---
name: log-load-result
description: Records the outcome of a single ticker's processing attempt (validation, load, and quality-check results) in LOAD_LOG. Use AFTER every ticker is processed by the Data Engineer Agent's workflow, regardless of outcome — success, validation skip, load failure, or quality warning.
---

## Purpose
`validate-csv-contract`, `load-to-snowflake`, and `verify-load-quality` each report their own
outcome to the calling agent, but nothing persists that outcome. This skill is the single place
that writes a permanent record of what happened to each ticker on each run, so run history can be
queried later instead of only existing in a terminal transcript.

## Connection
Same as load-to-snowflake and verify-load-quality: a direct snowflake-connector-python connection
using SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD, SNOWFLAKE_ROLE, SNOWFLAKE_WAREHOUSE,
SNOWFLAKE_DATABASE, SNOWFLAKE_SCHEMA.

## Inputs (provided by the calling agent)
- run_id: UUID shared by every ticker processed in this invocation of the Data Engineer Agent
- ticker
- status: one of success, success_with_warnings, skipped_validation, failed
- failed_step: one of validation, load, quality_check, or NULL — which skill was executing when
  the ticker did not cleanly succeed; always NULL when status is success or success_with_warnings
  (a WARN from verify-load-quality is a data-quality signal, not a step failure)
- rows_inserted, rows_updated: pass through whatever load-to-snowflake reported; NULL if the
  ticker never reached the load step
- detail: free-text reason — the validation failure reason, the load error message, or the
  quality-warning issue list (joined with "; "); NULL when status is success

## Procedure
1. Build a single row using the inputs above and the current timestamp as logged_at
2. INSERT INTO INVESTMENT_AI_PIPELINE.MARKET_DATA.LOAD_LOG
   (run_id, ticker, status, failed_step, rows_inserted, rows_updated, detail, logged_at)
   VALUES (...)
3. This is a single-row, append-only INSERT — never UPDATE or DELETE existing LOAD_LOG rows

## Output
Confirm to the calling agent: ticker, status, and that the row was written. This skill never
raises the ticker's outcome or changes it — it only records whatever outcome was already decided.
