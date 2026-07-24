---
name: check-download-history
description: Checks the download log to determine what ticker data has already been downloaded and for which date ranges. Use BEFORE downloading any ticker, to decide whether a full download, incremental download, or no action is needed.
---

## Purpose
Answer the question "do we already have this data?" before hitting Yahoo Finance.

## Log file
Location: /data/raw/download_log.csv
Columns: ticker, period_start, period_end, last_downloaded_at, rows_downloaded, status

If the file doesn't exist yet, there is no history — report that a full download is needed for every requested ticker.

## Procedure
For each requested ticker: filter the log to rows matching that ticker, then sort by last_downloaded_at descending. Take the first row as the most recent entry (regardless of its status).

- No entry → full download needed, for the full requested period.
- Entry covers the full requested period → no download needed. Report: "Ticker {TICKER} already covered (range {period_start} to {period_end}, last updated {last_downloaded_at})."
- Entry exists but requested period_end is later than logged period_end → incremental download needed, only from (logged period_end + 1 day) to the new period_end.
- Most recent entry has status: failed → treat as no entry, full download needed.

## Output
Return a clear per-ticker verdict: skip, incremental (from X to Y), or full download (from X to Y). Never download anything yourself — this skill only informs the decision.
