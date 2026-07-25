-- ============================================================
-- compute-daily-returns — full rebuild of FACT_DAILY_RETURNS
-- Run by: Analytics Agent, via the compute-daily-returns skill (MCP only).
-- Idempotent: CREATE OR REPLACE, safe to re-run any time FACT_DAILY_PRICE changes.
--
-- daily_return = adj_close(D) / adj_close(previous trading day) - 1, per ticker
--   (LAG() window function; first date per ticker gets NULL, expected/correct)
-- risk_free_rate = ^IRX's adj_close (annualized T-Bill yield, e.g. 4.35 = 4.35%)
--   converted to a daily rate: (adj_close / 100) / 252 trading days per year.
--   Same value across all tickers for a given price_date (shared reference).
-- ============================================================

CREATE OR REPLACE TABLE INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_RETURNS AS
WITH returns AS (
    SELECT
        ticker,
        price_date,
        adj_close / LAG(adj_close) OVER (PARTITION BY ticker ORDER BY price_date) - 1 AS daily_return
    FROM INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE
),
irx AS (
    SELECT price_date, (adj_close / 100.0) / 252.0 AS risk_free_rate
    FROM INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE
    WHERE ticker = '^IRX'
)
SELECT
    r.ticker,
    r.price_date,
    r.daily_return,
    i.risk_free_rate,
    CURRENT_TIMESTAMP() AS calculated_at
FROM returns r
LEFT JOIN irx i ON r.price_date = i.price_date;
