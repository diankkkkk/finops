# Technical Overview: Middle-Office Trade Reconciliation Demo

## Overview

This demo targets the **Wealth & Asset Management / Alternative Investments** sub-industry and illustrates how Databricks can serve as the real-time operational backbone for **middle-office trade reconciliation** at a multi-manager hedge fund. The demo is fully self-contained: all data is synthetic, nothing is downloaded at runtime, and a single Databricks Asset Bundle (DAB) command deploys the complete solution into any workspace in approximately fifteen minutes.

The core use case is **continuous, streaming trade reconciliation**: a 30,000-trade book is reconciled against eight external counterparty feeds (settlement agent, custodian, NYFIX matching, accounting, nostro cash, margin/collateral, valuation/P&L, and regulatory reporting) in real time as each feed arrives. Breaks are surfaced immediately, AI-generated next-best-action recommendations are streamed to operators, and human remediations flow back through the same pipeline to close the loop.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    UNITY CATALOG  ({catalog}.{schema}, one schema)              │
│                                                                                 │
│  streaming sources               pipeline output (Lakeflow)                     │
│  ┌──────────────────────┐        ┌──────────────────────────────────────────┐   │
│  │ stream_book_raw       │        │ recon_results  (streaming silver)        │   │
│  │ stream_nyfix_raw      │──────▶ │ remediations   (streaming silver)        │   │
│  │ stream_accounting_raw │  DLT  │ trade_recon_summary (gold MV)            │   │
│  │ stream_settlement_raw │  8×   │ trade_recon_summary_live (SQL VIEW)      │   │
│  │ stream_custodian_raw  │  join │ app_config                               │   │
│  │ stream_nostro_raw     │        └──────────────────────────────────────────┘   │
│  │ stream_margin_raw     │                                                       │
│  │ stream_valuation_raw  │        history and seed feeds                         │
│  │ stream_reg_raw        │        ┌──────────────────────────────────────────┐   │
│  │ remediation_events_raw│        │ src_*  (8 feed seeds)                    │   │
│  │ book_seed             │        │ fact_readiness_check                     │   │
│  └──────────────────────┘        │ daily_failure_history                    │   │
│                                  │ pod_daily_failure                        │   │
│  reference                       │ break_detail                             │   │
│  ┌──────────────────────┐        └──────────────────────────────────────────┘   │
│  │ break_playbook        │                                                       │
│  │ bronze_fix_execution  │        end-of-day snapshot (eod_*)                    │
│  │ vw_trade_readiness    │        ┌──────────────────────────────────────────┐   │
│  └──────────────────────┘        │ eod_trade_recon_summary                  │   │
│                                  │ eod_recon_results                        │   │
│                                  │ eod_break_detail / readiness / history   │   │
│                                  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────┘
         │                                    │
         │ Lakehouse//RT (Real-Time)           │ Standard SQL Warehouse
         │ warehouse (sub-second reads)        │ (writes, AI functions, Genie)
         ▼                                    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS APP  (FastAPI + React)                        │
│                                                                                 │
│  Python FastAPI backend                    React 19 frontend (Vite build)       │
│  ┌──────────────────────────────┐          ┌──────────────────────────────────┐ │
│  │ /data/kpis                   │          │ KPI Strip (8 BANs)               │ │
│  │ /data/blotter                │          │ Live Trade Blotter               │ │
│  │ /data/trade/{id}             │◀────────▶│ Trade Detail + Break Checks      │ │
│  │ /data/anomaly-history        │          │ Anomaly Control Chart (3σ)       │ │
│  │ /data/readiness-rail         │          │ Settlement Readiness Rail        │ │
│  │ /data/pod-stats              │          │ Pod Risk Distribution            │ │
│  │ /data/trade-map              │          │ Trade Map Visualization          │ │
│  │ /data/next-best-action-stream│          │ AI Next-Best-Action (SSE)        │ │
│  │ /data/genie/start+poll       │          │ Genie NL Q&A Panel               │ │
│  │ /data/workflow/{id}/{domain} │          │ Break Workflow Strip             │ │
│  │ /data/remediate/{id}/{domain}│          │ Remediation Round-Trip           │ │
│  │ /data/sim-clock              │          │ Live Clock / EOD Toggle          │ │
│  └──────────────────────────────┘          └──────────────────────────────────┘ │
│           │                                                                     │
│           │ (optional)                                                          │
│           ▼                                                                     │
│  Lakebase (managed Postgres)                                                    │
│  ┌──────────────────────────────┐                                               │
│  │ public.break_workflow        │  ← live case state (status, owner, history)  │
│  └──────────────────────────────┘                                               │
└─────────────────────────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    GENIE SPACE  "Middle-Office Reconciliation"                  │
│  Natural-language Q&A over all live + EOD + history tables                     │
│  (created by the bundle deploy; space id recorded in app_config)               │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Lakeflow Pipelines (DLT)** | Continuous streaming reconciliation engine: 8 independent stream-stream joins, silver streaming tables, gold materialized view |
| **Lakehouse//RT (Real-Time Warehouse)** | Sub-second read path for all app queries; answers polling requests in well under one second |
| **Databricks Apps** | Hosts the FastAPI + React application; handles OAuth, ingress, and service principal auth |
| **Unity Catalog** | Governs every table, all in one schema; manages grants to the app's service principal |
| **Genie** | In-app natural-language Q&A over the live and historical reconciliation tables |
| **Databricks SQL (Standard Warehouse)** | Writes, AI functions, bootstrap operations, and Genie backing |
| **Lakebase (managed Postgres)** | Stores live break-workflow case state (assignment, status transitions, resolution notes) |
| **MLflow / Foundation Model APIs** | AI-generated next-best-action recommendations, streamed token-by-token via SSE; model selectable at runtime |
| **Databricks Asset Bundles (DAB)** | Declarative infrastructure-as-code: one command deploys the entire solution |
| **Serverless Compute** | All jobs and the pipeline run serverless; no cluster management |
| **Delta Lake** | All tables are managed Delta; streaming sources are append-only |

---

## Data Flow: Medallion Architecture

### Bronze — Raw Streaming Ingestion

A continuously running **producer job** replays the synthetic 30,000-trade book and eight external feeds onto the current America/New_York date in real time at 1× wall-clock speed. Each real second, the producer appends all trades and feed rows whose remapped second-of-day falls within the elapsed window, stamped with today's ET date. At ET midnight the day rolls over automatically.

This produces nine append-only Delta streaming source tables:
- One **book** table (our booked trades)
- Eight **feed** tables (one per external counterparty system), each with a configurable affirmation lag (45 seconds to 20 minutes) simulating real-world feed latency

A tenth table, **remediation events**, receives operator-submitted break resolutions from the app.

All ten tables are **strictly append-only** and must never be modified; they are streaming sources consumed by the Lakeflow pipeline via `readStream`.

### Silver — Streaming Reconciliation

The **Lakeflow (DLT) pipeline** runs continuously in serverless mode with a one-second micro-batch trigger. Its topology is eight **independent stream-stream joins** — each join pairs the book stream against one feed stream using a 30-minute watermarked settle window. Independence is deliberate: each join's state is bounded by its own two watermarks, so a slow feed cannot stall the others.

Each join produces a per-domain check row with:
- `status`: `PASS` or `BREAK`
- `severity`, `reason_code`, `root_cause`
- `our_value` vs `their_value` (the field-level discrepancy)
- `suggested_action`

The eight check streams are unioned into a single **`recon_results`** streaming table. Eight DLT data-quality expectations are declared — one per domain — so the pipeline's Data Quality panel shows failed-record counts equal to the per-domain break counts.

A separate **`remediations`** streaming table ingests operator remediation events from the raw event source, making human resolutions travel the same real-time path as the reconciliation data.

### Gold — Serving Layer

Two gold artifacts serve the application:

1. **`trade_recon_summary`** (materialized view): per-trade rollup joining `recon_results` back to the book seed. Recomputes on the pipeline's trigger interval. Used as the basis for the frozen EOD snapshot.

2. **`trade_recon_summary_live`** (SQL VIEW, not an MV): a plain SQL view evaluated fresh on every read. It joins the book seed to a live aggregation of `recon_results` and `remediations`, scoped to the current ET trading day. Because it is a stored SQL expression with zero recompute overhead, it inherits `recon_results`' continuous per-microbatch freshness. The Lakehouse//RT warehouse evaluates this view in under one second per query.

### Reference & History

Static reference data loaded once by bootstrap and never modified at runtime:
- Eight source feed seeds (used by the producer to replay)
- `fact_readiness_check`: settlement readiness per trade and resource type
- `daily_failure_history`: 60-day settlement failure rate history
- `pod_daily_failure`: per-pod daily failure rates
- `break_detail`: field-level break detail
- `break_playbook`: remediation guidance per root-cause code
- `bronze_fix_execution_reports`: raw FIX execution reports

### Frozen Snapshot (`eod_*` tables)

A complete, immutable end-of-day snapshot copied from the live tables. The application supports a **dual-view mode**: a `?view=eod` query parameter (injected transparently by a fetch interceptor in the frontend) routes all backend queries to the snapshot's `eod_` tables instead of the live tables. This allows operators to compare the intraday live view against the closed book without a separate deployment.

---

## Component Details

### Lakeflow Pipeline

- **Type**: Continuous, serverless, Photon-enabled
- **Pattern**: 8 independent watermarked stream-stream joins (book ⋈ each feed), unioned into `recon_results`
- **Watermark**: 2-minute event-time watermark on both sides of each join; 30-minute settle window covers the longest feed lag (regulatory reporting at ~20 minutes)
- **Data Quality**: 8 `@dlt.expect` rules, one per domain; failed-record counts = break counts visible in the DLT Data Quality panel
- **Remediation loop**: `remediation_events_raw` → `remediations` streaming table → `trade_recon_summary_live` view clears the domain

### Producer Job

- Runs continuously (serverless, self-restarting in production)
- Maps the 30,000-trade book from a 9am–8pm source window onto a full 24-hour day, yielding ~21 trades/minute at genuine 1× real-time pace
- Each feed carries its affirmation lag; the book leads and feeds affirm over the following minutes
- On restart, resumes from the last second already written for today (no duplicates)
- At ET midnight, rolls to the new date automatically

### Databricks App

- **Backend**: Python FastAPI, served by uvicorn, running on the Apps platform
- **Frontend**: React 19, built with Vite/pnpm, served as static files from the same process
- **Read path**: All data queries go through the Lakehouse//RT warehouse via the Statement Execution REST API (the RT warehouse does not accept the Thrift protocol)
- **Write path**: Remediation events and workflow state use the standard SQL warehouse
- **AI**: Next-best-action recommendations call a Foundation Model endpoint; responses stream token-by-token via Server-Sent Events. The active model is selectable at runtime from the admin panel
- **Genie integration**: The app embeds a Genie panel; questions are submitted asynchronously (start + poll) to avoid browser timeout on long-running queries
- **Dual-view**: A fetch interceptor appends `?view=live` or `?view=eod` to every `/data/` request; the backend selects the schema per request via a Python `ContextVar`
- **Lakebase**: The break-workflow strip reads and writes a managed Postgres table for live case state (assignment, status transitions, resolution notes)

### Unity Catalog Governance

Every table lives in one schema, `{catalog}.{schema}` (default `trade_recon`); bootstrap creates it if it's missing. The frozen end-of-day snapshot's tables carry an `eod_` prefix so they sit beside the live tables of the same name.

The app's service principal is granted `USE CATALOG`, `USE SCHEMA`, and `SELECT` on the schema, plus `MODIFY` on the remediation events table. Grants are applied by the bootstrap job.

### Genie Space

A Genie space titled "Middle-Office Reconciliation" is created by the bundle deploy after the bootstrap job confirms all tables exist. It covers all live, EOD, history, reference, and stream tables, with per-table descriptions that encode the reconciliation rules (ET date scoping, replayed-day semantics, the frozen snapshot boundary). The space ID is recorded in `app_config`, where the app reads it at startup to construct deep links.

### Nightly Cleanup Job

Runs at 00:15 ET daily. Deletes rows from `recon_results` and `remediations` older than the configured retention window (default: current day only). Safe to run while the pipeline is live — these tables are consumed via batch `dlt.read()`, not `readStream`, so a `DELETE` does not break the pipeline. Raw streaming source tables are never touched.

---

## Deployment: Databricks Asset Bundle

The entire solution is declared as a Databricks Asset Bundle. A single command deploys all resources:

```bash
databricks bundle deploy -t prod -p <profile> --var catalog=<catalog>
```

This creates, in order:
1. The Lakehouse//RT warehouse
2. The Databricks App (builds the React frontend via pnpm)
3. The Lakeflow pipeline (continuous)
4. The producer job (continuous in production)
5. The nightly cleanup job (scheduled)
6. The bootstrap job, which is then **run once** to seed tables, start the producer, full-refresh the pipeline if needed, create the serving view, and apply grants
7. The Genie space (after bootstrap confirms tables exist)
8. A second job run to record the Genie space ID in `app_config`

The bundle supports multiple independent copies in the same workspace via `--var schema=<schema> --var app_name=<name> --var resource_prefix=<prefix>`.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Unity Catalog catalog with managed storage | Every table lives in one schema, created if it's missing; Lakehouse//RT requires managed tables (not UC default storage) |
| Lakehouse//RT preview enabled | A workspace admin enables it once via the Previews menu; the bundle then creates the Real-Time warehouse |
| Serverless compute enabled | Required for jobs and pipelines |
| SQL warehouse | Defaults to the workspace's Serverless Starter Warehouse; used for writes, AI functions, Genie, and bootstrap |
| Databricks CLI with bundle support | For `databricks bundle deploy` |
| Lakebase project | Created by the `prod` deploy (Lakebase Autoscaling) and attached to the app; backs the break-workflow case state strip; the app creates its table on first use |

> **Note on Lakehouse//RT**: The CLI schema predates the `REALTIME` warehouse type; `bundle validate` and `bundle deploy` will print a warning about an invalid enum value. This is expected and does not affect deployment.

---

## Key Design Decisions

**Why a SQL VIEW instead of a Materialized View for the live serving layer?** A materialized view batch-recomputes on a trigger interval (minimum ~20 seconds measured), producing a "freeze then jump" effect. A plain SQL view is evaluated fresh on every read with zero recompute overhead, inheriting `recon_results`' continuous per-microbatch freshness. The Lakehouse//RT warehouse evaluates the join in under one second.

**Why 8 independent stream-stream joins instead of a chained topology?** Each join's watermark state is bounded by its own two streams. A chained topology would make the global watermark hostage to the slowest feed (regulatory reporting at ~20 minutes), stalling all other domains.

**Why a separate `remediations` streaming table instead of replaying corrected feed rows?** The book-feed joins are watermarked to a 30-minute settle window. A remediation clicked hours after the trade would find the book side already evicted from join state and never match. Ingesting remediation events on their own stream processes them regardless of when the operator acts.

**Why Lakehouse//RT for reads?** The app polls multiple endpoints at ~1-second intervals. Standard serverless warehouse queries carry a 300–800ms round-trip floor; at 1-second polling, the slowest query (blotter) gated the entire tick. The RT warehouse answers the same queries in well under 100ms, making second-precision live updates genuinely smooth.