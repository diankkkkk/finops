# Modern FP&A Banking Demo — Assumption Governance & AI-Augmented Forecast Cockpit
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: cfo-banking-fpa demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App (FastAPI + React) that demonstrates a modern FP&A operating model for a credit-card banking P&L. It shows governed assumption management (who submitted what, rationale, lock state, audit trail), real-time performance vs. forecast with waterfall bridge analysis, and AI-generated variance explanations and recommended actions — all grounded in Unity Catalog gold tables and powered by Foundation Model API and Genie. |
| Intended audience | Teams pursuing FP&A assumption governance; P&L variance analysis, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Unity Catalog (Governance), Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 2 hours for the demo (including the data build and model deploys); 3 to 6 months to a production deployment. |
| Built with | Databricks Apps, Unity Catalog (Governance), Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

FP&A forecasting sits at the intersection of structured financial data (GL actuals, P&L bridges, channel funnels) and unstructured context (analyst rationale, macro commentary, assumption narratives). Stitching together a separate data warehouse, a governance tool, a machine-learning platform, and a GenAI layer creates version drift, access-control gaps, and latency that kills the planning cycle. Databricks solves this on one platform: Unity Catalog governs every assumption, model artifact, and audit record with a single permission model; Databricks SQL delivers low-latency P&L queries to the React front end via a serverless warehouse; MLflow tracks and registers the forecast models that Model Serving scores in real time; Mosaic AI agents surface assumption-impact analysis through natural language; AI/BI Genie lets non-technical finance stakeholders query actuals vs. plan without SQL; and Databricks Apps hosts the entire cockpit, eliminating a separate application tier.

**The problem this solves:**

In most banking FP&A environments, forecast assumptions live in spreadsheets or disconnected planning tools with no audit trail, no lock discipline, and no direct linkage to downstream P&L impact. When a rate or volume assumption changes, the effect on net interest margin or fee revenue must be manually traced, creating reconciliation cycles that can consume days before a board package. This solution replaces that fragmented process with a governed assumption register, real-time performance-vs-forecast monitoring, and an AI-augmented cockpit that surfaces downstream impact automatically, so FP&A teams spend time on decisions rather than data assembly.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Forecast assumptions are scattered across spreadsheets with no ownership, rationale, or lock state recorded. | A governed assumption register in Unity Catalog captures submitter, rationale, lock state, and timestamp with a full audit trail. |
| Quantifying the P&L impact of a changed assumption requires manual re-runs and offline reconciliation. | Model Serving scores updated assumptions in real time and the cockpit surfaces downstream P&L impact automatically via a waterfall bridge. |
| Non-technical stakeholders depend on FP&A analysts to pull actuals-vs-plan data on demand. | An AI/BI Genie space lets any finance persona query performance vs. forecast in natural language without writing SQL. |

## 2. Solution Components
This solution combines five FP&A capabilities on the Databricks platform, spanning governed assumption management, AI-driven forecasting, and portfolio analytics delivered through a unified application layer.

| Capability | Purpose | Databricks products |
|---|---|---|
| FP&A assumption governance | Capture, version, lock, and audit forecast assumptions with submitter attribution and rationale | Unity Catalog, Databricks Apps |
| P&L variance analysis | Reconcile actuals against plan with waterfall bridge decomposition and downstream impact callouts | Databricks Apps, Unity Catalog, Serverless SQL |
| AI-augmented financial forecasting | Generate forward-looking KPI forecasts and surface model-driven insights in natural language | Model Serving, Genie, AI/BI |
| Credit card portfolio performance monitoring | Track portfolio KPIs against forecast in real time and flag material deviations | Databricks Apps, Unity Catalog, Lakeflow |
| Channel acquisition analytics | Monitor funnel conversion and acquisition cost by channel with automated threshold alerts | Databricks Apps, Unity Catalog, Lakeflow |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind_with_review @ MED.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog · Lakebase roles | Analytical governance + operational access; unified identity |
| Store — OLTP | Lakebase (Postgres) | Low-latency app state, transactional reads/writes |
| Store — analytical | Delta Lake / UC tables | Governed system of record + analytics/ML |
| Sync | Lakebase ↔ lakehouse | Keep operational + analytical copies coherent |
| Intelligence | Model Serving · Genie · SQL | Endpoints the app calls |
| Experience | Databricks Apps | Interactive UI / API |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Operational | App reads/writes to Lakebase (OLTP) | app_sessions, transactions |
| Silver/Gold | Synced into the governed lakehouse; conformed + aggregated | orders, daily_activity |
| Serving | Governed endpoints the app calls back into | scoring_endpoint, genie_room |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| Synthetic raw extracts (demo-only) | Processor spend, GL/P&L bridge, channel acquisition, and macro rates | Bootstrap scripts generate and seed synthetic data directly into the bronze schema via SQL execution against a serverless SQL warehouse | One-time seed at environment setup; re-runnable idempotently via the setup flow |

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |


## 5. Modules in Detail
### Module 1 — Assumption Governance Workspace
**Purpose:** Provide a structured, auditable environment where FP&A contributors submit, justify, and lock the planning assumptions that drive the forecast. **Primary persona:** FP&A analyst, Line-of-Business CFO, Treasury/Marketing/Product contributor.
**Functionality:** Users create or update assumptions (rate, volume, spread, fee, etc.), attach a written rationale, and lock submissions with a timestamp; every create, lock, and unlock action is persisted as an immutable audit record so ownership and change history are always traceable. **Databricks products:** Databricks Apps (FastAPI + React front end), Unity Catalog (gold-layer assumption register and interaction-log audit table), Serverless SQL Warehouse (Statement Execution API for reads and writes).

---

### Module 2 — P&L Variance Analysis and Waterfall Bridge
**Purpose:** Surface the gap between actual and planned P&L results and decompose it into assumption-level drivers through a waterfall bridge. **Primary persona:** P&L owner, LoB CFO.
**Functionality:** The module renders a full actuals-vs-plan P&L with line-item variances and a waterfall chart that attributes the net variance to individual assumption movements, so finance leaders can immediately identify which drivers are on-side and which require action. **Databricks products:** Databricks Apps (visualization layer), Unity Catalog (gold-layer actuals-vs-plan and key-assumption bridge tables), Serverless SQL Warehouse.

---

### Module 3 — AI-Augmented Financial Forecasting
**Purpose:** Generate forward-looking KPI forecasts by running trained ML models against current assumptions and macro inputs, with natural-language interrogation of results. **Primary persona:** FP&A analyst, LoB CFO.
**Functionality:** Scoring models produce updated forecast KPIs whenever assumptions change; a Genie space lets non-technical users ask plain-English questions about forecast outputs, sensitivities, and scenario comparisons without writing SQL. **Databricks products:** Model Serving (forecast scoring models), Genie (natural-language analytics over forecast output tables), Unity Catalog (gold-layer forecast output KPI tables), Serverless SQL Warehouse, Databricks Apps.

---

### Module 4 — Credit Card Portfolio Performance Monitoring
**Purpose:** Track actual credit card portfolio metrics against forecast in real time and flag material deviations that require assumption review. **Primary persona:** Product CFO, FP&A analyst.
**Functionality:** The module presents performance-vs-forecast scorecards for key portfolio metrics (spend, revenue, credit loss, net interest margin) and surfaces downstream impact callouts when actuals diverge from plan by a configurable threshold. **Databricks products:** Databricks Apps, Unity Catalog (gold-layer performance-vs-forecast tables), Serverless SQL Warehouse, Lakeflow (pipelines ingesting and conforming synthetic processor and GL source data through the medallion layers).

---

### Module 5 — Channel Acquisition Analytics
**Purpose:** Monitor the funnel performance of each acquisition channel against plan and alert when conversion or cost metrics breach tolerance. **Primary persona:** Marketing contributor, FP&A analyst.
**Functionality:** Users see channel-level funnel metrics (impressions through booked accounts) alongside plan targets, with automated alerts surfaced in the UI when a channel's performance crosses a defined threshold, enabling rapid assumption updates upstream. **Databricks products:** Databricks Apps, Unity Catalog (gold-layer channel funnel and channel alert tables), Serverless SQL Warehouse, Lakeflow (pipelines conforming raw channel acquisition extracts into the silver and gold layers).

---

### Module 6 — Multi-Agent FP&A Copilot
**Purpose:** Orchestrate specialized AI agents to answer complex, cross-domain FP&A questions that span assumptions, forecasts, variance drivers, and portfolio data in a single conversational turn. **Primary persona:** LoB CFO, FP&A analyst (technical and non-technical).
**Functionality:** A Multi-Agent Supervisor routes user queries to purpose-built sub-agents (in the demo, covering areas such as macro rate impact, credit portfolio dynamics, and channel ROI) and synthesizes their responses into a coherent, cited answer; a Vector Search index over the assumption and forecast corpus enables retrieval-augmented grounding so answers reference current plan data. **Databricks products:** Agent Framework with Multi-Agent Supervisor, Model Serving (agent and sub-agent endpoints, FM API for LLM calls), Vector Search (retrieval index over FP&A corpus), Databricks Apps (chat interface), Unity Catalog (agent-accessible gold tables and interaction log).

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI installed and authenticated (`databricks auth login`); a Databricks workspace with Unity Catalog enabled, a serverless SQL warehouse, Model Serving capacity for the forecast models, and permissions to create catalogs and register models; `uv` (Python package manager) available locally; `apx` CLI available locally for building the Databricks App.

**Compute:** Serverless SQL warehouse (used by both the bootstrap scripts and the running application for Statement Execution API calls). Model training and agent deployment target Databricks Model Serving; no pinned interactive cluster is required.

```bash
# 1. Clone the repository and install dependencies
git clone <repo-url>
cd fpa-bank-demo-v2

# 2. Authenticate the CLI
databricks auth login

# 3a. Full setup: build the Unity Catalog medallion (bronze/silver/gold),
#     seed all tables, train the forecast models, and deploy the scoring
#     endpoints and agent -- idempotent, safe to re-run
uv run --group training python setup/setup.py --warehouse-id <WAREHOUSE_ID>

# --- OR ---

# 3b. Data foundation only (no model training dependencies):
#     runs the numbered SQL files in order to create and seed all
#     medallion tables
uv run python scripts/bootstrap_uc_assets.py <WAREHOUSE_ID>

# 4. Grant the app service principal read/write on the assumption register
#    and audit log tables so that lock/create operations and audit rows
#    persist to Unity Catalog
#    (run the appropriate GRANT statements in a notebook or SQL editor)

# 5. Build the Databricks App (React frontend + FastAPI backend)
apx build

# 6. Deploy the app bundle to the workspace
databricks bundle deploy -p <your-profile>

# 7. Push the built source to app compute
#    (bundle deploy alone does not update the running app)
databricks bundle run fpa-bank-demo-app -p <your-profile>

# 8. Set required environment variables on the Databricks App
#    (via the Apps UI or CLI):
#    FPA_BANK_DEMO_USE_UC=true
#    FPA_BANK_DEMO_WAREHOUSE_ID=<same warehouse id used in step 3>
#    Optional for production: FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY=false
```

**Validation:** After the app is running, confirm Unity Catalog connectivity by submitting a test assumption through the UI and then querying the audit log table via the interaction log API endpoint (`GET /api/fpa/interaction_log?limit=200`) or directly in a notebook. A row with a `create` action in the JSON payload column confirms that the app service principal has write access and that the Statement Execution API path is live. If UC is unreachable and `FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY` is `true`, the UI will still render using in-memory fixtures, which is a signal that warehouse credentials or grants need attention rather than a hard failure.

> **Note:** There are no Databricks Asset Bundles defined for the data foundation or model training steps. Those components (medallion table creation, seed data, model training, and Model Serving endpoint registration) are deployed exclusively through the setup scripts described in steps 3a/3b above and must be run manually before the app bundle is deployed.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Performance Efficiency** — Postgres-native OLTP for the app; lakehouse for analytics/ML.
- **Governance** — one governed analytical system of record behind the operational tier.
- **Reliability** — managed Postgres + coherent sync instead of a bolted-on external DB.
- **Production gap-fill (for IGs):** real auth/SSO, connection pooling + scaling, sync SLAs and
  conflict handling, backup/DR for the operational tier.

## 7. Project Plan & Timeline
| Phase | Activities | Outcome | Indicative duration |
|---|---|---|---|
| Foundation | Workspace + UC + access; deploy the demo | Running reference | 1-2 weeks |
| Data integration | Connect sources; map to the target tables; data quality | Production data flowing | 2-4 weeks |
| Hardening | Governance, CI/CD, observability, tuning | Production-ready | 2-3 weeks |
| Go-live | UAT, validation, cutover | Live | 1-2 weeks |

## 8. Professional Services Sizing
| Scenario | Scope | Indicative PS effort |
|---|---|---|
| Small | Supported sources, light governance, single environment | S |
| Medium | Some custom ingestion, multi-environment, standard governance | M |
| Large | Complex/custom integration, strict compliance, multi-region | L |

## 9. Resources & Next Steps
| Resource | Location |
|---|---|
| Source code | demo repository |
| Product documentation | docs.databricks.com |
| Guided build | Engage your Databricks Solutions Architect or a partner |

*Prepared by Databricks Field Engineering. Generated from the demo's `.demo-meta.yaml` + Unity Catalog schema.*
