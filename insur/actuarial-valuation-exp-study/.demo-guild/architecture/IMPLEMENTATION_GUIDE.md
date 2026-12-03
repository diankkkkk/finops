# Actuarial Valuation & Experience Study
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: actuarial-valuation-exp-study demo.

| Overview |  |
|---|---|
| What it is | End-to-end insurance demo that automates variable annuity (VA) reserve calculation across billions of stochastic projection cells and supports LTC incidence experience studies. Actuaries can interrogate results in natural language via AI-powered assistants, and reviewers can approve or adjust modeled payoffs and actuarial assumptions through a governed workflow app with a full audit trail. |
| Intended audience | Teams pursuing Actuarial Valuation Automation; Experience Study & Assumption Setting, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Data Warehousing (Databricks SQL), AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 45–60 minutes for the demo (including the ~17 GB payoff data load and full valuation run); 3–6 months to a production deployment. |
| Built with | Data Engineering (Lakeflow), Data Warehousing (Databricks SQL), AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Actuarial valuation produces billions of projected payoff cells per cycle, then demands governed, auditable answers from that data within hours of close. A stitched stack of vendor projection engines, flat-file transfers, and desktop aggregation tools cannot meet that bar. Databricks unifies every layer on one governed platform: Lakeflow pipelines ingest and transform raw policy, scenario, and payoff data at scale using serverless compute that expands for the heavy projection workload and releases immediately after; Databricks SQL and AI/BI Dashboards deliver reserve exhibits and experience-study analytics without data movement; Genie spaces let actuaries query results in natural language against the same governed tables; Mosaic AI Multi-Agent Supervisors combine Genie with a Vector Search-backed Knowledge Assistant over regulatory and practice-note documents; and Unity Catalog enforces lineage and access control across every asset, so the audit trail is built in, not reconstructed.

**The problem this solves:**

Principle-based and stochastic reserving methods require projecting every in-force contract across hundreds or thousands of economic scenarios, producing output volumes that overwhelm manual workflows. At most carriers, projection output lands as flat files, aggregation is rebuilt in spreadsheets each close cycle, management adjustments are agreed over email with no system of record, and any analytical question beyond the standard exhibits requires an actuary to locate and re-query the raw data. This solution automates the full pipeline from raw projection output to reviewed, approved reserve, captures every adjustment in a governed change log, and opens the results to natural-language interrogation so the valuation team spends time on judgment, not data wrangling.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Projection output arrives as flat files and is manually loaded, aggregated, and formatted into reserve exhibits each close cycle, creating a slow and error-prone month-end process. | A Lakeflow pipeline triggers automatically on new data arrival, runs seriatim present-value calculations at scale on serverless compute, and publishes monthly and annual reserve exhibits to Databricks SQL with no manual hand-offs. |
| Analytical questions such as identifying the worst-case scenario for a specific rider block must be routed to an actuary who knows where the files are, creating a queue that delays decisions. | A Genie space for natural-language analytics and a Multi-Agent Supervisor grounded in both governed reserve tables and indexed regulatory documents let any authorized user get answers directly, without intermediary. |
| Top-side reserve adjustments and LTC assumption changes are agreed outside any system and the audit trail is reconstructed after the fact. | An approval workflow in the Databricks App captures every per-product adjustment and assumption change with user identity, timestamp, and comment in a governed change log maintained in Unity Catalog. |

## 2. Solution Components
This solution assembles five actuarial capabilities on Databricks, spanning automated valuation pipelines, governed assumption management, reserve reporting, and AI-assisted analysis.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Actuarial Valuation Automation | Ingest raw policy, scenario, and payoff files and compute seriatim present values without manual hand-offs | Lakeflow (serverless jobs), Unity Catalog |
| Experience Study & Assumption Setting | Load, govern, and analyze LTC incidence and termination experience to support assumption setting | Lakeflow, Unity Catalog, AI/BI Dashboards |
| Reserve Reporting | Produce monthly and year-end reserve exhibits automatically from governed valuation tables | Lakeflow, AI/BI Dashboards, Unity Catalog |
| AI-Assisted Actuarial Analysis | Let actuaries query valuation results and guideline documents in natural language, with answers grounded in governed data and cross-checked against reference materials | Genie, Vector Search, Multi-Agent Supervisor, Model Serving, Databricks Apps |
| Assumption Approval Workflow | Capture reviewer adjustments to modeled payoffs and LTC assumptions with a full audit trail | Databricks Apps, Unity Catalog |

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
| Synthetic VA in-force portfolio (Gan & Valdez 2017 public dataset) | 9,550 contracts across product/rider types with account values across fund allocations; fund-to-asset-class mapping; product and rider lookup | CSV files uploaded once to a Unity Catalog volume; loaded into managed tables by the valuation job on file arrival | Static reference data; reloaded when the valuation job runs (demo-only/synthetic) |
| Synthetic stochastic economic scenarios | 1,000 real-world scenarios x 361 monthly time steps of returns per asset class | CSV files per asset class uploaded to a Unity Catalog volume; loaded by the valuation job | Static; reloaded per valuation run (demo-only/synthetic) |
| Synthetic VA rider payoff projections | Monthly rider payoffs per contract per scenario across the in-force block; discount factors | Multi-part CSV files uploaded to a Unity Catalog volume; loaded by the valuation job | Static; reloaded per valuation run (demo-only/synthetic) |
| Synthetic LTC experience data | Incidence and claim termination experience for the LTC experience study | Parquet files uploaded to a Unity Catalog volume; loaded into managed tables by the setup job | Static reference data (demo-only/synthetic) |
| VA and LTC actuarial reference documents | VA valuation guidelines and LTC experience study references (PDFs) | PDF files stored in a Unity Catalog volume; indexed in place by the Knowledge Assistants | Static; re-indexed when Knowledge Assistants are recreated (demo-only/synthetic) |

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
### Module 1 — Actuarial Valuation Automation
**Purpose:** Automate the end-to-end ingestion, projection, and aggregation of a principle-based reserve calculation so that no manual hand-offs are required between file arrival and a finished reserve exhibit. **Primary persona:** Valuation actuary.
**Functionality:** A Lakeflow pipeline detects new projection output files as they land in a Unity Catalog volume, loads policy, scenario, and payoff data, computes seriatim present values across all contracts and economic scenarios, and branches automatically to produce either monthly reserve reports or a full suite of annual reserve exhibits depending on the valuation period. **Databricks products:** Lakeflow (serverless jobs), Unity Catalog.

---

### Module 2 — Reserve Reporting and Analytics
**Purpose:** Deliver governed, interactive reserve exhibits and experience dashboards to actuarial and finance stakeholders without requiring direct table access. **Primary persona:** Valuation actuary, financial reporting actuary.
**Functionality:** Embedded AI/BI dashboards surface reserve summaries, rider-level breakdowns, and scenario distributions for the VA block alongside LTC experience metrics, all refreshed automatically from Unity Catalog tables after each valuation run. **Databricks products:** AI/BI Dashboards, Unity Catalog, Databricks Apps.

---

### Module 3 — Natural-Language Data Exploration
**Purpose:** Let actuaries and business stakeholders query valuation and experience results in plain English without writing SQL or waiting for a colleague who knows the data. **Primary persona:** Valuation actuary, chief actuary.
**Functionality:** A Genie space over the governed valuation and experience tables answers ad hoc questions such as identifying the worst-case scenarios for a given rider type or comparing reserve movements across product cohorts, returning results drawn directly from Unity Catalog. A parallel Genie space covers LTC incidence and termination experience for assumption-setting queries. **Databricks products:** Genie, Unity Catalog, Databricks Apps.

---

### Module 4 — AI-Assisted Actuarial Analysis
**Purpose:** Augment actuarial judgment by combining quantitative query results with retrieval from authoritative practice guidelines and valuation standards in a single conversational interface. **Primary persona:** Valuation actuary, actuarial modernization lead.
**Functionality:** A Multi-Agent Supervisor orchestrates a Genie agent over the valuation tables and a Knowledge Assistant indexed over regulatory and practice-note documents, so a question about reserve drivers is answered with both data evidence and relevant guideline context in one response. Separate supervisor configurations cover the VA valuation and LTC experience study domains. **Databricks products:** Mosaic AI Agent Framework (Multi-Agent Supervisor), Genie, Vector Search (Knowledge Assistant), Model Serving, Databricks Apps.

---

### Module 5 — Experience Study and Assumption Setting
**Purpose:** Support the actuarial assumption-setting cycle by making LTC incidence, termination, and morbidity-improvement experience queryable and comparable against industry benchmarks. **Primary persona:** Experience study actuary.
**Functionality:** Structured LTC experience tables in Unity Catalog are exposed through a dedicated Genie space and AI/BI dashboard, enabling actuaries to slice observed-to-expected ratios by cohort, duration, and benefit type and to interrogate results against indexed industry study documents through the Knowledge Assistant. **Databricks products:** Genie, AI/BI Dashboards, Vector Search (Knowledge Assistant), Unity Catalog, Databricks Apps.

---

### Module 6 — Assumption and Adjustment Approval Workflow
**Purpose:** Replace email-based management adjustments with a governed, auditable workflow that captures every change to modeled payoffs or actuarial assumptions with a user identity, timestamp, and comment. **Primary persona:** Appointed actuary, valuation manager.
**Functionality:** Reviewers enter per-product adjustments to projected payoffs for the VA block or revised LTC assumption parameters (incidence, selection, morbidity improvement, marital status) through a structured review interface; every submission is written to a change log in Unity Catalog, providing a complete audit trail for sign-off and regulatory documentation. **Databricks products:** Databricks Apps, Unity Catalog.

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI with Asset Bundle support, authenticated to the target workspace (`databricks auth login --host <workspace-url> --profile <profile>`). A Unity Catalog catalog and schema with write access. A SQL warehouse (the bundle defaults to a serverless starter warehouse; pass `--var warehouse_id=<id>` to specify another). Source data files (VA in-force, fund map, scenario returns, payoff files, LTC Parquet tables, and PDF reference documents for the Knowledge Assistants) must be pre-staged in a Unity Catalog volume at the configured `source_data_path` before setup runs; teardown never removes this location.

**Compute:** Serverless jobs compute (no pinned Databricks Runtime required).

```bash
# 1. Authenticate the CLI to the target workspace
databricks auth login --host <workspace-url> --profile <profile>

# 2. Validate the bundle
databricks bundle validate -t dev --profile <profile>

# 3. Deploy jobs, AI/BI dashboards, and the Databricks App
databricks bundle deploy -t dev --profile <profile>

# 4. Run demo setup: creates the schema and volumes, loads VA and LTC tables,
#    runs the VA valuation job, creates Genie spaces / Knowledge Assistants /
#    multi-agent supervisors, and grants the app service principal all required access
databricks bundle run demo_setup -t dev --profile <profile>

# 5. Start the Databricks App and open the URL it prints
databricks bundle run actuarial_app -t dev --profile <profile>

# --- Alternatively, run all of the above in a single command ---
bash setup/setup.sh -t dev -p <profile>
# Pass additional bundle variables as needed, e.g.: --var catalog=<catalog> --var schema=<schema>
```

**Validation:** A successful `demo_setup` run confirms that all VA and LTC tables are populated, the VA valuation job has completed (including the year-end reserve exhibits branch if `month=12` was passed), all Genie spaces, Knowledge Assistants, and multi-agent supervisors are created and their IDs written to the app configuration, and the app service principal holds the required grants. The app URL printed by step 5 should load the Actuarial App with the Analytics, Data Assistant, Augmented Actuary, and Approval sections all accessible. To verify the valuation pipeline independently, rerun it with `databricks bundle run VA_Valuation -t dev --profile <profile> --params month=12` and confirm the year-end exhibit branch executes.

> **Note:** The Genie spaces, Knowledge Assistants, and multi-agent supervisors are not deployed via Asset Bundle directly; they are created by the setup script that runs as part of `demo_setup`. They must be torn down via `demo_teardown` (or `teardown.sh`) rather than `bundle destroy`.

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
