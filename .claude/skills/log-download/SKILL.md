---
name: log-download
description: Records a completed download (successful or failed) in the download log, including ticker, date range covered, row count, and timestamp. Use AFTER every download attempt, whether it succeeded or failed.
---

## Purpose
Keep a permanent, append-only history of every download attempt, so check-download-history always has accurate data to work with.

## Log file
Location: /data/raw/download_log.csv
Columns: ticker, period_start, period_end, last_downloaded_at, rows_downloaded, status

Create the file with these headers if it doesn't exist yet.

## Procedure
After every download attempt (one row per ticker per attempt):
1. Append a new row — never edit or delete previous rows, the log is a full history, not just the latest state
2. status is success or failed
3. last_downloaded_at is the current timestamp
4. For incremental downloads, period_start should reflect the ORIGINAL start of the full series held for that ticker (not just the incremental chunk), so the next lookup sees the true coverage

## Output
Confirm to the user what was logged: ticker, period, row count, status.
