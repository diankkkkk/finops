# Technical Overview: Research & Demand Intelligence Demo

## Table of Contents
1. [Solution Summary](#solution-summary)
2. [Architecture Diagram](#architecture-diagram)
3. [Databricks Products Used](#databricks-products-used)
4. [Data Model & Medallion Architecture](#data-model--medallion-architecture)
5. [Data Flow](#data-flow)
6. [Application Components](#application-components)
7. [Key Capabilities & Use Cases](#key-capabilities--use-cases)
8. [Deployment Model](#deployment-model)
9. [Prerequisites](#prerequisites)
10. [Setup, Deploy & Teardown](#setup-deploy--teardown)

---

## Solution Summary

**Research & Demand Intelligence** is a governed, model-agnostic AI workspace for investment research, coverage, and asset-management teams in the wealth and alternative investment (WAM/AltInv) sub-industry. It turns a firm's own executed trading flow and public SEC filings into:

- **Forward demand signals** — where client demand is and where it is going, by asset class
- **Ranked cross-sell opportunities** — AI-scored whitespace with peer penetration and estimated revenue
- **Citation-grounded research notes** — first-draft house-style notes from SEC 10-K/10-Q filings in seconds
- **Natural-language analytics** — ask the flow star schema anything in plain English via an embedded research agent
- **Governed brief artifacts** — demand briefs generated live and persisted as governed artifacts in Unity Catalog

The demo is built entirely on Databricks, with Unity Catalog governance enforced at every layer. It is **model-agnostic**: every generative surface routes through any allowlisted Model Serving endpoint (Claude, GPT, Llama, etc.) via AI Gateway, selectable at runtime without a code change.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    Databricks Asset Bundle (databricks.yml)                     │
│                    Reproducible deploy of all resources below                   │
└───────────────────────────────────┬─────────────────────────────────────────────┘
                                    │
        ┌───────────────────────────▼──────────────────────────────┐
        │                  Databricks App                          │
        │         React (Vite/TypeScript) + FastAPI                │
        │                                                          │
        │  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐  │
        │  │  Demand      │  │ Opportunities│  │ Coverage &    │  │
        │  │  Intelligence│  │ (Cross-sell) │  │ Filings       │  │
        │  └──────┬───────┘  └──────┬───────┘  └──────┬────────┘  │
        │         │                 │                  │           │
        │  ┌──────▼─────────────────▼──────────────────▼────────┐  │
        │  │  FastAPI routes: /api/demand  /api/opportunities    │  │
        │  │  /api/brief  /api/genie  /api/governance  /api/note │  │
        │  └──────────────────────┬─────────────────────────────┘  │
        └─────────────────────────┼──────────────────────────────┘
                                  │  SQL (Statement Execution API)
                                  │  Model Serving calls (SDK)
                                  │  Genie Conversation API
                                  │
        ┌─────────────────────────▼──────────────────────────────┐
        │              Databricks Platform Services               │
        │                                                         │
        │  ┌──────────────┐  ┌──────────────┐  ┌─────────────┐  │
        │  │ Model Serving│  │  AI/BI Genie │  │Vector Search│  │
        │  │ + AI Gateway │  │  (text-to-SQL│  │(filing index│  │
        │  │ (Claude, GPT,│  │  over UDP    │  │ gte-large-en│  │
        │  │  Llama, etc.)│  │  star schema)│  │ embeddings) │  │
        │  └──────┬───────┘  └──────┬───────┘  └──────┬──────┘  │
        │         │                 │                  │          │
        │  ┌──────▼─────────────────▼──────────────────▼───────┐  │
        │  │           Serverless SQL Warehouse                 │  │
        │  │   AI Functions: ai_query · ai_analyze_sentiment    │  │
        │  │                 ai_forecast                        │  │
        │  └──────────────────────┬────────────────────────────┘  │
        └─────────────────────────┼──────────────────────────────┘
                                  │
        ┌─────────────────────────▼──────────────────────────────┐
        │              Unity Catalog (Medallion)                  │
        │                                                         │
        │  {catalog}.research_raw     ← SEC filings, style guides │
        │  {catalog}.research_bronze  ← parsed chunks, VS index  │
        │  {catalog}.research_silver  ← client flow, client master│
        │  {catalog}.research_gold    ← scorecard, alerts, notes  │
        │  {catalog}.research_udp     ← star schema, forecast,    │
        │                               cross-sell, brief_library │
        │  {catalog}.research_agent   ← model/agent configs       │
        │                                                         │
        │  Column masking + row-filter functions enforced here    │
        └────────────────────────────────────────────────────────┘
                                  ▲
        ┌─────────────────────────┴──────────────────────────────┐
        │         Lakeflow Jobs (Serverless)                      │
        │  Daily refresh: re-pin flow signal, recompute alerts    │
        │  On-demand reset: full re-seed of synthetic foundation  │
        └────────────────────────────────────────────────────────┘
```

---

## Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Unity Catalog** | Unified governance layer for all data assets. Enforces column masking (PII redaction) and row-level filters (desk entitlements) on the account table. Stores governed brief artifacts in a UC Volume. Provides lineage and audit across all layers. |
| **Delta Lake / Medallion** | All tables are Delta. The medallion architecture (raw → bronze → silver → gold → UDP) structures data from raw SEC filings through to AI-enriched gold tables and the demand star schema. |
| **Lakeflow Jobs (Serverless)** | Two scheduled/on-demand serverless jobs: a daily refresh that re-pins the hero flow signal and recomputes the proactive alert, and a full reset for demo repeatability. |
| **AI Functions** | `ai_query` and `ai_analyze_sentiment` run as governed SQL over the covered universe to produce the coverage scorecard (management tone, guidance direction, filing sentiment, top risk, investment thesis). `ai_forecast` generates the forward demand curve with lo/hi confidence bands over the executed-flow Delta tables — no separate modeling pipeline. |
| **Vector Search** | A Delta-sync index over parsed SEC filing chunks (10-K/10-Q), embedded with a foundation embedding model. Powers citation-grounded retrieval: every finding links to its exact source paragraph (`doc_title ¶n`). |
| **Model Serving / Foundation Model APIs** | All generative surfaces (research notes, demand briefs, outreach drafts) route through Model Serving endpoints. The app probes the workspace for READY endpoints and surfaces only those. Supports Claude (Opus, Sonnet, Haiku), GPT-5, Llama 4, and GPT-OSS variants. |
| **AI Gateway** | Unified governed interface for all model calls — single auth, rate limits, and usage tracking regardless of which model is selected. The model is a swappable component; changing it requires no code change. |
| **AI/BI Genie** | Embedded natural-language research agent over the UDP demand star schema. Translates plain-English questions into governed SQL, returns the answer, the generated SQL, and a result preview. Supports multi-turn conversation. |
| **Databricks Apps** | The entire front-end (React + FastAPI) runs as a Databricks App — SSO-gated to workspace users, authenticated via auto-injected service-principal OAuth in production and CLI profile locally. The app is deployed and managed by the Asset Bundle. |
| **Databricks Asset Bundles** | Single source of truth for all environment-specific configuration. Every value (catalog, warehouse ID, Genie space ID, brand name) is a bundle variable overridden per target. Moving to a new workspace is a config change, not a code change. |
| **Serverless SQL Warehouse** | Shared compute for all SQL queries from the app (Statement Execution API), AI Functions batch scoring, and Genie. |
| **UC Volumes** | Raw SEC filings (PDFs), style guide examples, and generated brief markdown artifacts are stored in Unity Catalog Volumes — governed, versioned, and accessible via the Files API. |

---

## Data Model & Medallion Architecture

The demo uses a six-schema medallion within a single Unity Catalog:

```
{catalog}.research_raw
  └── Volumes: filings/, transcripts/, credit_agreements/, style_guides/
      Raw SEC 10-K/10-Q PDFs and house style-guide examples

{catalog}.research_bronze
  └── Parsed filing chunks (doc_title, paragraph_idx, text)
  └── Vector Search index over filing chunks (gte-large-en embeddings)
  └── Style guide examples table

{catalog}.research_silver
  └── client_master          — synthetic ~150 clients (id, name, segment, rep)
  └── client_flow_executions — FIX-derived synthetic executed flow
                               (exec_id, client_id, ticker, product, side,
                                qty, notional_mm, exec_ts, venue, rfq_id)

{catalog}.research_gold
  └── covered_universe       — covered companies (ticker, analyst, sector, rec)
  └── coverage_scorecard     — AI Functions output (tone, sentiment, guidance,
                                top_risk, thesis, leverage_concern)
  └── doc_intelligence       — citation-grounded findings from Vector Search
  └── draft_notes            — pre-generated markdown research notes
  └── alerts                 — proactive hero alerts (JSON payload)
  └── internal_flow_signal   — aggregated net client flow by company/date
  └── materiality_flags      — KPI delta vs prior quarter with thresholds
  └── client_portfolio_exposure — client positions by company

{catalog}.research_udp
  └── FactTrades             — executed trade fact table (star schema center)
  └── FactPositions          — position fact table
  └── FactRevenue            — revenue fact table
  └── DimAccount             — client/account dimension (entitled view)
  └── dim_account_business   — governed view: column-masked + row-filtered
  └── DimInstrument          — instrument dimension
  └── DimExchange            — exchange/venue dimension (region, venue_type)
  └── product_demand_forecast — ai_forecast output (actual + forecast + lo/hi)
  └── client_crosssell       — AI-scored cross-sell whitespace scorecard
  └── brief_library          — governed brief metadata + body
  └── Volumes: briefs/       — generated brief markdown files (governed artifacts)

{catalog}.research_agent
  └── Model/agent configs
```

### Governance Layer (Unity Catalog)

The governance demo is enforced at the database layer, not in application code:

- **Column masking**: A `mask_client_name` function on `DimAccount.client_name` redacts PII to a stable pseudonym for un-entitled principals.
- **Row-level filter**: A `region_entitlement` function on `DimAccount.region` restricts un-entitled principals to their desk's region (e.g., NAM only).
- **Effect**: The same account table read by the entitled research desk (full book, ~160 rows, real names) versus the governed business-side view (~41 rows, masked names) — the reduction and masking happen inside Unity Catalog, not in the app.

---

## Data Flow

```
1. INGEST (one-time build)
   SEC EDGAR (live download) ──► {catalog}.research_raw (UC Volume)
   Synthetic FIX-style flow  ──► {catalog}.research_silver.client_flow_executions

2. BRONZE (parse + embed)
   research_raw Volumes ──► parse + chunk ──► research_bronze.filing_chunks
   filing_chunks ──► Vector Search index (gte-large-en embeddings)

3. SILVER (clean + join)
   client_flow_executions + client_master ──► research_silver (foundation)

4. GOLD (AI enrichment — batch, in SQL)
   filing_chunks + Vector Search ──► doc_intelligence (citation-grounded findings)
   covered_universe + doc_intelligence ──► coverage_scorecard
     (ai_query + ai_analyze_sentiment via AI Functions)
   doc_intelligence + flow + style_guides ──► draft_notes
     (Model Serving — Claude/GPT/Llama)
   materiality_flags + internal_flow_signal ──► alerts
     (Lakeflow serverless job, daily)

5. UDP STAR SCHEMA (demand intelligence layer)
   client_flow_executions ──► FactTrades + Dims (star schema)
   FactTrades ──► product_demand_forecast (ai_forecast in SQL)
   FactTrades + DimAccount ──► client_crosssell (ai_query propensity scoring)

6. APP (real-time serving)
   research_udp ──► /api/demand/* ──► Demand Intelligence UI
   research_udp ──► /api/opportunities/* ──► Opportunities UI
   research_gold ──► /api/alerts, /api/covered, /api/company/* ──► Coverage UI
   research_udp ──► Genie space ──► /api/genie/* ──► Research Agent UI
   research_udp + Model Serving ──► /api/brief/generate ──► Generated brief
   research_udp + Model Serving ──► /api/briefs/generate ──► Brief Studio (persisted)
   research_udp + Model Serving ──► /api/outreach/generate ──► Outreach draft
   research_gold + Model Serving ──► /api/note/generate ──► Live research note
   research_udp ──► /api/governance ──► Governance side-by-side view
```

---

## Application Components

### Backend (FastAPI)

The FastAPI backend runs as a Databricks App (uvicorn, port 8000). It uses dual-mode authentication: CLI profile locally, auto-injected service-principal OAuth in production. All SQL runs through the Databricks Statement Execution API against the serverless warehouse.

| Route module | Endpoints | Description |
|---|---|---|
| `data` routes | `/api/alerts`, `/api/covered`, `/api/scorecard`, `/api/company/{id}`, `/api/note/{id}` | Coverage & filings layer: alerts, covered universe, company deep-dive bundle, pre-generated notes |
| `demand` routes | `/api/demand/summary`, `/api/demand/forecast`, `/api/demand/flow`, `/api/opportunities`, `/api/opportunities/{id}` | UDP star schema: demand by asset class, ai_forecast series, flow concentration, cross-sell whitespace |
| `models` routes | `/api/models`, `/api/note/generate`, `/api/brief/generate`, `/api/outreach/generate` | Model abstraction: live endpoint probe, model-routed note/brief/outreach generation |
| `briefs` routes | `/api/briefs`, `/api/briefs/{id}`, `/api/briefs/generate` | Brief Studio: list/read/generate governed briefs (persisted to UC Volume + brief_library) |
| `genie` routes | `/api/genie/start`, `/api/genie/ask` | Genie Conversation API proxy: start/continue conversations, poll to completion, return answer + SQL + result preview |
| `governance` routes | `/api/governance` | Side-by-side entitled vs governed account view (UC masking/RLS demo) |
| `config` endpoint | `/api/config` | Environment-derived config (brand, catalog, workspace) served to the React build — nothing baked into the frontend |

### Frontend (React + TypeScript + Vite)

The React SPA is built with Vite and served as static files by FastAPI. Key UI sections:

| Section | Component | Description |
|---|---|---|
| **Landing** | `Landing`, `ArchFlow` | Cinematic entry with animated architecture flow diagram explaining the Databricks product stack |
| **Market Pulse** | `MarketPulse`, `Sparkline` | Live KPI tiles (synthetic streaming) with sparklines and a scrolling ticker tape |
| **Demand Intelligence** | `DemandIntelligence`, `ForecastChart` | Primary centerpiece: demand by asset class with trend bars, ai_forecast chart (actuals + forward line + confidence band), flow concentration by venue/segment |
| **Opportunities** | `Opportunities` | Ranked cross-sell whitespace table with client drilldown, peer penetration, and model-routed outreach draft |
| **Coverage & Filings** | `CoveredList`, `CompanyDetail` | Covered universe list with AI signal badges; company deep-dive with cited findings, flow chart, materiality table, client exposure |
| **Brief Studio** | `BriefStudio` | Create/view governed demand briefs: model selector, context/scope inputs, suggested prompts, library of saved briefs with UC volume paths |
| **Research Agent** | `GenieChat`, `GenieResult` | Embedded Genie chat sheet with suggestion chips, multi-turn conversation, SQL reveal, chart/table result toggle, PDF export |
| **Governance** | `Governance` | Side-by-side entitled vs governed account table showing UC column masking and row-filter effect |
| **Terminal View** | `TerminalView`, `TerminalGenie` | Bloomberg-style monospace terminal with command bar (`DEMAND`, `OPP`, `COV`, `<TKR> GO`, `GENIE`, `HELP`), function-key shortcuts, and all the same data/AI surfaces |
| **Model Selector** | `ModelSelector` | Top-bar dropdown listing only READY Model Serving endpoints; governs all generative surfaces |
| **Identity** | `Identity` | SSO identity chip showing authenticated user, workspace, and Unity Catalog governance note |

The frontend reads all environment-specific values (brand name, catalog, workspace host, volume path) from `/api/config` at runtime — nothing is baked into the build, enabling white-label rebranding without a rebuild.

---

## Key Capabilities & Use Cases

### 1. Demand Intelligence (Primary Centerpiece)
- **What**: Rolling 90-day executed client flow → per-asset-class traded notional, trade count, and trend vs. the prior window
- **How**: SQL over `FactTrades` star schema; `ai_forecast` AI Function produces the forward curve with lo/hi confidence bands
- **Databricks products**: Delta Lake, AI Functions (`ai_forecast`), Serverless SQL Warehouse

### 2. Cross-Sell Opportunities (Secondary Payoff)
- **What**: Every client scored against peers — whitespace products, propensity score, peer penetration %, estimated annual opportunity, ranked
- **How**: `ai_query` AI Function over the client flow and revenue tables; model-routed outreach draft via Model Serving
- **Databricks products**: AI Functions (`ai_query`), Model Serving / AI Gateway, Unity Catalog

### 3. Coverage & Filings (External Augmentation)
- **What**: SEC 10-K/10-Q text → AI coverage scorecard (tone, guidance, sentiment, top risk, thesis) + citation-grounded findings + one-click first-draft research note
- **How**: Vector Search retrieval over filing chunks; `ai_query` + `ai_analyze_sentiment` for batch scoring; Model Serving for live note generation
- **Databricks products**: Vector Search, AI Functions, Model Serving / AI Gateway, UC Volumes

### 4. Research Agent (Natural-Language Analytics)
- **What**: Ask the demand star schema anything in plain English; get the answer, the generated SQL, and a result preview (with chart/table toggle)
- **How**: AI/BI Genie space over the UDP star schema; Genie Conversation API proxied through FastAPI
- **Databricks products**: AI/BI Genie, Serverless SQL Warehouse, Unity Catalog

### 5. Brief Studio (Governed Artifacts)
- **What**: Generate a demand brief live, persist it as a governed markdown artifact in a UC Volume, record it in `brief_library`, and retrieve it later
- **How**: Model Serving for generation; Databricks Files API for UC Volume write; SQL INSERT for library record
- **Databricks products**: Model Serving / AI Gateway, UC Volumes, Unity Catalog, Serverless SQL Warehouse

### 6. Governance (CDO/Data Leadership Story)
- **What**: Side-by-side view of the same account table read two ways — entitled research desk (full book, real names) vs. governed business-side (PII masked, desk-restricted rows)
- **How**: UC column-mask function on `client_name`; UC row-filter function on `region`; enforced at the catalog layer, not in app code
- **Databricks products**: Unity Catalog (column masking, row-level security)

### 7. Proactive Alerts (Pre-Computed, "Ready Before You Log In")
- **What**: A hero alert (e.g., covenant breach + net-sell streak + client exposure) is waiting when the presenter opens the app
- **How**: Serverless Lakeflow job runs daily, re-pins the flow signal to recent weekdays, recomputes materiality flags, and writes the alert + draft note to gold tables
- **Databricks products**: Lakeflow Jobs (serverless), Delta Lake, AI Functions, Model Serving

---

## Deployment Model

The demo is packaged as a **Databricks Asset Bundle** (`databricks.yml`). Every environment-specific value is a bundle variable:

| Variable | Description | Default |
|---|---|---|
| `catalog` | Unity Catalog holding the `research_*` schemas | *(illustrative example)* |
| `warehouse_id` | Serverless SQL warehouse ID | *(set per deployment)* |
| `genie_space_id` | Genie space ID for the embedded research agent | *(set per deployment)* |
| `analyst_id` | Default analyst persona the workspace opens on | `AN001` |
| `brand_name` | White-label brand shown in the UI | `Acme Capital` (neutral placeholder) |
| `notification_email` | Job failure notification address | *(set per deployment)* |

The bundle manages:
- **Two jobs**: `research_demo_refresh` (daily 06:00 ET, serverless) and `research_demo_reset` (manual, serverless)
- **One app**: `research-workspace` (Databricks App, React + FastAPI)

App resources are wired in the bundle resource definition — the warehouse and Genie space IDs are injected as environment variables at runtime via `value_from`, so no IDs are hardcoded in application code.

### Auth Model
- **In Databricks Apps**: auto-injected service-principal OAuth token; the SP is granted least-privilege UC permissions (USE CATALOG, USE SCHEMA, SELECT on relevant schemas; CAN_USE on warehouse; CAN_RUN on Genie space)
- **Locally**: Databricks CLI profile (configurable via `DATABRICKS_PROFILE` environment variable)

---

## Prerequisites

| Prerequisite | Notes |
|---|---|
| **Databricks CLI ≥ 0.298** | With a profile pointing at the target workspace. Older CLIs may hit an expired Terraform GPG key. |
| **Unity Catalog** | An existing catalog you can create schemas in. Setup creates the `research_*` schemas but does **not** create the catalog itself. |
| **Serverless SQL Warehouse** | Required. Its ID must be provided at setup time. |
| **Foundation Model endpoints in-region** | Claude Sonnet, Claude Opus, and a text embedding model (for Vector Search) must be available in the workspace. Additional chat endpoints (Haiku, GPT-5, Llama 4, GPT-OSS) are optional but enhance the model-selector demo. |
| **Outbound internet on the build machine** | The SEC ingestion step downloads real 10-K/10-Q PDFs from SEC EDGAR. |
| **Genie builder module (optional)** | Required only for the Genie space build steps. Set `GENIE_BUILDER_PATH` or skip with `RUN_GENIE=0`. |
| **Python 3.12+ and Node 20+** | For local development only. In production, the Databricks App runtime handles both. |
| **`uv`** | For local Python virtual environment management (local dev only). |

---

## Setup, Deploy & Teardown

All lifecycle operations are **idempotent** (safe to re-run). Every SQL step uses `CREATE ... IF NOT EXISTS` / `OR REPLACE`; Python steps create-if-missing.

### Full Setup Sequence

```bash
# Step 1: Build the data foundation (idempotent).
# Governance/grants auto-skip until the app service principal exists.
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_WAREHOUSE_ID=<warehouse_id> \
  ./setup/setup.sh

# Step 2: Deploy the bundle (jobs + app) to the target workspace.
databricks bundle deploy -t <target> -p <profile>

# Step 3: Roll the app onto the new code (deploy alone does not restart the running app).
databricks bundle run research_workspace -t <target> -p <profile>

# Step 4: Apply governance + grants now that the app service principal exists.
# Data steps are idempotent, so re-running setup is safe.
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_WAREHOUSE_ID=<warehouse_id> \
  APP_SP=<app-service-principal-id> ./setup/setup.sh
```

### Finding the Live App URL

```bash
databricks apps list -p <profile>
databricks apps get <app-name> -p <profile>   # its url field
```

Or navigate to **Compute → Apps** in the workspace UI. The app is SSO-gated to workspace users.

### Teardown

Removes everything setup and the bundle created, with no orphans. Requires `--yes` to execute (otherwise prints a dry-run plan):

```bash
APP_PROFILE=<profile> TARGET=<target> APP_CATALOG=<catalog> \
  GENIE_SPACE_IDS=<space_id[,space_id]> ./setup/teardown.sh --yes
```

Teardown sequence:
1. `databricks bundle destroy` — removes the two jobs and the app
2. Deletes the Vector Search index and endpoint
3. Deletes the Genie spaces (by ID)
4. Drops the six `research_*` Unity Catalog schemas (cascade — all tables, views, volumes, functions inside them)

A clean workspace can run **setup → deploy → teardown → setup** and end working, with no manual steps.

### Setup Toggle Options

| Environment variable | Effect |
|---|---|
| `RUN_SEC=0` | Skip live SEC EDGAR download and Vector Search index creation |
| `RUN_GENIE=0` | Skip Genie space build steps |
| `APP_SP=<id>` | Also apply UC grants to the app service principal (run after first bundle deploy) |
| `APP_VS_ENDPOINT=<name>` | Override the Vector Search endpoint name |

---

## Ownership

Maintained by Ray Rosalez (`ray.rosalez@databricks.com`), Databricks Field Engineering. Issues and improvements welcome via pull request.