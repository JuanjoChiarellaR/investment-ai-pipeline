---
name: verify-load-quality
description: Runs post-merge quality checks on FACT_DAILY_PRICE for a just-loaded ticker — row reconciliation against the source CSV, business sanity checks, and duplicate-PK detection. Use AFTER load-to-snowflake has merged a ticker's data, to confirm what landed in Snowflake is correct and complete.
---

## Purpose
`validate-csv-contract` checks the source file is well-formed, and `load-to-snowflake` checks
the MERGE ran. Neither can see what actually ended up in Snowflake. This skill closes that gap:
it verifies the loaded data is complete and sane, catching silent MERGE failures or bad values
that would otherwise go unnoticed.

## Connection
Same as load-to-snowflake: a direct snowflake-connector-python connection using
SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD, SNOWFLAKE_ROLE, SNOWFLAKE_WAREHOUSE,
SNOWFLAKE_DATABASE, SNOWFLAKE_SCHEMA. Read-only — never modifies rows.

## Checks (run against FACT_DAILY_PRICE for the ticker just merged)
1. **Reconciliation**: COUNT(DISTINCT price_date) in Snowflake for the ticker must be >=
   COUNT(DISTINCT Date) in the validated CSV that was just loaded. A lower count means the
   MERGE silently dropped or partially applied rows.
2. **Business sanity**: no row with open, high, low, close, or adj_close <= 0; no row with
   negative volume; no row with price_date in the future (> today).
3. **No duplicate PK**: `GROUP BY ticker, price_date HAVING COUNT(*) > 1` must return zero
   rows for this ticker.

## Output
Return: PASS, or WARN plus a list of specific issues found (e.g. "row count mismatch: CSV has
1255 unique dates, Snowflake has 1200", "3 rows with non-positive close price", "2 duplicate
PK rows"). This is a signal, not a gate — never undo, retry, or modify the load based on the
result. The calling agent decides what to do with a WARN.
