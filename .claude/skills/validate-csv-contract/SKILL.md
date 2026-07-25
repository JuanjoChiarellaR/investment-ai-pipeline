---
name: validate-csv-contract
description: Validates that a CSV file matches the expected OHLCV output contract (exact columns, no nulls in Adj_Close, valid data types) before it is loaded into Snowflake. Use BEFORE loading any ticker CSV produced by the Market Data Agent.
---

## Purpose
Prevent corrupt or malformed data from ever reaching Snowflake, by checking the contract before any load attempt.

## Contract being validated
Exact columns, in this order: Date, Open, High, Low, Close, Adj_Close, Volume
- No multi-index / no extra unnamed columns
- Date column must parse as a valid date for every row
- Adj_Close must have zero null values
- Open, High, Low, Close, Adj_Close must be numeric (float-compatible)
- Volume must be numeric (integer-compatible)
- At least 1 row of data (not an empty file)

## Procedure
1. Read the CSV
2. Check columns match the contract exactly (name, count, order)
3. Check for nulls in Adj_Close — reject if any found
4. Check Date parses fully, and Open/High/Low/Close/Adj_Close/Volume are numeric
5. Check the file has at least 1 data row

## Output
Return: PASS or FAIL, plus a specific reason if FAIL (e.g. "missing column Volume", "3 rows with null Adj_Close", "Volume column contains non-numeric values"). Never modify the CSV — this skill only inspects and reports.
