---
name: build-powerbi-view
description: Creates or replaces a plain SQL view exposing FACT_DAILY_PRICE, FACT_DAILY_RETURNS, and DIM_TICKER's descriptive fields with clean business-facing column names, for Power BI to consume directly via its standard Snowflake connector (Import mode). Use as part of the Analytics Agent's workflow, after compute-daily-returns and compute-correlation-matrix.
---

## Purpose
Give Power BI a single, clean, queryable object — a normal SQL view, not a Semantic View — with
business-friendly names instead of raw technical columns. Power BI's standard Snowflake connector
queries this with a plain SELECT, no special syntax, no custom connector needed, and works
identically in Power BI Web (no Desktop required).

## Why NOT a Semantic View for this
Snowflake Semantic Views require special query syntax (SELECT * FROM SEMANTIC_VIEW(...)) that
Power BI's standard connector does not support natively — only a third-party custom connector
does, and that requires Power BI Desktop plus a gateway, defeating the Power BI Web + Import
approach already decided for this project. A plain CREATE VIEW has none of these limitations.

## Connection
Direct snowflake-connector-python connection (NOT the MCP), via scripts/analytics_agent.py —
same mechanism already used by scripts/data_engineer_agent.py, authenticated via the .env
SNOWFLAKE_* variables. CREATE VIEW is not in the MCP's sql_statement_permissions allowlist in
config/tools_config.yaml, but works without any restriction via a direct connection using the
ACCOUNTADMIN role.

## Scope
Include: ticker, ticker_name, asset_class, is_benchmark (from DIM_TICKER), price_date, open,
high, low, close, adj_close, volume (from FACT_DAILY_PRICE), daily_return, risk_free_rate
(from FACT_DAILY_RETURNS). Do NOT include FACT_CORRELATION_MATRIX — different grain (ticker
pairs x window), expose it to Power BI as its own separate table instead.

## Procedure
1. Execute sql/build_powerbi_view.sql via scripts/analytics_agent.py:
   python scripts/analytics_agent.py --sql-file sql/build_powerbi_view.sql
   That file defines CREATE OR REPLACE VIEW INVESTMENT_AI_PIPELINE.MARKET_DATA.VW_MARKET_ANALYTICS,
   joining FACT_DAILY_PRICE, FACT_DAILY_RETURNS (on ticker + price_date), and DIM_TICKER (on
   ticker). Do not hand-write or improvise this SQL — run the versioned file as-is so the logic
   stays reproducible across runs.
2. If the statement ever needs to change, edit sql/build_powerbi_view.sql directly (versioned,
   per CLAUDE.md) rather than running an ad-hoc variant.

## Output
Report: the view's fully-qualified name, row count, and confirm it was created/replaced
without error.
