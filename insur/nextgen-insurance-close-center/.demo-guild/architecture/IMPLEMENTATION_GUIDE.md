# NextGen Life: AI-Powered Financial Close Acceleration
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: nextgen-insurance-close-center demo.

| Overview |  |
|---|---|
| What it is | A full-stack demo showing how a life insurance carrier can compress its financial close cycle from 15 days to 7 days using Databricks. It combines automated Bronze-Silver-Gold Delta Live Tables pipelines for multi-source reconciliation, a Mosaic AI agent that diagnoses reinsurance breaks in 60 seconds, LDTI/ASC 944 CSM roll-forward calculations, and a persona-driven Streamlit app with embedded AI/BI dashboards and Genie natural-language Q&A. |
| Intended audience | Teams pursuing Financial close automation; Reinsurance reconciliation, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Mosaic AI / GenAI, Model Serving, AI/BI Dashboards, AI/BI Genie, Databricks Apps). |
| Time to deploy | About 2 hours for the demo (including synthetic data generation and the three-layer pipeline build); 8 to 12 weeks to a production deployment. |
| Built with | Data Engineering (Lakeflow), Mosaic AI / GenAI, Model Serving, AI/BI Dashboards, AI/BI Genie, Databricks Apps |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Life insurance financial close is a multi-system, multi-discipline problem: policy administration, general ledger, actuarial, reinsurance, and custodian data must all reconcile before a single number can be signed off. Stitched stacks force teams to move data between systems, losing lineage and governance at every handoff. The Databricks Data Intelligence Platform eliminates those seams. Lakeflow pipelines ingest and transform all source feeds into a governed Delta Lake medallion architecture under Unity Catalog, so every balance is traceable to its source. Mosaic AI and Model Serving power an exception-diagnosis agent that operates over the same governed tables. AI/BI Dashboards and a Genie space for natural-language analytics give finance personas self-serve visibility without SQL expertise. A Databricks App unifies all of this into a single, role-aware interface, on elastic serverless compute, with no data leaving the security perimeter.

**The problem this solves:**

Life insurance carriers close their books on 12-to-18-day cycles driven by manual spreadsheet reconciliation, siloed actuarial runs, and analyst-intensive exception investigation. A single reinsurance break can consume days of senior analyst time, delay LDTI calculations, and push board-package deadlines. The result is compressed review windows, elevated audit risk, and finance teams spending close week on data wrangling instead of analysis. This solution replaces that workflow with automated Lakeflow pipelines, an AI agent that diagnoses and drafts resolutions for reconciliation breaks autonomously, and persona-specific views that give the CFO, Controller, and Chief Actuary real-time close status from Day 1. In the demo, a representative life carrier compresses its close cycle from 15 days to 7 and reduces exception diagnosis from hours to under a minute.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Reconciliation breaks are investigated manually by senior analysts cross-referencing treaty documents, bordereaux, and ledger exports, consuming days per break. | An AI exception agent queries governed Delta tables, identifies root cause, and drafts a resolution memo and journal entry in under a minute, with a full audit trail. |
| LDTI ASC 944 CSM roll-forwards run serially on actuarial workstations, delivering preliminary results days into the close cycle and leaving little time for review. | Lakeflow pipelines parallelize cohort processing across serverless compute, delivering preliminary LDTI results within hours of period close so actuaries can review flagged cohorts before board-package deadlines. |
| Close status is assembled from emails and spreadsheets, giving leadership a lagging, incomplete picture that requires analyst intermediaries to interpret. | A Databricks App with AI/BI Dashboards and a Genie space for natural-language analytics gives each persona a live, role-specific view of workstream health, break exposure, and projected close date from the first day of close. |

## 2. Solution Components
The solution assembles five tightly integrated capabilities across Databricks' data, AI, and application layers to accelerate the insurance financial close cycle end to end.

| Capability | Purpose | Databricks products |
|---|---|---|
| Automated close pipeline | Ingest, reconcile, and aggregate data from policy, GL, actuarial, reinsurance, and investment sources through medallion layers | Lakeflow Pipelines, Unity Catalog, Delta Lake |
| Reinsurance reconciliation | Detect treaty-level breaks and variance by comparing ceded ledger and bordereaux data in the Silver layer | Lakeflow Pipelines, Unity Catalog |
| AI exception management | Autonomously diagnose reconciliation breaks, identify root cause, and draft resolution memos with full audit trail | Agent Bricks (Mosaic AI Agent Framework), Model Serving, Unity Catalog |
| LDTI / ASC 944 actuarial reporting | Compute CSM roll-forward across cohorts, split OCI versus P&L, and surface flagged assumption changes for actuary review | Lakeflow Pipelines, AI/BI Dashboard, Unity Catalog |
| Persona-driven finance operations | Deliver role-specific views (CFO, Controller, Actuary, Finance Engineering) with embedded dashboards, natural-language analytics, and pipeline controls in a single governed application | Databricks Apps, Genie, AI/BI Dashboard, Unity Catalog |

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
| FAST/CSC (policy admin) | Policy transactions and in-force data | Lakeflow (Auto Loader) via file drop or JDBC, ingested in the Bronze layer by the Bronze ingestion pipeline | Demo: synthetic data generated by a data-generation script; production cadence would be event-driven or scheduled per carrier feed |
| SAP S/4HANA (GL) | General ledger entries and journal data | Lakeflow (Auto Loader) via JDBC or ADLS/S3 file drop, ingested in the Bronze layer | Demo: synthetic; production would align to daily or intraday GL extract cadence |
| AXIS (actuarial) | Actuarial model outputs (cohort-level reserve and CSM data) | Lakeflow ingestion of flat-file or Delta output from AXIS, ingested in the Bronze layer | Demo: synthetic; production cadence driven by actuarial model run schedule (typically period-close) |
| Internal ceded ledger | Ceded premium and claim records | Lakeflow (Auto Loader) file drop, ingested in the Bronze layer | Demo: synthetic; production would be event-driven on ledger posting |
| Bordereaux (reinsurer-submitted) | Treaty-level cession and claim detail from reinsurers | Lakeflow (Auto Loader) picking up incoming bordereaux files, ingested in the Bronze layer | Demo: synthetic; production cadence is reinsurer-submission-driven (typically monthly or at close) |
| Bloomberg (investment data) | Investment positions and market data | Lakeflow ingestion of Bloomberg file feed, ingested in the Bronze layer | Demo: synthetic; production would follow Bloomberg data delivery schedule |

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
### Module 1 — Financial Close Orchestration
**Purpose:** Automate the end-to-end financial close pipeline across all source systems, eliminating manual handoffs and silent failures. **Primary persona:** Finance Engineering / Controller.
**Functionality:** Lakeflow pipelines ingest data from policy administration, general ledger, actuarial, reinsurance, custodian, and market data sources through Bronze, Silver, and Gold layers, producing close KPIs, workstream health status, and reconciliation break tables that refresh automatically as source files arrive. A close orchestrator script sequences the full pipeline run and exposes trigger controls so engineers or controllers can initiate any stage on demand.
**Databricks products:** Lakeflow (Delta Live Tables pipelines), Unity Catalog, serverless compute

---

### Module 2 — Close Performance Dashboard
**Purpose:** Give finance leadership a real-time, single-pane view of close cycle progress, break exposure, and workstream health. **Primary persona:** CFO.
**Functionality:** An AI/BI Lakeview dashboard surfaces Gold-layer metrics including day-of-close status, total break exposure, auto-resolution rate, and per-workstream SLA tracking, so the CFO can assess close health before the morning standup without analyst intermediation.
**Databricks products:** AI/BI (Lakeview dashboards), Databricks Apps, Unity Catalog Delta tables

---

### Module 3 — Natural-Language Close Analytics
**Purpose:** Let finance executives query live close data in plain English without SQL or BI training. **Primary persona:** CFO.
**Functionality:** A Genie space connected to the Gold-layer close and reconciliation tables answers questions about projected close dates, at-risk workstreams, and variance by counterparty or treaty, generating and executing SQL transparently so the CFO receives direct answers against current data.
**Databricks products:** AI/BI Genie, Unity Catalog Delta tables

---

### Module 4 — AI-Powered Exception Management
**Purpose:** Autonomously diagnose reconciliation breaks and draft resolution memos, reducing analyst investigation time from hours to seconds. **Primary persona:** Controller / Reinsurance Analyst.
**Functionality:** A Mosaic AI agent queries break records, cross-references treaty and bordereaux data through tool calls, identifies root causes (such as treaty misallocation or bordereaux discrepancies), and produces a structured resolution memo with a proposed journal entry ready for human review and approval. In the demo, a $2.1 million reinsurance break is diagnosed in under 60 seconds.
**Databricks products:** Mosaic AI Agent (Model Serving, AI Agent framework), Unity Catalog Delta tables, Databricks Apps

---

### Module 5 — Reinsurance Reconciliation
**Purpose:** Replace spreadsheet-based treaty reconciliation with an automated pipeline that detects and classifies ceded-ledger breaks against bordereaux data. **Primary persona:** Reinsurance Analyst / Controller.
**Functionality:** Silver-layer Lakeflow pipelines join ceded ledger transactions against bordereaux submissions by treaty, flag variances by break type, and surface a prioritized break list with amounts and reference IDs that feeds directly into the exception management agent and the close dashboard.
**Databricks products:** Lakeflow (Delta Live Tables), Unity Catalog Delta tables, Databricks Apps

---

### Module 6 — LDTI / ASC 944 Actuarial Reporting
**Purpose:** Accelerate the Contractual Service Margin roll-forward and LDTI cohort calculation from multi-day batch runs to a same-day result. **Primary persona:** Chief Actuary.
**Functionality:** A Gold-layer pipeline computes the ASC 944 CSM roll-forward across insurance cohorts segmented by product line, separating OCI and P&L components automatically and flagging cohorts with material assumption changes for actuary review, delivering preliminary results within hours of period close rather than days. In the demo, this covers 96 cohorts across term life, whole life, universal life, and long-term care.
**Databricks products:** Lakeflow (Delta Live Tables), serverless compute, Unity Catalog Delta tables, Databricks Apps

---

### Module 7 — Persona-Driven Finance Operations Portal
**Purpose:** Deliver a single, role-aware application surface that presents each finance persona with exactly the controls and views relevant to their close responsibilities. **Primary persona:** All finance personas (CFO, Controller, Reinsurance Analyst, Chief Actuary, Finance Engineering).
**Functionality:** A Databricks App provides persona-specific tabs that embed the AI/BI dashboard, the Genie space, the exception agent workbench, the LDTI summary, and pipeline trigger controls, so every role operates from one governed application backed by the same Unity Catalog data layer without requiring notebook access.
**Databricks products:** Databricks Apps, AI/BI (embedded dashboard), AI/BI Genie, Mosaic AI Agent, Lakeflow, Unity Catalog

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace with Unity Catalog enabled; Databricks CLI installed and configured (`databricks configure`); Python 3.10+; a SQL warehouse (serverless recommended); target catalog and schema created or constants updated in each script before running.

**Compute:** Serverless SQL warehouse recommended for all pipeline and dashboard workloads.

```bash
# 1. Generate synthetic policy, reinsurance, and GL data
databricks run 00_generate_synthetic_data.py

# 2. Build the data foundation — run the Lakeflow (SDP/Delta Live Tables) pipelines
#    Create three pipelines in the Databricks UI from the Bronze ingestion script,
#    the Silver reconciliation script, and the Gold close-metrics script,
#    then trigger them in sequence via the close orchestrator:
python3 06_close_orchestrator.py

# 3. Create the AI/BI Lakeview dashboard
python3 create_dashboard.py

# 4. Import the app source and deploy the Databricks App
databricks workspace import /Workspace/Users/<you>/life-demo/app/app.py \
  --file app/app.py --format RAW --overwrite

databricks apps deploy nextgen-life-close-center \
  --source-code-path /Workspace/Users/<you>/life-demo/app
```

**Validation:** After deployment, open the Databricks App URL and confirm the landing page loads with all five persona tiles visible. Navigate to the CFO view and verify the close dashboard renders live KPI tiles from the Gold-layer Delta tables. Confirm the exception agent tab loads the breaks list and that at least one break shows an auto-resolved status, indicating the Mosaic AI agent and Model Serving endpoint are reachable. In the Finance Engineering view, verify all pipeline-trigger buttons are present and that the architecture diagram reflects the full Bronze-to-Gold lineage.

> **Note:** The Genie space is not deployable via Asset Bundle automation. After the app is live, configure it manually by following the Genie room setup guide and pasting the provided context instructions into the Genie space description in the Databricks UI.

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
