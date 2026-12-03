# AI Spend Intelligence — Technical Overview

## Purpose

AI Spend Intelligence is a **Databricks App** that turns raw AI/LLM consumption data into a governed, CFO-grade spend cockpit for financial-services organisations. It surfaces AI as a real operating-expense line, enforces spend controls against budgets, charges cost centres back to lines of business, and ties spend to provider risk and workforce leverage — all backed by governed Unity Catalog tables and an embedded Genie space for natural-language questions.

The demo targets four personas simultaneously: **CFO / Office of the CFO**, **Chief AI Officer**, **Head of AI FinOps & Governance**, and **LOB Leader** (e.g. Head of Retail Banking). Each persona sees a reframed view of the same governed data model.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS WORKSPACE                                 │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    DATABRICKS APP (FEVM Serverless)                  │  │
│  │                                                                      │  │
│  │  ┌─────────────────────────┐   ┌──────────────────────────────────┐ │  │
│  │  │  React 18 + Vite + TS   │   │  Flask Backend (Python)          │ │  │
│  │  │  Tailwind + Recharts    │   │                                  │ │  │
│  │  │  SWR data fetching      │◄──│  GET  /api/dashboard             │ │  │
│  │  │  Client-side filter     │   │  POST /api/genie/ask             │ │  │
│  │  │  recompute (no refetch) │   │  POST /api/genie/stream (SSE)    │ │  │
│  │  │  Persona selector       │   │  POST /api/generate-email        │ │  │
│  │  │  Genie SSE drawer       │   │                                  │ │  │
│  │  │  Email modal (Claude)   │   │  ┌──────────────┐  ┌──────────┐ │ │  │
│  │  └─────────────────────────┘   │  │ Real Backend │  │  Mock    │ │ │  │
│  │                                │  │ (UC + live   │  │ Backend  │ │ │  │
│  │                                │  │  overlay)    │  │(fallback)│ │ │  │
│  │                                │  └──────┬───────┘  └──────────┘ │ │  │
│  │                                │         │                        │ │  │
│  └────────────────────────────────┼─────────┼────────────────────────┘ │  │
│                                   │         │                           │  │
│  ┌────────────────────────────────▼─────────▼────────────────────────┐ │  │
│  │              SERVERLESS SQL WAREHOUSE                              │ │  │
│  └────────────────────────────────┬──────────────────────────────────┘ │  │
│                                   │  Statement Execution API            │  │
│  ┌────────────────────────────────▼──────────────────────────────────┐ │  │
│  │              UNITY CATALOG  ({catalog}.{schema})                  │ │  │
│  │                                                                    │ │  │
│  │  BRONZE / SEED LAYER (synthetic typed tables)                     │ │  │
│  │  ┌──────────────────┐  ┌──────────────────┐  ┌─────────────────┐ │ │  │
│  │  │ ai_spend_by_entity│  │ group_opex        │  │ group_revenue   │ │ │  │
│  │  │ ai_spend_trend   │  │ model_provider_mix│  │ platform_surface│ │ │  │
│  │  │ lob_financials   │  │ cost_center_alloc │  │ provider_risk   │ │ │  │
│  │  │ headcount_by_entity│ │ dashboard_sections│  │                 │ │ │  │
│  │  └──────────────────┘  └──────────────────┘  └─────────────────┘ │ │  │
│  │                                                                    │ │  │
│  │  SILVER / LIVE VIEWS (over system tables)                         │ │  │
│  │  ┌──────────────────┐  ┌──────────────────┐  ┌─────────────────┐ │ │  │
│  │  │ v_provider_mix   │  │ v_surface_mix     │  │ v_model_roster  │ │ │  │
│  │  │ (system.ai_gateway│  │ (system.billing   │  │ v_telemetry     │ │ │  │
│  │  │  .external_model │  │  .usage)          │  │ (system.serving │ │ │  │
│  │  │  _spend)         │  │                   │  │  .endpoint_usage│ │ │  │
│  │  └──────────────────┘  └──────────────────┘  └─────────────────┘ │ │  │
│  │                                                                    │ │  │
│  │  GOLD / PAYLOAD (assembled JSON)                                  │ │  │
│  │  ┌──────────────────────────────────────────────────────────────┐ │ │  │
│  │  │ dashboard_sections  (one JSON row per UI section)            │ │ │  │
│  │  └──────────────────────────────────────────────────────────────┘ │ │  │
│  └────────────────────────────────────────────────────────────────────┘ │  │
│                                                                           │  │
│  ┌──────────────────────────────────────────────────────────────────────┐ │  │
│  │  GENIE SPACE  ("AI Spend Intelligence")                              │ │  │
│  │  Trusted queries over {catalog}.{schema} tables                      │ │  │
│  │  Queried via Genie Conversation API (SSE streaming to the app)       │ │  │
│  └──────────────────────────────────────────────────────────────────────┘ │  │
│                                                                           │  │
│  ┌──────────────────────────────────────────────────────────────────────┐ │  │
│  │  MODEL SERVING  (Foundation Model / AI Gateway)                      │ │  │
│  │  Claude (Anthropic) via workspace endpoint — email draft generation  │ │  │
│  └──────────────────────────────────────────────────────────────────────┘ │  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Databricks Products Used

| Product | Role in this demo |
|---|---|
| **Databricks Apps** (FEVM Serverless) | Hosts the full-stack application (Flask + React). Deployed and managed via Databricks Asset Bundle. |
| **Unity Catalog** | Governs all spend tables, views, and the JSON payload table. Schema is declaratively managed by the bundle. |
| **Serverless SQL Warehouse** | Executes all queries from the app backend (Statement Execution API) and from the Genie space. |
| **Genie / AI-BI** | "AI Spend Intelligence" Genie space provisioned over the governed tables. Queried via the Genie Conversation API with SSE streaming; embedded in the app as a chat drawer. |
| **AI Gateway** (`system.ai_gateway.external_model_spend`) | Live system table providing real provider mix and model roster data for the live overlay. |
| **Model Serving** | Foundation model endpoint (Claude via Anthropic) used for AI-drafted action emails ("Nudge owner"). Also provides `system.serving.endpoint_usage` telemetry. |
| **System Tables** (`system.billing.usage`, `system.serving.endpoint_usage`, `system.ai_gateway.external_model_spend`) | Live data sources for provider mix, platform surface mix, and gateway telemetry overlaid on synthetic totals. |
| **Databricks Asset Bundle (DABs)** | Declarative deployment of the app, UC schema, and setup/teardown jobs. |
| **MLflow** | Not directly surfaced in the current build; the workspace AI Gateway endpoint (used for email generation) is accessed via the SDK's serving endpoint query API. |

> **Note:** Vector Search and MLflow experiment tracking are not present in this demo. The feedback document (`FEEDBACK_2026-09-03.md`) proposes a future "Genie One / Databricks One" integration as the executive consumption layer, but this is not yet implemented in the repo.

---

## Data Flow and Medallion Architecture

### Data Strategy: Hybrid (Synthetic Totals + Live Mix Overlay)

Real external-model spend in a typical demo workspace is minimal and carries no banking line-of-business attribution. The demo therefore uses **synthetic but realistic totals** for all dollar figures and LOB attribution, while overlaying **live proportions** from system tables for provider mix, surface mix, and telemetry. If any live query returns fewer than 3 rows, the synthetic mix is used as a fallback — the app always renders.

### Bronze Layer — Synthetic Typed Tables

Seeded by an idempotent setup script into `{catalog}.{schema}`:

| Table | Grain | Content |
|---|---|---|
| `ai_spend_by_entity` | LOB / cost centre | Monthly AI spend ($K), budget, MoM growth, frontier %, attribution method |
| `group_opex` | Category × month | Group opex by category ($M), AI Platform flagged |
| `ai_spend_trend` | Month | Total group AI spend ($K/month) |
| `group_revenue` | Month | Group revenue ($M/month) |
| `model_provider_mix` | Provider | Frontier/open-weight tier, share, colour |
| `platform_surface_mix` | Surface | AI Gateway / AI Functions / Vector Search / Genie / Agents & MCP share |
| `provider_concentration_risk` | Initiative | Single-provider dependency %, business exposure |
| `cost_center_allocation` | Cost centre → LOB | Chargeback shares across 5 LOBs, allocation basis |
| `lob_financials` | LOB | Revenue, opex, run-the-bank share |
| `headcount_by_entity` | LOB / cost centre | Headcount budget/forecast/actual (FTE), fully-loaded cost/FTE, people cost/month, AI spend/month |
| `dashboard_sections` | Section key | Pre-assembled JSON payload (one row per UI section) |

The taxonomy covers 5 revenue-earning LOBs (Retail Banking, Commercial Banking, Institutional Banking, Payments, P&C/Life Insurance) and 6 cost centres (Claims, Finance, Operations, Technology, HR, Others).

### Silver Layer — Live Views over System Tables

Four views are created in `{catalog}.{schema}` that query Databricks system tables at runtime:

| View | Source system table | Purpose |
|---|---|---|
| `v_provider_mix` | `system.ai_gateway.external_model_spend` | Real provider share by spend units |
| `v_model_roster` | `system.ai_gateway.external_model_spend` | Models in use with call counts |
| `v_surface_mix` | `system.billing.usage` (last 30 days) | DBU share by billing product, mapped to AI platform surfaces |
| `v_telemetry` | `system.serving.endpoint_usage` (last 3 days) | Request count, active endpoints, days |

### Gold Layer — Assembled Dashboard Payload

The `dashboard_sections` Delta table holds one JSON row per UI section. The real backend reads this table and overlays live provider/surface proportions from the silver views. The mock backend computes the identical payload in-process from the canonical Python data model, with no warehouse dependency.

### Live Overlay Logic

The real backend runs the four live view queries concurrently (threaded). Results are used to reshape the provider and surface mix shares within the pre-assembled payload. Any live query that fails or returns sparse data falls back to the synthetic mix. The assembled payload is cached in-process for 5 minutes to keep the UI snappy.

---

## Application Components

### Backend (Flask + `databricks-sdk`)

- **Flask entrypoint**: Serves the React SPA and exposes four API routes.
- **`GET /api/dashboard`**: Returns the full dashboard payload (governed sections + live overlay, or synthetic fallback).
- **`POST /api/genie/ask`**: Synchronous Genie Conversation API call; returns reply text, SQL, query results, and suggested follow-up questions.
- **`POST /api/genie/stream`**: SSE endpoint that wraps the Genie call and streams events: `status → tool_start → sql → tool_result → token(s) → suggested_questions → done`. Enables token-by-token rendering in the UI.
- **`POST /api/generate-email`**: Calls a Claude foundation model endpoint via the workspace AI Gateway to draft action emails (e.g. "Nudge owner" for a budget overrun). Supports tone selection and AI rewrite.
- **Real backend**: Reads `dashboard_sections` from Unity Catalog via the Statement Execution API, overlays live views, caches the result, and warms the cache in a background thread on startup.
- **Mock backend**: Computes the identical payload from the in-process Python data model. Used locally without Databricks auth and as a graceful fallback if Unity Catalog is unreachable.
- **Genie service**: Wraps the Genie Conversation API. Supports both app service-principal identity and user-token passthrough (`X-Forwarded-Access-Token`). Handles scope errors, failed-message recovery, attachment parsing, and suggested-question extraction.
- **LLM helper**: Calls a Claude model endpoint via the SDK's serving endpoint query API for email generation.

### Frontend (React 18 + Vite + TypeScript)

Built with Vite and compiled into Flask's `static/` and `templates/` directories by a build script.

**Key libraries:** React 18, Vite, TypeScript, Tailwind CSS, Recharts (charts), SWR (data fetching), lucide-react (icons).

**UI sections (9):**

| Section | Data source | Key interactions |
|---|---|---|
| Executive Summary | KPI tiles + persona-scoped insights | Clickable insight cards → Genie drawer; persona-aware KPI ordering |
| AI as % of Opex | `group_opex`, `ai_spend_trend`, `group_revenue` | Stacked bar + area chart; hook bar to next section |
| Model Providers / Cockpit | `model_provider_mix`, `platform_surface_mix`, `ai_spend_by_entity` | Toggle: by provider / by surface; live telemetry panel |
| Genie on the Cockpit | Genie space | Seed question chips → SSE streaming drawer |
| Spend Controls | `ai_spend_by_entity` | Budget utilisation bars; "Nudge owner" → Claude email modal |
| Reallocation | `cost_center_allocation`, `ai_spend_by_entity` | Stacked bar (direct + allocated); chargeback table |
| Value Lens | `lob_financials`, reallocation output | Run-the-bank vs change-the-bank 2×2; scatter plot |
| Workforce Leverage | `headcount_by_entity` | AI spend vs headcount/people cost trend; per-entity table |
| Provider Risk | `provider_concentration_risk` | Concentration % table; "Set fallbacks" → Claude email modal |

**Client-side filter recompute:** The header filter bar (Region, Legal Entity, LOB/Cost Centre, Workspace, Model Provider) recomputes every KPI, chart, and table entirely client-side using per-entity weight vectors returned in the payload. Ratios are re-derived, not averaged. No refetch is triggered.

**Persona selector:** Four personas (CFO, Chief AI Officer, Head of AI FinOps, LOB Leader) reframe Key Insights, KPI ordering/emphasis, and Genie starter chips. Persisted via cookie and `sessionStorage`.

**Genie drawer:** SSE streaming with step-by-step thought process, SQL disclosure, query result table, token-by-token answer rendering, and suggested follow-up questions. Stale-guard via monotonic request ID and `AbortController`.

**Email modal:** Claude-drafted action emails with tone selector (professional / friendly / urgent / concise) and AI rewrite. Calls `/api/generate-email`.

**Theme toggle:** Light/dark mode with `localStorage` persistence and no flash on load.

---

## Deployment

### Databricks Asset Bundle

All deployable components are defined in the bundle:

| Resource | Bundle file | What it creates |
|---|---|---|
| Databricks App | `resources/app.yml` | The app, bound to the SQL warehouse |
| Unity Catalog schema | `resources/schema.yml` | `{catalog}.{schema}` (declarative; dropped on `bundle destroy`) |
| Setup job | `resources/jobs.yml` | Serverless job: runs the seed script |
| Teardown job | `resources/jobs.yml` | Serverless job: drops all objects |

**Deployment sequence:**

```bash
# 1. Build the React frontend into Flask's static/ and templates/
cd app && bash build_frontend.sh && cd ..

# 2. Validate and deploy the bundle (app + schema + jobs)
databricks bundle validate -t dev
databricks bundle deploy   -t dev

# 3. Seed synthetic data and live views
databricks bundle run setup -t dev

# 4. Provision the Genie space (not DAB-deployable; idempotent script)
#    Set env vars first: DATABRICKS_WAREHOUSE_ID, DATABRICKS_CATALOG, DATABRICKS_SCHEMA
python app/setup/genie_space.py
# Copy the printed GENIE_SPACE_ID into app/app.yaml
```

**Bundle variables** (override per target or on the CLI):

| Variable | Purpose |
|---|---|
| `app_name` | Databricks App name |
| `warehouse_id` | SQL warehouse ID |
| `catalog` | Unity Catalog catalog name |
| `schema` | Unity Catalog schema name |

### Components Not Managed by the Bundle

| Component | Reason | How to provision |
|---|---|---|
| Genie space | No DAB resource type for Genie spaces | Idempotent provisioning script (finds by title, updates in place or creates) |
| SQL warehouse | Pre-existing shared resource | Referenced by `warehouse_id` variable |

### Teardown

```bash
# 1. Drop all tables, views, and optionally the Genie space
python app/setup/teardown.py --genie-space-id=<id>

# 2. Destroy bundle-managed resources (app, jobs, schema)
databricks bundle destroy -t dev
```

Both setup and teardown scripts are idempotent and safe to re-run.

---

## Runtime Configuration

The app reads configuration from environment variables (set in `app/app.yaml` for the deployed app, or via `.env` for local development):

| Variable | Purpose |
|---|---|
| `DATABRICKS_WAREHOUSE_ID` | SQL warehouse for all queries |
| `DATABRICKS_CATALOG` | Unity Catalog catalog |
| `DATABRICKS_SCHEMA` | Unity Catalog schema |
| `GENIE_SPACE_ID` | Genie space to query |
| `GENIE_USE_APP_IDENTITY` | `true` = app service principal; `false` = forward user token |
| `USE_MOCK_BACKEND` | `true` = synthetic payload only (no UC dependency) |
| `CHAT_MODEL` | Foundation model endpoint name for email generation |

---

## Prerequisites

### Workspace and Infrastructure

- A Databricks workspace with **serverless compute** enabled (FEVM or equivalent)
- A **serverless SQL warehouse** (existing, shared; not created by the bundle)
- A **Unity Catalog** catalog (pre-existing, shared; the bundle creates only the schema)
- The deploying principal must have `CREATE SCHEMA` on the catalog and `CAN_USE` on the warehouse

### System Table Access

The live overlay requires read access to:
- `system.ai_gateway.external_model_spend`
- `system.billing.usage`
- `system.serving.endpoint_usage`

If these are unavailable or return sparse data, the app falls back to synthetic values automatically.

### Foundation Model / AI Gateway

- A Claude model endpoint (e.g. a Claude Sonnet variant) must be available in the workspace for the email-generation feature. The endpoint name is configurable via the `CHAT_MODEL` environment variable.
- If the endpoint is unavailable, the email modal returns a placeholder draft.

### Local Development

- Python 3.9+ with `pip`
- Node.js 18+ with `npm`
- Databricks CLI configured with a profile or `DATABRICKS_HOST` / `DATABRICKS_TOKEN`
- `USE_MOCK_BACKEND=true` allows fully local development without any Databricks connectivity

```bash
# Backend
cd app
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
USE_MOCK_BACKEND=true python app.py

# Frontend (separate terminal, Vite dev server with proxy to Flask)
cd app/frontend
npm install
npm run dev
```

---

## Key Design Decisions

| Decision | Rationale |
|---|---|
| **Hybrid data strategy** (synthetic totals + live mix) | Real demo workspace AI spend is negligible and carries no banking LOB attribution; synthetic totals enable a credible banking narrative while live system-table proportions ground the provider/surface story in real data |
| **Client-side filter recompute** | Instant filter response without warehouse round-trips; per-entity weight vectors are pre-computed and shipped in the payload |
| **Synthetic fallback at every layer** | The app never white-screens: mock backend → synthetic payload → live overlay attempted in background |
| **App service-principal identity for Genie** | Avoids user-token scope issues in demo environments; user-token passthrough is supported when scopes are configured |
| **SSE streaming for Genie** | Matches the UX of the proserve reference implementation; stale-guard prevents race conditions when users ask follow-up questions quickly |
| **Persona-scoped insights pre-authored** | Demo-stable; avoids live LLM calls for the primary narrative while Claude is reserved for the interactive email-draft feature |