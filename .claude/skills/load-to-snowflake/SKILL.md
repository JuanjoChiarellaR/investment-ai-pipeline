---
name: load-to-snowflake
description: Bulk-loads a validated ticker CSV into Snowflake using write_pandas and merges it into FACT_DAILY_PRICE, avoiding duplicate rows. Use AFTER validate-csv-contract has confirmed the file is valid.
---

## Purpose
Efficiently load one ticker's OHLCV data into Snowflake, upserting rather than duplicating on repeated runs.

## Connection
Use snowflake-connector-python directly (not the MCP) with connection parameters from environment variables: SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD, SNOWFLAKE_ROLE (ACCOUNTADMIN), SNOWFLAKE_WAREHOUSE (COMPUTE_WH), SNOWFLAKE_DATABASE (INVESTMENT_AI_PIPELINE), SNOWFLAKE_SCHEMA (MARKET_DATA).

## Procedure
1. Ensure the ticker exists in DIM_TICKER: if not present, INSERT it with first_loaded_at = current timestamp
2. Load the validated DataFrame into a temporary staging table using write_pandas (auto_create_table=True, table_type="temporary")
3. Rename/lowercase the DataFrame columns to match the target table (ticker, price_date, open, high, low, close, adj_close, volume, loaded_at) before staging
4. Run a MERGE from the staging table into FACT_DAILY_PRICE on (ticker, price_date):
   - WHEN MATCHED: update all price columns and loaded_at
   - WHEN NOT MATCHED: insert the full row
5. Drop the staging table, whether the merge succeeded or failed

## Output
Return: ticker, rows inserted, rows updated, and success/failure — this is what the calling agent uses for its final summary.
