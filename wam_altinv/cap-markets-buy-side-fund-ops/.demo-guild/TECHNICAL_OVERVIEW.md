# Fund Operations Hub — Capital Markets Buy-Side Technical Overview

## 1. What This Demo Shows

The **Fund Operations Hub** is a full-stack Databricks App built for the CFO and Head of Fund Operations at a fictional multi-strategy alternative asset manager (~$85B AUM, 12 funds). It demonstrates how Databricks unifies the entire fund operations lifecycle — NAV calculation, custodian reconciliation, performance attribution, and audit-ready reporting — on a single governed platform, replacing the custodian feeds + Excel + middle-office patchwork that characterises the industry today.

The demo is structured around four scenes:

| Scene | Tab | What it shows |
|---|---|---|
| 1 | Morning View / Fund Operations | Real-time NAV by fund, daily change, break counts, reconciliation status, NAV lineage drill-down to source |
| 2 | Break Queue | AI-classified reconciliation breaks, one-click approval, straight-through auto-resolution, full audit trail |
| 3 | Performance Attribution | Allocation/selection/interaction decomposition vs benchmark, sector and security drill-down, AI narrative, Genie launch |
| 4 | Audit Pack | Month-end NAV packs with lineage summary, break-resolution log, four-eyes approval, governed distribution |

Additional tabs: **NAV Calculation** (point-in-time reconstruction), **Analytics** (native AI/BI charts + Genie/dashboard link-outs), **LP Reports** (capital accounts + AI quarterly investor letter with in-app editing and PDF export), **Unity Catalog** (in-app governed data browser), and **Data Lineage** (interactive source→Delta→view→NAV DAG).

---

## 2. Databricks Products Used

| Product | Role in this demo |
|---|---|
| **Databricks Apps** | Hosts the full-stack application (FastAPI backend + React SPA) as a managed, OAuth-authenticated web app |
| **Lakebase (PostgreSQL)** | Primary read/write store for the app; Delta tables are synced to Lakebase so the app queries PostgreSQL at low latency. Also stores the feedback table and session-level approval state |
| **Delta Lake / Unity Catalog** | Governed source of truth for all fund data (NAV, positions, breaks, attribution, LP accounts). Unity Catalog enforces access control, column-level lineage, and schema governance |
| **Lakeflow (Pipelines / Jobs)** | Two-task scheduled job: `gen` (regenerates the rolling data window) → `sync` (refreshes Lakebase from Delta). Ships paused; unpause to keep the demo current |
| **Databricks SQL Warehouse** | Automatic fallback query engine when Lakebase is unavailable; also used for governed Delta writes (break resolution, etc.) |
| **Foundation Model API (FMAPI)** | Single streaming endpoint for all AI features. Supports Anthropic (Claude), OpenAI (GPT), Google (Gemini), and open-source models (Llama, Qwen3, GPT-OSS). All AI features route through one shared streaming generator |
| **Genie (AI/BI)** | Natural-language analytics over the governed fund data. Launched from the Attribution and Analytics tabs via the Genie Conversation API |
| **AI/BI Dashboards (Lakeview)** | Governed dashboard created by a setup script; embedded link-out from the Analytics tab. Embed token minted via the three-step OAuth flow |
| **MLflow** | Referenced in the demo talk track for AI classification model versioning (break type prediction + confidence scores stored in `recon_breaks`) |
| **Databricks Asset Bundles (DABs)** | Infrastructure-as-code: declares the Unity Catalog schema, Lakebase instance, data-generation job, and Databricks App in `databricks.yml` |

---

## 3. Architecture

### 3.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        Databricks Workspace                             │
│                                                                         │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                    Databricks App (hosted)                       │   │
│  │                                                                  │   │
│  │   React SPA (TypeScript + Tailwind + Recharts + @xyflow/react)   │   │
│  │        ↕  REST / SSE  ↕                                          │   │
│  │   FastAPI Backend (Python 3.9)                                   │   │
│  │   ├── routes/fund_ops    (Scene 1 — NAV dashboard + lineage)     │   │
│  │   ├── routes/breaks      (Scene 2 — break queue + resolution)    │   │
│  │   ├── routes/attribution (Scene 3 — attribution + lineage)       │   │
│  │   ├── routes/nav_pack    (Scene 4 — audit pack + approval)       │   │
│  │   ├── routes/ai          (FMAPI streaming narratives)            │   │
│  │   ├── routes/genie       (Genie Conversation API proxy)          │   │
│  │   ├── routes/analytics   (native chart datasets + embed token)   │   │
│  │   ├── routes/catalog     (in-app UC browser + lineage DAG)       │   │
│  │   ├── routes/lp          (LP capital accounts + investor letter) │   │
│  │   ├── routes/feedback    (thumbs + comment → Lakebase)           │   │
│  │   └── routes/config      (workspace URLs, IDs, current user)     │   │
│  │                                                                  │   │
│  │   Query layer:                                                   │   │
│  │   ├── lakebase_client.py  (asyncpg pool, OAuth token refresh)    │   │
│  │   └── sql_client.py       (Statement Execution API fallback)     │   │
│  └──────────────────────────────────────────────────────────────────┘   │
│            │                          │                    │            │
│            ▼                          ▼                    ▼            │
│   ┌─────────────────┐    ┌────────────────────┐  ┌──────────────────┐  │
│   │    Lakebase     │    │  SQL Warehouse     │  │  Foundation      │  │
│   │  (PostgreSQL)   │    │  (fallback + DDL   │  │  Model API       │  │
│   │  Primary read/  │    │   writes)          │  │  (Claude / GPT / │  │
│   │  write store    │    │                    │  │   Gemini / OSS)  │  │
│   └────────┬────────┘    └────────┬───────────┘  └──────────────────┘  │
│            │  sync                │ governed                            │
│            │  (job: sync task)    │ source of truth                     │
│            ▼                      ▼                                     │
│   ┌──────────────────────────────────────────────────────────────────┐  │
│   │              Unity Catalog — {catalog}.{schema}                  │  │
│   │                                                                  │  │
│   │  Delta Tables (Bronze→Silver→Gold medallion)                     │  │
│   │  Reference: funds, custodians, accounting_systems,               │  │
│   │             pricing_sources, benchmarks, securities              │  │
│   │  NAV:       nav_daily, nav_components, positions                 │  │
│   │  Recon:     recon_breaks                                         │  │
│   │  Attrib:    performance_attribution, security_attribution,       │  │
│   │             fund_returns                                         │  │
│   │  Reporting: nav_pack, nav_pack_approvals                         │  │
│   │  LP:        lp_investors, lp_commitments                         │  │
│   │  Views:     vw_fund_ops_summary, vw_break_queue,                 │  │
│   │             vw_nav_lineage, vw_attribution_summary,              │  │
│   │             vw_nav_trend, vw_lp_positions                        │  │
│   └──────────────────────────────────────────────────────────────────┘  │
│            ▲                                                             │
│            │  gen task (daily rolling window)                           │
│   ┌────────┴─────────────────────────────────────────────────────────┐  │
│   │  Lakeflow Job  (gen → sync, daily schedule, ships paused)        │  │
│   │  gen:  PySpark notebook — regenerates trailing window of         │  │
│   │        synthetic fund data anchored to latest business day       │  │
│   │  sync: Python notebook — mirrors Delta tables/views to Lakebase  │  │
│   └──────────────────────────────────────────────────────────────────┘  │
│                                                                         │
│   ┌──────────────────────┐   ┌──────────────────────────────────────┐   │
│   │  Genie Space         │   │  AI/BI Dashboard (Lakeview)          │   │
│   │  (NL analytics over  │   │  (governed charts; link-out from     │   │
│   │   governed tables)   │   │   Analytics tab)                     │   │
│   └──────────────────────┘   └──────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Data Flow — Medallion Pattern

The demo uses a logical medallion architecture within a single Unity Catalog schema:

```
External Sources (simulated)
  Custodian feeds (State Street, BNY Mellon, Northern Trust, Citco)
  Pricing vendors (Bloomberg BVAL, ICE, Markit, Reuters)
  Fund accounting systems (Geneva, SimCorp, Charles River)
        │
        │  Lakeflow job — gen task (PySpark notebook)
        ▼
BRONZE — raw ingested records
  nav_components  (raw component values tagged to source system + timestamp)
  positions       (raw holdings with internal + custodian prices)
  recon_breaks    (raw exceptions with AI predicted_type + confidence)
        │
        │  PySpark transformations within the gen notebook
        ▼
SILVER — cleansed, enriched, joined
  nav_daily       (internal vs custodian NAV, diff bps, recon status)
  performance_attribution  (sector-level alloc/selection/interaction)
  security_attribution     (security-level selection effects)
  fund_returns    (monthly portfolio vs benchmark returns)
  nav_pack / nav_pack_approvals  (month-end audit artefacts)
  lp_investors / lp_commitments  (LP capital accounts)
        │
        │  SQL views (created by gen notebook)
        ▼
GOLD — governed, query-ready views
  vw_fund_ops_summary   (latest NAV + break counts per fund)
  vw_break_queue        (breaks enriched with fund + custodian names)
  vw_nav_lineage        (components joined to source-system names)
  vw_attribution_summary (attribution aggregated by fund/strategy/PM)
  vw_nav_trend          (daily NAV series per fund)
  vw_lp_positions       (LP capital accounts per fund)
        │
        │  Lakeflow job — sync task (mirrors to Lakebase)
        ▼
Lakebase (PostgreSQL)
  Same tables + views replicated for low-latency app queries
  + feedback table (app-owned, not synced from Delta)
```

### 3.3 Request Flow (App Runtime)

```
Browser
  │  HTTPS (Databricks Apps OAuth proxy)
  ▼
FastAPI (app.py)
  RequestContextMiddleware  →  sets _query_engine + _ai_model context vars
  from X-Query-Engine / X-AI-Model request headers
  │
  ├── GET /api/fund-ops/dashboard
  │     run_query() → lakebase_client (asyncpg) → Lakebase PostgreSQL
  │                   [fallback] → sql_client → SQL Warehouse
  │
  ├── POST /api/breaks/resolve
  │     in-memory approval set (session)
  │     + execute_write() → Lakebase
  │     + execute_sql() → Delta table (SQL Warehouse)
  │
  ├── POST /api/attribution/narrative  (SSE stream)
  │     stream_llm_chat() → FMAPI serving endpoint
  │     (model selected via X-AI-Model header)
  │
  ├── POST /api/genie/start-conversation
  │     genie_client → Genie Conversation API → poll → return result
  │
  └── GET /api/dashboard/embed-token
        3-step OAuth flow → Lakeview embed token
```

---

## 4. Component Descriptions

### 4.1 Frontend (React SPA)

Built with React 18 + TypeScript + Tailwind CSS + Recharts + `@xyflow/react`. Served as a static SPA from the FastAPI app.

Key UI components and what they demonstrate:

| Component | Databricks capability demonstrated |
|---|---|
| **FundOpsDashboard** | Real-time NAV grid, clickable KPI cards (each opens a detail overlay with an embedded assistant), Morning Brief overlay with streamed AI summary |
| **BreakQueue** | AI classification + confidence scores, one-click approval, straight-through resolution (STP) rows, audit trail, break trend chart |
| **Attribution** | Allocation/selection/interaction decomposition, sector drill-down to security level, AI narrative (streamed), Genie link-out |
| **NavCalculation** | Point-in-time NAV reconstruction (date picker → governed history), component waterfall, AI explanation, custodian comparison |
| **NavPack** | Month-end pack with lineage summary, break-resolution log, four-eyes approval, distribution confirmation |
| **Analytics** | Native Recharts rendering of governed AI/BI datasets; "Open in Databricks" and "Ask Genie" link-outs |
| **LPReports** | LP capital accounts, streamed AI quarterly investor letter, in-app Markdown editing, PDF export on company letterhead |
| **CatalogBrowser** | In-app Unity Catalog browser: tables, views, column metadata, row previews |
| **DataLineage** | Interactive `@xyflow/react` DAG: source systems → Lakeflow → Delta tables → governed views → displayed NAV |
| **CockpitChatBar** | Multi-turn floating assistant grounded in live fund operations data |
| **MorningBrief** | Tight executive overlay: critical KPIs + streamed AI summary of what needs action |

The AI model selector (top bar) lets the presenter switch between Anthropic, OpenAI, Google, and open-source Foundation Model API endpoints. The selection is propagated via the `X-AI-Model` request header; the backend's `RequestContextMiddleware` sets a per-request context variable so every AI feature uses the selected model without any per-route changes.

### 4.2 Backend (FastAPI)

Python 3.9, targeting the Databricks Apps runtime. Key patterns:

- **Dual query engine**: `run_query()` in `_shared.py` tries Lakebase first (asyncpg connection pool with OAuth token auto-refresh every 45 minutes), falls back to the SQL Warehouse Statement Execution API automatically. No user-facing toggle.
- **SSE streaming**: All AI endpoints return `StreamingResponse` with `text/event-stream`. A single `_stream_from_fmapi()` generator handles all models, including reasoning-model payloads (GPT-OSS) where the chain-of-thought is filtered and only the answer text is streamed.
- **In-memory session state**: Break approvals and NAV pack approvals are tracked in Python sets for the demo session, with best-effort persistence to both Lakebase and the governed Delta table.
- **Server-side cache**: A lightweight TTL cache (5-minute default, 200-entry max) avoids redundant Lakebase queries on repeated tab visits or multi-tab sessions.
- **Catalog warm-up**: On startup, the app pre-fetches Unity Catalog metadata in the background so the first visit to the Catalog/Lineage tabs is instant.

### 4.3 Data Generation and Sync

A **Databricks Asset Bundles job** with two tasks:

1. **gen** — A PySpark notebook that generates a complete synthetic fund operations dataset (14 tables + 5 views) anchored to the latest business day. Seeded and idempotent; re-running produces a consistent dataset. The `LATEST_DATE` environment variable pins the window for reproducible demos.
2. **sync** — A Python notebook that mirrors the Unity Catalog Delta tables and views to the Lakebase PostgreSQL database. Runs headless; can also be invoked locally via the Databricks CLI.

The job ships with a daily schedule (paused). Unpausing it keeps the demo current: each run advances the rolling window so a new business day appears.

### 4.4 Post-Deploy Automation

A master post-deploy script orchestrates six steps after `bundle deploy`:

1. Creates the Lakebase PostgreSQL database and application user; adds the Lakebase resource to the app
2. Syncs Unity Catalog tables → Lakebase
3. Creates the Lakeview dashboard (idempotent)
4. Creates the Genie space (idempotent)
5. Grants Unity Catalog and Lakebase permissions to the app service principal; enables dashboard embedding
6. Generates `app.yml` with correct resource IDs, uploads the built frontend, redeploys the app

### 4.5 Governance Features

- **Unity Catalog lineage**: Every NAV component is tagged to its source system and timestamp. The Data Lineage tab renders this as an interactive DAG inside the app; the "Open in Databricks" button links to the Unity Catalog lineage explorer.
- **Point-in-time NAV reconstruction**: The NAV Calculation tab supports an "as of" date picker. Because history is stored as governed Delta data (not relying on Delta file time-travel, which VACUUM prunes), the reconstruction is durable — the pattern that satisfies SEC Rule 17a-4 / FINRA recordkeeping requirements.
- **Four-eyes approval**: NAV packs require CFO sign-off before distribution. The approval is recorded in `nav_pack_approvals` with role, name, timestamp, and comment.
- **Audit trail**: Every break resolution writes an audit trail string to `recon_breaks`. The break detail panel surfaces this trail alongside the data lineage steps.
- **Feedback loop**: A thumbs-up/down + comment widget writes to a Lakebase `feedback` table (created idempotently on app startup). The table is excluded from the Delta sync so it persists across data refreshes.

---

## 5. Infrastructure as Code (Databricks Asset Bundles)

`databricks.yml` declares:

| Resource | Type | Purpose |
|---|---|---|
| `{schema}` | UC Schema | Demo data estate |
| `generate_data` | Job | Two-task gen→sync pipeline with daily schedule |
| `{app_name}` | Databricks App | Full-stack fund operations portal |

The Lakebase instance is intentionally **not** declared in the bundle (to support both fresh-instance and existing-instance deployments without hitting account-level instance quotas). It is created or reused by the post-deploy script.

Variables: `catalog_name`, `schema_name`, `warehouse_id`, `app_name`, `lakebase_instance_name`, `lakebase_database`.

---

## 6. Prerequisites

| Requirement | Notes |
|---|---|
| Databricks workspace | FEVM serverless recommended; requires Apps, Lakebase, Unity Catalog |
| Databricks CLI 0.259+ | `brew install databricks` or the official install script |
| Authenticated CLI profile | `databricks auth login --host <workspace-url> --profile <name>` |
| Node.js 18+ and npm | Frontend build |
| Python 3.9+ | `pip install "databricks-sdk>=0.36.0" asyncpg` |
| SQL Warehouse | Any running warehouse; ID obtained via `databricks api get /api/2.0/sql/warehouses` |
| Unity Catalog | A catalog the deploying user has `CREATE SCHEMA` on |

**Important runtime constraint**: The app backend targets Python 3.9 on the Databricks Apps runtime. Use `Optional[X]` syntax, not `X | None` (Python 3.10+). Do not add type hints or reformat the Python source.

---

## 7. Setup and Teardown

### One-command setup
```bash
python3 scripts/setup.py --profile <profile> \
  --catalog <catalog> \
  --warehouse-id <warehouse_id> \
  --lakebase-instance <unique-instance-name>
```

### Manual four-step deployment
```bash
# 1. Build frontend
cd app/frontend && npm install && npm run build && cd ../..

# 2. Deploy infrastructure (UC schema, Lakebase, job, app)
databricks bundle deploy -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=<unique-instance-name>"

# 3. Generate data (14 tables + 5 views)
databricks bundle run generate_data -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=<unique-instance-name>"

# 4. Post-deploy (Lakebase sync, dashboard, Genie, permissions, app.yml, redeploy)
export CATALOG_NAME="<catalog>"
export WAREHOUSE_ID="<warehouse_id>"
export LAKEBASE_INSTANCE_NAME="<unique-instance-name>"
export LAKEBASE_DATABASE="fund_ops_app"
export APP_NAME="<app-name>"
python3 scripts/post_deploy.py --profile <profile>
```

### Teardown
```bash
python3 scripts/teardown.py --profile <profile> --yes
# Add --delete-instance to also drop the Lakebase instance
```

The setup/teardown cycle is idempotent: `setup → teardown → setup` on a clean workspace ends in a working state with no orphaned resources.

---

## 8. Key Architectural Decisions and Patterns

| Decision | Rationale |
|---|---|
| **Lakebase as primary, SQL Warehouse as fallback** | Lakebase (PostgreSQL) gives sub-second query latency for the app's read-heavy workload. The SQL Warehouse fallback ensures the demo works even if Lakebase is unavailable or permissions are not yet propagated |
| **Single FMAPI streaming generator** | All AI features (narratives, morning brief, break explanations, investor letters, NAV explanations) route through one `_stream_from_fmapi()` function. Model selection via request header means any model works everywhere without per-route changes |
| **Governed history over Delta time-travel** | Point-in-time NAV reconstruction stores history as explicit rows in Delta tables rather than relying on Delta file time-travel (which VACUUM prunes after ~7 days). This is the durable pattern for SEC 17a-4 / FINRA recordkeeping |
| **In-memory session state for approvals** | The app service principal has SELECT-only access to the governed tables. Break and NAV pack approvals are tracked in Python sets for the session, with best-effort persistence to Lakebase and Delta. This keeps the demo interactive without requiring MODIFY grants on production-pattern tables |
| **`app.yml` and `frontend/dist/` gitignored** | Both are generated at deploy time by the post-deploy script (which injects workspace-specific IDs). This prevents stale config from being committed and ensures each deployment is self-consistent |
| **Catalog metadata warmed on startup** | The app pre-fetches Unity Catalog table/view metadata in the background during startup so the first visit to the Catalog and Lineage tabs is instant |

---

## 9. What Is Not Present in This Demo

- **Vector Search / RAG**: Not used. All AI features are grounded in structured data passed as context in the system prompt, not retrieved from a vector index.
- **MLflow experiment tracking UI**: The demo references MLflow for break classification model versioning in the talk track, but the MLflow UI is not embedded or linked from the app. The `predicted_type` and `confidence` columns in `recon_breaks` represent the output of a classification model; the model itself is not deployed or tracked within the demo.
- **Delta Sharing**: Referenced in the demo talk track as the distribution mechanism for approved NAV packs (to fund administrator, auditor data room, board). The approval workflow is implemented; the actual Delta Sharing distribution is illustrative in the demo context.
- **Real custodian/pricing feeds**: All source data is synthetic, generated by a seeded PySpark notebook. The source system names (Bloomberg, State Street, Geneva, etc.) are illustrative examples.