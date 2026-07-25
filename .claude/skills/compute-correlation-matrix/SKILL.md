---
name: compute-correlation-matrix
description: Computes pairwise Pearson correlation between all investable tickers (excluding ^IRX) for 5 fixed lookback windows (1, 2, 3, 4, 5 years) into FACT_CORRELATION_MATRIX. Use as the second step of the Analytics Agent's workflow, after compute-daily-returns.
---

## Purpose
Pre-calculate the correlation matrix because it's computationally heavier (a self-join across
every pair of tickers) and doesn't fit a simple dynamic DAX pattern the way single-ticker
metrics do — this is the one deliberate exception to "leave everything at daily grain".

## Connection
Via the Snowflake MCP tool calls (mcp__snowflake__run_snowflake_query) — no Python connector.

## Scope of tickers
All tickers in DIM_TICKER EXCEPT ^IRX (is_benchmark alone is not the filter — ^IRX specifically
is excluded because it's a risk-free rate reference, not an investable asset; other benchmarks
like SPY/AGG/VT ARE included in the matrix).

## Windows
Exactly 5 window lengths, in years: 1, 2, 3, 4, 5 — each measured back from the most recent
price_date in FACT_DAILY_PRICE.

## Procedure
Execute the statement in sql/compute_correlation_matrix.sql via MCP
(mcp__snowflake__run_snowflake_query). That statement rebuilds all 5 windows in ONE idempotent
CREATE OR REPLACE TABLE statement — DELETE is blocked by config/tools_config.yaml, so this is a
full rebuild rather than a per-window DELETE+INSERT. For every pair of investable tickers
(including a ticker against itself, which must equal 1.0 — check this in verification), it
computes Snowflake's native CORR(a.daily_return, b.daily_return) over FACT_DAILY_RETURNS,
filtered to price_date >= the window's start date, joining ticker A and ticker B's daily_return
on matching price_date. The result is a full N x N matrix per window, not just the upper
triangle. Do not hand-write or improvise this SQL — run the versioned file as-is so the logic
stays reproducible across runs.

## Output
Report: number of ticker pairs computed per window (should be identical across all 5 windows),
and confirm every ticker's self-correlation (ticker_a = ticker_b) equals 1.0.
