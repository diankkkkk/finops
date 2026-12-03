# Buy-Side Office of the CFO — Demo Hub
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: buy-side-cfo-hub demo.

| Overview |  |
|---|---|
| What it is | A Databricks App that serves as a unified front door to three connected buy-side CFO demos: Fund Operations (NAV & reconciliation), LP/Investor Reporting (governed investor letters), and FP&A & Forecasting. The hub renders clickable module cards driven by a governed Unity Catalog registry table, so adding or retiring a demo is a row change rather than a code change. It frames the 'one platform, one governance layer' story before routing prospects to the relevant deep-dive demo. |
| Intended audience | Teams pursuing Demo launcher / portal; Buy-side fund operations, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Unity Catalog (Governance), Data Warehousing (Databricks SQL), Delta Lake). |
| Time to deploy | About 5 minutes for the demo (including the registry table build and bundle deploy); 2 to 4 weeks to a production deployment. |
| Built with | Databricks Apps, Unity Catalog (Governance), Data Warehousing (Databricks SQL), Delta Lake |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**
A stitched stack forces the buy-side CFO office to reconcile data across separate warehouses, document stores, and AI services, each with its own access controls and deployment lifecycle. Databricks eliminates that fragmentation. Delta Lake provides a single, versioned foundation for both structured fund data and unstructured investor documents. Unity Catalog enforces one governance layer across every asset, so permissioning a new module never means re-wiring security in a separate system. Databricks SQL delivers low-latency warehousing for NAV, expense, and performance queries. Databricks Apps host each use-case front end natively on the same platform, and a Unity Catalog-backed registry means adding or retiring a module is a metadata change, not an engineering project. One platform, one control plane, elastic compute on demand.

**The problem this solves:**
Buy-side CFO teams in wealth and alternative investment management typically operate across disconnected tools: fund accounting systems that do not talk to FP&A models, LP reporting that is assembled manually from multiple data pulls, and no single entry point for the analysts and executives who need all three. The result is slow close cycles, inconsistent numbers across reports, and a CFO organization that spends its time managing data rather than acting on it. This solution consolidates Fund Operations, LP Investor Reporting, and FP&A into a single governed hub, so any stakeholder can navigate to the relevant capability instantly and trust that every module draws from the same governed data layer.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Fund Operations, LP reporting, and FP&A live in separate tools with no shared data layer, forcing manual reconciliation before any cross-functional analysis. | A unified Databricks App hub surfaces all three capabilities from one governed entry point, with each module reading from a shared Unity Catalog data layer. |
| Adding or retiring a reporting module requires code changes, redeployment, and re-validation of access controls across multiple systems. | Module inventory is managed as governed metadata in Unity Catalog, so updates are configuration changes with no redeployment required. |
| Analysts and executives navigate multiple disconnected applications, increasing the risk of working from inconsistent or stale data. | A single launcher directs every user to the correct live application, ensuring consistent, governed data access across all CFO use cases. |

## 2. Solution Components
The solution assembles five capabilities across the Buy-Side Office of the CFO suite, each backed by purpose-built Databricks products and unified under a single governance layer.

| Capability | Purpose | Databricks products |
|---|---|---|
| Demo launcher portal | Single entry point that surfaces all CFO use-case modules and routes users to the relevant live application | Databricks Apps, Unity Catalog |
| Registry-driven content management | Governs demo metadata (titles, status, product tags, live links) so the portal updates via data, not code | Unity Catalog |
| Buy-side fund operations | NAV calculation, reconciliation, and performance attribution across fund positions | Lakeflow, Unity Catalog, Genie |
| LP investor reporting | Governed, multi-agent generation of investor letters with audit-ready sourcing | Agent Bricks (Multi-Agent Supervisor), Vector Search, Model Serving, Unity Catalog |
| FP&A and forecasting | Expense management, unit economics analysis, and forward-looking financial forecasting | Genie, Model Serving, Lakeflow, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — scaffold_review @ LOW.)*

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
The source list provided is empty; this hub has no external data sources — it reads only from an internal Unity Catalog registry table that is populated at deploy time. There are no rows to include in a source systems table.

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
### Module 1 — Demo Hub Portal

**Purpose:** Provide a single, governed entry point that surfaces all Office of the CFO use cases in one place. **Primary persona:** Sales engineer or customer champion running a discovery or proof-of-concept session.

**Functionality:** A user opens the hub and sees a card for each available use case, each card driven by a registry table in Unity Catalog that holds the title, tagline, status, and product tags for that module; clicking a card launches the corresponding live demo in a new tab. Adding or retiring a use case requires only a row change in the registry, not a code change.

**Databricks products:** Databricks Apps, Unity Catalog

---

### Module 2 — Fund Operations (NAV, Reconciliation, and Performance Attribution)

**Purpose:** Automate the daily fund operations workflow covering net asset value calculation, position reconciliation, and performance attribution. **Primary persona:** Fund operations analyst or controller.

**Functionality:** The module ingests trade, position, and market data through Lakeflow pipelines, applies reconciliation logic to surface breaks, and produces NAV and attribution outputs that are governed and auditable in Unity Catalog. Users interact with results through a Databricks App front end that surfaces exceptions and drill-down analytics.

**Databricks products:** Lakeflow, Unity Catalog, Databricks Apps, Genie

---

### Module 3 — LP and Investor Reporting

**Purpose:** Generate accurate, governed investor letters and reporting packages for limited partners at scale. **Primary persona:** Investor relations officer or CFO.

**Functionality:** A Multi-Agent Supervisor orchestrates specialized agents that retrieve fund data, pull relevant context from a Vector Search index over the document corpus, and draft narrative investor letters; a human reviewer can inspect, edit, and approve each letter before distribution through the Databricks App front end.

**Databricks products:** Mosaic AI Agent Framework (Multi-Agent Supervisor), Vector Search, Model Serving, Unity Catalog, Databricks Apps

---

### Module 4 — FP&A, Expense Management, and Forecasting

**Purpose:** Deliver integrated financial planning and analysis covering expense management, unit economics, and forward-looking forecasts. **Primary persona:** FP&A analyst or Head of Finance.

**Functionality:** Lakeflow pipelines consolidate actuals from source systems into a governed data model; a forecasting model served through Model Serving produces rolling projections, and a Genie space lets finance users ask natural-language questions against actuals and forecasts without writing SQL.

**Databricks products:** Lakeflow, Model Serving, Genie, Unity Catalog, Databricks Apps

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Python 3.8+, Node.js (for local dev only), Databricks CLI configured with a profile that has access to the target workspace, a running SQL warehouse, and Unity Catalog enabled in the workspace.

**Compute:** Serverless SQL warehouse (passed via `--warehouse-id`); no cluster runtime pinning required for the hub itself.

```bash
# 1. Clone the repository and install dependencies
git clone <hub-repo-url>
cd <hub-repo-directory>
pip install -r requirements.txt   # or equivalent setup dependencies

# 2. Build the data foundation and deploy the app (single idempotent command)
python3 setup/setup.py \
  --profile <databricks-cli-profile> \
  --warehouse-id <sql-warehouse-id> \
  --workspace-id <apps-workspace-id> \
  --catalog <target-catalog> \
  --schema <target-schema> \
  --app-name <app-name>
```

**Validation:** A successful run exits without error and the Databricks App becomes reachable at its workspace URL. Confirm by opening the app and verifying that the three module cards render with titles, taglines, and live links populated from the registry table. To tear down cleanly and confirm no orphaned resources remain, run the teardown script (`python3 setup/teardown.py --profile <profile> --warehouse-id <id> --yes`) and verify it completes without errors.

> **Note:** No Databricks Asset Bundles are defined for this solution. The setup script handles all provisioning directly, including creating the Unity Catalog registry table and deploying the Databricks App. There are no bundle-managed jobs, pipelines, or Model Serving endpoints to validate separately.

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
