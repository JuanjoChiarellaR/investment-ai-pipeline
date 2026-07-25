"""Market Data Agent — downloads and validates historical OHLCV data from Yahoo Finance.

Modes:
  watchlist  (default) — fixed 8-ticker watchlist, 5 years
  tickers    — specific tickers passed via --tickers
  topn       — dynamic top-N US equities by market cap, via yfinance screener

Usage:
  python scripts/market_data_agent.py
  python scripts/market_data_agent.py --mode tickers --tickers AAPL,NVDA --years 2
  python scripts/market_data_agent.py --mode topn --topn 10 --years 1
"""

import argparse
import os
import time
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf
from curl_cffi import requests as cffi_requests

WATCHLIST = ["SPY", "QQQ", "VNQ", "VT", "IEF", "GLD", "AGG", "IXN", "^IRX"]
RAW_DATA_DIR = "data/raw"
LOG_FILE = os.path.join(RAW_DATA_DIR, "download_log.csv")
LOG_COLUMNS = ["ticker", "period_start", "period_end", "last_downloaded_at", "rows_downloaded", "status"]
MAX_YEARS = 5
MIN_DELAY_SECONDS = 3
RATE_LIMITED_DELAY_SECONDS = 5
MAX_RETRIES = 3


def load_log():
    if not os.path.exists(LOG_FILE):
        return pd.DataFrame(columns=LOG_COLUMNS)
    return pd.read_csv(LOG_FILE, parse_dates=["period_start", "period_end", "last_downloaded_at"])


def check_download_history(ticker, requested_start, requested_end, log_df):
    """Returns (verdict, start, end) where verdict is one of: skip, incremental, full."""
    ticker_rows = log_df[log_df["ticker"] == ticker].sort_values("last_downloaded_at", ascending=False)

    if ticker_rows.empty:
        return "full", requested_start, requested_end

    latest = ticker_rows.iloc[0]

    if latest["status"] == "failed":
        return "full", requested_start, requested_end

    if latest["period_start"] <= requested_start and latest["period_end"] >= requested_end:
        return "skip", latest["period_start"], latest["period_end"]

    if requested_end > latest["period_end"]:
        incremental_start = latest["period_end"] + timedelta(days=1)
        return "incremental", incremental_start, requested_end

    return "skip", latest["period_start"], latest["period_end"]


def download_ticker_ohlcv(ticker, start, end, session):
    """Downloads OHLCV for ONE ticker. Returns (dataframe_or_None, error_or_None)."""
    delay = RATE_LIMITED_DELAY_SECONDS

    for attempt in range(MAX_RETRIES + 1):
        try:
            df = yf.download(
                ticker,
                start=start.strftime("%Y-%m-%d"),
                end=(end + timedelta(days=1)).strftime("%Y-%m-%d"),
                session=session,
                progress=False,
                auto_adjust=False,
                threads=False,
            )

            if df is None or df.empty:
                return None, "empty response from Yahoo Finance"

            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            df = df.reset_index()
            df = df.rename(columns={"Adj Close": "Adj_Close"})
            df = df[["Date", "Open", "High", "Low", "Close", "Adj_Close", "Volume"]]
            df = df.dropna(subset=["Adj_Close"])

            return df, None

        except Exception as e:
            msg = str(e)
            if "429" in msg or "Too Many Requests" in msg.lower():
                if attempt < MAX_RETRIES:
                    time.sleep(delay)
                    delay *= 2
                    continue
                return None, f"rate limited after {MAX_RETRIES} retries: {msg}"
            return None, f"download error: {msg}"

    return None, "max retries exceeded"


def save_ticker_csv(ticker, df, is_incremental):
    path = os.path.join(RAW_DATA_DIR, f"{ticker}.csv")

    if is_incremental and os.path.exists(path):
        existing = pd.read_csv(path, parse_dates=["Date"])
        combined = pd.concat([existing, df], ignore_index=True)
        combined = combined.drop_duplicates(subset=["Date"]).sort_values("Date")
        combined.to_csv(path, index=False)
        return len(combined)

    df = df.sort_values("Date")
    df.to_csv(path, index=False)
    return len(df)


def log_download(ticker, period_start, period_end, rows_downloaded, status, log_df):
    original_start = period_start
    prior = log_df[(log_df["ticker"] == ticker) & (log_df["status"] == "success")]
    if not prior.empty:
        original_start = min(prior["period_start"].min(), period_start)

    new_row = pd.DataFrame([{
        "ticker": ticker,
        "period_start": original_start,
        "period_end": period_end,
        "last_downloaded_at": datetime.now(),
        "rows_downloaded": rows_downloaded,
        "status": status,
    }])

    log_df = new_row if log_df.empty else pd.concat([log_df, new_row], ignore_index=True)
    log_df.to_csv(LOG_FILE, index=False)
    return log_df


def get_topn_tickers(n):
    query = yf.EquityQuery("and", [
        yf.EquityQuery("eq", ["region", "us"]),
    ])
    result = yf.screen(query, sortField="intradaymarketcap", sortAsc=False, size=n)
    quotes = result.get("quotes", [])
    return [q["symbol"] for q in quotes[:n]]


def run(tickers, years, mode_label):
    years = min(years, MAX_YEARS)
    requested_end = datetime.now().date()
    requested_end = datetime(requested_end.year, requested_end.month, requested_end.day)
    requested_start = requested_end - timedelta(days=int(years * 365.25))

    os.makedirs(RAW_DATA_DIR, exist_ok=True)
    log_df = load_log()

    session = cffi_requests.Session(impersonate="chrome")

    skipped, incremental_done, full_done, failed = [], [], [], []

    for i, ticker in enumerate(tickers):
        verdict, start, end = check_download_history(ticker, requested_start, requested_end, log_df)

        if verdict == "skip":
            print(f"[{ticker}] SKIP — already covered ({start.date()} to {end.date()})")
            skipped.append(ticker)
            continue

        if i > 0:
            time.sleep(MIN_DELAY_SECONDS)

        print(f"[{ticker}] {verdict.upper()} download — {start.date()} to {end.date()}")
        df, error = download_ticker_ohlcv(ticker, start, end, session)

        if error:
            print(f"[{ticker}] FAILED — {error}")
            log_df = log_download(ticker, start, end, 0, "failed", log_df)
            failed.append(ticker)
            continue

        rows_saved = save_ticker_csv(ticker, df, is_incremental=(verdict == "incremental"))
        log_df = log_download(ticker, start, end, rows_saved, "success", log_df)
        print(f"[{ticker}] SUCCESS — {rows_saved} rows saved")

        if verdict == "incremental":
            incremental_done.append(ticker)
        else:
            full_done.append(ticker)

    print("\n=== Market Data Agent — Summary ===")
    print(f"Mode: {mode_label}")
    print(f"Skipped: {len(skipped)} {skipped}")
    print(f"Incrementally updated: {len(incremental_done)} {incremental_done}")
    print(f"Fully downloaded: {len(full_done)} {full_done}")
    print(f"Failed: {len(failed)} {failed}")


def main():
    parser = argparse.ArgumentParser(description="Market Data Agent")
    parser.add_argument("--mode", choices=["watchlist", "tickers", "topn"], default="watchlist")
    parser.add_argument("--tickers", type=str, default="", help="Comma-separated tickers (mode=tickers)")
    parser.add_argument("--years", type=float, default=None, help="Years of history (capped at 5; default 5 for watchlist/tickers, 1 for topn)")
    parser.add_argument("--topn", type=int, default=10, help="Number of tickers (mode=topn)")
    args = parser.parse_args()

    if args.mode == "watchlist":
        run(WATCHLIST, years=args.years or 5, mode_label="watchlist")
    elif args.mode == "tickers":
        tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
        run(tickers, years=args.years or 5, mode_label=f"specific tickers ({len(tickers)})")
    elif args.mode == "topn":
        tickers = get_topn_tickers(args.topn)
        run(tickers, years=args.years or 1, mode_label=f"top-{args.topn} by market cap")


if __name__ == "__main__":
    main()
