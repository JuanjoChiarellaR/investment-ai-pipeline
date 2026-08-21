# Investment AI Pipeline

An end-to-end financial analytics engineering system where specialized Claude Code agents orchestrate market-data ingestion, Snowflake loading, and analytical modeling, creating a governed data foundation for Microsoft Fabric, Power BI, and future AI-driven consumption experiences.

## Executive Overview

**Business Need**

Financial-market analysis usually requires stitching together several disconnected steps: pulling data from a market-data provider, validating and cleaning it, maintaining the analytical calculations that turn prices into returns and risk metrics, loading everything into a warehouse, and then rebuilding or reconnecting that logic every time a downstream BI tool needs it. Done manually or ad hoc, this produces fragmented workflows, duplicated logic, inconsistent calculations across tools, and poor reuse across analytical applications.

**Solution**

This project builds an end-to-end financial analytics pipeline that retrieves market data from Yahoo Finance, orchestrates the workflow through specialized Claude Code agents, validates and loads the data into Snowflake, creates reusable analytical tables, views, and a Semantic View, moves the curated analytical outputs into Microsoft Fabric, and exposes them through a Power BI semantic model and report.

**How It Works**

Three specialized Claude Code agents coordinate the workflow: the **Market Data Agent** retrieves and maintains historical market data, the **Data Engineer Agent** validates, loads, reconciles, and audits that data in Snowflake, and the **Analytics Agent** builds reusable analytical calculations and consumption objects. Python and SQL perform the deterministic data operations — the agents orchestrate those operations, select reusable skills, enforce workflow boundaries, and validate outputs.

**Outcome**

The result is a governed, reusable financial-market data foundation that supports interactive Power BI analysis today, and creates a foundation for future consumption experiences such as a Portfolio Builder and a Snowflake Cortex Agent.

## What This Project Demonstrates

- External data ingestion from a live market-data API, with rate-limit-aware, resumable downloads
- Multi-agent orchestration with explicit single-responsibility boundaries
- Deterministic Python and SQL execution underneath the orchestration layer
- Snowflake data engineering: staged loads, idempotent `MERGE` upserts, schema ownership
- Analytical and semantic modeling (daily returns, correlation matrices, a Semantic View)
- Governed downstream integration into Microsoft Fabric and Power BI
- Auditability and data-quality verification at every stage

## Architecture

```mermaid
flowchart TD
    A[Yahoo Finance] --> B[Market Data Agent]
    B --> C["data/raw/*.csv"]
    C --> D[Data Engineer Agent]
    D --> E["Snowflake: DIM_TICKER, FACT_DAILY_PRICE, LOAD_LOG"]
    E --> F[Analytics Agent]
    F --> G["Snowflake: FACT_DAILY_RETURNS, FACT_CORRELATION_MATRIX,<br/>VW_MARKET_ANALYTICS, SV_MARKET_ANALYTICS"]
    G --> H["Dataflow Gen2:<br/>Market Analytics Dataflow"]
    H --> I["Fabric Warehouse:<br/>InvestmentAIPipelineWarehouse"]
    I --> J["Power BI Semantic Model:<br/>InvestmentAIPipelineModel"]
    J --> K[Power BI Report]

    G -.Planned.-> L["Cortex Agent<br/>(Planned / In Development)"]
    G -.Planned.-> M["Portfolio Builder<br/>(Planned / In Development)"]

    classDef completed fill:#d4edda,stroke:#28a745,color:#155724;
    classDef planned fill:#fff3cd,stroke:#e0a800,color:#856404,stroke-dasharray: 4 3;
    class A,B,C,D,E,F,G,H,I,J,K completed;
    class L,M planned;
```

The solid path is fully implemented today. The Analytics Agent uses two distinct Snowflake connection mechanisms: the Snowflake MCP for `CREATE OR REPLACE TABLE` operations (`FACT_DAILY_RETURNS`, `FACT_CORRELATION_MATRIX`), and a direct `snowflake-connector-python` connection for `CREATE VIEW` and `CREATE SEMANTIC VIEW` (`VW_MARKET_ANALYTICS`, `SV_MARKET_ANALYTICS`), since those statement types are outside the MCP's permission allowlist. The dashed branches — a Cortex Agent and a Portfolio Builder — are planned extensions, not yet built.

## Current Implementation Status

| Output | Status |
|---|---|
| Power BI Analytics | Completed |
| Portfolio Builder | Planned / In Development |
| Cortex Agent | Planned / In Development |

## Why Agent Orchestration

Python and SQL perform the deterministic data operations. Claude Code agents orchestrate those operations, select reusable skills, enforce workflow boundaries, validate outputs, and coordinate the pipeline. The agents do not replace conventional software engineering — they coordinate it:

```
Claude Code Agent
      ↓ orchestrates
Reusable Skills
      ↓ execute
Python / SQL
      ↓ operate on
Data
```

Each agent owns a narrow slice of the pipeline, has an explicit list of what it must *not* do, and calls a fixed set of versioned "skills" — reusable units of logic (a download routine, a validation check, a SQL rebuild) rather than one-off prompts re-derived every run.

## The Three Agents

### Market Data Agent

Downloads and validates historical OHLCV (open/high/low/close/adjusted-close/volume) data from Yahoo Finance. Its watchlist covers 9 tickers — 8 investable instruments (`SPY, QQQ, VNQ, VT, IEF, GLD, AGG, IXN`) plus `^IRX`, the 13-week T-Bill yield used as the risk-free-rate reference. It supports three modes: the default watchlist, a specific list of requested tickers, or a dynamic top-N scan by market capitalization. A hard 5-year history cap applies in every mode.

For each ticker it checks download history to decide whether a skip, incremental, or full download is needed, downloads sequentially (never in parallel) using a Chrome-impersonated session with exponential backoff on HTTP 429 responses, and appends the outcome to an audit log — regardless of success or failure.

- **Input**: ticker symbols and a mode/date range.
- **Output**: one validated CSV per ticker under `data/raw/`, plus an append-only `data/raw/download_log.csv`.
- **Tools**: `Bash, Read, Write`. **Skills**: `check-download-history`, `download-ticker-ohlcv`, `log-download`.
- **Scope boundary**: never calculates returns/volatility/KPIs, never touches Snowflake, never writes outside `data/raw/`.
- **Handoff**: produces the CSVs the Data Engineer Agent consumes.

Full detail: [`.claude/agents/market-data-agent.md`](.claude/agents/market-data-agent.md) · skills: [`.claude/skills/check-download-history/`](.claude/skills/check-download-history/), [`.claude/skills/download-ticker-ohlcv/`](.claude/skills/download-ticker-ohlcv/), [`.claude/skills/log-download/`](.claude/skills/log-download/)

### Data Engineer Agent

Loads the Market Data Agent's CSVs into a governed Snowflake schema. For every CSV found, it validates the file against an exact column contract, stages the data and merges it into `FACT_DAILY_PRICE` and `DIM_TICKER` using `write_pandas` plus a `MERGE` statement (never a truncate-and-reload), runs post-merge reconciliation and business-sanity checks, and records the outcome — success, warning, validation failure, or load failure — in an append-only log tied to a single run ID per invocation.

- **Input**: `{TICKER}.csv` files in `data/raw/` (columns: `Date, Open, High, Low, Close, Adj_Close, Volume`).
- **Output**: rows in `DIM_TICKER` and `FACT_DAILY_PRICE`, plus one `LOAD_LOG` row per ticker per run.
- **Tools**: `Bash, Read, Write`. **Skills**: `validate-csv-contract`, `load-to-snowflake`, `verify-load-quality`, `log-load-result`.
- **Key implementation detail**: uses a direct `snowflake-connector-python` connection (not the MCP), because `write_pandas` requires a low-level connection the MCP does not expose as a tool call. Every load is a `MERGE` keyed on `(ticker, price_date)`, so re-running the pipeline never creates duplicate rows.
- **Scope boundary**: never calculates KPIs, never creates Cortex/semantic objects, never modifies `data/raw/`.
- **Handoff**: raw daily prices land in `FACT_DAILY_PRICE`, ready for the Analytics Agent.

Full detail: [`.claude/agents/data-engineer-agent.md`](.claude/agents/data-engineer-agent.md) · skills: [`.claude/skills/validate-csv-contract/`](.claude/skills/validate-csv-contract/), [`.claude/skills/load-to-snowflake/`](.claude/skills/load-to-snowflake/), [`.claude/skills/verify-load-quality/`](.claude/skills/verify-load-quality/), [`.claude/skills/log-load-result/`](.claude/skills/log-load-result/)

### Analytics Agent

Transforms raw daily prices already in Snowflake into an analytical layer. It is a SQL-only agent — per this project's persistence convention, an agent whose entire workload is SQL doesn't need its own Python business logic, so its logic lives entirely in versioned `.sql` files rather than a full script.

It computes a daily return per ticker and a shared daily risk-free-rate reference derived from `^IRX`, precomputes a pairwise correlation matrix across five fixed lookback windows (1 through 5 years, excluding `^IRX` since it isn't an investable asset), and builds two consumption objects: a plain SQL view for Power BI, and a Semantic View for a future Cortex Agent.

- **Input**: `FACT_DAILY_PRICE` and `DIM_TICKER` (read-only).
- **Output**: `FACT_DAILY_RETURNS`, `FACT_CORRELATION_MATRIX`, `VW_MARKET_ANALYTICS`, `SV_MARKET_ANALYTICS`.
- **Tools**: `mcp__snowflake__run_snowflake_query`, `mcp__snowflake__create_object`, `mcp__snowflake__list_objects`, `mcp__snowflake__describe_object`, `Bash, Read, Write`. **Skills**: `compute-daily-returns`, `compute-correlation-matrix`, `build-powerbi-view`, `build-semantic-view`.
- **Key implementation detail**: two separate Snowflake connection mechanisms within one agent. `compute-daily-returns` and `compute-correlation-matrix` run through the Snowflake MCP, since both simply rebuild a table with `CREATE OR REPLACE`. `build-powerbi-view` and `build-semantic-view` run through a small standalone executor script instead, because `CREATE VIEW` and `CREATE SEMANTIC VIEW` are outside the MCP's permission allowlist — this is a deliberate governance split (MCP handles permission-scoped approved SQL; the direct connector handles reviewed DDL the allowlist doesn't cover), not an accidental bypass.
- **Scope boundary**: never pre-calculates fixed-period KPIs (data stays at daily grain for BI tools to compute dynamically) — the correlation matrix is the sole deliberate exception; never builds Power BI visuals or DAX.
- **Handoff**: `VW_MARKET_ANALYTICS` and `FACT_CORRELATION_MATRIX` become the upstream analytical source for the downstream Fabric/Power BI pipeline; `SV_MARKET_ANALYTICS` prepares the ground for a future Cortex Agent.

Full detail: [`.claude/agents/analytics-agent.md`](.claude/agents/analytics-agent.md) · skills: [`.claude/skills/compute-daily-returns/`](.claude/skills/compute-daily-returns/), [`.claude/skills/compute-correlation-matrix/`](.claude/skills/compute-correlation-matrix/), [`.claude/skills/build-powerbi-view/`](.claude/skills/build-powerbi-view/), [`.claude/skills/build-semantic-view/`](.claude/skills/build-semantic-view/)

## Snowflake Analytical Data Model

A small dimensional model — one dimension table and several fact/consumption objects, all in `INVESTMENT_AI_PIPELINE.MARKET_DATA`:

| Object | Purpose | Key Columns | Upstream Source | Downstream Consumer |
|---|---|---|---|---|
| `DIM_TICKER` | Ticker reference data | `ticker` (PK), `ticker_name`, `asset_class`, `is_benchmark` | Data Engineer Agent | `VW_MARKET_ANALYTICS`, `SV_MARKET_ANALYTICS` |
| `FACT_DAILY_PRICE` | Daily OHLCV per ticker | `ticker`, `price_date` (PK) | Market Data Agent CSVs | Analytics Agent, `VW_MARKET_ANALYTICS` |
| `LOAD_LOG` | Append-only per-ticker, per-run load outcome | `run_id`, `ticker`, `status`, `failed_step` | Data Engineer Agent | Operational auditing |
| `FACT_DAILY_RETURNS` | Daily return + shared risk-free-rate reference | `ticker`, `price_date` (PK) | `FACT_DAILY_PRICE`, `^IRX` | `FACT_CORRELATION_MATRIX`, `VW_MARKET_ANALYTICS` |
| `FACT_CORRELATION_MATRIX` | Pairwise correlation, 5 fixed windows | `ticker_a`, `ticker_b`, `window_years` (PK) | `FACT_DAILY_RETURNS` | Downstream Fabric/Power BI pipeline |
| `VW_MARKET_ANALYTICS` | Flat analytical view for BI | joins price + returns + ticker attributes | `FACT_DAILY_PRICE`, `FACT_DAILY_RETURNS`, `DIM_TICKER` | Microsoft Fabric (`Market Analytics Dataflow`) |
| `SV_MARKET_ANALYTICS` | Semantic View for natural-language queries | tables/relationships/facts/dimensions over the same 3 sources | `FACT_DAILY_PRICE`, `FACT_DAILY_RETURNS`, `DIM_TICKER` | Future Cortex Agent (not yet built) |

## Data Grain

- `FACT_DAILY_PRICE` and `FACT_DAILY_RETURNS`: **ticker × trading date**.
- `FACT_CORRELATION_MATRIX`: **ticker A × ticker B × analysis window (years)**.

The architecture deliberately keeps market data at daily grain rather than persisting fixed-period KPIs (e.g. "1-year return"), so period-sensitive metrics stay flexible for whatever date range a user selects downstream, and the underlying primitives stay reusable across consumers. The correlation matrix is the sole precomputed exception, since it is computationally heavier and reused across the same fixed windows rather than recomputed per report interaction.

## Computation Ownership

| Calculation / Capability | Layer | Reason |
|---|---|---|
| OHLCV retrieval | Yahoo Finance / Python | External source ingestion |
| Daily returns | Snowflake | Reusable analytical primitive |
| Risk-free-rate transformation | Snowflake | Shared analytical input derived from `^IRX` |
| Correlation matrix | Snowflake | Heavier reusable calculation across fixed windows |
| Cumulative / Annualized Return | Power BI DAX | Depends on user-selected date range |
| Annualized Volatility | Power BI DAX | Dynamic filter context |
| Sharpe Ratio | Power BI DAX | Depends on user-selected period |

Placement is deliberate: primitives that are expensive or shared across every consumer live in Snowflake; metrics that depend on whatever the user is currently filtering to live in Power BI's DAX layer, where filter context is native.

## Key Engineering Decisions

**Agent specialization** — Three narrowly-scoped agents instead of one monolithic pipeline. Each has an explicit list of what it must not do, which keeps failures isolated (a Yahoo Finance rate limit can't silently corrupt a Snowflake load) and makes the system easier to reason about and extend.

**Deterministic execution** — All financial calculations happen in Python or SQL, never inside the language model. Agents orchestrate — they decide which skill to run and when — but the calculation itself is deterministic, versioned code.

**Idempotent execution** — Every rebuild uses `CREATE OR REPLACE` (the correlation matrix and daily-returns tables) or staged `MERGE` upserts (the price table), so re-running the pipeline never duplicates data. `DELETE` is deliberately blocked in the Snowflake MCP's permission configuration, which is why the correlation matrix is rebuilt as a single `CREATE OR REPLACE` covering all five windows rather than a per-window delete-then-insert.

**Auditability** — Both the download stage (`data/raw/download_log.csv`) and the load stage (`LOAD_LOG`, keyed by a shared `run_id` per run) are append-only records of every attempt, successful or not — never edited or overwritten.

**MCP vs. direct Snowflake connector** — A deliberate permission-governance split, not a workaround. The Snowflake MCP handles permission-scoped, pre-approved SQL operations (`SELECT`, `INSERT`, `MERGE`, `CREATE OR REPLACE TABLE`, and similar statement types explicitly allowed in `config/tools_config.yaml`). Statement types outside that allowlist — `CREATE VIEW`, `CREATE SEMANTIC VIEW` — run instead through a direct `snowflake-connector-python` connection, used only for those specific, reviewed operations.

**Security note on `ACCOUNTADMIN`** — The direct Snowflake connection currently uses the `ACCOUNTADMIN` role, in this single-user portfolio environment. A production implementation should replace it with a dedicated, least-privilege role scoped only to the specific DDL and data-access permissions each agent actually needs.

**Daily-grain architecture** — See [Data Grain](#data-grain) above.

**Correlation precomputation** — The one deliberate exception to daily-grain-only storage, because pairwise correlation across many tickers and five lookback windows is computationally heavier and doesn't fit a simple, cheap, dynamic DAX pattern.

**Version-controlled execution** — All SQL, Python scripts, agent specifications, reusable skills, and configuration live in this repository as versioned files, rather than being re-derived ad hoc on each run.

## Reliability and Data Quality

- Sequential (never parallel) downloads, using a Chrome-impersonated HTTP session and exponential backoff on HTTP 429 rate-limit responses.
- `check-download-history` decides skip / incremental / full per ticker before any network call is made.
- CSV contract validation before any data reaches Snowflake: exact expected columns, zero nulls in `Adj_Close`, fully parseable dates, numeric OHLC/adjusted-close columns, integer-valued volume.
- Post-merge verification against what actually landed in Snowflake: row-count reconciliation against the source CSV, business-sanity checks (no non-positive prices, no negative volume, no future dates), and duplicate-primary-key detection.
- Append-only logging at both the download stage and the load stage, so every attempt — successful, skipped, or failed — has a permanent record.

## Formulas

**Daily Return**
```
daily_return = adj_close / previous_adj_close - 1
```

**Risk-Free Rate** (derived from `^IRX`)
```
risk_free_rate = (irx_adj_close / 100.0) / 252.0
```

**Correlation**
```sql
CORR(daily_return_a, daily_return_b)
```

Power BI's dynamic measures — cumulative/annualized return, annualized volatility, Sharpe ratio — are computed in DAX over whatever period the user selects; see the [downstream Power BI repository](https://github.com/JuanjoChiarellaR/power-bi-portfolio/tree/main/01-financial-markets-analytics) for the full measure definitions.

## Consumption Layer

`VW_MARKET_ANALYTICS` is the primary upstream analytical source for the downstream Power BI pipeline, alongside `FACT_CORRELATION_MATRIX`. `SV_MARKET_ANALYTICS` is built but not yet consumed by anything — it exists to prepare the semantic foundation for a future Cortex Agent.

## Microsoft Fabric Connection Layer

The Snowflake-to-Power BI connection is part of the completed, implemented architecture:

```
Snowflake: VW_MARKET_ANALYTICS, FACT_CORRELATION_MATRIX
  → Dataflow Gen2 "Market Analytics Dataflow"
  → Fabric Warehouse "InvestmentAIPipelineWarehouse"
  → Power BI Semantic Model "InvestmentAIPipelineModel"
  → Power BI Report
```

**Why Dataflow Gen2** — it is the downstream ingestion and transformation layer between Snowflake and Microsoft Fabric: it reads the analytical objects Snowflake already prepared and lands the data the Power BI solution needs into Fabric.

**Why Import instead of DirectQuery** — a workload-specific decision. This project analyzes historical financial-market data rather than requiring real-time market updates, so Import mode gives fast interactive filtering and DAX execution, avoids sending a Snowflake query on every report interaction, and reduces unnecessary Snowflake warehouse-credit consumption for a batch-oriented historical-analytics workflow. This is not a claim that DirectQuery is technically inferior in general — it was the better fit for this workload.

**Why Fabric Warehouse instead of Lakehouse** — also workload fit. The downstream dataset is already clean, structured, typed, and relational, which aligns naturally with a SQL-oriented Power BI semantic-model integration. The Warehouse choice reflects workload fit rather than a limitation of Lakehouse — both can support structured analytical workloads, but the relational, SQL-centric pattern used here aligned naturally with Fabric Warehouse.

**Architecture responsibility** — Snowflake owns the governed upstream market-data layer, daily-grain analytical tables, reusable SQL calculations, the risk-free-rate transformation, correlation precomputation, `VW_MARKET_ANALYTICS`, and `SV_MARKET_ANALYTICS`. Dataflow Gen2 owns downstream ingestion and transformation into Fabric. The Fabric Warehouse owns relational storage for downstream BI. The Power BI Semantic Model owns DAX and filter-context-dependent, period-sensitive metrics. The Power BI Report owns interactive analysis and visualization. Snowflake provides the governed analytical foundation and reusable market-data layer, while Microsoft Fabric and Power BI apply dynamic DAX measures and user-selected filter context for interactive financial analysis.

## Power BI Analytics

The Power BI report built on top of this pipeline covers four pages: Market Performance Comparison, Risk & Return Analysis, Correlation & Diversification Analysis, and Asset Detail Analysis — each combining the daily-grain Snowflake data with dynamic, filter-context-aware DAX measures.

![Market Performance Comparison](assets/dashboard-performance.png)

*Market Performance Comparison — one of the report's four pages, shown here for context.*

The full report — all four dashboard pages, DAX measure definitions, calculated tables, and additional screenshots — is documented in a separate, dedicated repository: [power-bi-portfolio/01-financial-markets-analytics](https://github.com/JuanjoChiarellaR/power-bi-portfolio/tree/main/01-financial-markets-analytics).

## Planned Extensions

**Portfolio Builder — Planned / In Development**
A future public web experience where a user could define tickers, weights, or investment amounts and evaluate portfolio-level risk and performance metrics on top of this same analytical foundation. Not yet built.

**Cortex Agent — Planned / In Development**
`SV_MARKET_ANALYTICS` already exists as the semantic foundation a Snowflake Cortex Agent would need for natural-language, conversational analysis. The Semantic View is built; the conversational agent itself does not exist yet.

## Repository Structure

```
.claude/
  agents/          Agent specifications (Market Data, Data Engineer, Analytics)
  skills/          12 versioned, reusable skills invoked by the agents
scripts/
  market_data_agent.py     Standalone Market Data Agent implementation
  data_engineer_agent.py   Standalone Data Engineer Agent implementation
  analytics_agent.py       Thin .sql-file executor for Analytics Agent DDL outside the MCP allowlist
sql/
  schema.sql                     DIM_TICKER, FACT_DAILY_PRICE, LOAD_LOG, FACT_DAILY_RETURNS, FACT_CORRELATION_MATRIX
  compute_daily_returns.sql       FACT_DAILY_RETURNS rebuild
  compute_correlation_matrix.sql FACT_CORRELATION_MATRIX rebuild
  build_powerbi_view.sql         VW_MARKET_ANALYTICS
  build_semantic_view.sql        SV_MARKET_ANALYTICS
data/
  raw/             Downloaded ticker CSVs + download_log.csv
config/
  tools_config.yaml   Snowflake MCP permission allowlist
assets/
  power-bi-logo.jpeg
  dashboard-performance.png   Screenshot of the Power BI report (Market Performance Comparison page)
```

## Getting Started

Dependencies (`requirements.txt`): `yfinance`, `pandas`, `curl_cffi`, `snowflake-connector-python[pandas]`.

Required environment variables (names only — never commit actual values):
```
SNOWFLAKE_ACCOUNT
SNOWFLAKE_USER
SNOWFLAKE_PASSWORD
SNOWFLAKE_ROLE
SNOWFLAKE_WAREHOUSE
SNOWFLAKE_DATABASE
SNOWFLAKE_SCHEMA
```

Running the pipeline directly as standalone Python (each script is independently runnable):
```bash
# Market Data Agent
python scripts/market_data_agent.py
python scripts/market_data_agent.py --mode tickers --tickers AAPL,NVDA --years 2
python scripts/market_data_agent.py --mode topn --topn 10 --years 1

# Data Engineer Agent
python scripts/data_engineer_agent.py
python scripts/data_engineer_agent.py --data-dir data/raw

# Analytics Agent — direct-connector DDL (view/semantic-view rebuilds)
python scripts/analytics_agent.py --sql-file sql/build_powerbi_view.sql
python scripts/analytics_agent.py --sql-file sql/build_semantic_view.sql
```

The Analytics Agent's other two skills (`compute-daily-returns`, `compute-correlation-matrix`) run their `.sql` files through the Snowflake MCP rather than a standalone script, since both are simple `CREATE OR REPLACE TABLE` statements.

Invoking an agent through Claude Code (rather than running its script directly) additionally gets you the orchestration layer: mode/parameter selection from natural-language requests, workflow sequencing across skills, and the scope boundaries and error handling described in each agent's specification.

## Applying This Pattern in a Production Environment

The architecture generalizes beyond financial markets to any data-engineering workflow adopting agentic orchestration:

- Single-responsibility agents with explicit scope boundaries, so failures stay isolated.
- Reusable, versioned skills instead of ad hoc prompts re-derived on every run.
- Deterministic Python/SQL underneath the orchestration layer — the agent decides *what* to run, never *how* the calculation works.
- Explicit input/output contracts between stages (e.g. the exact CSV column contract between the Market Data and Data Engineer agents).
- Idempotent pipelines (`CREATE OR REPLACE`, staged `MERGE`) so re-runs are always safe.
- Append-only audit logging at every stage.
- Data-quality gates between stages, not just at the end.
- Permission-scoped tool access (an MCP allowlist as a real governance mechanism, not just documentation).
- Governed analytical layers that can serve more than one downstream consumer (Power BI today, a Cortex Agent tomorrow) without re-deriving the underlying logic.

This is a reusable pattern, not a claim that this specific portfolio project is production-hardened as-is — see the `ACCOUNTADMIN` security note above for one concrete gap a production adoption would need to close.

## Roadmap

- Portfolio Builder (planned)
- Cortex Agent (planned)
- Scheduled, automated pipeline orchestration
- Monitoring and alerting on pipeline failures
- Broader asset universe beyond the current 9-ticker watchlist
- Additional market or fundamental data sources
- Automated testing for agent scripts and SQL

## Related Projects

**This repository (`investment-ai-pipeline`)** focuses on external ingestion, Claude Code agent orchestration, Python and SQL execution, Snowflake data engineering, analytical and semantic modeling, governance and auditability, and the Fabric integration layer.

**[`power-bi-portfolio`](https://github.com/JuanjoChiarellaR/power-bi-portfolio/tree/main/01-financial-markets-analytics)** focuses on the Power BI semantic and report model: DAX measures, financial metrics, report pages, visualization, and screenshots. It does not duplicate this repository's engineering detail, and this repository does not duplicate its report documentation.

## Author

Juanjo Chiarella — Computer Engineer, MBA in Business Analytics. Connect via the links in the [`power-bi-portfolio`](https://github.com/JuanjoChiarellaR/power-bi-portfolio) profile README.
