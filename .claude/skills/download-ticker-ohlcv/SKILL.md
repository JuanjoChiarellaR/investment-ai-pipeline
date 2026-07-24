---
name: download-ticker-ohlcv
description: Downloads OHLCV historical data for a single ticker from Yahoo Finance and saves it as a CSV, using anti-rate-limiting measures. Use when an actual download is needed (after check-download-history confirms one is required).
---

## Purpose
Safely download historical price data for ONE ticker and save it in the exact format the next agent (Data Engineer Agent) expects.

## Input
A single ticker symbol and a date range (period_start, period_end) — these come from the calling agent's decision (full or incremental).

## Anti-blocking measures (mandatory — Yahoo has rate-limited this project before)
- Sequential only — never use threads=True or parallel requests
- Minimum 3-second delay before this download if another download just ran; increase to 5+ seconds if a 429 was seen recently
- On rate limit (429): exponential backoff (base delay × 2^attempt), respecting the Retry-After header if present, up to 3 retries
- Use a curl_cffi session with browser impersonation (e.g. impersonate="chrome") instead of the default requests session
- Never combine with other tickers in a single yf.download() call

## Output contract
File: /data/raw/{TICKER}.csv
Exact columns: Date, Open, High, Low, Close, Adj_Close, Volume
- No multi-index columns (flatten if yfinance returns a MultiIndex)
- Drop rows with null Adj_Close
- If this is an incremental download, APPEND the new rows to the existing CSV (don't overwrite), keeping the file sorted by Date

## Output
Return: ticker, rows downloaded, actual date range covered, and success/failure — this is what the calling agent will pass to log-download.
