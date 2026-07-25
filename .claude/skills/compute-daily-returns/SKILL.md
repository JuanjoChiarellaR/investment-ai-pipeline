---
name: compute-daily-returns
description: Computes daily return per ticker (from adj_close) and the daily risk-free rate reference (derived from ^IRX) into FACT_DAILY_RETURNS. Use as the first step of the Analytics Agent's workflow, and whenever FACT_DAILY_PRICE has new data to reflect.
---

## Purpose
Turn raw daily prices into daily returns — the base unit Power BI will use to compute any
dynamic KPI (cumulative return, volatility, Sharpe ratio) over whatever date range the user
filters to.

## Connection
Via the Snowflake MCP tool calls (mcp__snowflake__run_snowflake_query) — no Python connector.

## Return calculation
Use adj_close (not close) — it already accounts for splits and dividends, which is why the
Market Data Agent's contract distinguishes it from raw close.
daily_return for ticker T on date D = (adj_close_D / adj_close_previous_trading_day) - 1
Computed via the LAG() window function partitioned by ticker, ordered by price_date. The first
date for each ticker will have a NULL daily_return (no prior day to compare) — this is expected
and correct, not an error.

## Risk-free rate calculation
^IRX's adj_close is an annualized percentage (e.g. 4.35 means 4.35% annualized), not a decimal
and not a daily rate. Converted: daily_risk_free_rate = (irx_adj_close / 100) / 252
(252 = standard trading-days-per-year convention). This value is joined onto every ticker's row
for the same price_date — it is the same value across all tickers on a given date, by design.

## Procedure
Execute the statement in sql/compute_daily_returns.sql via MCP
(mcp__snowflake__run_snowflake_query). That statement:
1. CREATE OR REPLACEs FACT_DAILY_RETURNS, computing daily_return per ticker via LAG() over
   FACT_DAILY_PRICE, for every ticker in DIM_TICKER (including ^IRX itself — it also gets a row
   here, useful for reference, even though it's excluded from the correlation matrix).
2. Joins the ^IRX-derived daily_risk_free_rate onto every row by matching price_date.
3. Sets calculated_at to the current timestamp.
This is a full rebuild each time (CREATE OR REPLACE), not an incremental append — daily returns
are cheap to recompute for the full history, and this avoids any drift/edge-case bugs from
partial incremental logic. Do not hand-write or improvise this SQL — run the versioned file as-is
so the logic stays reproducible across runs.

## Output
Report: number of tickers processed, total rows written, and the price_date range covered.
