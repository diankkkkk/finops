# Buy-Side Fund Operations Hub (CFO Office)
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: cap-markets-buy-side-fund-ops demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App that replaces custodian-feed-and-Excel fund operations with a governed, real-time integrity layer. It covers four scenes: real-time NAV traced to source systems, AI-powered reconciliation break detection and one-click resolution, performance attribution with sector/security drill-down and full data lineage, and audit-ready month-end NAV pack generation with four-eyes approval and governed distribution. An embedded AI assistant, Morning Brief, LP investor letter generator, and in-app Unity Catalog browser round out the experience. |
| Intended audience | Teams pursuing NAV calculation & reconciliation; AI-powered break detection & resolution, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Lakebase, Mosaic AI / GenAI, AI/BI Genie, AI/BI Dashboards, Unity Catalog (Governance)). |
| Time to deploy | About 20–30 minutes for the demo (including synthetic data generation and bundle deploy); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Lakebase, Mosaic AI / GenAI, AI/BI Genie, AI/BI Dashboards, Unity Catalog (Governance) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**
Fund operations data is inherently multi-modal: structured position and NAV records, custodian feeds, accrual tables, and unstructured audit narratives all need to coexist under a single governance layer. Databricks delivers that on one platform. Delta Lake and Lakeflow pipelines ingest and version every source feed with full lineage; Unity Catalog enforces access controls and data contracts across every downstream consumer. Lakebase provides the low-latency transactional store the application tier reads directly, while SQL warehouses serve governed analytics. Mosaic AI powers break classification, resolution proposals, and narrative generation without moving data outside the platform. AI/BI Genie and AI/BI Dashboards surface governed metrics to finance users without bespoke BI tooling. Databricks Apps hosts the entire CFO-facing experience in the same security perimeter. No stitched stack, no reconciliation of reconciliation systems.

**The problem this solves:**
Fund operations at alternative asset managers typically runs across custodian portals, middle-office systems, and spreadsheets that are manually assembled at month-end. NAV breaks surface late, resolution is undocumented, performance attribution lives in a separate system from the NAV data it depends on, and audit packs are assembled by hand under deadline pressure. Regulatory recordkeeping requirements demand point-in-time reproducibility that file-based workflows cannot reliably provide. This solution replaces that assembly process with a governed, real-time integrity layer: automated break detection and AI-assisted resolution, attribution on the same dataset as NAV, durable point-in-time reconstruction, and audit-ready packs with four-eyes approval and governed distribution.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| NAV breaks are discovered manually by comparing custodian reports against internal records in spreadsheets, with no systematic classification or audit trail. | Lakeflow pipelines continuously reconcile internal and custodian NAV; an AI-powered break queue auto-classifies each break by type and severity and proposes resolutions with a full approval audit trail. |
| Performance attribution runs in a separate system from NAV data, requiring manual data exports and creating version-mismatch risk at reporting time. | Attribution is computed on the same Unity Catalog governed dataset as NAV, with sector and security-level drill-down, AI narrative generation, and direct Genie launch from the same interface. |
| Month-end audit packs are assembled by hand from multiple source exports, with no durable point-in-time reconstruction and limited traceability for regulators or auditors. | Audit-ready NAV packs are generated automatically with data-lineage summaries, break-resolution logs, four-eyes approval workflow, and governed distribution to fund administrators and auditor data rooms, with durable point-in-time NAV reconstruction. |

## 2. Solution Components
The Fund Operations Hub delivers five integrated capabilities on a single Databricks platform, replacing the fragmented custodian feeds, middle-office systems, and manual reconciliation workflows typical of buy-side fund operations.

| Capability | Purpose | Databricks products |
|---|---|---|
| NAV calculation & reconciliation | Compute daily NAV per fund, compare against custodian independently, and trace every component (pricing, accruals, cash) to its source with point-in-time reconstruction for durable regulatory recordkeeping | Lakeflow pipelines, Unity Catalog, Databricks Apps |
| AI-powered break detection & resolution | Auto-classify reconciliation breaks by type and severity, surface AI-proposed resolutions, and record every approval or straight-through auto-resolution in a full audit trail | Model Serving, Unity Catalog, Databricks Apps |
| Performance attribution with lineage | Decompose fund returns into allocation, selection, and interaction effects versus benchmark at sector and security level, with an AI narrative and natural-language analytics on the same governed dataset as NAV | Genie, Model Serving, Unity Catalog, Databricks Apps |
| Audit-ready reporting & governance | Package month-end NAV packs with data-lineage summaries, break-resolution logs, and four-eyes approval workflows for distribution to fund administrators, auditors, and the board | Unity Catalog, Lakeflow pipelines, Databricks Apps |
| LP investor reporting | Generate AI-drafted quarterly investor letters editable in-app and exportable as formatted PDFs, drawing on governed capital-account and commitment data | Model Serving, Unity Catalog, Databricks Apps |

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

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|

> No external sources are listed in the manifest for this solution. All data is synthetic, generated by an idempotent data-generation script that seeds Delta tables in Unity Catalog with simulated fund reference data, NAV history, positions, reconciliation breaks, performance attribution, and LP capital accounts. A scheduled Lakeflow pipeline (gen → sync tasks) regenerates the trailing window and refreshes the Lakebase instance the application reads. This is a demo-only data pattern; a production deployment would replace the generator with ingestion connectors to live custodian feeds, accounting systems, pricing vendors, and benchmark providers.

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
### Module 1 — NAV Calculation and Custodian Reconciliation

**Purpose:** Deliver a real-time, component-level view of each fund's net asset value and its agreement with the custodian's independent calculation. **Primary persona:** Fund Controller / CFO.

**Functionality:** Users see daily NAV by fund alongside custodian NAV, with drill-down into every pricing, accrual, and cash component traced to its source system; point-in-time reconstruction lets a controller reproduce the NAV as it stood on any prior business date, satisfying SEC Rule 17a-4 / FINRA recordkeeping requirements. Reconciliation status and break counts surface on the same screen, giving operations staff an immediate integrity signal without leaving the application.

**Databricks products:** Lakeflow (data ingestion and daily refresh pipeline), Delta tables in Unity Catalog (governed, durable point-in-time history), Lakebase (low-latency read layer for the application), SQL Warehouse (analytical fallback queries), Databricks Apps (front-end delivery).

---

### Module 2 — AI-Powered Break Detection and Resolution

**Purpose:** Automatically classify, prioritize, and propose resolutions for reconciliation breaks, reducing manual triage time and creating a complete audit trail. **Primary persona:** Reconciliation Analyst / Operations Manager.

**Functionality:** An AI-scored break queue surfaces each discrepancy with a predicted break type, confidence level, and a proposed resolution; analysts can approve resolutions with a single click, accept straight-through auto-resolution for high-confidence cases, or override and annotate, with every action written to an immutable audit log.

**Databricks products:** Databricks Foundation Model API (break classification and resolution generation, model-selectable across Claude, GPT, and Gemini families), Lakebase (break queue and audit trail persistence), Lakeflow (pipeline that surfaces new breaks as positions and prices refresh), Databricks Apps (break queue UI and approval workflow).

---

### Module 3 — Performance Attribution with Full Lineage

**Purpose:** Provide allocation, selection, and interaction effect decomposition versus benchmark, with drill-down to the security level and a traceable link back to the same governed dataset that produced NAV. **Primary persona:** Portfolio Manager / CFO / Risk Officer.

**Functionality:** Users decompose fund returns by sector and individual security, compare effects against a benchmark, and read an AI-generated narrative summary of the period's drivers; a Genie launch-out lets them ask free-form questions against the same attribution dataset without leaving the governed data layer.

**Databricks products:** Delta tables in Unity Catalog (attribution and returns data sharing lineage with NAV tables), Genie (natural-language analytics over the attribution dataset), Databricks Foundation Model API (AI narrative generation), SQL Warehouse (attribution queries), Databricks Apps (attribution visualization and Genie link-out).

---

### Module 4 — Audit-Ready Reporting and Governance

**Purpose:** Produce month-end NAV packs with full data lineage, four-eyes approval, and governed distribution to auditors, fund administrators, and the board. **Primary persona:** CFO / Chief Compliance Officer / External Auditor.

**Functionality:** Each NAV pack bundles a data-lineage summary, a break-resolution log, and a structured approval workflow requiring dual sign-off before the pack is released to configured distribution channels (auditor data room, fund administrator, board); an interactive lineage DAG renders the full source-to-NAV data flow natively in the application.

**Databricks products:** Unity Catalog (data lineage graph, governed table and view browser, access controls for distribution), Lakebase (pack metadata, approval state, and distribution log), Databricks Apps (lineage DAG visualization, approval UI, and governed distribution workflow).

---

### Module 5 — LP Investor Reporting

**Purpose:** Generate personalized, AI-drafted quarterly investor letters for each limited partner, editable in-application and exportable as formatted PDF reports. **Primary persona:** Investor Relations / CFO.

**Functionality:** The module draws on each LP's capital account, commitment, and fund-level performance data to produce a draft quarterly letter via the Foundation Model API; the user can edit the narrative inline within the application and download a finished PDF on company letterhead, eliminating the manual assembly step between data and investor communication.

**Databricks products:** Databricks Foundation Model API (quarterly letter drafting, model-selectable), Delta tables in Unity Catalog (LP investor master and capital account data), Lakebase (application-layer read for LP positions and commitments), Databricks Apps (in-app editing interface and PDF export).

---

### Module 6 — Governed Analytics and Natural-Language Exploration

**Purpose:** Surface AI/BI dashboards and a conversational analytics assistant directly within the fund operations application, grounded on the same governed data used for NAV and attribution. **Primary persona:** CFO / Portfolio Manager / Operations Analyst.

**Functionality:** Embedded Lakeview dashboards display NAV trends, break patterns, and attribution summaries with direct link-outs to the full Databricks environment; a Genie space lets any persona ask natural-language questions against the governed dataset and receive answers with full data lineage, while a Morning Brief overlay streams an AI-generated summary of the most critical KPIs requiring action at the start of each day.

**Databricks products:** AI/BI Dashboards (Lakeview, embedded in-app with "Open in Databricks" link-out), Genie (natural-language analytics, embedded and linked), Databricks Foundation Model API (Morning Brief streaming summary), Unity Catalog (single governed data layer shared across all modules), Databricks Apps (host for all embedded analytics and the Morning Brief overlay).

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.240+ with a configured profile; a Unity Catalog-enabled workspace with Lakebase (PostgreSQL) enabled; a running SQL Warehouse; Node.js 18+ and npm (for the React frontend build); Python 3.10+ with `pip` dependencies installable from the repo; sufficient workspace permissions to create schemas, jobs, apps, and a Genie space.

**Compute:** The data-generation job and SQL queries run against a SQL Warehouse (serverless or provisioned). The Databricks App runs on serverless app compute. No interactive cluster is required for deployment.

```bash
# 1. Clone the repository and install Python dependencies
git clone <repo-url> fund-ops-hub && cd fund-ops-hub
pip install -r requirements.txt

# 2. One-command setup: builds the frontend, deploys the Asset Bundle,
#    runs the data-generation job, and executes the post-deploy script
#    (Lakebase sync, Lakeview dashboard, Genie space, permissions, app.yml rewrite, app redeploy)
python3 scripts/setup.py --profile <profile> \
  --catalog <catalog> \
  --warehouse-id <warehouse_id> \
  --lakebase-instance fund-ops-<initials>
```

If you prefer to run the four stages individually:

```bash
# 1. Build the React frontend
cd app/frontend && npm install && npm run build && cd ../..

# 2. Deploy the Asset Bundle (schema, Lakebase resource, job, app)
databricks bundle deploy -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=fund-ops-<initials>"

# 3. Run the data-generation job (gen task → sync task)
databricks bundle run generate_data -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=fund-ops-<initials>"

# 4. Run the post-deploy script (Lakebase sync, dashboard creation,
#    Genie space creation, UC + Lakebase permission grants,
#    app.yml update, app redeploy)
export CATALOG_NAME="<catalog>" WAREHOUSE_ID="<warehouse_id>"
export LAKEBASE_INSTANCE_NAME="fund-ops-<initials>" LAKEBASE_DATABASE="fund_ops_app" APP_NAME="fund-ops-portal"
python3 scripts/post_deploy.py --profile <profile>
```

**Validation:** Navigate to the deployed Databricks App URL. Confirm the Fund Operations Dashboard loads with NAV cards populated across all funds, the Break Queue shows classified breaks with AI-predicted types and confidence scores, and the Analytics tab renders the embedded Lakeview dashboard with an active "Ask Genie" link-out. A successful post-deploy script exits with no errors and confirms Lakebase sync completion, dashboard creation, and Genie space registration. To tear down all resources (Genie space, dashboard, bundle resources, Lakebase database and role), run `python3 scripts/teardown.py --profile <profile> --yes`; append `--delete-instance` to also remove the Lakebase instance.

> **Note:** The Lakeview dashboard and Genie space are created by dedicated post-deploy scripts rather than the Asset Bundle, and cannot be redeployed via `databricks bundle deploy` alone. Re-running `scripts/post_deploy.py` (or `scripts/setup.py`) is idempotent and will recreate them if missing.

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
