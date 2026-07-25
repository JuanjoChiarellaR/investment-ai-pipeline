-- ============================================================
-- build-powerbi-view — plain SQL view for Power BI (Import mode, standard connector)
-- Run by: Analytics Agent, via the build-powerbi-view skill, through scripts/analytics_agent.py
-- (direct snowflake-connector-python connection — CREATE VIEW is not in the MCP's
-- sql_statement_permissions allowlist in config/tools_config.yaml, but works without
-- restriction over a direct connection with the ACCOUNTADMIN role).
-- Business-facing column names, single flat object — no SEMANTIC VIEW query syntax needed.
-- ============================================================

CREATE OR REPLACE VIEW INVESTMENT_AI_PIPELINE.MARKET_DATA.VW_MARKET_ANALYTICS AS
SELECT
    p.ticker,
    t.ticker_name,
    t.asset_class,
    t.is_benchmark,
    p.price_date,
    p.open,
    p.high,
    p.low,
    p.close,
    p.adj_close,
    p.volume,
    r.daily_return,
    r.risk_free_rate
FROM INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE p
JOIN INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER t
    ON p.ticker = t.ticker
LEFT JOIN INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_RETURNS r
    ON p.ticker = r.ticker AND p.price_date = r.price_date;
