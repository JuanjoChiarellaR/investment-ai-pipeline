---
name: query-load-status
description: Ad-hoc, read-only report of what is currently loaded in FACT_DAILY_PRICE — row count, min/max price_date per ticker, and total row count. Use anytime to check load status without hand-writing SQL. Not part of the Data Engineer Agent's automatic per-run workflow.
---

## Purpose
Answer "what's currently loaded in Snowflake?" on demand, for the user or a future Analytics
Agent, without hand-writing SQL each time. This is a standalone convenience skill — it is not
invoked automatically by the Data Engineer Agent's load workflow.

## Connection
Query via the Snowflake MCP tool (`mcp__snowflake__run_snowflake_query`) — SELECT is already
permitted in config/tools_config.yaml. This is simplest for interactive/ad-hoc use and doesn't
require spinning up a python connector.

## Procedure
Run against INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE:
1. Per-ticker: `SELECT ticker, COUNT(*) AS row_count, MIN(price_date) AS earliest_date, MAX(price_date) AS latest_date FROM FACT_DAILY_PRICE GROUP BY ticker ORDER BY ticker`
2. Total: `SELECT COUNT(*) AS total_rows FROM FACT_DAILY_PRICE`

If a specific ticker is requested, filter both queries with `WHERE ticker = '<TICKER>'`.

## Output
Return a simple table: ticker, row count, earliest date, latest date — plus the total row
count across all tickers. Read-only — never modifies data.
