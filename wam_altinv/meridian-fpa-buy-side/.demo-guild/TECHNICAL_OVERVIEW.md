# Meridian FP&A Command Center (Buy-Side) — Technical Overview

## Purpose & demo positioning

This solution is a deployable **Databricks App** that demonstrates a modern **FP&A workflow for a buy-side asset manager** focused on **expense management, unit economics, forecasting, and board/Investor Day preparation**. It is designed to show:

- A **single governed copy of data** (synthetic, deterministic) used consistently across analytics, AI narratives, and app experiences.
- **In-SQL forecasting** and **LLM-assisted narratives** that are *grounded in governed aggregates*.
- A **Genie** “Ask” experience over the same governed semantic layer.
- An optional **Mosaic AI Supervisor** integration for an “Investor Day” orchestration flow.

> This repo does **not** implement Lakeflow Pipelines, Vector Search, or MLflow tracking in code. Those products are referenced in narrative materials, but the runnable implementation here is centered on Databricks Apps + Databricks SQL + Unity Catalog + AI Functions + Genie, with optional Mosaic AI Serving integration.

---

## Key Databricks products used

### 1) Unity Catalog (governance + system of record)
**Role in the demo**
- Hosts all synthetic FP&A tables, views, and Unity Catalog functions in a governed schema.
- Enables the “glass box” story: every number shown in the app is backed by a queryable governed asset.

**What’s implemented**
- Tables are created and loaded into UC via an automated setup process.
- Semantic views and UC functions are created via SQL DDL (`CREATE OR REPLACE VIEW/FUNCTION`).

**What’s not implemented**
- Row/column masking policies, tags, or lineage visualization are not explicitly configured in code (though UC inherently supports lineage).

---

### 2) Databricks SQL (Serverless SQL Warehouse)
**Role in the demo**
- Primary query engine for the app backend.
- Executes:
  - KPI/semantic views
  - `AI_FORECAST()` time-series forecasts
  - AI Functions (`ai_query`) for narratives and briefs

**What’s implemented**
- The backend uses the **Databricks SQL Connector** to query a configured SQL warehouse.
- The app includes performance optimizations:
  - A small **connection pool**
  - A **TTL result cache** for read-only endpoints
  - Cache invalidation on write-backs

---

### 3) Databricks Apps (full-stack app hosting)
**Role in the demo**
- Hosts a production-style web application behind Databricks authentication.
- Provides a single UI for:
  - Command Center (morning view)
  - Financial statements (P&L / Balance Sheet / Cash Flow)
  - Forecast & scenarios
  - Investor Day Studio
  - Ask experience (Genie embed/deep link)
  - Autonomous Finance (agent proposal queue + decision log)

**What’s implemented**
- Frontend: **React + Vite + Tailwind**, with charting via **Recharts** and **ECharts**.
- Backend: **FastAPI** serving:
  - JSON APIs for each view
  - Static frontend assets
  - “Workspace links” deep-linking into Databricks assets (UC explorer, warehouse, Genie, etc.)

---

### 4) Databricks AI Functions (LLM-in-SQL)
**Role in the demo**
- Generates CFO-ready narratives and structured JSON outputs directly in SQL using `ai_query(...)`.

**What’s implemented**
- Materialized AI outputs for fast UX (no live LLM call during navigation):
  - Command Center executive briefing and morning brief
  - Reforecast board brief and per-metric recommended actions
  - Investor Day narrative package
  - Variance narratives by cost category

**Grounding approach**
- Prompts are constructed from governed aggregates (e.g., P&L totals, forecast outputs, waterfall drivers), and the model is instructed to use **only** those numbers.

---

### 5) `AI_FORECAST()` (in-SQL forecasting)
**Role in the demo**
- Produces a continuous reforecast with prediction intervals, used in the Forecast & Scenarios experience.

**What’s implemented**
- Forecasts are generated in SQL and persisted to tables for instant reads by the app.
- Forecasts include **upper/lower bounds** (prediction intervals).

---

### 6) AI/BI Genie (natural-language analytics)
**Role in the demo**
- Provides an “Ask” experience over governed tables/views, with generated SQL visible to users.

**What’s implemented**
- A setup utility creates a Genie space via REST API calls using the Databricks SDK.
- A benchmark harness runs a question set and records heuristic pass/fail results.

**What’s not implemented**
- No custom semantic model beyond the SQL views/functions; Genie relies on the curated instructions + trusted assets list.

---

### 7) Mosaic AI Serving / Supervisor (optional integration)
**Role in the demo**
- Supports an optional “real supervisor” run for Investor Day orchestration.

**What’s implemented**
- The app backend includes routes designed to call a configured serving endpoint and parse responses.
- A bundle resource file indicates a supervisor resource exists in at least one environment.

**What’s not implemented**
- The repo does not include the agent definition, tool registration, or MLflow tracing/evals. Endpoint creation is described as a manual/extra step in enablement docs.

---

## Solution components (repo-grounded)

### A) Synthetic data generation (deterministic)
- Generates a realistic buy-side FP&A dataset at **monthly grain** across multiple years.
- Encodes a “realism spine”:
  - A research hiring cohort drives compensation increases
  - Increased research workloads drive cloud/compute increases
  - Allocations reconcile to the GL to the cent
  - Waterfall decomposition ties exactly to the expense ratio move

Outputs include:
- Parquet files for each table
- A reconciliation report (JSON) proving tie-outs

---

### B) Unity Catalog loading (tables)
A loader script:
- Creates catalog/schema (optionally skipping catalog creation if permissions are missing)
- Creates or replaces tables with typed schemas
- Inserts data in batches via the SQL warehouse

---

### C) Semantic layer (views + UC functions)
SQL DDL builds:
- KPI views (expense ratio, variance, unit economics, TCO, flows, etc.)
- UC functions for reusable KPI logic and waterfall decomposition
- PRD-aligned “scene” views (assumptions, scenarios, full revenue, etc.)

---

### D) Forecasting + AI narratives (materialized)
SQL DDL builds:
- Forecast tables using `AI_FORECAST()`
- Precomputed AI narratives using `ai_query(...)` stored in tables for fast app reads

---

### E) Databricks App (React + FastAPI)
Backend responsibilities:
- Query the SQL warehouse
- Return `{ rows, sql }` for “glass box” transparency
- Handle write-backs (assumptions updates, sign-offs, agent decisions) via SQL mutations
- Provide deep links into Databricks assets

Frontend responsibilities:
- Render the multi-tab CFO workflow
- Display the SQL behind each metric/narrative where applicable
- Cache API responses client-side for snappy navigation

---

## Data flow (medallion-style mapping)

This repo does not implement Lakeflow/DLT pipelines; however, the solution can be described in a **medallion conceptual model**:

- **Bronze (raw facts)**: synthetic “source-like” fact tables (GL, headcount, cloud billing, flows, AUM, etc.)
- **Silver (conformed + reconciled)**: allocation tables and reconciled rollups that tie back to the GL
- **Gold (semantic + decision-ready)**:
  - KPI views (expense ratio, unit economics, variance)
  - Forecast outputs (reforecast tables)
  - AI narrative tables (board briefs, executive briefings)
  - UC functions (waterfall decomposition, Investor Day assembly tools)

> Illustrative placeholders: `{catalog}.{schema}` for all assets.

---

## Architecture (logical)

```text
                        +--------------------------------------+
                        |          Databricks Apps             |
                        |  React SPA + FastAPI backend         |
                        |  - OAuth via Apps proxy              |
                        |  - Glass-box: returns {rows, sql}     |
                        +-------------------+------------------+
                                            |
                                            | Databricks SQL Connector
                                            v
+---------------------------+     +------------------------------+
| Unity Catalog (governed)  |<--->| Databricks SQL Warehouse     |
| - Tables (Delta)          |     | - Views + UC functions       |
| - Views (semantic layer)  |     | - AI_FORECAST()              |
| - UC functions (tools)    |     | - ai_query() narratives      |
+---------------------------+     +------------------------------+
            ^
            |
            | Setup automation (idempotent)
            v
+---------------------------+
| Local setup orchestrator  |
| - Generate synthetic data |
| - Load to UC via SQL WH   |
| - Run SQL DDL (views/etc) |
| - Build frontend          |
| - Deploy app bundle       |
+---------------------------+

Optional:
+---------------------------+
| AI/BI Genie               |
| - Space over governed     |
|   views/tables            |
| - Benchmark harness       |
+---------------------------+

Optional:
+---------------------------+
| Mosaic AI Serving         |
| - Supervisor endpoint     |
|   for Investor Day run    |
+---------------------------+
```

---

## End-to-end setup & deployment (Databricks Asset Bundles)

The repo uses a **Databricks Asset Bundle** to deploy the app. Deployment is parameterized via bundle variables (no workspace URL hardcoded).

Typical inputs (placeholders):
- `{catalog}` and `{schema}` for UC location
- `{warehouse_id}` for the SQL warehouse backing the app
- Optional IDs for Genie space and serving endpoints

The setup process is **idempotent**:
- Data generation is deterministic
- Tables/views/functions are created with `CREATE OR REPLACE`
- Bundle deploy/run is repeatable

---

## Prerequisites

### Databricks workspace prerequisites
- A workspace with:
  - **Unity Catalog** enabled
  - A **SQL warehouse** available (serverless recommended)
  - Permissions to create schema objects in the target `{catalog}.{schema}`
  - If creating a new catalog: metastore permission to **CREATE CATALOG** (otherwise use `--skip-catalog`)

### Local machine prerequisites
- Python 3 environment with required packages installed (dev requirements)
- Node.js 18+ and npm for building the frontend
- Databricks CLI authenticated to the target workspace (profile-based)

### Feature prerequisites (for full experience)
- `AI_FORECAST()` availability in Databricks SQL (requires appropriate SKU/features)
- AI Functions availability for `ai_query(...)`
- Genie enabled in the workspace (for Ask experience)
- Optional: a Mosaic AI Serving endpoint configured if demonstrating the “real supervisor” run

---

## What is intentionally *not* in this repo

To keep this a portable demo, several commonly-associated platform components are **not** implemented here:

- **Lakeflow Pipelines / DLT**: no streaming/CDC ingestion pipelines are defined.
- **Vector Search**: no embeddings, vector indexes, or retrieval flows are present.
- **MLflow**: no experiment tracking, model registry usage, or agent tracing is implemented in code.
- **Lakebase**: write-backs are performed via SQL mutations to governed tables; there is no separate OLTP layer configured here.

---

## Primary use cases demonstrated (buy-side FP&A)

- **Expense ratio governance** (bps framing, plan vs actual, QoQ waterfall decomposition)
- **Variance analysis with grounded narratives** (LLM outputs constrained to governed numbers)
- **Unit economics by fund/strategy** (cost-to-serve allocations + contribution margin)
- **Continuous reforecasting** (in-SQL forecasting with confidence intervals)
- **Board/Investor Day preparation** (assembled narrative + targets + sign-off workflow)
- **Natural-language analytics** (Genie over governed semantic layer)
- **Human-in-the-loop decisioning** (assumption edits, approvals, decision logs)

---

## Roles & operating model (how teams use it)

- **Finance / FP&A**: consumes KPIs, narratives, scenarios; approves assumptions and packages.
- **Data/Analytics Engineering**: owns semantic layer views/functions and data quality tie-outs.
- **Governance / Risk**: relies on UC as the governed substrate; reviews auditability of AI outputs.
- **Field / Demo operator**: deploys via bundle variables; uses deep links to prove “substance behind UI.”

---

## Demo readiness checklist (technical)

- [ ] SQL warehouse is running and its ID is provided to setup
- [ ] `{catalog}.{schema}` exists and is writable (or catalog creation is permitted)
- [ ] Setup completes end-to-end (data → UC → SQL DDL → frontend build → app deploy)
- [ ] App `/api/health` indicates configured components (Genie/agent optional)
- [ ] Genie space created and benchmark executed (optional but recommended)
- [ ] Optional supervisor endpoint configured if demonstrating the long-running orchestration route

---

*This document intentionally avoids specific catalog/schema/table paths and any endpoint/space/app instance names. Use `{catalog}.{schema}` placeholders and provide values at deploy time.*