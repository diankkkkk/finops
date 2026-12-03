# AWM Advisor Intelligence — Technical Overview

## Table of Contents

1. [Demo Summary](#1-demo-summary)
2. [Architecture Diagram](#2-architecture-diagram)
3. [Databricks Products Used](#3-databricks-products-used)
4. [Data Architecture — Medallion Layers](#4-data-architecture--medallion-layers)
5. [Application Components](#5-application-components)
6. [Data Flow](#6-data-flow)
7. [Key Screens and Their Data Sources](#7-key-screens-and-their-data-sources)
8. [Deployment Model](#8-deployment-model)
9. [Prerequisites](#9-prerequisites)
10. [What Is and Is Not Covered by the Asset Bundle](#10-what-is-and-is-not-covered-by-the-asset-bundle)

---

## 1. Demo Summary

**AWM Advisor Intelligence** is a production-grade Databricks App built for the Wealth and Asset Management (WAM) / Alternative Investments sub-industry. It demonstrates how a wealth advisor can replace five siloed morning systems with a single governed platform that unifies:

- **Structured portfolio data** — AUM, performance, IPS drift, holdings
- **Unstructured document intelligence** — SEC filings (10-K, 10-Q, 8-K), earnings call transcripts, CIMs, covenant compliance reports
- **AI-generated alerts** — proactive signals surfaced from both structured and unstructured sources
- **Agentic workflows** — a three-agent cascade (Research → Portfolio Construction → Client Personalization) that drafts client communications autonomously
- **Natural-language analytics** — embedded AI/BI Genie for ad-hoc SQL-free questions over the governed dataset

The fictional firm **Meridian Wealth Partners** is used for branding. All client names are synthetic; issuer/ticker names are public market reference data. No real customer data or PII appears anywhere in the demo.

---

## 2. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS WORKSPACE                                 │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    DATABRICKS APP (AppKit)                           │  │
│  │                                                                      │  │
│  │  ┌─────────────────────────┐   ┌──────────────────────────────────┐ │  │
│  │  │   React Frontend        │   │   Express/Node Backend           │ │  │
│  │  │   (Vite + TypeScript)   │   │   (AppKit server plugin)         │ │  │
│  │  │                         │   │                                  │ │  │
│  │  │  Pages:                 │   │  Routes:                         │ │  │
│  │  │  • Portfolio Dashboard  │   │  • /api/portfolio-chat  ─────────┼─┼──┼──► Model Serving
│  │  │  • Drift Analysis       │   │    (SSE streaming)               │ │  │    Endpoint (MAS)
│  │  │  • Document Intelligence│   │  • /api/files/*  ────────────────┼─┼──┼──► Unity Catalog
│  │  │  • Agent Orchestration  │   │    (Volume CRUD)                 │ │  │    Volumes
│  │  │  • Advisor Chat (Genie) │   │  • /api/lakebase/todos  ─────────┼─┼──┼──► Lakebase
│  │  │  • Tech Stack           │   │    (Postgres CRUD)               │ │  │    (Postgres)
│  │  │                         │   │                                  │ │  │
│  │  │  Always-on surfaces:    │   │  Server-side cache:              │ │  │
│  │  │  • Morning Briefing Bell│   │  • answerCache (Delta table)     │ │  │
│  │  │  • Portfolio Assistant  │   │  • warmCache (boot-time fill)    │ │  │
│  │  └────────────┬────────────┘   └──────────────────────────────────┘ │  │
│  │               │ useAnalyticsQuery()                                  │  │
│  └───────────────┼──────────────────────────────────────────────────────┘  │
│                  │ AppKit Analytics Plugin (SQL Warehouse)                  │
│                  ▼                                                          │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │              UNITY CATALOG  ({catalog}.{schema})                      │ │
│  │                                                                       │ │
│  │  Bronze Layer                Silver Layer          Gold Layer         │ │
│  │  ┌──────────────────┐       ┌──────────────┐      ┌───────────────┐  │ │
│  │  │ Historical prices│       │ Advisor daily│      │ gold_app_*    │  │ │
│  │  │ Company profiles │  ───► │ returns      │ ───► │ serving tables│  │ │
│  │  │ Financials       │       │ Company fund.│      │ (pre-joined,  │  │ │
│  │  │ ETF holdings     │       └──────────────┘      │  per-advisor) │  │ │
│  │  │ News / transcripts│                             └───────┬───────┘  │ │
│  │  │ SEC filing chunks│                                      │          │ │
│  │  │ BDC XBRL data    │                                      │          │ │
│  │  └──────────────────┘                                      │          │ │
│  │                                                             │          │ │
│  │  Vector Search Indexes ◄── (KA sub-agent reads these)      │          │ │
│  │  ┌──────────────────────────────────────────────────────┐  │          │ │
│  │  │ vs_signals  │ vs_sec_filings  │ vs_earnings_transcripts│  │          │ │
│  │  └──────────────────────────────────────────────────────┘  │          │ │
│  │                                                             │          │ │
│  │  Operational tables                                         │          │ │
│  │  ┌──────────────────────────────────────────────────────┐  │          │ │
│  │  │ app_morning_briefings │ app_client_communications     │  │          │ │
│  │  │ agent_answer_cache    │ gold_unified_signals          │  │          │ │
│  │  └──────────────────────────────────────────────────────┘  │          │ │
│  └─────────────────────────────────────────────────────────────┘          │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    AI / ML LAYER                                     │  │
│  │                                                                      │  │
│  │  Model Serving Endpoint (MAS)                                        │  │
│  │  ┌────────────────────────────────────────────────────────────────┐  │  │
│  │  │  Supervisor Agent (Agent Bricks)                               │  │  │
│  │  │  ┌──────────────────────────┐  ┌──────────────────────────┐   │  │  │
│  │  │  │ Knowledge Assistant (KA) │  │ Genie Space sub-agent    │   │  │  │
│  │  │  │ (RAG over Vector Search) │  │ (natural-language SQL)   │   │  │  │
│  │  │  └──────────────────────────┘  └──────────────────────────┘   │  │  │
│  │  └────────────────────────────────────────────────────────────────┘  │  │
│  │                                                                      │  │
│  │  AI/BI Genie Space ──────────────────────────────────────────────►  │  │
│  │  (embedded in Advisor Chat page; also used as MAS sub-agent)        │  │
│  │                                                                      │  │
│  │  MLflow Experiments (traces for every agent invocation)             │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │  Lakeflow Jobs (nightly pipeline: bronze ingest → silver → gold)    │  │
│  │  Lakebase (Postgres) — app-layer CRUD (audit tables, todo example)  │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Databricks Products Used

### 3.1 Databricks Apps (AppKit)
The entire application is deployed as a **Databricks App** using the `@databricks/appkit` and `@databricks/appkit-ui` SDKs. The app runtime is declared in `app.yaml` and managed by a Databricks Asset Bundle (`databricks.yml`). AppKit provides:

- **Analytics plugin** — executes parameterized SQL queries against a Serverless SQL Warehouse; results are consumed by the React frontend via the `useAnalyticsQuery()` hook
- **Files plugin** — read/write access to Unity Catalog Volumes for document storage and file browsing
- **Genie plugin** — embeds an AI/BI Genie space directly in the app for natural-language data queries
- **Lakebase plugin** — connects to a managed Postgres (Lakebase) instance for transactional CRUD (used for audit tables and a demo todo list)
- **Server plugin** — runs an Express/Node.js backend within the app container

The app declares explicit resource bindings for each plugin (SQL Warehouse, Volume, Genie Space, Model Serving endpoint, Lakebase branch/database), and the Databricks platform injects the corresponding credentials at runtime via environment variables.

### 3.2 Unity Catalog
All data lives in a single Unity Catalog schema (`{catalog}.{schema}`). Unity Catalog provides:

- **Governance** — every dashboard metric is traceable to its source table and calculation; the Tech Stack page deep-links directly to Unity Catalog lineage for any table
- **Volumes** — used by the Files plugin for document storage
- **Delta tables** — all bronze, silver, and gold tables are Delta format
- **Vector Search indexes** — three indexes (signals, SEC filings, earnings transcripts) stored as Unity Catalog objects and consumed by the Knowledge Assistant sub-agent

### 3.3 Serverless SQL Warehouse
A Serverless SQL Warehouse executes all dashboard queries. The warehouse ID is injected into the app at deploy time via the `sql-warehouse` resource binding. All 15+ SQL query files in `config/queries/` run against this warehouse via the AppKit Analytics plugin.

### 3.4 AI/BI Genie
A Genie Space is configured over the full portfolio schema (54 tables). It serves two roles:
1. **Embedded in the Advisor Chat page** — the full Genie UI is embedded directly in the app for natural-language SQL queries
2. **As a sub-agent of the Supervisor Agent** — the Genie Space is wired as a sub-agent to handle quantitative questions (IPS drift, AUM, P&L, fundamentals, BDC covenants)

### 3.5 Agent Bricks — Mosaic AI Supervisor Agent (MAS)
A **Supervisor Agent** (Agent Bricks) is deployed as a Model Serving endpoint. It routes incoming questions to two specialized sub-agents:

| Sub-agent | Type | Handles |
|---|---|---|
| Knowledge Assistant | RAG over Vector Search | Qualitative: management tone, filing disclosures, credit signals, news sentiment |
| Genie Space agent | Natural-language SQL | Quantitative: IPS drift, AUM, P&L, fundamentals, BDC covenants, beat/miss |

The MAS endpoint is consumed by the Express backend's `/api/portfolio-chat` route, which streams responses to the frontend as Server-Sent Events (SSE).

### 3.6 Agent Bricks — Knowledge Assistant (KA)
A **Knowledge Assistant** sub-agent performs semantic RAG over three Vector Search indexes:
- Signals index (AI-generated signals from news, filings, transcripts, BDC XBRL)
- SEC filings index (10-K, 10-Q, 8-K, 424B chunks, section-labeled)
- Earnings transcripts index (call transcript chunks by section)

### 3.7 Vector Search
Three Vector Search indexes are maintained in Unity Catalog. They are synced on a daily (signals) and monthly (filings, transcripts) cadence by the upstream data pipeline. The indexes are not directly queried by the app — they are consumed exclusively through the Knowledge Assistant sub-agent.

### 3.8 MLflow Experiments
MLflow traces are captured for every agent invocation, tool call, and LLM hop through the MAS endpoint. The Tech Stack page provides a direct deep-link to the MLflow experiment's usage/trace view.

### 3.9 Lakeflow Jobs
The upstream data pipeline (bronze ingestion → silver transformation → gold serving tables) runs as Lakeflow Jobs on a scheduled cadence:
- **Daily (Mon–Fri, 6:00 AM UTC):** prices, analyst ratings, indexes, news, unified signals, signals Vector Search index
- **Monthly (1st of month, 3:00 AM UTC):** company profiles, financials, ETF data, SEC filings, earnings transcripts, all three Vector Search index resyncs

The pipeline is managed in a separate data-engineering project and is not part of this application bundle. The app reads only the finished gold tables.

Additionally, two **bundle-managed jobs** (`awm_advisor_setup` and `awm_advisor_teardown`) run idempotent SQL scripts to seed or remove the demo data schema.

### 3.10 Lakebase (Postgres)
A managed Postgres instance (Lakebase) is used for transactional app-layer storage. The app creates its own schema and tables on startup. In the demo, this powers:
- A CRUD todo list (illustrative Lakebase capability demo)
- A pattern for future advisor approval/audit writes (the "Approve & Send" flow currently writes client-side only)

### 3.11 Databricks Asset Bundles (DABs)
The app is deployed and managed via a Databricks Asset Bundle (`databricks.yml`). The bundle defines:
- `dev` and `prod` deployment targets
- All resource bindings (SQL Warehouse, Volume, Genie Space, Model Serving endpoint, Lakebase)
- Two setup/teardown jobs for demo data seeding

---

## 4. Data Architecture — Medallion Layers

The data follows a standard medallion architecture within a single Unity Catalog schema.

### Bronze Layer — Raw Ingested Data
Raw data ingested from external sources, stored as Delta tables. Key bronze tables include:

| Category | Contents |
|---|---|
| Market data | Daily adjusted OHLCV prices, index returns (S&P 500, DJIA, NASDAQ, Russell 2000, VIX) |
| Company data | Profiles, analyst ratings, analyst estimates, price targets |
| Financials | Income statements, balance sheets, cash flows, financial ratios, key metrics, growth rates |
| ETF data | ETF metadata, constituent holdings, sector look-through weights |
| Text / documents | Stock news articles, earnings call transcripts (full + chunked), SEC filing chunks (10-K, 10-Q, 8-K, 424B), raw financial reports |
| BDC XBRL | Annual snapshots and time-series metrics for 16 Business Development Companies |

### Silver Layer — Cleaned and Joined
Pre-computed intermediate tables that join and clean bronze data:

| Table | Contents |
|---|---|
| Advisor daily returns | Pre-computed daily cumulative returns per advisor (250 trading days), anchored to a fixed start date |
| Company fundamentals | Cleaned and joined fundamentals (110 columns) — income, balance, ratios, estimates, analyst ratings, price targets |

### Gold Layer — Analytics-Ready Serving Tables
Pre-joined, pre-aggregated tables optimized for the app's dashboard queries. All gold tables are filtered at query time by `advisor_id` parameter. Key gold tables:

| Table | Powers |
|---|---|
| `gold_app_portfolio_summary` | Portfolio Intelligence KPI stat cards (AUM, performance, drift count, clients at risk) |
| `gold_app_asset_allocation` | Asset Allocation donut chart |
| `gold_app_performance_timeseries` | Performance vs Benchmark area chart (daily) |
| `gold_app_top_holdings` | Top Holdings table |
| `gold_app_concentration_risk` | Concentration Risk heatmap (asset class × risk profile) |
| `gold_app_holdings_list` | Document Intelligence holdings selector |
| `gold_app_company_fundamentals` | Document Intelligence KPI delta table |
| `gold_app_bdc_fundamentals_quarterly` | Document Intelligence BDC-specific quarterly metrics |
| `gold_app_management_tone` | Document Intelligence management tone stacked bars |
| `gold_app_documents` | Document Intelligence document list |
| `gold_app_alerts` | Active Alerts feed; Agent Orchestration signal selector |
| `gold_account_ips_drift` | Drift Analysis full account × asset class detail |
| `gold_unified_signals` | Full rationale text for alerts (joined by the alerts query to bypass truncation) |
| `gold_bdc_early_warnings` | BDC covenant stoplight scorecard |

### Operational / App Tables
Tables written by the AI pipeline and app layer:

| Table | Contents |
|---|---|
| `app_morning_briefings` | AI-generated morning briefing sections per advisor per day |
| `app_client_communications` | AI-drafted client emails per signal per affected client |
| `agent_answer_cache` | Server-side Delta table caching MAS responses for warm-start performance |

---

## 5. Application Components

### 5.1 Frontend (React + TypeScript)
Built with React 19, TypeScript, Vite, Tailwind CSS, and Radix/shadcn UI components via `@databricks/appkit-ui`. Key architectural patterns:

- **`useAnalyticsQuery(queryKey, params)`** — AppKit hook that executes a named SQL query (from `config/queries/`) against the SQL Warehouse and returns typed results. All 15+ dashboard widgets use this hook.
- **`AdvisorContext`** — React context that holds the selected advisor ID and exposes typed SQL parameters to all pages. Switching advisors re-runs all queries instantly.
- **`useMasChat`** — custom hook managing SSE streaming from the `/api/portfolio-chat` backend route, with a three-layer answer cache (prefab prompts → localStorage → live MAS call).
- **`useChatStore`** — global chat state (conversations, messages) persisted to `localStorage` with cross-tab sync.

### 5.2 Backend (Express/Node.js)
An Express server managed by the AppKit server plugin. Key routes:

| Route | Function |
|---|---|
| `/api/portfolio-chat` | Proxies requests to the MAS Model Serving endpoint as SSE; implements server-side answer caching with write-through to a Delta table |
| `/api/files/*` | Volume file operations (list, upload, download, delete, mkdir, preview) via the AppKit Files plugin |
| `/api/lakebase/todos` | CRUD operations against a Lakebase Postgres table (illustrative) |

### 5.3 SQL Query Layer
All dashboard SQL lives in `config/queries/` as named `.sql` files. Each file corresponds to a key in the `QueryRegistry` type (auto-generated by AppKit's `generate-types` command), ensuring end-to-end type safety from SQL result columns to React component props. Parameters are passed as typed SQL bind variables (e.g., `sql.string(advisorId)`).

### 5.4 Server-Side Answer Cache
The backend maintains a two-level cache for MAS responses:
1. **In-memory map** — populated at boot by hydrating from a Delta table; provides sub-millisecond cache hits
2. **Delta table write-through** — every new MAS response is asynchronously written to a Delta table in Unity Catalog, so the cache survives restarts and is shared across deployments

A warm-cache process runs at startup to pre-populate responses for all known prompt chips, ensuring the demo never waits for a live model call on the first click.

---

## 6. Data Flow

```
User Action (browser)
        │
        ▼
React Component
        │
        ├─── useAnalyticsQuery(queryKey, {advisor_id}) ──────────────────────►
        │         AppKit Analytics Plugin                                      │
        │         │                                                            │
        │         ▼                                                            │
        │    Serverless SQL Warehouse                                          │
        │         │                                                            │
        │         ▼                                                            │
        │    Unity Catalog gold_app_* tables ◄── (pre-computed by pipeline)   │
        │         │                                                            │
        │         └──────────────────────────────────────────────────────────►
        │                                                                      │
        │                                                                      ▼
        │                                                              Typed result rows
        │                                                              rendered in UI
        │
        ├─── Chat message (prompt chip or free text)
        │         │
        │         ▼
        │    /api/portfolio-chat (Express)
        │         │
        │         ├── Cache hit? ──► replay as SSE ──► browser
        │         │
        │         └── Cache miss?
        │                   │
        │                   ▼
        │              MAS Model Serving Endpoint
        │                   │
        │                   ├── Qualitative question?
        │                   │         ▼
        │                   │    Knowledge Assistant (KA)
        │                   │         ▼
        │                   │    Vector Search (vs_signals /
        │                   │    vs_sec_filings /
        │                   │    vs_earnings_transcripts)
        │                   │
        │                   ├── Quantitative question?
        │                   │         ▼
        │                   │    Genie Space sub-agent
        │                   │         ▼
        │                   │    SQL Warehouse → gold tables
        │                   │
        │                   └── SSE stream ──► browser
        │                             │
        │                             └── write-through ──► agent_answer_cache (Delta)
        │
        └─── Genie page embed
                  │
                  ▼
             AI/BI Genie Space (full embed via AppKit Genie plugin)
                  │
                  ▼
             SQL Warehouse → all 54 tables in {catalog}.{schema}
```

---

## 7. Key Screens and Their Data Sources

| Screen | Route | Primary Data Sources | Databricks Products |
|---|---|---|---|
| **Portfolio Intelligence** | `/` | `gold_app_portfolio_summary`, `gold_app_asset_allocation`, `gold_app_performance_timeseries`, `gold_app_top_holdings`, `gold_app_alerts`, `gold_account_ips_drift` | SQL Warehouse, Unity Catalog |
| **Drift Analysis** | `/drift` | `gold_account_ips_drift`, `gold_app_concentration_risk` | SQL Warehouse, Unity Catalog |
| **Document Intelligence** | `/documents` | `gold_app_holdings_list`, `gold_app_company_fundamentals`, `gold_app_bdc_fundamentals_quarterly`, `gold_app_management_tone`, `gold_app_documents`, `gold_app_alerts`, `gold_unified_signals` | SQL Warehouse, Unity Catalog |
| **Agent Orchestration** | `/agents` | `gold_app_alerts`, `app_client_communications`, `gold_account_ips_drift` | SQL Warehouse, Unity Catalog |
| **Advisor Chat** | `/genie` | Genie Space (natural-language SQL) + MAS endpoint (RAG + SQL) | AI/BI Genie, Agent Bricks, Vector Search, Model Serving |
| **Tech Stack** | `/tech-stack` | Static deep-links (env-configured) | Lakeflow Jobs, Agent Bricks, MLflow, Genie, Unity Catalog Lineage |
| **Morning Briefing Bell** | Sidebar (all pages) | `app_morning_briefings` | SQL Warehouse, Unity Catalog |
| **Portfolio Assistant** | Floating (all pages) | MAS endpoint via `/api/portfolio-chat` | Agent Bricks, Model Serving, Vector Search |

---

## 8. Deployment Model

The app is deployed via **Databricks Asset Bundles** with two targets:

| Target | Mode | Notes |
|---|---|---|
| `dev` | development | Default target; uses placeholder variable values that must be filled in |
| `prod` | production | Workspace root path scoped to current user; production resource IDs |

### Bundle-Managed Resources
- The Databricks App itself (source code, resource bindings, user API scopes)
- Two SQL jobs: `awm_advisor_setup` and `awm_advisor_teardown` (idempotent demo data seeding)

### Bundle Variables (must be set before deploy)
| Variable | Description |
|---|---|
| `sql_warehouse_id` | Serverless SQL Warehouse ID |
| `files_path` | Unity Catalog Volume path for file storage |
| `files_id` | Volume securable name for permission binding |
| `genie_space_id` | AI/BI Genie Space ID |
| `genie_space_name` | Genie Space display name |
| `serving_endpoint_name` | MAS Model Serving endpoint name |
| `postgres_branch` | Full Lakebase Postgres branch resource name |
| `postgres_database` | Full Lakebase Postgres database resource name |

### Deploy Commands
```bash
databricks bundle validate -t dev
databricks bundle deploy   -t dev
databricks bundle run app  -t dev
```

The workspace host is **not** hardcoded — it must be provided via `DATABRICKS_HOST` environment variable or a CLI profile (`-p <profile>`).

---

## 9. Prerequisites

### Workspace Requirements
- Databricks workspace with Unity Catalog enabled
- Privilege to `CREATE CATALOG` on the metastore (or a pre-created catalog with `CREATE SCHEMA` granted)
- A running **Serverless SQL Warehouse**
- Databricks Apps enabled in the workspace

### Manually Provisioned Components (not in the bundle)
The following must be created before deploying the bundle. See `MANUAL_DEPLOY.md` for step-by-step instructions.

| Component | Why Manual | Bundle Variable |
|---|---|---|
| **AI/BI Genie Space** | Genie spaces are not a DAB resource type | `genie_space_id`, `genie_space_name` |
| **MAS Supervisor Agent + serving endpoint** | Agent Bricks Supervisor Agents are created through Agent Bricks UI, not DABs | `serving_endpoint_name` |
| **Knowledge Assistant sub-agent + Vector Search indexes** | KA agents and Vector Search indexes are not DAB-deployable | (reached transitively via MAS) |
| **Upstream data pipeline** | Bronze/silver/gold tables and daily/monthly refresh jobs live in a separate data-engineering project | `sql_warehouse_id` (points at finished schema) |
| **Lakebase Postgres instance** | Lakebase project/branch/database provisioned separately | `postgres_branch`, `postgres_database` |

### Local Development Requirements
- Node.js v22+
- npm
- Databricks CLI (for bundle deployment)
- `DATABRICKS_HOST` set in `.env` (or a configured CLI profile)

### Build-Time Environment Variables (optional)
The Tech Stack page deep-links are populated from `VITE_*` environment variables set at build time. If left blank, the links render as inert (`#`) anchors. See `.env.example` for the full list.

---

## 10. What Is and Is Not Covered by the Asset Bundle

### Covered by `databricks bundle deploy`
- The Databricks App (all source code, resource bindings)
- Demo data setup job (`awm_advisor_setup`)
- Demo data teardown job (`awm_advisor_teardown`)

### Not Covered — Must Be Provisioned Manually
- AI/BI Genie Space
- Agent Bricks Supervisor Agent and its Model Serving endpoint
- Knowledge Assistant sub-agent
- Vector Search endpoint and indexes
- Upstream data pipeline (Lakeflow Jobs, bronze/silver/gold tables)
- Lakebase Postgres project, branch, and database
- Lakeview (AI/BI) dashboard (referenced by the Tech Stack page; deployable via DABs `resources.dashboards` if exported to JSON, but currently maintained manually)

### Provision Order
1. Provision all manually-created components (Genie Space, MAS endpoint, KA, Vector Search, pipeline, Lakebase)
2. Set all bundle variables in `databricks.yml` (or via `--var` / `DATABRICKS_BUNDLE_VAR_*`)
3. Set `DATABRICKS_HOST` (environment variable or CLI profile)
4. `databricks bundle validate -t dev`
5. `databricks bundle deploy -t dev`
6. `databricks bundle run awm_advisor_setup -t dev` (seed demo data)
7. `databricks bundle run app -t dev`