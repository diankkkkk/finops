# Technical Overview: CFO Banking FP&A Demo (`cfo-banking-fpa`)

## 1. Purpose and Use Case

This demo presents a **Modern Financial Planning & Analysis (FP&A) operating model for a banking credit-card business**. It addresses three structural pain points common in bank finance functions:

1. **Assumption accountability gap** — 40–60 forecast assumptions owned by 5–8 teams (Macro, Treasury, Portfolio, Marketing, Risk) assembled manually with no single system of record, no governed change-management workflow, and no audit trail.
2. **Performance visibility lag** — actuals arrive 10–15 days post-month-end; variance analysis is static and assembly-heavy.
3. **Slow signal-to-action loop** — a vintage tracking above the modeled NCO assumption may take 4–10 weeks to route through Risk → Credit Policy → origination tightening.

The demo shows a **continuous, governed, AI-augmented FP&A cockpit** ("Meridian FP&A") built entirely on the Databricks Lakehouse — where the forecast lives where the transaction data lives, every assumption is versioned and auditable, and variance-to-action closes in seconds rather than weeks.

**Target personas:** P&L owners, Line-of-Business CFOs, FP&A analysts, Marketing/Treasury/Product contributors, Credit Risk leadership.

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                          DATABRICKS WORKSPACE                                   │
│                                                                                 │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  UNITY CATALOG  ({catalog})                                              │   │
│  │                                                                          │   │
│  │  bronze.*          silver.*           gold.*           metrics.*         │   │
│  │  ─────────────     ──────────────     ──────────────   ──────────────    │   │
│  │  processor_card    v_card_spend_      assumption_      net_income_usd    │   │
│  │  _spend_daily      conformed_dlt      register         net_revenue_usd   │   │
│  │  gl_pnl_extract    v_pnl_lines_       performance_     opex_usd          │   │
│  │  _daily            conformed_dlt      vs_forecast                        │   │
│  │  channel_acq_      v_channel_         forecast_output                    │   │
│  │  weekly            funnel_conf_dlt    _kpis                              │   │
│  │  macro_rate_       v_macro_rate_      pnl_actuals_                       │   │
│  │  daily             conformed_dlt      vs_plan                            │   │
│  │                    macro_features     key_assumption                     │   │
│  │                    _dlt               _bridge                            │   │
│  │                    pnl_lob_summary    channel_funnel                     │   │
│  │                    _dlt               channel_alerts                     │   │
│  │                    channel_funnel     bridge_contrib                     │   │
│  │                    _dlt               utions                             │   │
│  │                                       dim_as_of                          │   │
│  │                                       app_interaction                    │   │
│  │                                       _log                               │   │
│  │                                       ai_recommend                       │   │
│  │                                       ation_log                          │   │
│  │                                       nco_forecast_                      │   │
│  │                                       predictions_dlt                    │   │
│  │                                       (+ nim, acq,                       │   │
│  │                                        spend, rewards                    │   │
│  │                                        _predictions_dlt)                 │   │
│  │                                                                          │   │
│  │  models.*                                                                │   │
│  │  ─────────────────────────────────────────────────────────────────────  │   │
│  │  nco_forecast  nim_forecast  acquisition_forecast  spend_forecast        │   │
│  │  rewards_forecast  supervisor_agent                                      │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │  LAKEFLOW DECLARATIVE PIPELINES (7)                                     │    │
│  │                                                                         │    │
│  │  medallion-pipeline          bronze → silver → gold (streaming DLT)     │    │
│  │  channel-alerts-pipeline     rule-engine → gold.channel_alerts_dlt      │    │
│  │  nco-forecast-refresh        gold features → nco model → predictions    │    │
│  │  nim-forecast-refresh        gold features → nim model → predictions    │    │
│  │  acquisition-forecast-refresh  → acquisition model → predictions        │    │
│  │  spend-forecast-refresh      → spend model → predictions                │    │
│  │  rewards-forecast-refresh    → rewards model → predictions              │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │  MODEL SERVING ENDPOINTS (6)                                            │    │
│  │                                                                         │    │
│  │  nco-forecast endpoint    nim-forecast endpoint                         │    │
│  │  acquisition-forecast     spend-forecast                                │    │
│  │  rewards-forecast         supervisor-agent                              │    │
│  │                                                                         │    │
│  │  Foundation Model API (FMAPI):  databricks-claude-sonnet-4-5            │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │  GENIE SPACE                                                            │    │
│  │  Natural-language Q&A over {catalog}.gold.*                             │    │
│  │  Conversations API (start / message / poll)                             │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │  DATABRICKS APP  ("Meridian FP&A")                                      │    │
│  │                                                                         │    │
│  │  FastAPI backend (Python)          React frontend (TypeScript)          │    │
│  │  ─────────────────────────         ──────────────────────────           │    │
│  │  FpaFacade (routing layer)         TanStack Router (SPA)                │    │
│  │  UcFpaBackend (UC reads/writes)    TanStack Query (data fetching)       │    │
│  │  DemoStore (in-memory fallback)    Persona context (demo walkthroughs)  │    │
│  │  LLM client (FMAPI calls)          App-mode context (Demo / Live UC)    │    │
│  │  Genie client (Conversations API)  shadcn/ui + Tailwind CSS             │    │
│  │  Asset catalog (deep-link pills)                                        │    │
│  │                                                                         │    │
│  │  SQL Warehouse (serverless)  ←→  Statement Execution API                │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │  MLFLOW (Tracking + UC Model Registry)                                  │    │
│  │  6 experiments · 6 registered models · versioned aliases (prod/@prod)   │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Single governance layer for all data assets (bronze/silver/gold/metrics/models schemas), fine-grained access control, data lineage, and the UC Model Registry for all 6 ML models |
| **Lakeflow Declarative Pipelines (DLT)** | 7 pipelines: one medallion pipeline (bronze→silver→gold streaming), one rule-engine channel-alerts pipeline, and five per-model forecast-refresh pipelines that re-score registered models against fresh features |
| **Databricks Apps** | Hosts the full-stack FP&A application (FastAPI + React) as a managed compute resource; wired to a serverless SQL warehouse via the `app.yml` resource binding |
| **Serverless SQL Warehouse** | Executes all DDL/DML (bootstrap, seed) and all runtime reads/writes from the app via the Statement Execution API |
| **Model Serving** | Hosts 6 endpoints: 5 specialty forecast models (NCO, NIM, Acquisition, Spend, Rewards) + 1 supervisor agent; also exposes the Foundation Model API endpoint (Claude Sonnet) |
| **Foundation Model API (FMAPI)** | Powers all in-app AI surfaces: assumption recommended actions, P&L line-item WHY commentary, waterfall bridge diagnostics, channel alert recommended actions, committee chat, exec summary, and bridge talk-track |
| **Genie** | Natural-language Q&A over the gold schema; the app integrates the Genie Conversations API (start-conversation / create-message / poll) for live chat docks in Live UC mode |
| **MLflow** | Tracks 6 training experiments; registers all 5 forecast models + supervisor agent to the UC Model Registry; model aliases (`prod` / `Production`) are used by serving endpoints and Lakeflow pipelines |
| **Delta Lake** | All bronze, silver (as streaming tables), gold, and metrics tables are Delta; append-only audit log (`app_interaction_log`) is Delta; bridge contributions and predictions tables are Delta |
| **Databricks Asset Bundles (DABs)** | `databricks.yml` declares the App, 7 Lakeflow pipelines, and setup/teardown scripts as bundle resources; `databricks bundle deploy` + `bundle run` is the deployment path |

---

## 4. Data Architecture: Medallion Layers

### 4.1 Bronze — Raw Extracts

Four synthetic landing-area tables representing upstream source systems:

| Table | Source System (illustrative) | Content |
|---|---|---|
| Card processor spend (daily) | Card processor (e.g., TSYS) | Daily spend volume, interchange yield by LoB |
| GL P&L extract (daily) | ERP (e.g., SAP) | Actual and plan USD by LoB and line item |
| Channel acquisition (weekly) | Marketing analytics (e.g., Adobe) | Applications, booked/active accounts, CPA by channel |
| Macro rate (daily) | FRED / BLS | Fed Funds, unemployment, and other macro series |

In production these would be populated by Auto Loader or batch ingest jobs. In the demo they are seeded with synthetic data whose dates are computed relative to `current_date()` so the demo always feels current.

### 4.2 Silver — Conformed Views

Two delivery paths exist in parallel:

- **Static SQL views** (`infra/fpa_demo/03_silver_views.sql`): `CREATE OR REPLACE VIEW` statements that trim, cast, and cleanse bronze columns. Used when the medallion Lakeflow pipeline has not been run.
- **Lakeflow DLT streaming tables** (medallion pipeline): `@dlt.expect` / `@dlt.expect_or_drop` decorators enforce data quality rules (e.g., `actual_usd IS NOT NULL`, `applications >= 0`, `cpa_plan_usd > 0`). These are the production-grade path.

Silver tables produced by the DLT pipeline:
- Conformed P&L lines (typed, trimmed, DQ-validated)
- Conformed card spend
- Conformed channel funnel
- Conformed macro rates (series names normalized to canonical identifiers for downstream pivot)

### 4.3 Gold — Application-Facing Curated Tables

All tables the FP&A app reads at runtime. Two delivery paths:

**Seeded via SQL bootstrap** (always present after setup):

| Table | Purpose |
|---|---|
| `assumption_register` | All forecast assumptions: submitter, team, rationale, lock state, timestamps |
| `performance_vs_forecast` | Metric-level actual vs forecast with status (on_track / soft / critical) |
| `forecast_output_kpis` | Top-line KPI strip: active accounts, balances, purchase volume, NIM, NCO, net income |
| `pnl_actuals_vs_plan` | Full credit-card P&L: actual / plan / forecast / variance per line item |
| `key_assumption_bridge` | Locked assumption vs actual with NI impact, variance commentary, and AI recommendation |
| `channel_funnel` | Weekly channel acquisition funnel with conversion rates |
| `channel_alerts` | Rule-engine-detected channel anomalies with severity and rule provenance |
| `bridge_contributions` | Waterfall bridge steps: Plan baseline → driver-bucket deltas → Actual |
| `dim_as_of` | Single-row canonical period anchor (eliminates multi-clock confusion across the UI) |
| `app_interaction_log` | Append-only audit trail of assumption creates, locks, and unlocks |
| `ai_recommendation_log` | Audit of every FMAPI call: model, latency, action, urgency, persona |

**Materialized by Lakeflow DLT pipelines** (Live UC mode):

| DLT Table | Producing Pipeline |
|---|---|
| `pnl_lob_summary_dlt` | Medallion pipeline |
| `channel_funnel_dlt` | Medallion pipeline |
| `macro_features_dlt` | Medallion pipeline |
| `channel_alerts_dlt` | Channel alerts pipeline |
| `nco_forecast_predictions_dlt` | NCO forecast-refresh pipeline |
| `nim_forecast_predictions_dlt` | NIM forecast-refresh pipeline |
| `acquisition_forecast_predictions_dlt` | Acquisition forecast-refresh pipeline |
| `spend_forecast_predictions_dlt` | Spend forecast-refresh pipeline |
| `rewards_forecast_predictions_dlt` | Rewards forecast-refresh pipeline |

### 4.4 Metrics Schema — Single Source of Truth Views

A dedicated `metrics` schema holds views that compute P&L subtotals (Net Revenue, OpEx, Risk, Net Income) from the gold line-item table. These ensure the app, Genie, and any downstream dashboard all read the same computed number without client-side re-aggregation.

---

## 5. ML and AI Components

### 5.1 Five Specialty Forecast Models

Each model is trained on a shared synthetic 36-month credit-card panel, registered to the UC Model Registry under `{catalog}.models.{model_name}`, aliased to `prod`, and deployed to a dedicated Model Serving endpoint. All use `sklearn.ensemble.GradientBoostingRegressor` wrapped in `MultiOutputRegressor`.

| Model | Features | Targets | Owning Team (illustrative) |
|---|---|---|---|
| NCO Forecast | Unemployment, GDP growth, COF, roll rate, balances, active accounts | NCO USD, Provision USD, Net Income USD | Credit Risk |
| NIM Forecast | Balances, Fed Funds, COF, asset yield, FTP pool, deposit beta | Interest income USD, COF USD, NIM % | Treasury / ALCO |
| Acquisition Forecast | Marketing spend, blended CPA, conversion rate, attrition rate, unemployment | Active accounts, Balances USD | Marketing / Portfolio |
| Spend Forecast | Active accounts, GDP growth, DPI growth, interchange bps, fee yield bps, balances | Purchase volume USD, Interchange USD, Other fee income USD | Card Analytics |
| Rewards Forecast | Purchase volume, points accrual cpp, partner true-up rate | Rewards expense USD | Loyalty |

### 5.2 Supervisor Agent

A `mlflow.pyfunc.PythonModel` that orchestrates two sub-agents (VarianceExplainer and RecommendedAction) by routing user intent. Both sub-agents call the Foundation Model API (Claude Sonnet) with distinct system prompts and grounding contexts. Registered to the UC Model Registry and deployed to a Model Serving endpoint.

### 5.3 Foundation Model API (FMAPI)

All in-app AI surfaces call `databricks-claude-sonnet-4-5` directly via the Databricks SDK's `serving_endpoints.query()` with structured system prompts:

| AI Surface | Endpoint | Output |
|---|---|---|
| Assumption recommended action | FMAPI | `{why_vs_plan, action, urgency, reasoning}` JSON |
| P&L line-item WHY commentary (batch) | FMAPI | `{kpi_name: why_string}` map |
| Waterfall bridge diagnostic insight | FMAPI | One-sentence root-cause (structural vs behavioral) |
| Channel alert recommended action | FMAPI | One-sentence imperative action |
| Committee chat | FMAPI | Conversational FP&A answer |
| Performance exec summary | FMAPI | 2-sentence CFO-ready KPI strip summary |
| Bridge talk-track | FMAPI | 2-sentence CFO-ready waterfall paragraph |

All FMAPI calls fall back gracefully to pre-seeded canned text when the endpoint is unavailable, so the demo never blocks on infrastructure.

### 5.4 Genie Integration

The app integrates the Databricks Genie Conversations API directly:
- `POST /api/2.0/genie/spaces/{space_id}/start-conversation` — opens a new conversation
- `POST /api/2.0/genie/spaces/{space_id}/conversations/{id}/messages` — sends follow-up turns
- `GET` polling until the message reaches a terminal state (COMPLETED / FAILED)

In Live UC mode, the in-app chat docks (Performance, Assumptions, Channels) route through the configured Genie space, which has the same Unity Catalog permissions as the workspace. In Demo mode, the same UI uses scripted canned responses.

---

## 6. Application Architecture

### 6.1 Backend (Python / FastAPI)

The backend is a FastAPI application served by Uvicorn (2 workers) inside the Databricks App compute.

**Key layers:**

| Layer | Responsibility |
|---|---|
| `FpaFacade` | Routing layer: directs reads/writes to `UcFpaBackend` (Live UC) or `DemoStore` + offline fixtures (Demo mode). Handles fallback logic when UC is unavailable. |
| `UcFpaBackend` | All Unity Catalog reads/writes via the Statement Execution API. Handles assumption CRUD, P&L reads, KPI reads, channel data, audit log appends, and model scoring via serving endpoints. |
| `DemoStore` | Thread-safe in-memory store seeded from the same assumption taxonomy as the SQL seed data. Used when `FPA_BANK_DEMO_USE_UC=false` or as fallback. |
| Offline fixtures | Static Python data structures mirroring the SQL seed: forecast KPIs, P&L lines, key assumption bridge, channel funnel, channel alerts, waterfall bridge. |
| `LLM client` | Wraps all FMAPI calls with structured system prompts, JSON parsing, and graceful fallback. |
| `Genie client` | Wraps the Genie Conversations API with inline polling. |
| `Asset catalog` | Maps each UI section to its underlying Databricks assets (UC tables, Genie space, Model Serving endpoints, Lakeflow pipelines) for deep-link pills in Live UC mode. |

**Demo / Live UC toggle:** The `X-FPA-Mode` HTTP header (sent by the frontend) controls whether the backend uses UC or in-memory fixtures per request. `X-FPA-Mode: demo` forces `use_uc=False`; `live` or absent uses the app-level environment config.

**Audit trail:** Every assumption create, lock, and unlock appends a row to the `app_interaction_log` Delta table (best-effort; also mirrored in-memory). The `ai_recommendation_log` table captures every FMAPI call with model, latency, action, urgency, and persona.

**Forecast recompute (slider-driven scenarios):**
- *Demo mode*: linear sensitivity matrix (`SENSITIVITY_MATRIX` in offline fixtures) — each assumption metric maps to KPI sensitivity coefficients; delta is applied multiplicatively.
- *Live UC mode*: all 5 specialty model endpoints are called in parallel (via `ThreadPoolExecutor`) with the overridden feature values; each model overlays its predicted outputs onto the matching KPI rows.

### 6.2 Frontend (React / TypeScript)

A single-page application built with Vite, TanStack Router (file-based routing), TanStack Query (server state), and shadcn/ui + Tailwind CSS.

**Routes / Modules:**

| Route | Module | Key Components |
|---|---|---|
| `/` (index) | Landing / overview | Dashboard summary tiles, approval pipeline bar |
| `/assumptions` | Assumption Workspace (Module 1) | Assumption cards with Plan/Forecast/Current columns, lock/unlock, slider-driven scenario recompute, approval pipeline, AI recommended action, Genie dock |
| `/performance` | Performance vs Forecast (Module 2) | KPI strip, Full P&L view, vs Key Assumptions bridge (with 6-month sparklines), waterfall bridge, click-to-drill P&L→bridge filter, Genie dock |
| `/channels` | Channel Performance (Module 3) | Channel funnel table, CPA vs plan, AI-detected alerts with rule provenance, Genie dock |
| `/architecture` | Architecture reference | Static diagram for demo walkthroughs |

**Key UI patterns:**
- **Demo / Live UC toggle** (`DataModeToggle`): persisted to `localStorage`; sends `X-FPA-Mode` header on every API call.
- **Persona toggle** (`PersonaToggle`): switches the demo viewer's role (Economist, Treasury, Product Finance, Marketing, Risk, FP&A Controller, CFO) for guided approval-workflow walkthroughs.
- **Approval pipeline bar** (`ApprovalPipelineBar`): interactive multi-stage sign-off workflow with strict ordering or free-navigate mode.
- **Asset pills** (`AssetPill`): in Live UC mode, each rendered panel shows deep-link pills to the underlying UC table, Genie space, Model Serving endpoint, or Lakeflow pipeline.
- **AI insight cell** (`AiInsightCell`): in Live UC mode, auto-calls `/api/fpa/ai/bridge-insight` per bridge row; in Demo mode renders the canned diagnostic text instantly.
- **Floating Genie dock** (`PerformanceGenieDock`, `AssumptionGenieDock`, `ChannelGenieDock`): FAB-style chat button that opens a chat panel backed by either the simulated Genie (Demo) or the live Genie Conversations API (Live UC).
- **P&L driver map** (`pnl-driver-map.ts`): static mapping from each P&L line item to the assumption metrics that drive it; powers the click-to-drill investigation flow (click a P&L row → bridge filters to its driver assumptions automatically).
- **Waterfall bridge** (`WaterfallBridge`): renders the Plan → driver-bucket deltas → Actual waterfall; FMAPI generates a CFO-ready talk-track paragraph on demand.

---

## 7. Data Flow Summary

```
Upstream feeds (card processor, GL/ERP, marketing analytics, macro)
        │
        ▼
{catalog}.bronze.*  (Delta tables, seeded synthetically in demo)
        │
        ▼  [Lakeflow medallion pipeline — streaming DLT with DQ expectations]
{catalog}.silver.*  (conformed / typed / DQ-validated streaming tables)
        │
        ├──▶ gold.pnl_lob_summary_dlt  (aggregated P&L by LoB × period)
        ├──▶ gold.channel_funnel_dlt   (funnel with conversion rates)
        └──▶ gold.macro_features_dlt   (pivoted macro feature vector)
                │
                ├──▶ [NCO forecast-refresh pipeline]  → gold.nco_forecast_predictions_dlt
                ├──▶ [NIM forecast-refresh pipeline]  → gold.nim_forecast_predictions_dlt
                ├──▶ [Acquisition forecast-refresh]   → gold.acquisition_forecast_predictions_dlt
                ├──▶ [Spend forecast-refresh]         → gold.spend_forecast_predictions_dlt
                └──▶ [Rewards forecast-refresh]       → gold.rewards_forecast_predictions_dlt

{catalog}.gold.*  (seeded curated tables + DLT prediction tables)
        │
        ├──▶ metrics.*  (Net Revenue / OpEx / Risk / Net Income views)
        │
        ▼
Databricks App (FastAPI backend)
        │
        ├── FpaFacade ──▶ UcFpaBackend ──▶ SQL Warehouse (Statement Execution API)
        │                                         │
        │                                         └──▶ gold.assumption_register (CRUD)
        │                                         └──▶ gold.app_interaction_log (audit)
        │
        ├── LLM client ──▶ FMAPI (Claude Sonnet) ──▶ AI insights, recommended actions
        │
        ├── Genie client ──▶ Genie Conversations API ──▶ NL Q&A over gold.*
        │
        └── Model scoring ──▶ 5 Model Serving endpoints ──▶ scenario recompute
                │
                └──▶ gold.ai_recommendation_log (audit)
        │
        ▼
React SPA (TanStack Router + Query)
        │
        ├── /assumptions  — Assumption Workspace (Module 1)
        ├── /performance  — Performance vs Forecast (Module 2)
        └── /channels     — Channel Performance (Module 3)
```

---

## 8. Setup, Deployment, and Teardown

### 8.1 Prerequisites

- Databricks workspace with Unity Catalog metastore enabled
- Permission to create a catalog (or use an existing catalog with schema-create permission)
- A serverless SQL warehouse
- Databricks CLI authenticated (`databricks auth login`)
- Python ≥ 3.11, `uv` package manager
- Node.js (for frontend build via `apx build`)

### 8.2 Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `FPA_BANK_DEMO_USE_UC` | Enable Unity Catalog reads/writes | `false` |
| `FPA_BANK_DEMO_WAREHOUSE_ID` | Serverless SQL warehouse GUID | (none) |
| `FPA_BANK_DEMO_UC_CATALOG` | Target catalog name | `fpa_demo_v2` (illustrative) |
| `FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY` | Fall back to in-memory fixtures on UC failure | `true` |
| `FPA_BANK_DEMO_GENIE_SPACE_ID` | Genie space ID for live chat docks | (configured per workspace) |
| `DATABRICKS_CONFIG_PROFILE` | Databricks CLI profile for training scripts | (none) |

### 8.3 Full Build (from zero)

```bash
# 1. Authenticate
databricks auth login --host https://{workspace-host} --profile {profile}
export DATABRICKS_CONFIG_PROFILE={profile}

# 2. Deploy bundle (App + 7 Lakeflow pipelines)
databricks bundle deploy -p "$DATABRICKS_CONFIG_PROFILE"

# 3. Build UC catalog + tables + seed + 5 forecast models + supervisor agent
uv run --group training python setup/setup.py --warehouse-id {warehouse_id}

# 4. Push app to compute
databricks bundle run fpa-bank-demo-app -p "$DATABRICKS_CONFIG_PROFILE"
```

Flags for partial builds:
- `--skip-models`: UC assets only (no ML training dependencies required)
- `--skip-uc`: Models only (catalog must already exist)

The setup script is **idempotent**: all SQL uses `CREATE ... IF NOT EXISTS` / `OR REPLACE` and `TRUNCATE + INSERT`; model training bumps the MLflow version and calls `update_config` on the existing endpoint. Running setup twice produces no duplicates or errors.

### 8.4 UC-Only Bootstrap (no ML)

A standalone script runs the numbered SQL files in `infra/fpa_demo/` in order (`01_` through `11_`) against a SQL warehouse:

```bash
uv run python scripts/bootstrap_uc_assets.py {warehouse_id}
```

### 8.5 Teardown (idempotent, no orphans)

```bash
# 1. Remove catalog + models + endpoints + experiments (+ pipelines by name)
uv run --group training python setup/teardown.py --warehouse-id {warehouse_id}

# 2. Remove bundle-managed assets (App + pipelines)
databricks bundle destroy -p "$DATABRICKS_CONFIG_PROFILE"
```

Teardown removes (in dependency-safe order): 6 serving endpoints → 6 registered UC models → 7 Lakeflow pipelines → 6 MLflow experiments → the entire catalog (`DROP CATALOG ... CASCADE`). Assets already gone are skipped; re-running is safe.

### 8.6 Unity Catalog Grants

After bootstrap, grant the App service principal write access to the assumption register and audit log tables so lock/unlock/create operations and audit persistence work from UC:

```sql
GRANT MODIFY ON TABLE {catalog}.gold.assumption_register TO `{app_service_principal}`;
GRANT MODIFY ON TABLE {catalog}.gold.app_interaction_log TO `{app_service_principal}`;
```

Read grants for analysts and account users are templated in the grants SQL file.

---

## 9. What Is Not Present in This Repo

- **Real upstream data connectors**: bronze tables are seeded with synthetic data. Production deployment would replace the seed with Auto Loader jobs or streaming ingestion from actual card processor, GL/ERP, and marketing analytics feeds.
- **Databricks Workflows / Jobs**: model training and pipeline scheduling are not wired to Workflows in this demo; pipelines are triggered manually or via `databricks bundle run`.
- **Formal Databricks Metric Views**: the `metrics` schema uses standard `CREATE OR REPLACE VIEW` statements. The code comments note that these can be migrated to formal `CREATE METRIC VIEW` when that feature reaches GA.
- **Vector Search**: not used in this demo. All AI surfaces use direct FMAPI calls with structured prompts grounded in the gold schema data; there is no RAG retrieval layer.
- **Databricks SQL Dashboards / AI/BI Dashboards**: the app is a custom Databricks App, not a Databricks SQL dashboard. The Genie space provides the natural-language query surface over the same gold tables.