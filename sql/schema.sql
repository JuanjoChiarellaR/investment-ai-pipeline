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

ALTER TABLE INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER
    ADD COLUMN IF NOT EXISTS ticker_name VARCHAR;
ALTER TABLE INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER
    ADD COLUMN IF NOT EXISTS asset_class VARCHAR;
ALTER TABLE INVESTMENT_AI_PIPELINE.MARKET_DATA.DIM_TICKER
    ADD COLUMN IF NOT EXISTS is_benchmark BOOLEAN;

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

-- ============================================================
-- FACT_DAILY_RETURNS — daily return per ticker + daily risk-free rate reference
-- Owned by: Analytics Agent. Computed from FACT_DAILY_PRICE via compute-daily-returns skill.
-- risk_free_rate is derived from ^IRX (annualized T-Bill yield / 100 / 252 trading days),
-- and is the SAME value across all tickers for a given price_date (shared reference, not
-- ticker-specific) — this is intentional, see Analytics Agent spec.
-- ============================================================

CREATE TABLE IF NOT EXISTS INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_DAILY_RETURNS (
    ticker VARCHAR NOT NULL,
    price_date DATE NOT NULL,
    daily_return FLOAT,
    risk_free_rate FLOAT,
    calculated_at TIMESTAMP_NTZ NOT NULL,
    PRIMARY KEY (ticker, price_date)
);

-- ============================================================
-- FACT_CORRELATION_MATRIX — pairwise correlation between INVESTABLE tickers only
-- (^IRX is excluded — it's a risk-free rate reference, not an investable asset, so
-- correlating it does not serve a diversification-analysis purpose)
-- Owned by: Analytics Agent. window_years is one of 1, 2, 3, 4, 5.
-- ============================================================

CREATE TABLE IF NOT EXISTS INVESTMENT_AI_PIPELINE.MARKET_DATA.FACT_CORRELATION_MATRIX (
    ticker_a VARCHAR NOT NULL,
    ticker_b VARCHAR NOT NULL,
    window_years INT NOT NULL,
    correlation FLOAT,
    calculated_at TIMESTAMP_NTZ NOT NULL,
    PRIMARY KEY (ticker_a, ticker_b, window_years)
);
