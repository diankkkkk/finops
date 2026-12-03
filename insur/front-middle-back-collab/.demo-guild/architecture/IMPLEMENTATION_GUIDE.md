# Front-Middle-Back Office Collaboration for Insurance
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: front-middle-back-collab demo.

| Overview |  |
|---|---|
| What it is | Demonstrates how four insurance personas—Actuary, Portfolio Manager, Operations, and Finance—collaborate on a single Databricks platform to detect an asset/liability duration mismatch, submit a mandate change with AI assistance, reconcile IBOR/ABOR breaks, and approve resolutions. The demo shows role-scoped data access, AI-powered decision support with live web search via MCP, and operational write-back to a managed Postgres layer, all without copying data between teams. |
| Intended audience | Teams pursuing Asset-Liability Management; Portfolio Mandate Management, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Mosaic AI / GenAI, Model Serving, Machine Learning (MLflow), Unity Catalog (Governance), Lakebase). |
| Time to deploy | About 45–60 minutes for the demo (including synthetic data generation and agent deployment); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Mosaic AI / GenAI, Model Serving, Machine Learning (MLflow), Unity Catalog (Governance), Lakebase |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Insurance workflows spanning actuarial, front office, operations, and finance fail at the seams because each team owns a separate tool and a separate copy of the data. Databricks eliminates those seams by providing a single Data Intelligence Platform where structured portfolio and liability data sits in Unity Catalog alongside unstructured research, governed by one access model and one business vocabulary. Lakebase delivers transactional write-back so status changes are visible instantly across teams rather than at the next batch window. Mosaic AI and Model Serving power an agentic portfolio companion that can reach external market data via MCP, while AI/BI Genie and AI/BI Dashboards give every persona natural-language and visual analytics over the same governed tables. Databricks Apps surfaces role-scoped experiences without moving data, and MLflow tracks every model artifact end to end. No stitched stack required.

**The problem this solves:**

Life and annuity insurers manage general-account assets against long-dated policy liabilities across four teams, each working in its own tool. When an asset/liability duration mismatch surfaces, the remediation travels by email and spreadsheet: the actuary flags it in one system, the portfolio manager researches and edits the mandate in another, operations reconciles IBOR against ABOR in a third, and finance approves adjustments it cannot trace to the original finding. Every hand-off creates a data copy, introduces delay, and lets definitional drift accumulate around terms like "duration" or "break." This solution collapses that chain into a single governed platform, cutting cycle time from detection to approved mandate change and giving every team a consistent, role-scoped view of the same data.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Actuarial, portfolio, operations, and finance teams each maintain separate tools and data copies, so a duration mismatch triggers a multi-day chain of emails and spreadsheets before any mandate change is approved. | All four personas work from the same Unity Catalog data under role-scoped access, so a mismatch detected by the actuary flows to an approved mandate change and reconciled breaks within a single governed session. |
| Portfolio managers research market outlook manually and edit mandates in disconnected systems, with no audit trail linking the market rationale back to the original ALM finding. | An AI companion powered by Model Serving and Mosaic AI, with live external market data via MCP, assists the portfolio manager in-context and logs every interaction to MLflow, keeping the full decision chain traceable. |
| Operations logs IBOR/ABOR break root causes in a separate tool, and finance sees reconciliation status only after a batch hand-off, delaying approvals and obscuring trends. | Break root causes are written directly to Lakebase as they are recorded, so finance sees pending approvals instantly and reviews reconciliation trends through AI/BI Dashboards with no batch lag. |

## 2. Solution Components
This solution delivers five cross-functional capabilities for life and annuity insurers, each built on Databricks-native products and governed through a single Unity Catalog schema shared across actuarial, front-office, middle-office, and finance personas.

| Capability | Purpose | Databricks products |
|---|---|---|
| Asset-Liability Management Analytics | Detect duration mismatches between general-account assets and policy liabilities through natural-language queries and trigger rebalance requests directly from the insight | Genie, Agent Bricks (Databricks One chat), Lakeflow, Unity Catalog |
| Portfolio Mandate Management | Allow portfolio managers to review client mandates and positions, consult an AI companion grounded in live portfolio data and external market context, and submit mandate changes | Databricks Apps, Model Serving, Mosaic AI Agent Framework, Foundation Model APIs, Unity Catalog |
| IBOR/ABOR Reconciliation Workflow | Surface daily book-of-record breaks to operations staff, support root-cause investigation via natural-language queries, and record dispositions in real time with no batch hand-off | Databricks Apps, Lakebase, Genie, Unity Catalog |
| Cross-Team Workflow Automation | Route rebalance requests and reconciliation break approvals across personas in a single session, with each status change immediately visible to downstream teams | Databricks Apps, Lakebase, Lakeflow, Unity Catalog |
| Role-Based Data Governance | Enforce persona-scoped data access and a shared business vocabulary (duration, exposure, break) so every team reads the same tables under consistent definitions | Unity Catalog, Databricks Apps |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind @ HIGH.)*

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

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| genie_space | Natural-language analytics over the solution's gold tables |
| knowledge_assistant | Agent Bricks agent in Databricks One chat, linked as <host> Created over liability data. |
| lakeview_dashboard | Curated dashboards over the gold tables |
| databricks_app | Interactive front end for the solution |
| mlflow_experiment | Tracks model experiments and the certified champion |
| uc_registered_model | Registered UC model created by the setup job. Endpoint ftb-portfolio-agent-<target> deploy |
| job | Orchestrates the data build and scheduled runs |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic security master, portfolio mandates, and reconciliation breaks | Reference data for securities, client portfolio mandates, and the initial population of IBOR/ABOR reconciliation breaks | Generated in-process by a reference-data generation script using a fixed random seed; written directly to Unity Catalog Delta tables via a serverless setup job | Once at environment setup; deterministic and reproducible (demo-only/synthetic) |
| Synthetic positions, transactions, and liability data | Daily position and transaction history across portfolios and securities; seriatim policy in-force records with multi-year cash-flow projections | Derived from the reference data by simulation notebooks in the same serverless setup job; written to Unity Catalog Delta tables | Once at environment setup; covers a multi-month simulation window (demo-only/synthetic) |
| Tavily web search (external) | Real-time market commentary and macroeconomic context used by the portfolio AI companion | Queried at inference time via a Unity Catalog HTTP connection configured as an MCP tool; called by the portfolio agent on Model Serving | On-demand, per agent invocation |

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
### Module 1 — Asset-Liability Management Analytics

**Purpose:** Give actuaries a natural-language interface to detect duration mismatches between general-account assets and long-dated policy liabilities. **Primary persona:** Actuary.

**Functionality:** The actuary asks plain-English questions about liability and asset duration alignment and receives grounded, data-backed answers that surface mismatches; when a gap is confirmed, the actuary triggers a rebalance request directly from the same session. A Lakeflow pipeline link surfaces the liability data aggregation lineage for transparency.

**Databricks products:** Genie (natural-language analytics over liability and asset holdings data), Databricks One (AI chat powered by an Agent Bricks agent), Lakeflow (liability data aggregation pipeline), Unity Catalog (role-scoped access to liability and asset tables)

---

### Module 2 — Portfolio Mandate Management

**Purpose:** Enable portfolio managers to review client mandates, model the impact of proposed changes with AI assistance, and submit approved mandate updates within a governed workflow. **Primary persona:** Portfolio Manager.

**Functionality:** The portfolio manager opens a client request, reviews the current mandate and live position data, and interacts with an AI companion to explore how adjusting mandate parameters affects expected outcomes; the companion draws on both internal portfolio data and real-time external market context before the manager submits the change for execution. In the demo, this flow is illustrated for a pension fund client with a target-duration adjustment scenario.

**Databricks products:** Databricks Apps (portfolio requests front end), Mosaic AI Agent Framework with Model Serving (AI companion endpoint), Foundation Model APIs (response generation), MCP external tool integration via a Unity Catalog connection (live web search for market context), Unity Catalog (model registry and governed data access), SQL warehouse (on-behalf-of-user query execution)

---

### Module 3 — IBOR/ABOR Reconciliation Workbench

**Purpose:** Provide investment operations analysts with a structured workspace to investigate, root-cause, and action daily breaks between the Investment Book of Record and the Accounting Book of Record. **Primary persona:** Operations Analyst.

**Functionality:** The analyst views the current day's in-flight breaks filtered by status, uses an embedded Genie query interface to investigate individual discrepancies against live position and holdings data, records a categorized root cause, and submits the break for finance approval, with every status change written immediately to the operational store.

**Databricks products:** Databricks Apps (reconciliation front end), Lakebase (Postgres operational store for low-latency read/write of break records), Genie (embedded natural-language investigation of break data), Unity Catalog (governed access to position and holdings tables)

---

### Module 4 — Reconciliation Approval and Trend Insights

**Purpose:** Allow finance reviewers to approve root-caused reconciliation breaks and monitor resolution trends through governed analytics. **Primary persona:** Finance Reviewer.

**Functionality:** The finance reviewer sees only breaks in a pending-approval state, approves or rejects each with a traceable record, and then consults an AI/BI dashboard to track break volumes, days-to-close, and root-cause distributions over time.

**Databricks products:** Databricks Apps (reconciliation front end, finance view), Lakebase (shared operational store ensuring zero-latency visibility into operations-submitted updates), AI/BI dashboards (reconciliation trend analytics), Unity Catalog (role-scoped data access)

---

### Module 5 — Cross-Team Workflow Automation

**Purpose:** Automate the end-to-end hand-off of work items, status changes, and data updates across actuarial, front-office, operations, and finance teams without data copies or batch delays. **Primary persona:** All personas (workflow infrastructure).

**Functionality:** Each action taken in any persona's application, from a rebalance request submission to a break status change, is written back to the shared operational and analytical stores in real time, so downstream personas see current state immediately; the setup and teardown lifecycle for all components is managed as a single deployable unit.

**Databricks products:** Lakebase (real-time operational state shared across apps), Lakeflow (data pipeline orchestration for liability and position data), Databricks Asset Bundles (unified deployment and lifecycle management of all apps, jobs, and the agent endpoint), Model Serving (agent endpoint lifecycle managed by the Agent Framework)

---

### Module 6 — Role-Based Data Governance and Persona Routing

**Purpose:** Enforce role-scoped data access and route each persona to their relevant tools, dashboards, and Genie spaces from a single entry point. **Primary persona:** All personas (platform capability).

**Functionality:** A persona-switcher application presents each user with only the data, applications, Genie spaces, and dashboards appropriate to their role; Unity Catalog column- and table-level permissions ensure that the same underlying tables surface different scopes of data depending on the authenticated identity, with a shared business vocabulary (duration, exposure, break) applied consistently across all views.

**Databricks products:** Databricks Apps (role assignment and navigation front end), Unity Catalog (fine-grained access control, shared schema, and business ontology across all personas), Genie (persona-specific natural-language analytics spaces), AI/BI dashboards (persona-specific operational and investment analytics)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Unity Catalog with `CREATE SCHEMA` on the target catalog; serverless compute for jobs and notebooks; Databricks Apps with on-behalf-of-user authorization (`sql` scope) enabled; a Lakebase database instance with a Postgres role that can create schemas; Model Serving, Mosaic AI Agent Framework, and Foundation Model APIs (the agent uses `databricks-claude-3-7-sonnet`; response drafting uses `databricks-meta-llama-3-1-405b-instruct`); a SQL warehouse you can `CAN_USE`; a Unity Catalog HTTP connection flagged as an MCP connection with the Tavily API key held in a Databricks secret scope (not inline); Genie and AI/BI dashboards (optional, for persona links). Databricks CLI v1.18.0 or later with bundle support for app `config` and `user_api_scopes`; bash and Python 3 locally.

**Compute:** Serverless jobs and notebooks throughout. The apps run on Databricks Apps (Flask). No pinned interactive cluster is required.

```bash
# 1. Clone the repository and authenticate
git clone https://github.com/databricks-field-eng/front-middle-back-collab.git
cd front-middle-back-collab
databricks auth login -p <profile>

# 2. Create shared prerequisites manually (once per workspace):
#    - Target UC catalog
#    - SQL warehouse
#    - Lakebase instance and database
#    - UC HTTP connection for Tavily MCP web search (flagged as MCP; API key in a secret scope)
#    See MANUAL_DEPLOY.md for click paths.

# 3. Set required variables in databricks.yml under targets.<name>.variables
#    (at minimum: warehouse_id, lakebase_instance, lakebase_database).
#    Then validate the bundle configuration:
databricks bundle validate -t dev -p <profile>

# 4. Build from zero: deploys the bundle (apps, Genie spaces, dashboards, jobs), runs the setup job, and
#    starts the three apps. The bundle creates Portfolio Requests and Reconciliation; Role Assignment is
#    created too, except on `fins`, where it's bound to the existing front-middle-back-collab app.
#    The setup job creates the UC schema; generates synthetic reference data (security master,
#    portfolio mandates, reconciliation breaks per industry), positions, transactions, and liability
#    cash flows; and loads the breaks into Lakebase and grants the Reconciliation app access.
setup/setup.sh dev -p <profile>

# 5. Tear down when finished (deletes both schemas, then the apps, Genie spaces, dashboards and jobs;
#    on `fins`, unbind role_assignment first to keep the front-middle-back-collab app):
setup/teardown.sh dev -p <profile>
```

**Validation:** Run `databricks bundle summary -t dev -p <profile>` to retrieve the URLs for the three apps, two Genie spaces and two dashboards. Then confirm end-to-end health with three spot checks: (1) open the Role Assignment app, select the Actuarial persona, and verify that role-scoped tables are visible; (2) open the Reconciliation app and confirm that the latest valuation date shows open breaks; (3) open the Portfolio Requests app, load a client (in the demo, *Alpha Pension Fund*), and send the AI companion a question to confirm the Foundation Model endpoint responds.

**Note on components not deployable via Asset Bundles:** The bundle deploys the three apps (creating two and, on `fins`, binding Role Assignment to the existing `front-middle-back-collab` app), both Genie spaces, both AI/BI dashboards and the Lakeflow Designer pipeline job. The Designer file's source tables are hard-coded as `insur.front_middle_back_collab.*`, so edit them before deploying to any other catalog or schema (see MANUAL_DEPLOY.md). The following must be created manually:

- The Agent Bricks agent in Databricks One chat for ALM Q&A

Any link variable left at its default (`none`) is hidden automatically in the Role Assignment app. The five `bu_demo_*` persona groups are also provisioned manually: create them as account-level groups, make the Role Assignment app's service principal Group Manager on each, and set their IDs in the `*_group_id` variables (see MANUAL_DEPLOY.md).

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
