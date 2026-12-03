# Real Estate Finance Intelligence Hub — Technical Overview

## Purpose and Positioning

The **Real Estate Finance Intelligence Hub** is a full-stack, AI-augmented **Databricks App** built for the finance office of a single-family rental REIT. It demonstrates how Databricks moves a finance team from descriptive dashboards through predictive scenario planning to **prescriptive mitigation** — where seven AI agents don't just recommend an action, they execute it.

The demo is framed around a fictional REIT and is fully re-skinnable for any real-estate or asset-management account by editing a single block of environment variables — no code changes required.

**Sub-industry:** Wealth & Asset Management / Alternative Investments  
**Primary personas:** VP Finance / FP&A, CFO, Investor Relations, Solutions Architect

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        SOURCE OF TRUTH                                  │
│  Property GL star schema (parquet seeds bundled in-repo)                │
│  ft_gl_detail · dim_property · dim_geography · account_hierarchy        │
└────────────────────────────┬────────────────────────────────────────────┘
                             │  Data build script (one-shot, idempotent)
                             ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     UNITY CATALOG (Delta Lake)                          │
│  {catalog}.{schema}                                                     │
│  ├─ Star schema tables (loaded from parquet via staging Volume)         │
│  └─ ~19 derived app tables (monthly_financials, revenue_transactions,   │
│       expense_transactions, property_master, acquisition_pipeline,      │
│       agent_run_history, saved_scenarios, audit_trail, …)               │
└──────┬──────────────┬──────────────┬──────────────┬─────────────────────┘
       │              │              │              │
       ▼              ▼              ▼              ▼
┌──────────┐  ┌──────────────┐  ┌────────┐  ┌──────────────────────┐
│Serverless│  │ Foundation   │  │AI/BI   │  │ AI/BI (Lakeview)     │
│SQL       │  │ Model serving│  │Genie   │  │ Dashboard            │
│Warehouse │  │ (Claude)     │  │Space   │  │ (embedded iframe)    │
└────┬─────┘  └──────┬───────┘  └───┬────┘  └──────────────────────┘
     │               │              │
     └───────────────┴──────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│              DATABRICKS APP  (Plotly Dash, gunicorn)                    │
│  Runs as its own service principal · auth via ambient SP credentials    │
│                                                                         │
│  Pages: Overview · Forecast · Expenses · Scenarios · Insights ·         │
│         Agent Tools · Run History · Alerts · Properties                 │
│                                                                         │
│  Persistent AI chat rail (Claude + 4 tools, every page)                 │
│                                                                         │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │  7 AGENTS  (agents/)                                             │   │
│  │  In-app: synchronous via trigger_agent()                         │   │
│  │  Scheduled: Lakeflow Jobs (notebooks/) defined in bundle         │   │
│  │                                                                  │   │
│  │  property_data_sync · budget_watchdog · acquisition_screener     │   │
│  │  report_narrator · investor_reporting_agent                      │   │
│  │  anomaly_detector · scenario_agent                               │   │
│  └──────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│           DATABRICKS ASSET BUNDLE  (databricks.yml)                     │
│  App resource · seed job · teardown job · 5 scheduled agent jobs        │
│  Fully portable — seed parquet ships in-repo, no source-workspace dep   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Databricks Products Used

| Product | Role in the Demo |
|---|---|
| **Databricks Apps** | Hosts the Plotly Dash application; runs as its own service principal; serves the full UI over HTTPS |
| **Databricks SQL (Serverless SQL Warehouse)** | All runtime queries from the app (`utils/db.py`); all agent read/write operations; DDL during data build |
| **Unity Catalog** | Single governance boundary for all Delta tables, the staging Volume, and access control; the app SP is granted least-privilege (USE, SELECT, MODIFY, READ VOLUME) |
| **AI/BI Genie** | Governed NL-to-SQL retrieval used in three places: the Overview executive briefing, the Insights "Explain this insight" flow, and the Scenario Copilot's `ask_genie` tool |
| **AI/BI Dashboards (Lakeview)** | An embedded governed BI dashboard built programmatically by the dashboard-build script and surfaced as an iframe in the app |
| **Model Serving (Foundation Model APIs)** | Claude Sonnet (illustrative version) served via the workspace's hosted endpoint; called over the OpenAI-compatible API using the app's SP auth — no external API key required |
| **Lakeflow Jobs** | Five scheduled agent jobs (property sync, budget watchdog, acquisition screener, report narrator, investor reporting) defined in the Asset Bundle; deployed paused so they don't fire before data is seeded |
| **Databricks Asset Bundles** | Packages the app, seed job, teardown job, and all scheduled jobs into a single portable bundle deployable into any Unity Catalog workspace |
| **Mosaic AI / GenAI** | Tool-using conversational agents (chat popup + Scenario Copilot) orchestrated by Claude; the scenario agent runs a 1,000-path Monte Carlo and generates narrative summaries |

> **Note:** MLflow and Vector Search are **not present** in this demo. All retrieval is done via Databricks SQL (structured queries) and AI/BI Genie (NL-to-SQL). There is no embedding pipeline or vector index.

---

## Data Layer

### Star Schema (Source of Truth)

Four parquet files are bundled in-repo and loaded into Delta on first deploy:

| Table | Rows (approx.) | Role |
|---|---|---|
| GL detail fact table | ~65,500 | Posted GL transactions (2022–2026) |
| Property dimension | 90 | Property attributes (address, market, sq ft, bedrooms, year built) |
| Geography dimension | 8 | Market / region mapping |
| Account hierarchy | 14 | Chart of accounts (revenue/expense category mapping) |

The sample covers ~90 properties across 8 markets. A scale factor (~80×) is applied at query time so dashboard figures read at full-portfolio scale (illustrative: ~61,000 homes, 12 markets) while preserving the real data's shape and seasonality.

### Derived Application Tables (~19 total)

The data-build script derives all application tables from the star schema via SQL:

- **Transactional:** monthly financials, revenue transactions, expense transactions
- **Property:** property master, rent rolls, occupancy daily
- **Planning:** base financial model, scenario projections, saved scenarios
- **Agent outputs:** agent run history, budget variance log, anomaly alerts, narrative log, forecast accuracy log, acquisition pipeline, IR packages, audit trail, QA prep log, IR distribution list

All tables are Delta, governed by Unity Catalog, and queryable by the app's service principal.

### Data Flow (Medallion Pattern)

This demo does not use an explicit Bronze/Silver/Gold medallion architecture. Instead:

- **Raw layer:** the bundled parquet files (star schema) loaded into Delta via a staging Volume — equivalent to Bronze
- **Curated layer:** the ~19 derived application tables built by SQL transformations from the star schema — equivalent to Silver/Gold
- **Agent outputs:** tables written by agents at runtime (anomaly alerts, budget variance log, narrative log, audit trail) — operational Gold

---

## The Three Agent Layers

### Layer A — Seven Workflow Agents

Each agent is a `BaseAgent` subclass running a multi-step Python + SQL pipeline. Every run logs an immutable record to the agent run history table. In-app they run synchronously (non-blocking, background thread); in production the heavy steps run as **Lakeflow Jobs** executing the corresponding notebooks.

| Agent | What it does | Scheduled cadence |
|---|---|---|
| **Property data sync** | Syncs property ERP + rent-roll system data into Delta, reconciles the unified ledger, refreshes caches | Nightly |
| **Budget watchdog** | Pulls actuals vs budget across all markets, flags categories >5% over budget, drafts a reallocation memo | Every 6 hours |
| **Acquisition screener** | Scans MLS + off-market candidates, scores against a cap-rate hurdle, ranks top 20, drafts underwriting summaries | Weekly (Monday) |
| **Report narrator** | Identifies top-3 KPI variances, drafts a board-ready CFO narrative, distributes via email + Slack | Weekly (Monday) + on-demand |
| **Investor reporting agent** | 14-step quarterly IR package pipeline with parallel drafting (ThreadPoolExecutor) and a CFO approval gate | Quarterly |
| **Anomaly detector** | Z-score + isolation forest (scikit-learn) over the expense transaction feed; auto-resolves low-confidence flags or escalates | In-app / on-demand |
| **Scenario agent** | Applies lever deltas to the base financial model, reprojects NOI, runs 1,000-path Monte Carlo (NumPy), generates narrative | In-app, on every lever change |

**Ephemeral vs. persistent runs:** UI-triggered agent runs are ephemeral by default (`persist=False`) — they compute and stash their result for display but do not write to the shared demo tables. Scheduled job runs are persistent.

### Layer B — Conversational Tool-Using Agents

Two Claude-orchestrated agents use tool calling to answer questions and take actions:

**Persistent AI chat popup** (available on every page):
- `query_financials` — read-only SQL SELECT against the Delta tables
- `trigger_agent` — fire any of the 7 workflow agents
- `apply_scenario_levers` — apply lever values and return projections
- `get_budget_alerts` — retrieve active budget breaches

**Scenario Copilot** (Scenarios page):
- `apply_scenario_levers` — translate plain-English "what if" into lever values and reproject
- `query_financials` — fast SQL for data questions
- `ask_genie` — delegate to the Genie space for governed deep-dive analysis (~15s; used only when explicitly requested)

Both use a two-phase callback pattern: Phase 1 appends the user message and a "thinking" placeholder immediately (responsive UI); Phase 2 computes the reply and applies any captured lever values.

### Layer C — Genie-Grounded Narrators

Two flows use Genie to ground data retrieval, then Claude to write the prose:

- **Overview executive briefing** — Genie fetches portfolio KPIs for the selected grain (monthly/quarterly/annual); Claude writes a structured briefing (headline → driver bullets → Watch → Recommended action)
- **Insights "Explain this insight"** — Genie fetches the specific data behind a flagged insight; Claude narrates it for a CFO audience

Both have a hard wall-clock deadline for the Genie call; on timeout they fall back to Claude alone using the facts already available on the card.

---

## Application Structure

### Pages

| Page | Purpose | Act |
|---|---|---|
| **Overview** | Executive briefing + KPI cards + revenue/expense chart + expense donut; grain selector (Monthly/Quarterly/Annual) re-scopes everything including the briefing | Descriptive |
| **Forecast** | Rolling 12-month NOI trajectory with forecast tail; accuracy table by category | Predictive |
| **Expenses** | Operating expense by market and category; actual vs budget table | Descriptive |
| **Scenarios** | Interactive lever sliders + Scenario Copilot + live NOI reprojection + base-vs-scenario chart + sensitivity heatmap + Monte Carlo | Predictive |
| **Insights** | AI-surfaced insight feed (budget breaches, anomalies, narratives) + Recommended mitigations panel + detail modal with agent connection | Prescriptive |
| **Agent Tools** | Searchable/filterable tool grid; live tools route through the Report Drafter to branded exportable PDFs | Prescriptive |
| **Run History** | Clickable agent run log with step timeline and session-local artifact output | Operational |
| **Alerts** | Anomaly alerts table + budget breach table | Operational |
| **Properties** | Property master KPIs + acquisition pipeline top-20 table | Reference |

### Key Components

- **Report Drafter** — 4-phase wizard (select → configure → generating → preview) that produces branded, exportable finance reports (Investor Supplemental, Board Narrative, Expense Variance, Acquisition Pipeline) from live Delta data + Claude
- **Scenario Levers** — 6 interactive sliders (3 revenue, 3 expense) with live readouts; updated by drag, NL input, saved scenario tabs, or the chat assistant
- **Sensitivity Heatmap** — growth × maintenance cost grid showing net income delta; color-coded green (favorable) to coral (unfavorable)
- **Save Scenario Modal** — persists lever values and projections to the saved scenarios table in Unity Catalog
- **Demo Settings Panel** — in-app rebrand and retheme (persona name/role, company name, app name, tagline, accent color); changes persist across reloads without redeployment

---

## Configuration and Portability

All runtime configuration is environment-overridable via `config.py` and `app.yaml`:

| Variable group | Purpose |
|---|---|
| `RFH_CATALOG`, `RFH_SCHEMA` | Target Unity Catalog location for all tables |
| `RFH_WAREHOUSE_ID` | Serverless SQL warehouse (required; no default) |
| `RFH_LLM_ENDPOINT` | Claude serving endpoint name |
| `RFH_WORKSPACE_HOST`, `RFH_WORKSPACE_ID` | Workspace URL and org ID for dashboard embed and Genie links |
| `RFH_DASHBOARD_ID` | Lakeview dashboard ID (printed by the dashboard-build script) |
| `RFH_GENIE_SPACE_ID` | Genie space ID (optional; app degrades gracefully without it) |
| `BRAND_*` | Company name, persona, tagline, industry framing, notification targets — re-skins the entire app without code changes |

The app runs identically locally (CLI profile auth) and inside a Databricks App (ambient SP auth, env injected via `app.yaml`). Workspace-specific IDs have no hardcoded defaults.

---

## Deployment

The demo is packaged as a **Databricks Asset Bundle** (`databricks.yml`) containing:

- **App resource** — the Dash application
- **Seed job** — one-shot: create catalog/schema/Volume → upload bundled parquet → load star schema → derive all app tables → build and publish the Lakeview dashboard
- **Teardown job** — idempotent: trash the dashboard → `DROP SCHEMA … CASCADE` → drop catalog if empty
- **5 scheduled agent jobs** — deployed paused; unpause in the Jobs UI after seeding

The bundle is **fully self-contained**: the star-schema parquet files ship in-repo, so it deploys into any Unity Catalog workspace with no dependency on a source workspace or pre-existing catalog.

### Deploy Steps (summary)

```bash
# 1. Deploy the bundle
databricks bundle deploy -t dev -p {profile} --var warehouse_id={warehouse-id}

# 2. Seed data + build dashboard
databricks bundle run seed_job -t dev -p {profile}

# 3. Grant the app's service principal access to the seeded data
python setup/03_grant_access.py --catalog {catalog} --schema {schema} \
    --warehouse-id {warehouse-id} --app-name {app-name}

# 4. Set workspace-specific env vars in app.yaml, redeploy, start the app
databricks bundle deploy -t dev -p {profile} --var warehouse_id={warehouse-id}
databricks bundle run finance_hub -t dev -p {profile}
```

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Unity Catalog enabled | The catalog is created with the target metastore's default managed storage — no hardcoded cloud path |
| Serverless SQL warehouse | Required; no default; passed via `--var warehouse_id` or `RFH_WAREHOUSE_ID` |
| Claude serving endpoint | A Claude model endpoint available in the target workspace; configurable via `RFH_LLM_ENDPOINT` |
| Databricks CLI authenticated | `databricks auth login --profile {profile}` against the target workspace |
| App service principal granted | The grant script (`setup/03_grant_access.py`) must run after the app resource exists; without it the app connects but all queries return empty |
| Genie space (optional) | If `RFH_GENIE_SPACE_ID` is not set, the app degrades gracefully — Genie-grounded flows fall back to Claude-only answers |
| Lakeview dashboard (optional) | If `RFH_DASHBOARD_ID` is not set, the embedded dashboard panel shows a setup hint instead of a broken iframe |

---

## Known Simplifications and Caveats

- **Scenario math** is a calibrated illustrative model (shared `ScenarioAgent._project`), not a month-by-month re-forecast. Numbers are consistent across KPIs, heatmap, Monte Carlo, and the forecast chart because they all share the same projection function.
- **The growth lever scales revenue only** in the current implementation, so NOI margin expands as growth rises — a documented simplification noted in the demo guide.
- **Some Agent Tools tiles are design prototypes** (clearly labeled in the UI); the live tools route through the Report Drafter to produce branded PDFs.
- **No real customer data** — the star schema is synthetic but modeled on realistic single-family rental portfolio economics.
- **MLflow and Vector Search are not used** — there is no model training, experiment tracking, or vector retrieval pipeline in this demo.
- **Genie integration is optional** — the app is designed to degrade gracefully at every Genie call point, falling back to Claude-only answers if the Genie space is not configured or the call times out.