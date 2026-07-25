"""Data Engineer Agent — loads Market Data Agent CSVs into Snowflake.

Owns: INVESTMENT_AI_PIPELINE.MARKET_DATA (DIM_TICKER, FACT_DAILY_PRICE, LOAD_LOG).
Does NOT calculate KPIs, does NOT touch Cortex/semantic objects (Analytics Agent's scope).

For every {TICKER}.csv found in the input directory:
  1. validate-csv-contract  — reject malformed files before they ever reach Snowflake
  2. load-to-snowflake      — upsert (MERGE) into DIM_TICKER / FACT_DAILY_PRICE
  3. verify-load-quality    — sanity-check what actually landed in Snowflake
  4. log-load-result        — always write one LOAD_LOG row per ticker

Usage:
  python scripts/data_engineer_agent.py
  python scripts/data_engineer_agent.py --data-dir data/raw
"""

import argparse
import glob
import os
import re
import uuid
from datetime import datetime, timezone

import pandas as pd
import snowflake.connector
from snowflake.connector.pandas_tools import write_pandas

RAW_DATA_DIR = "data/raw"
EXCLUDE_FILES = {"download_log.csv"}

CONTRACT_COLUMNS = ["Date", "Open", "High", "Low", "Close", "Adj_Close", "Volume"]
NUMERIC_FLOAT_COLUMNS = ["Open", "High", "Low", "Close", "Adj_Close"]

DATABASE = os.environ.get("SNOWFLAKE_DATABASE", "INVESTMENT_AI_PIPELINE")
SCHEMA = os.environ.get("SNOWFLAKE_SCHEMA", "MARKET_DATA")
FQ_DIM_TICKER = f"{DATABASE}.{SCHEMA}.DIM_TICKER"
FQ_FACT_DAILY_PRICE = f"{DATABASE}.{SCHEMA}.FACT_DAILY_PRICE"
FQ_LOAD_LOG = f"{DATABASE}.{SCHEMA}.LOAD_LOG"


# ------------------------------------------------------------------
# Connection
# ------------------------------------------------------------------

def get_connection():
    """Standalone snowflake-connector-python connection (NOT the MCP)."""
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        role=os.environ.get("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        database=DATABASE,
        schema=SCHEMA,
    )


# ------------------------------------------------------------------
# Skill 1: validate-csv-contract
# ------------------------------------------------------------------

def validate_csv_contract(csv_path):
    """Returns dict(passed, reason, df). df is the parsed DataFrame if passed, else None."""
    try:
        df = pd.read_csv(csv_path)
    except Exception as e:
        return {"passed": False, "reason": f"could not read CSV: {e}", "df": None}

    actual_columns = list(df.columns)
    if actual_columns != CONTRACT_COLUMNS:
        return {
            "passed": False,
            "reason": f"columns do not match contract exactly: expected {CONTRACT_COLUMNS}, got {actual_columns}",
            "df": None,
        }

    if len(df) < 1:
        return {"passed": False, "reason": "file has 0 data rows", "df": None}

    null_adj_close = df["Adj_Close"].isna().sum()
    if null_adj_close > 0:
        return {"passed": False, "reason": f"{null_adj_close} rows with null Adj_Close", "df": None}

    parsed_dates = pd.to_datetime(df["Date"], errors="coerce")
    bad_dates = parsed_dates.isna().sum()
    if bad_dates > 0:
        return {"passed": False, "reason": f"{bad_dates} rows with unparseable Date", "df": None}

    for col in NUMERIC_FLOAT_COLUMNS:
        numeric = pd.to_numeric(df[col], errors="coerce")
        bad = numeric.isna() & df[col].notna()
        if bad.sum() > 0:
            return {"passed": False, "reason": f"{col} column contains non-numeric values", "df": None}

    volume_numeric = pd.to_numeric(df["Volume"], errors="coerce")
    bad_volume = volume_numeric.isna() & df["Volume"].notna()
    if bad_volume.sum() > 0:
        return {"passed": False, "reason": "Volume column contains non-numeric values", "df": None}
    non_integer_volume = (volume_numeric.dropna() % 1 != 0).sum()
    if non_integer_volume > 0:
        return {"passed": False, "reason": f"Volume column contains {non_integer_volume} non-integer values", "df": None}

    return {"passed": True, "reason": None, "df": df}


# ------------------------------------------------------------------
# Skill 2: load-to-snowflake
# ------------------------------------------------------------------

def _sanitize_identifier(ticker):
    return re.sub(r"[^A-Za-z0-9_]", "_", ticker)


def load_to_snowflake(conn, ticker, df):
    """Upserts one ticker's validated DataFrame into DIM_TICKER / FACT_DAILY_PRICE.

    Returns dict(success, rows_inserted, rows_updated, error).
    """
    cur = conn.cursor()
    stage_table = f"STG_FACT_DAILY_PRICE_{_sanitize_identifier(ticker)}"

    try:
        # Step 1: ensure ticker exists in DIM_TICKER
        cur.execute(f"SELECT 1 FROM {FQ_DIM_TICKER} WHERE ticker = %s", (ticker,))
        if cur.fetchone() is None:
            cur.execute(
                f"INSERT INTO {FQ_DIM_TICKER} (ticker, first_loaded_at) VALUES (%s, CURRENT_TIMESTAMP())",
                (ticker,),
            )

        # Step 2/3: build staging DataFrame matching target table shape
        stage_df = df.rename(columns={
            "Date": "price_date",
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Adj_Close": "adj_close",
            "Volume": "volume",
        }).copy()
        stage_df["price_date"] = pd.to_datetime(stage_df["price_date"]).dt.date
        stage_df["ticker"] = ticker
        stage_df["loaded_at"] = pd.Timestamp.now()
        for col in ["open", "high", "low", "close", "adj_close"]:
            stage_df[col] = stage_df[col].astype(float)
        stage_df["volume"] = stage_df["volume"].astype("int64")
        stage_df = stage_df[["ticker", "price_date", "open", "high", "low", "close", "adj_close", "volume", "loaded_at"]]

        success, nchunks, nrows, _ = write_pandas(
            conn,
            stage_df,
            stage_table,
            auto_create_table=True,
            table_type="temporary",
            quote_identifiers=False,
            overwrite=True,
            use_logical_type=True,
        )
        if not success:
            return {"success": False, "rows_inserted": None, "rows_updated": None,
                     "error": f"write_pandas failed to stage {nrows} rows for {ticker}"}

        # Step 4: MERGE staging -> FACT_DAILY_PRICE
        merge_sql = f"""
            MERGE INTO {FQ_FACT_DAILY_PRICE} AS tgt
            USING {stage_table} AS src
            ON tgt.ticker = src.ticker AND tgt.price_date = src.price_date
            WHEN MATCHED THEN UPDATE SET
                tgt.open = src.open,
                tgt.high = src.high,
                tgt.low = src.low,
                tgt.close = src.close,
                tgt.adj_close = src.adj_close,
                tgt.volume = src.volume,
                tgt.loaded_at = src.loaded_at
            WHEN NOT MATCHED THEN INSERT (ticker, price_date, open, high, low, close, adj_close, volume, loaded_at)
            VALUES (src.ticker, src.price_date, src.open, src.high, src.low, src.close, src.adj_close, src.volume, src.loaded_at)
        """
        cur.execute(merge_sql)
        result = cur.fetchone()
        rows_inserted = result[0] if result else 0
        rows_updated = result[1] if result and len(result) > 1 else 0

        conn.commit()
        return {"success": True, "rows_inserted": rows_inserted, "rows_updated": rows_updated, "error": None}

    except Exception as e:
        conn.rollback()
        return {"success": False, "rows_inserted": None, "rows_updated": None, "error": str(e)}

    finally:
        # Step 5: never leave a staging table behind, success or failure
        try:
            cur.execute(f"DROP TABLE IF EXISTS {stage_table}")
        except Exception:
            pass
        cur.close()


# ------------------------------------------------------------------
# Skill 3: verify-load-quality
# ------------------------------------------------------------------

def verify_load_quality(conn, ticker, df):
    """Read-only sanity checks against FACT_DAILY_PRICE for the ticker just merged.

    Returns dict(status, issues) where status is PASS or WARN.
    Runs all three checks in a single round trip to Snowflake.
    """
    csv_unique_dates = pd.to_datetime(df["Date"]).dt.date.nunique()
    cur = conn.cursor()
    try:
        cur.execute(
            f"""
            WITH t AS (
                SELECT price_date, open, high, low, close, adj_close, volume
                FROM {FQ_FACT_DAILY_PRICE}
                WHERE ticker = %s
            ),
            dup AS (
                SELECT price_date FROM t GROUP BY price_date HAVING COUNT(*) > 1
            )
            SELECT
                (SELECT COUNT(DISTINCT price_date) FROM t) AS unique_dates,
                (SELECT COUNT(*) FROM t
                    WHERE open <= 0 OR high <= 0 OR low <= 0 OR close <= 0 OR adj_close <= 0
                       OR volume < 0 OR price_date > CURRENT_DATE()) AS bad_rows,
                (SELECT COUNT(*) FROM dup) AS dup_rows
            """,
            (ticker,),
        )
        sf_unique_dates, bad_rows, dup_rows = cur.fetchone()

        issues = []
        if sf_unique_dates < csv_unique_dates:
            issues.append(f"row count mismatch: CSV has {csv_unique_dates} unique dates, Snowflake has {sf_unique_dates}")
        if bad_rows > 0:
            issues.append(f"{bad_rows} rows fail business sanity checks (non-positive price, negative volume, or future date)")
        if dup_rows > 0:
            issues.append(f"{dup_rows} duplicate PK rows")

        status = "WARN" if issues else "PASS"
        return {"status": status, "issues": issues}

    finally:
        cur.close()


# ------------------------------------------------------------------
# Skill 4: log-load-result
# ------------------------------------------------------------------

def log_load_result(conn, run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail):
    cur = conn.cursor()
    try:
        cur.execute(
            f"""
            INSERT INTO {FQ_LOAD_LOG}
                (run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail, logged_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP())
            """,
            (run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail),
        )
        conn.commit()
    finally:
        cur.close()


# ------------------------------------------------------------------
# Orchestration
# ------------------------------------------------------------------

def discover_ticker_csvs(data_dir):
    paths = sorted(glob.glob(os.path.join(data_dir, "*.csv")))
    return [p for p in paths if os.path.basename(p) not in EXCLUDE_FILES]


def run(data_dir=RAW_DATA_DIR):
    run_id = str(uuid.uuid4())
    print(f"=== Data Engineer Agent — run_id={run_id} ===")

    csv_paths = discover_ticker_csvs(data_dir)
    if not csv_paths:
        print(f"No ticker CSVs found in {data_dir}")
        return

    conn = get_connection()

    loaded_ok = []          # (ticker, rows_inserted, rows_updated)
    skipped_validation = [] # (ticker, reason)
    failed_load = []        # (ticker, error)
    warned = []             # (ticker, issues_str)

    try:
        for csv_path in csv_paths:
            ticker = os.path.splitext(os.path.basename(csv_path))[0].upper()
            print(f"\n[{ticker}] processing {csv_path}")

            status = None
            failed_step = None
            rows_inserted = None
            rows_updated = None
            detail = None

            # Step 1: validate-csv-contract
            validation = validate_csv_contract(csv_path)
            if not validation["passed"]:
                print(f"[{ticker}] VALIDATION FAILED — {validation['reason']}")
                status = "skipped_validation"
                failed_step = "validation"
                detail = validation["reason"]
                skipped_validation.append((ticker, validation["reason"]))
                log_load_result(conn, run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail)
                continue

            df = validation["df"]
            print(f"[{ticker}] validation PASSED ({len(df)} rows)")

            # Step 2: load-to-snowflake
            load_result = load_to_snowflake(conn, ticker, df)
            if not load_result["success"]:
                print(f"[{ticker}] LOAD FAILED — {load_result['error']}")
                status = "failed"
                failed_step = "load"
                detail = load_result["error"]
                failed_load.append((ticker, load_result["error"]))
                log_load_result(conn, run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail)
                continue

            rows_inserted = load_result["rows_inserted"]
            rows_updated = load_result["rows_updated"]
            print(f"[{ticker}] LOAD SUCCESS — inserted={rows_inserted}, updated={rows_updated}")

            # Step 3: verify-load-quality
            quality = verify_load_quality(conn, ticker, df)
            if quality["status"] == "PASS":
                print(f"[{ticker}] QUALITY PASS")
                status = "success"
                failed_step = None
                detail = None
                loaded_ok.append((ticker, rows_inserted, rows_updated))
            else:
                issues_str = "; ".join(quality["issues"])
                print(f"[{ticker}] QUALITY WARN — {issues_str}")
                status = "success_with_warnings"
                failed_step = None
                detail = issues_str
                warned.append((ticker, issues_str))
                loaded_ok.append((ticker, rows_inserted, rows_updated))

            # Step 4: log-load-result (mandatory for every ticker)
            log_load_result(conn, run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail)

        # Total row count in FACT_DAILY_PRICE after the run
        cur = conn.cursor()
        cur.execute(f"SELECT COUNT(*) FROM {FQ_FACT_DAILY_PRICE}")
        total_rows = cur.fetchone()[0]
        cur.close()

    finally:
        conn.close()

    print("\n=== Data Engineer Agent — Summary ===")
    print(f"run_id: {run_id}")
    print(f"Loaded successfully: {len(loaded_ok)}")
    for ticker, ins, upd in loaded_ok:
        print(f"  [{ticker}] inserted={ins}, updated={upd}")
    print(f"Skipped (failed validation): {len(skipped_validation)}")
    for ticker, reason in skipped_validation:
        print(f"  [{ticker}] {reason}")
    print(f"Failed during load: {len(failed_load)}")
    for ticker, error in failed_load:
        print(f"  [{ticker}] {error}")
    print(f"Loaded with data-quality warnings: {len(warned)}")
    for ticker, issues_str in warned:
        print(f"  [{ticker}] {issues_str}")
    print(f"Total rows in FACT_DAILY_PRICE: {total_rows}")


def main():
    parser = argparse.ArgumentParser(description="Data Engineer Agent")
    parser.add_argument("--data-dir", type=str, default=RAW_DATA_DIR, help="Directory containing ticker CSVs")
    args = parser.parse_args()
    run(data_dir=args.data_dir)


if __name__ == "__main__":
    main()
