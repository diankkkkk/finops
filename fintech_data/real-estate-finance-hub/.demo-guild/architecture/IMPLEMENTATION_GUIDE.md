# Real Estate Finance Intelligence Hub
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: real-estate-finance-hub demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App for the finance office of a single-family rental REIT that moves teams from descriptive dashboards to predictive scenario planning to prescriptive mitigation. Seven AI agents surface budget breaches, anomalies, and investor reporting needs—then execute the fix with one click. Interactive NOI scenario planning, Genie-grounded executive briefings, and AI-drafted board narratives all run over a governed property general-ledger star schema. |
| Intended audience | Teams pursuing NOI forecasting and scenario planning; Prescriptive budget-variance mitigation, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 45–60 minutes for the demo (including the data build); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Real estate finance intelligence demands a platform that can join structured general-ledger data with unstructured market commentary, run predictive models at scale, and surface results through governed, role-aware interfaces without stitching together a fragile multi-vendor stack. Databricks delivers this as a single Data Intelligence Platform: Delta Lake and Unity Catalog govern the property GL star schema and all derived financial tables in one place; Databricks SQL provides serverless, elastic query performance for interactive finance workloads; AI/BI Genie and AI/BI Dashboards turn that governed data into natural-language analytics and embedded BI views; Mosaic AI and Model Serving power scenario narration, agent reasoning, and chat; and Databricks Apps host the entire finance command center as a first-class, authenticated application. No external orchestration layer, no separate vector store, no identity patchwork.

**The problem this solves:**

Finance teams managing real estate portfolios are stuck in a reactive cycle: descriptive dashboards tell them what happened, but translating that into forward-looking decisions requires manual scenario modeling in spreadsheets, ad-hoc analyst requests for data pulls, and slow back-and-forth with asset managers before any mitigation action is taken. By the time a risk is quantified and communicated, the window to act has narrowed. This solution collapses that cycle into a single governed application where scenario planning, AI-generated insight, and agent-executed actions coexist over a live, auditable data foundation, moving the finance team from observation to prescriptive action in one session.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Finance analysts pull GL data manually and build scenario models in disconnected spreadsheets, with no audit trail or version control. | Interactive scenario planning runs directly over governed Delta Lake tables, with every assumption and output logged and reproducible. |
| Insight generation requires queuing analyst requests and waiting for dashboard refreshes that show only historical performance. | A Genie space for natural-language analytics and an AI/BI Dashboard deliver on-demand answers and narrated briefings grounded in live financial data. |
| Risk mitigation recommendations sit in slide decks; executing them requires separate workflows across multiple teams and tools. | A multi-agent layer orchestrates analysis and executes mitigation actions from within the same governed Databricks App, closing the loop from insight to action. |

## 2. Solution Components
This solution delivers five integrated capabilities across forecasting, mitigation, reporting, screening, and self-serve analytics, each grounded in Databricks-native products.

| Capability | Purpose | Databricks products |
|---|---|---|
| NOI forecasting and scenario planning | Project net operating income under user-defined rent, vacancy, and expense assumptions | Model Serving, Lakeflow, Unity Catalog |
| Prescriptive budget-variance mitigation | Identify budget variances and dispatch AI agents to recommend and execute corrective actions | Agent Bricks, Model Serving, Databricks Jobs, Unity Catalog |
| Agentic investor and board reporting | Generate narrative-driven investor and board packages from live financial data | Agent Bricks, Model Serving, Databricks Apps, Unity Catalog |
| Acquisition screening against cap-rate hurdle | Score candidate properties against configurable cap-rate and return thresholds | Model Serving, Lakeflow, Unity Catalog |
| Self-serve financial analytics | Let finance users query the general-ledger star schema in natural language | Genie, Databricks Apps, Unity Catalog |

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
| Synthetic property general-ledger star schema (demo-only) | Property-level GL detail, dimension tables for properties and geography, account hierarchy, and all derived financial tables including monthly financials, revenue and expense transactions, and property master records | Parquet seed files shipped in-repo, loaded into Unity Catalog Delta tables via a one-time setup script that builds the catalog and derives all downstream tables by SQL | Static seed; re-run the setup script to rebuild from source |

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
### Module 1 — NOI Forecasting and Scenario Planning
**Purpose:** Give finance teams a forward-looking view of Net Operating Income under user-defined economic assumptions. **Primary persona:** FP&A Analyst / Asset Manager.
**Functionality:** Users adjust drivers such as rent growth, vacancy, and expense escalation through interactive controls; the module recalculates property- and portfolio-level NOI projections in real time and surfaces the delta against the current budget. Forecast narratives are generated by a foundation model served through Model Serving, translating numerical outputs into plain-language commentary.
**Databricks products:** Serverless SQL Warehouse, Model Serving, Databricks Apps (Plotly Dash front end)

---

### Module 2 — Prescriptive Budget-Variance Mitigation
**Purpose:** Move beyond variance reporting by automatically diagnosing expense overruns and dispatching corrective actions through a coordinated agent layer. **Primary persona:** Controller / Finance Operations Manager.
**Functionality:** When a budget variance breaches a configured threshold, a Multi-Agent Supervisor orchestrates a set of specialized agents that identify root-cause line items, generate ranked mitigation options, and execute the highest-confidence action (such as flagging a vendor contract or adjusting a reserve allocation) without requiring manual handoffs. A run-history view records every agent decision and its outcome for audit purposes.
**Databricks products:** Mosaic AI Agent Framework (Multi-Agent Supervisor and task agents), Model Serving, Serverless SQL Warehouse, Databricks Apps

---

### Module 3 — Agentic Investor and Board Reporting
**Purpose:** Automate the production of narrative-rich investor and board packages grounded in live portfolio financials. **Primary persona:** Investor Relations Manager / CFO.
**Functionality:** A reporting agent retrieves current period financials, compares them against prior periods and benchmarks, and drafts a structured narrative report with key metrics, variance explanations, and forward guidance language, all narrated by a foundation model. The output can be reviewed, edited, and exported directly from the application.
**Databricks products:** Mosaic AI Agent Framework, Model Serving, AI/BI Genie (for governed metric retrieval), Serverless SQL Warehouse, Databricks Apps

---

### Module 4 — Acquisition Screening Against Cap-Rate Hurdle
**Purpose:** Rapidly evaluate prospective property acquisitions against portfolio cap-rate and return thresholds. **Primary persona:** Acquisitions Analyst / Portfolio Manager.
**Functionality:** Users input or upload candidate property financials; the module scores each asset against configurable cap-rate hurdles and return criteria, ranks the pipeline, and produces a concise screening summary with a pass/fail disposition and the key drivers behind each decision.
**Databricks products:** Model Serving, Serverless SQL Warehouse, Databricks Apps

---

### Module 5 — Self-Serve Financial Analytics (Natural Language to SQL)
**Purpose:** Let non-technical finance stakeholders query the property general-ledger data in plain English without writing SQL. **Primary persona:** Asset Manager / Finance Business Partner.
**Functionality:** A Genie space connected to the governed financial data model interprets natural-language questions, generates and executes the corresponding SQL, and returns results alongside a model-narrated explanation, enabling ad hoc analysis without analyst intermediation.
**Databricks products:** AI/BI Genie, Model Serving, Serverless SQL Warehouse, Databricks Apps

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.200+ (Asset Bundles support) installed and configured with a profile pointing to the target workspace; Unity Catalog enabled on the workspace; a Serverless SQL Warehouse provisioned (warehouse ID required at deploy time); Foundation Model APIs enabled (the workspace-hosted Claude endpoint is used for all AI features — no external API key required); an AI/BI Genie space and an AI/BI (Lakeview) dashboard configured in the workspace; permissions to create catalogs and schemas in Unity Catalog.

**Compute:** Serverless SQL Warehouse for all data foundation queries and app-serving SQL; the Databricks App runs as its own service principal on Databricks Apps serverless compute. No pinned Databricks Runtime cluster is required for the deploy path.

```bash
# 1. Clone the repository and install Python dependencies
git clone <repo-url> && cd <repo-dir>
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Build the data foundation
# Runs the data-build script: creates the catalog, loads the GL star schema
# (fact and dimension tables), derives all application tables by SQL,
# and seeds agent/scenario output tables into Unity Catalog
databricks python setup/01_build_data.py --profile <profile>

# 3. Deploy the Asset Bundle (app + scheduled agent jobs)
databricks bundle deploy -t dev -p <profile> --var warehouse_id=<warehouse-id>

# 4. Run the seed job (builds derived tables and the embedded BI dashboard)
databricks bundle run seed_job -t dev -p <profile>

# 5. Start the Databricks App
databricks bundle run finance_hub -t dev -p <profile>
```

**Validation:** Confirm the data foundation by verifying that the star schema tables and all derived application tables are present in Unity Catalog under the catalog created by the data-build script. Confirm the bundle deployment by checking that the app service and scheduled agent jobs appear in the workspace under their respective Databricks Apps and Jobs surfaces. Navigate to the running app URL returned by the `bundle run` command and verify that the Overview page loads, the persistent AI chat rail responds, and the Scenarios tab renders scenario output — these exercise the SQL Warehouse, the Claude serving endpoint, and the Genie integration in a single pass.

> **Note:** The AI/BI Genie space and the AI/BI (Lakeview) dashboard are not deployed via Asset Bundles. The Genie space must be created manually in the workspace and pointed at the application tables; the Lakeview dashboard is built and embedded separately. Rebranding (company name, logo, color scheme) is handled by editing the `BRAND_*` environment variables in the app configuration file — no code changes are required.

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
