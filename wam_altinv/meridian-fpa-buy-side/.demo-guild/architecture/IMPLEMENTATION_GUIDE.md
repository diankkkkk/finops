# Meridian FP&A Command Center — Buy-Side CFO Demo
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies:  meridian-fpa-buy-side demo.

| Overview |  |
|---|---|
| What it is | A fully deployable Databricks App that demonstrates a next-generation FP&A workflow for a buy-side asset manager's CFO, covering expense ratio analysis, unit economics, continuous reforecasting, Investor Day preparation, and an autonomous FP&A agent. The demo shows how Databricks collapses a 2–3 week manual variance close into a governed, AI-assisted workflow with every number traceable through Unity Catalog. It advances from 'the number moved' through 'here's exactly why' to 'the agent runs the next cycle with a human in command.'. |
| Intended audience | Teams pursuing FP&A & expense management; AI-assisted variance analysis, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), Machine Learning (MLflow), Mosaic AI / GenAI, AI/BI Genie, Unity Catalog (Governance)). |
| Time to deploy | About 1 hour for the demo (including the data build); 3 to 6 months to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), Machine Learning (MLflow), Mosaic AI / GenAI, AI/BI Genie, Unity Catalog (Governance) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Buy-side FP&A intelligence fails when structured cost data lives in one system, unstructured context lives in another, and the models that connect them live nowhere governed. Databricks eliminates that fragmentation. Delta Lake and Unity Catalog provide a single governed foundation for fund-level expense, allocation, and forecast data alongside the semantic layer and AI-generated narratives that make it interpretable. Databricks SQL delivers low-latency analytics directly against that governed layer. MLflow tracks and governs the forecasting models; Model Serving operationalizes them at scale. A Genie space exposes natural-language querying to finance users without SQL. Mosaic AI agents orchestrate autonomous FP&A workflows with human oversight. A Databricks App ties every capability into one coherent, access-controlled experience, with no stitching, no data copies, and no governance gaps across the stack.

**The problem this solves:**

Buy-side finance teams face a recurring crisis: a cost metric moves, the board wants an explanation in hours, and the team is manually reconciling ledger exports, fund allocations, and narrative commentary across disconnected tools. The result is slow, error-prone variance analysis, reforecasts built on stale assumptions, and no credible path to autonomous planning cycles. This solution replaces that workflow with a governed, AI-augmented FP&A command center that delivers instant variance attribution by fund and strategy, AI-generated board-ready narratives, on-demand reforecasting, and a supervised agentic layer that can own the next planning cycle end to end.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Expense variance analysis is assembled manually from ledger exports and spreadsheets, taking days and introducing reconciliation risk. | A governed semantic layer over Delta Lake surfaces fund- and strategy-level variance attribution instantly, with AI-generated narratives ready for board review. |
| Reforecasting requires a finance analyst to rebuild assumptions by hand each cycle, with no auditability of model inputs or outputs. | An AI forecasting function governed by MLflow and Unity Catalog produces auditable, on-demand reforecasts directly against the live data layer. |
| Finance users depend on data or engineering teams to answer ad hoc cost questions, creating bottlenecks before high-stakes deadlines. | A Genie space for natural-language analytics lets FP&A users query fund economics in plain English, with a Mosaic AI agent available to own routine planning tasks autonomously. |

## 2. Solution Components
The solution assembles five tightly integrated capabilities on Databricks, covering the full FP&A lifecycle from daily expense monitoring through autonomous agent-driven close cycles.

| Capability | Purpose | Databricks products |
|---|---|---|
| FP&A and expense management | Unified KPI views and fund-level unit economics surfaced in an interactive dashboard | Databricks Apps, Unity Catalog, Serverless SQL |
| AI-assisted variance analysis | Natural-language explanation of expense-ratio movements, generated inline against live data | Genie, AI-generated SQL narratives via Model Serving |
| Continuous reforecasting | Automated forward projections refreshed against actuals using a semantic reforecast function | Lakeflow, Unity Catalog functions, Model Serving |
| Investor Day preparation | Board-ready narrative summaries and variance commentary produced on demand | Genie, Model Serving, Vector Search |
| Autonomous finance agent | Human-supervised agent that executes multi-step FP&A tasks end-to-end with tool use | Agent Bricks (Multi-Agent Supervisor), Model Serving, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_bi_genie_analytics` — bind_with_review @ MED.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | Grants, RLS/CLS, lineage to tile/answer, certified metrics |
| Store | Delta Lake / UC gold tables | Well-modeled marts / dims+facts |
| Semantics | Genie instructions · metric views · comments | Grounding for trustworthy NL answers |
| Serve | Databricks SQL | Query execution for BI + Genie |
| Experience | AI/BI Dashboards · Genie | Canonical visuals + NL querying |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | (upstream) raw → conformed | (from bound ingestion pattern) |
| Gold | Well-modeled marts with certified metrics + descriptions | sales_mart, kpi_metrics |
| Semantic | Genie grounding + dashboard datasets | genie_room, dashboard_ds |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic data generator | Fund-level expense transactions, cost allocations, AUM figures, and unit economics used to populate all FP&A tables | Python-based data generation script writes Parquet files that are loaded into Unity Catalog Delta tables via a setup pipeline | Generated once at deployment; re-run on demand (demo-only / synthetic) |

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
### Module 1 — FP&A Dashboard and Expense Management
**Purpose:** Give the CFO and FP&A team a real-time view of firmwide expense ratios, unit economics, and fund-level cost attribution. **Primary persona:** VP of FP&A / CFO.
**Functionality:** Users explore actuals versus budget across expense categories, funds, and strategies, with KPI views surfaced through a serverless SQL semantic layer that ensures every metric ties out consistently. The dashboard serves as the command-center entry point before any deeper analysis or reforecast work begins.
**Databricks products:** Databricks Apps (React/FastAPI front end), Databricks SQL (serverless warehouse, KPI semantic layer views)

---

### Module 2 — AI-Assisted Variance Analysis
**Purpose:** Automatically generate plain-language narratives explaining why key metrics — particularly the expense ratio — moved, so the FP&A team can defend variances to the board without manual write-ups. **Primary persona:** VP of FP&A.
**Functionality:** For any selected period or fund slice, the module invokes AI-generated variance narratives built into the semantic layer, producing a structured explanation of cost drivers, offsets, and materiality that can be reviewed and promoted directly into board materials.
**Databricks products:** Databricks SQL (AI narrative functions in the semantic layer), Databricks Apps (narrative display and review UI)

---

### Module 3 — Continuous Reforecasting
**Purpose:** Replace the manual, spreadsheet-driven reforecast cycle with a model-driven, always-current projection that the FP&A team can refresh on demand. **Primary persona:** VP of FP&A.
**Functionality:** A forecasting function embedded in the semantic layer ingests actuals to date and produces updated full-year projections by fund and expense category; users can adjust assumptions through the app and immediately see the revised outlook.
**Databricks products:** Databricks SQL (AI forecast function in the semantic layer), Databricks Apps (scenario input and projection display), Model Serving (forecast model endpoint backing the reforecast function)

---

### Module 4 — Natural-Language Analytics (Ask the Data)
**Purpose:** Let finance users query the full expense and unit-economics dataset in plain English without writing SQL, accelerating ad hoc board-prep research. **Primary persona:** VP of FP&A / CFO.
**Functionality:** A Genie space grounded in the FP&A semantic layer answers questions such as "Which strategies drove the expense ratio increase this quarter?" and returns data-backed answers with supporting figures, enabling rapid iteration during board preparation.
**Databricks products:** AI/BI Genie (natural-language analytics space over the semantic layer), Databricks SQL (serverless warehouse)

---

### Module 5 — Investor Day Preparation
**Purpose:** Consolidate the outputs of variance analysis, reforecasting, and ad hoc queries into a coherent, board-ready narrative package under time pressure. **Primary persona:** VP of FP&A / CFO.
**Functionality:** Users assemble approved variance narratives, updated forecast figures, and fund-level commentary into a structured summary view designed for export or presentation, reducing the last-mile effort before a board or investor meeting.
**Databricks products:** Databricks Apps (summary assembly and export UI), Databricks SQL (semantic layer providing consistent, auditable figures)

---

### Module 6 — Autonomous Finance Agent
**Purpose:** Delegate routine FP&A cycle tasks — variance investigation, reforecast refresh, narrative drafting — to a supervised AI agent that operates across the full data and tool surface. **Primary persona:** VP of FP&A (as supervisor).
**Functionality:** The agent accepts a high-level objective (for example, "prepare the monthly close package"), decomposes it into sub-tasks, calls the appropriate tools (SQL queries, forecast functions, narrative generation), and returns results for human review and approval before any output is promoted.
**Databricks products:** Mosaic AI Agent Framework (FP&A agent with tool-calling), Model Serving (agent and underlying model endpoints), Databricks Apps (human-in-the-loop review and approval UI), Databricks SQL (tools the agent calls against the semantic layer)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI authenticated to the target workspace (`databricks auth login --host <your-workspace-host> --profile <your-profile>`). A `CREATE CATALOG` grant on the workspace, or an admin-provisioned catalog with `ALL PRIVILEGES` granted to you. Python 3 with a virtual environment (`python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`). Node 18+ and npm for the frontend build step.

**Compute:** Serverless SQL warehouse (passed at deploy time via `--warehouse-id`). No pinned Databricks Runtime cluster is required for the setup path.

```bash
# 1. Authenticate the CLI (if not already done)
databricks auth login --host <your-workspace-host> --profile <your-profile>

# 2. Install Python dependencies
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

# 3. Run the unified setup script — generates synthetic data, loads Unity Catalog tables,
#    builds the semantic layer (KPI views, UC functions), deploys the reforecast and
#    AI-narrative SQL layers, builds the React/Vite frontend, and deploys the Databricks App.
#    The script is idempotent and safe to re-run.
python3 setup/setup.py \
  --profile <your-profile> \
  --warehouse-id <your-warehouse-id> \
  --catalog <your-catalog> \
  --schema <your-schema> \
  --app-name <your-app-name>
```

**Validation:** A successful run of the setup script confirms end-to-end deployment: synthetic data generated and loaded to Unity Catalog Delta tables, semantic-layer views and `ai_forecast()` UC function registered, AI variance narratives built, frontend compiled, and the Databricks App live. To tear down all resources without orphans, run the teardown script: `python3 setup/teardown.py --profile <profile> --warehouse-id <id> --yes`.

> **Note:** No Databricks Asset Bundles (`databricks.yml` is present in the repo as a thin wrapper) are used as the primary deployment mechanism. The setup script is the authoritative deploy path. The Genie space ("Ask Meridian") and its context configuration are not deployed programmatically and must be created manually in the AI/BI Genie UI using the context document provided in the repository.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Governance** — NL answers and BI share one governed semantic layer and access model.
- **Operational Excellence** — certified metrics prevent metric drift across teams.
- **Cost** — serverless SQL scales to concurrency without a fixed BI cluster.
- **Production gap-fill (for IGs):** curate + certify the full metric set, tune Genie instructions,
  add RLS/masking, and establish a semantic-layer review process.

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
