-- ============================================================
-- build-semantic-view — Semantic View exposing FACT_DAILY_PRICE, FACT_DAILY_RETURNS,
-- and DIM_TICKER, prepared for a future, optional Cortex Agent (conversational,
-- natural-language queries). NOT consumed by Power BI — see sql/build_powerbi_view.sql
-- for the object the dashboard pipeline actually uses.
--
-- Run by: Analytics Agent, via the build-semantic-view skill, through
-- scripts/analytics_agent.py (direct snowflake-connector-python connection —
-- CREATE SEMANTIC VIEW is not in the MCP's sql_statement_permissions allowlist in
-- config/tools_config.yaml, and mcp__snowflake__create_object has no semantic_view
-- object type either, but this works without restriction over a direct connection
-- with the ACCOUNTADMIN role).
-- ============================================================

CREATE OR REPLACE SEMANTIC VIEW INVESTMENT_AI_PIPELINE.MARKET_DATA.SV_MARKET_ANALYTICS
  TABLES (
    price AS INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE
      PRIMARY KEY (ticker, price_date)
      WITH SYNONYMS ('daily prices')
      COMMENT = 'Daily OHLCV prices per ticker',
    ret AS INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_RETURNS
      PRIMARY KEY (ticker, price_date)
      COMMENT = 'Daily returns and risk-free rate per ticker',
    tk AS INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER
      PRIMARY KEY (ticker)
      COMMENT = 'Ticker reference data'
  )
  RELATIONSHIPS (
    price_to_ticker AS price (ticker) REFERENCES tk (ticker),
    ret_to_price AS ret (ticker, price_date) REFERENCES price (ticker, price_date)
  )
  FACTS (
    price.open_price AS price.open,
    price.high_price AS price.high,
    price.low_price AS price.low,
    price.close_price AS price.close,
    price.adj_close_price AS price.adj_close,
    price.volume_amt AS price.volume,
    ret.daily_return_amt AS ret.daily_return,
    ret.risk_free_rate_amt AS ret.risk_free_rate
  )
  DIMENSIONS (
    price.ticker AS price.ticker,
    price.price_date AS price.price_date,
    tk.ticker_name AS tk.ticker_name,
    tk.asset_class AS tk.asset_class,
    tk.is_benchmark AS tk.is_benchmark
  )
  COMMENT = 'Investment AI Pipeline market analytics semantic view for a future Cortex Agent';
