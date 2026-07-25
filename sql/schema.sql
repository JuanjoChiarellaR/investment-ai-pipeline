-- ============================================================
-- Investment AI Pipeline — Market Data Schema
-- Created and owned by: Data Engineer Agent
-- Run once (or whenever schema changes) via the Snowflake MCP connection
-- ============================================================

CREATE DATABASE IF NOT EXISTS INVESTMENT_AI_PIPELINE;

CREATE SCHEMA IF NOT EXISTS INVESTMENT_AI_PIPELINE.MARKET_DATA;

CREATE TABLE IF NOT EXISTS INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER (
    ticker VARCHAR PRIMARY KEY,
    first_loaded_at TIMESTAMP_NTZ
);

CREATE TABLE IF NOT EXISTS INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_PRICE (
    ticker VARCHAR,
    price_date DATE,
    open FLOAT,
    high FLOAT,
    low FLOAT,
    close FLOAT,
    adj_close FLOAT,
    volume NUMBER,
    loaded_at TIMESTAMP_NTZ,
    PRIMARY KEY (ticker, price_date)
);

-- Note: FACT_KPI_METRICS is NOT created here — that table belongs to the
-- Analytics Agent (Agent 3), which owns its own schema/DDL.

-- ============================================================
-- LOAD_LOG — per-ticker, per-run outcome record
-- Owned by: Data Engineer Agent. Append-only operational history,
-- written once per ticker per run by the log-load-result skill.
-- Status values: success, success_with_warnings, skipped_validation, failed
-- failed_step values: validation, load, quality_check, or NULL
-- (NULL when status is success or success_with_warnings)
-- ============================================================

CREATE TABLE IF NOT EXISTS INVESTMENT_AI_PIPELINE.MARKET_DATA.LOAD_LOG (
    log_id NUMBER AUTOINCREMENT PRIMARY KEY,
    run_id VARCHAR NOT NULL,
    ticker VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    failed_step VARCHAR,
    rows_inserted NUMBER,
    rows_updated NUMBER,
    detail VARCHAR,
    logged_at TIMESTAMP_NTZ NOT NULL
);
