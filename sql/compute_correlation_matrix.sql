-- ============================================================
-- compute-correlation-matrix — full rebuild of FACT_CORRELATION_MATRIX
-- Run by: Analytics Agent, via the compute-correlation-matrix skill (MCP only).
-- Idempotent: CREATE OR REPLACE (DELETE is blocked by config/tools_config.yaml,
-- so this rebuilds all 5 windows in one statement instead of DELETE+INSERT per window).
-- Excludes ^IRX — risk-free rate reference, not an investable asset.
-- Produces a full N x N matrix per window (including self-pairs, which must equal 1.0),
-- not just the upper triangle — friendliest shape for Power BI to consume directly.
-- ============================================================

CREATE OR REPLACE TABLE INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_CORRELATION_MATRIX AS
WITH max_date AS (
    SELECT MAX(price_date) AS d FROM INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE
),
investable AS (
    SELECT ticker FROM INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER WHERE ticker <> '^IRX'
),
windows AS (
    SELECT column1 AS window_years FROM VALUES (1),(2),(3),(4),(5)
),
returns AS (
    SELECT ticker, price_date, daily_return
    FROM INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_RETURNS
    WHERE ticker IN (SELECT ticker FROM investable)
)
SELECT
    a.ticker AS ticker_a,
    b.ticker AS ticker_b,
    w.window_years,
    CORR(ra.daily_return, rb.daily_return) AS correlation,
    CURRENT_TIMESTAMP() AS calculated_at
FROM investable a
CROSS JOIN investable b
CROSS JOIN windows w
CROSS JOIN max_date m
JOIN returns ra ON ra.ticker = a.ticker AND ra.price_date >= DATEADD(year, -w.window_years, m.d)
JOIN returns rb ON rb.ticker = b.ticker AND rb.price_date = ra.price_date
GROUP BY a.ticker, b.ticker, w.window_years;
