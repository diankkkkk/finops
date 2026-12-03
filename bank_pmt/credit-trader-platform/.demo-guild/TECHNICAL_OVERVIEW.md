# Credit Trader Platform — Technical Overview

## 1. Executive Summary

**Credit Trader** is a Databricks App demo that surfaces an AI-powered RFQ (Request for Quote) intelligence agent for a credit trading desk. It targets three personas — Head of Credit, Credit Trader, and Credit Sales — and provides each with a tailored view of IG/HY corporate bond and CDS flow, real-time KPI tiles, AI-generated morning briefings, an interactive chat assistant, and actionable alerts. The entire stack runs inside a single Databricks workspace: the frontend is a compiled React SPA, the backend is a FastAPI server, the operational database is **Databricks Lakebase** (managed PostgreSQL), and the AI layer calls a **Foundation Model API** endpoint.

---

## 2. Business Context

| Dimension | Detail |
|---|---|
| **Sub-industry** | Banking & Payments (FICC / Credit Trading) |
| **Personas** | Head of Credit (desk-wide), Credit Trader (individual book), Credit Sales (client coverage) |
| **Instruments** | Investment-Grade (IG) and High-Yield (HY) corporate bonds; Credit Default Swaps (CDS) |
| **Key workflows** | RFQ monitoring, win/loss analysis, spread-vs-market benchmarking, axe inventory management, net position hedging, client coverage alerts |

---

## 3. Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Databricks Apps** | Hosts the full-stack application (FastAPI backend + React SPA) as a managed, serverless web app with built-in OAuth and service-principal injection |
| **Lakebase (Managed PostgreSQL)** | Operational OLTP store for RFQs, trades, clients, dealers, securities, briefings, and citations; provides low-latency queries via a connection pool |
| **Foundation Model API** | Powers AI morning briefings and the interactive chat assistant (Claude Sonnet, illustrative example); called via the OpenAI-compatible SDK endpoint |
| **Databricks Asset Bundles (DABs)** | Declares and deploys the App resource and the seed data Job in a single `databricks.yml` manifest; enables `make setup` / `make teardown` idempotency |
| **Databricks Jobs (Serverless Notebook)** | Runs the one-time Lakebase seed as a bundle-managed job; uses the Databricks SDK for OAuth rather than the CLI |
| **Databricks SDK (Python)** | Dual-mode auth: CLI profile in local dev, auto-injected service-principal credentials in the Apps runtime |
| **Unity Catalog** | An alternative Delta Lake schema (DDL provided) can store the same synthetic data for SQL Warehouse–based querying; the primary runtime path uses Lakebase |

> **Note:** The demo does **not** use Lakeflow Pipelines, Vector Search, MLflow model registry, or Genie Spaces in its current implementation. The chat route contains a placeholder `"genie"` model selector that routes to the same Foundation Model endpoint with a modified system prompt — a true Genie Space integration is not wired up.

---

## 4. Architecture

### 4.1 High-Level Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Databricks Workspace                         │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                    Databricks App                            │   │
│  │                                                              │   │
│  │  ┌─────────────────────┐   ┌──────────────────────────────┐ │   │
│  │  │   React SPA (Vite)  │   │   FastAPI Backend (uvicorn)  │ │   │
│  │  │                     │   │                              │ │   │
│  │  │  PersonaSelector    │◄──►  /api/rfqs                   │ │   │
│  │  │  MetricsTiles       │   │  /api/metrics/{persona}      │ │   │
│  │  │  RfqGrid            │   │  /api/briefing/{persona}     │ │   │
│  │  │  ChartsRow          │   │  /api/chat  (POST)           │ │   │
│  │  │  AIInsightsPanel    │   │  /api/alerts                 │ │   │
│  │  │  AlertsPanel        │   │  /api/charts/*               │ │   │
│  │  │  DetailDrawer       │   │  /api/drilldown              │ │   │
│  │  │  KpiDrilldownDrawer │   │  /api/trades                 │ │   │
│  │  │  ChatPanel          │   │  /api/citations              │ │   │
│  │  │  NetPositionDrawer  │   │  /api/trace                  │ │   │
│  │  │  AxeRecsDrawer      │   │                              │ │   │
│  │  └─────────────────────┘   └──────────┬───────────────────┘ │   │
│  │                                       │                      │   │
│  └───────────────────────────────────────┼──────────────────────┘   │
│                                          │                          │
│          ┌───────────────────────────────┼──────────────────┐       │
│          │                               │                  │       │
│          ▼                               ▼                  ▼       │
│  ┌───────────────┐            ┌──────────────────┐  ┌─────────────┐ │
│  │   Lakebase    │            │  Foundation Model │  │  Unity      │ │
│  │  (Managed PG) │            │  API (Claude)     │  │  Catalog    │ │
│  │               │            │                  │  │  (alt path) │ │
│  │  rfqs         │            │  /serving-        │  │             │ │
│  │  trades       │            │  endpoints/{name} │  │  {catalog}  │ │
│  │  clients      │            │                  │  │  .{schema}  │ │
│  │  dealers      │            │  briefing gen    │  │  .rfqs etc. │ │
│  │  securities   │            │  chat Q&A        │  │             │ │
│  │  briefings    │            │                  │  │             │ │
│  │  citations    │            └──────────────────┘  └─────────────┘ │
│  └───────────────┘                                                  │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │              Databricks Asset Bundle (DABs)                  │   │
│  │   App resource  +  Seed Job  →  make setup / make teardown   │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

### 4.2 Request Flow

```
Browser
  │
  │  HTTP (static assets served by FastAPI from frontend/dist)
  │  /api/* calls (JSON)
  ▼
FastAPI (uvicorn, port 8000)
  │
  ├─► server/db.py  ──────────────────────► Lakebase PostgreSQL
  │     psycopg connection pool                (SSL, OAuth token)
  │     Token auto-refresh every ~50 min
  │
  └─► server/llm.py ──────────────────────► Foundation Model API
        OpenAI-compatible client               (workspace OAuth)
        model = SERVING_ENDPOINT env var
```

### 4.3 Auth Flow

```
Local Dev:
  CLI profile → WorkspaceClient → OAuth token → Lakebase + FM API

Databricks Apps Runtime:
  Auto-injected SP credentials → WorkspaceClient() → same token path
  LAKEBASE_HOST injected via app resource binding (valueFrom: lakebase)
```

---

## 5. Data Model

The operational database contains seven tables in a flat (non-medallion) schema appropriate for an OLTP workload. A parallel Delta Lake schema (Unity Catalog) is also provided for SQL Warehouse–based access.

```
clients ──────────────────────────────────────────────────────────────
  id, name, segment (asset_manager|hedge_fund|pension|insurance),
  region (NA|EMEA|APAC), tier (Tier 1|2|3)

dealers ──────────────────────────────────────────────────────────────
  id, name, region

securities ───────────────────────────────────────────────────────────
  cusip (PK), issuer, security_name, sector, rating_bucket
  (IG_HIGH|IG_MID|IG_LOW|HY_HIGH|HY_LOW), rating (Moody's),
  coupon, maturity_years, product_type (CORP_BOND|CDS)

rfqs ─────────────────────────────────────────────────────────────────
  id (PK), rfq_id, trade_date, client_id (FK), dealer_id (FK),
  cusip (FK), security_name, side (buy|sell), notional,
  quoted_spread_bps, status (won|lost|passed|pending),
  trader_name, product_category, venue
  (tradeweb|marketaxess|bloomberg|voice), rating_bucket, sector

trades ───────────────────────────────────────────────────────────────
  id (PK), rfq_id_fk (FK → rfqs), trade_date, cusip, side,
  notional, exec_spread_bps, pnl_bps

briefings ────────────────────────────────────────────────────────────
  id (PK), persona, briefing_date, headline, body, generated_at

citations ────────────────────────────────────────────────────────────
  id (PK), source, ref_id, snippet, venue
```

**Synthetic data scale (illustrative defaults):**
- ~40 clients, ~18 dealers, ~250 securities
- ~4,000 RFQs spanning a 120-day window
- ~1,800 trades (won RFQs, some with partial fills)
- 3 persona-specific briefings with 4 citations

---

## 6. Component Breakdown

### 6.1 Frontend (React + Vite + Tailwind)

Built as a single-page application compiled to static assets and served by FastAPI in production. Key UI components:

| Component | Purpose |
|---|---|
| **PersonaSelector** | Toggles between Head of Credit / Credit Trader / Credit Sales; all API calls re-fire on change |
| **MetricsTiles** | Six KPI tiles (Win Rate, Total P&L, Avg Spread, Total Volume, Active RFQs, Hit Ratio) with sparklines and WoW deltas; click-to-drilldown |
| **ChartsRow** | Two charts, persona-adaptive: Head of Credit sees Top Traders P&L + Top Axes Sold; Credit Trader sees Top Dealers P&L + Net Position; Credit Sales sees Time-to-Close + Spread Scatter |
| **RfqGrid** | Paginated RFQ table with optional columns (date, client, dealer, trader); click row to open DetailDrawer |
| **AIInsightsPanel** | Collapsible panel combining the morning briefing (with clickable citation chips) and the ChatPanel |
| **ChatPanel** | Multi-turn chat with suggestion chips; model selector (Claude / OpenAI / Genie placeholder) |
| **AlertsPanel** | Right-rail alerts with severity badges and expandable detail rows |
| **DetailDrawer** | Slide-in drawer showing full RFQ detail, trade fills, and the agent reasoning trace |
| **KpiDrilldownDrawer** | 30-day trend line + breakdowns by sector, venue, and rating for any KPI tile |
| **AxeRecommendationsDrawer** | Spread-tightening recommendations for top inventory axes |
| **NetPositionDrawer** | Per-axe net long/short exposure with suggested hedge actions |
| **VenueKpiPopover** | Compact KPI card for a single venue, triggered by clicking a chart legend chip |

### 6.2 Backend (FastAPI)

All routes live under `/api/`. The server is stateless; all state is in Lakebase.

| Route module | Endpoints | Notes |
|---|---|---|
| `rfqs` | `GET /api/rfqs` | Filterable by persona, client, status, product, dealer, rating, sector; computes `vs_market_bps` and `pnl_dollars` inline |
| `trades` | `GET /api/trades` | Optionally filtered by `rfq_id` |
| `metrics` | `GET /api/metrics/{persona}` | 6 KPI tiles with 14-day sparklines and WoW deltas |
| `briefing` | `GET /api/briefing/{persona}` | Latest briefing row for the persona |
| `citations` | `GET /api/citations`, `GET /api/citations/{id}` | Source snippets for briefing footnotes |
| `chat` | `POST /api/chat` | Multi-turn LLM chat grounded in briefing + desk snapshot |
| `alerts` | `GET /api/alerts` | Persona-specific alert list (pending, lost Tier 1, quiet client, vs-market, underperforming trader, narrow loss, concentration) |
| `charts` | `GET /api/charts/*` | Hit ratio trend, time-to-close trend, top dealers/traders P&L, axes sold, net position, spread-execution scatter, venue KPIs, axe recommendations |
| `drilldown` | `GET /api/drilldown` | 30-day series + sector/venue/rating breakdowns for any KPI key |
| `trace` | `GET /api/trace` | Static demo agent reasoning trace (placeholder for MLflow Tracing) |

### 6.3 AI Layer (`server/llm.py`)

- Uses the **OpenAI-compatible SDK** pointed at the Databricks workspace's `/serving-endpoints` base URL.
- Auth token is minted fresh per request via `WorkspaceClient.config.authenticate()`.
- The chat endpoint builds a system prompt containing: (a) the persona's morning briefing, (b) a compact desk snapshot queried live from Lakebase, and (c) role-specific instructions.
- The model is configurable via the `SERVING_ENDPOINT` environment variable; the demo defaults to a Claude Sonnet model (illustrative example).
- A fallback path retries with the default endpoint if a non-default model name is unavailable.

### 6.4 Database Layer (`server/db.py`)

- **psycopg3** connection pool (`psycopg_pool.ConnectionPool`) with min=1, max=8 connections.
- OAuth tokens for Lakebase have a ~1-hour TTL; the pool is rebuilt at ~50 minutes to avoid auth errors without any manual intervention.
- In the Apps runtime, `LAKEBASE_HOST` is injected automatically via the app resource binding; in local dev it is resolved from the CLI profile.
- All queries use named-parameter style (`%(name)s`) to prevent SQL injection.

### 6.5 Persona Scoping (`server/config.py`)

Each non-head persona maps to a single trader name. The `trader_filter()` helper injects an `AND trader_name = %(persona_trader)s` clause into every query that accepts a persona, so Credit Trader and Credit Sales see only their own book's data.

---

## 7. Deployment & Lifecycle

### 7.1 Databricks Asset Bundle

The `databricks.yml` manifest declares:
- An **App** resource with a reference to the Foundation Model serving endpoint (permission: `CAN_QUERY`).
- A **Job** resource (serverless notebook) for the one-time Lakebase seed.

The Lakebase resource binding (injecting `LAKEBASE_HOST`) is attached post-deploy via the Apps API because the Lakebase `projects/branches/endpoints` model is not yet managed by DABs `database_instances`.

### 7.2 Idempotent Setup / Teardown

```
make setup   PROFILE={workspace_profile}
  1. Create Lakebase project / branch / endpoint (get-or-create)
  2. databricks bundle deploy  (app + seed job)
  3. Post-deploy script: attach Lakebase resource, start app compute,
     grant SELECT on all tables to the app service principal
  4. databricks bundle run seed_data  (create DB + schema + synthetic rows)

make teardown  PROFILE={workspace_profile}
  1. databricks bundle destroy  (app + job + synced workspace files)
  2. databricks postgres delete-project {project} --purge
     (cascades branch, endpoint, database, all tables)
```

Both commands are safe to re-run. The Foundation Model serving endpoint is a shared workspace resource and is **not** created or destroyed by this lifecycle.

### 7.3 Local Development

```bash
# Backend
export DATABRICKS_PROFILE={your_profile}
uv venv && uv pip install -r requirements.txt
uvicorn app:app --reload --port 8000

# Frontend (Vite proxies /api → localhost:8000)
cd frontend && npm install && npm run dev
```

---

## 8. Prerequisites

| Requirement | Details |
|---|---|
| **Databricks workspace** | Serverless compute enabled; user or SP with `CAN_MANAGE` on Apps |
| **Lakebase** | Workspace must have the Lakebase (managed PostgreSQL) feature enabled |
| **Foundation Model API** | A Claude Sonnet (or equivalent) serving endpoint must exist in the workspace and be accessible to the app's service principal |
| **Databricks CLI** | v0.200+ with `databricks bundle` and `databricks postgres` sub-commands |
| **Python** | 3.11+ for local backend dev; `psycopg[binary,pool]>=3.2`, `fastapi`, `uvicorn`, `databricks-sdk`, `openai`, `pydantic` |
| **Node.js** | 18+ for frontend build (`npm run build` in `frontend/`) |
| **CLI profile** | A configured profile (or `DATABRICKS_HOST` + `DATABRICKS_TOKEN` env vars) pointing at the target workspace |

---

## 9. What Is and Is Not Present

### Present
- Full-stack Databricks App (FastAPI + React SPA)
- Lakebase (managed PostgreSQL) as the operational data store
- Foundation Model API integration for briefings and chat
- Persona-scoped data filtering across all API routes
- Idempotent setup/teardown via DABs + helper scripts
- Synthetic data generation (no external data dependencies)
- Parallel Unity Catalog Delta Lake schema (for SQL Warehouse access)

### Not Present (in current implementation)
- **Lakeflow / DLT pipelines** — data is synthetic and loaded directly; no streaming or batch ingestion pipeline
- **Vector Search** — no semantic search or RAG retrieval over RFQ history
- **MLflow** — no model training, experiment tracking, or registered models; the agent trace endpoint returns a static placeholder
- **Genie Spaces** — the UI model selector includes a "Genie Space" option but it routes to the same Foundation Model endpoint with a modified system prompt; no actual Genie Space is configured
- **Real market data** — all RFQ, trade, and security data is synthetically generated