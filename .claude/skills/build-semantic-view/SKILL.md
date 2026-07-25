---
name: build-semantic-view
description: Creates or replaces a Snowflake Semantic View exposing FACT_DAILY_PRICE, FACT_DAILY_RETURNS, and DIM_TICKER for future use by a Cortex Agent (conversational, natural-language queries). This is a separate consumer from Power BI — not used by the dashboard pipeline. Use as part of the Analytics Agent's workflow, as an independent parallel track to build-powerbi-view.
---

## Purpose
Prepare the data layer for a future Cortex Agent (a separate, optional project track — the user
wants to practice building one). This is NOT consumed by Power BI — see build-powerbi-view for
that. Semantic Views and plain SQL views are two parallel outputs from the same base tables,
each for a different consumer.

## Connection
Direct snowflake-connector-python connection (NOT the MCP), via scripts/analytics_agent.py —
same mechanism as build-powerbi-view. CREATE SEMANTIC VIEW is not in the MCP's
sql_statement_permissions allowlist, and mcp__snowflake__create_object has no semantic_view
object type either, but this works without restriction via a direct connection using the
ACCOUNTADMIN role.

## Procedure
1. Execute sql/build_semantic_view.sql via scripts/analytics_agent.py:
   python scripts/analytics_agent.py --sql-file sql/build_semantic_view.sql
   That file defines CREATE OR REPLACE SEMANTIC VIEW
   INVESTMENT_AI_PIPELINE.MARKET_DATA.SV_MARKET_ANALYTICS over FACT_DAILY_PRICE,
   FACT_DAILY_RETURNS, and DIM_TICKER, with TABLES/RELATIONSHIPS/FACTS/DIMENSIONS already
   defined. Do not hand-write or improvise this SQL — run the versioned file as-is.
2. If it errors, debug and fix directly in sql/build_semantic_view.sql, then re-run step 1.
3. If it succeeds cleanly, the statement is confirmed working — no further action needed on
   the file itself.

## Output
Report: the Semantic View's fully-qualified name and confirm it was created/replaced without
error. Note explicitly that this is prepared for a future Cortex Agent — no agent is being
created in this step.
