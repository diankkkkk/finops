# Office of the CFO – Data Provider Edition (Beacon CFO Pulse)
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: office-of-cfo-data-providers demo.

| Overview |  |
|---|---|
| What it is | A fully live, no-mock-data Databricks demo built for the data-provider CFO archetype, where revenue is licensing and cost is content acquisition. It covers four connected scenes—FP&A morning view, product P&L with TCO drill-down, usage/revenue leakage detection, vendor cost scenario modeling, and client profitability with pricing approvals—all reading from Unity Catalog Delta tables, Lakebase Postgres, and three embedded Genie spaces. The demo also ships a bring-your-own-data guide mapping Salesforce, NetSuite, ServiceNow, and Workday HCM Lakeflow Connect sources to the canonical bronze schema. |
| Intended audience | Teams pursuing Product P&L and TCO management; Revenue leakage and overage detection, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Lakeflow Connect, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards, Machine Learning (MLflow)). |
| Time to deploy | About 2 hours for the demo (including the data build and manual Genie space setup); 6 to 12 weeks to a production deployment. |
| Built with | Data Engineering (Lakeflow), Lakeflow Connect, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards, Machine Learning (MLflow) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

A data-provider CFO office runs on signals that span structured transactional systems (contracts, GL, API gateway logs) and unstructured content (vendor agreements, entitlement schedules). Stitching a separate ingestion layer, a separate warehouse, a separate ML platform, and a separate AI layer creates governance gaps exactly where revenue leakage hides. Databricks closes that gap on one platform: Lakeflow Connect pulls from CRM, ERP, and HRIS sources directly into Delta under Unity Catalog governance; Lakeflow pipelines transform raw events into product-economics and client-profitability gold tables; Databricks SQL powers low-latency serving; AI/BI Dashboards and Genie spaces surface margin and usage analytics in natural language; and MLflow with Model Serving operationalizes anomaly detection and propensity models against the same governed data. Every metric, every model, every AI answer traces back to a single lineage graph.

**The problem this solves:**

Data providers license products whose true margin is invisible until month-end, by which point overage credits have been issued, vendor re-pricing has already hit cost of goods, and at-risk renewals have gone unworked. Finance teams reconcile API gateway logs against contract entitlements in spreadsheets, model vendor cost scenarios in disconnected tools, and approve pricing exceptions over email. The result is revenue leakage, margin surprises, and renewal cycles that start too late. This solution replaces that fragmented workflow with a continuously updated product P&L, ML-flagged usage anomalies, live vendor cost scenario modeling, and a governed pricing-approval workflow, all accessible to finance and commercial teams without writing SQL.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Product-level margin is assembled manually at month-end from siloed gateway logs, contract data, and GL exports, arriving too late to act on. | Lakeflow pipelines continuously reconcile API usage, contract entitlements, vendor costs, and GL into a live product P&L accessible through AI/BI Dashboards and Genie natural-language analytics. |
| Revenue leakage from undetected overages and under-utilized entitlements is discovered reactively, after credits are already issued. | MLflow-registered anomaly models score usage against entitlements in Model Serving, surfacing overage and under-utilization flags before the billing cycle closes. |
| Pricing approvals and renewal recommendations circulate over email with no audit trail and no connection to fully-loaded client margin. | A governed pricing-approval workflow backed by Lakebase and driven by client-profitability scores and churn propensity models closes the loop between analytics and commercial action. |

## 2. Solution Components
The solution is composed of five capabilities that together cover the full CFO workflow for a data-licensing business, from margin visibility through pricing governance.

| Capability | Purpose | Databricks products |
|---|---|---|
| Product P&L and TCO management | Continuously ingests API gateway logs, contract data, vendor costs, and GL entries to produce governed, product-level margin metrics | Lakeflow pipelines, Unity Catalog, AI/BI dashboard |
| Revenue leakage and overage detection | Compares contracted entitlements against observed usage, flags anomalies with an ML model, and routes credits through a maker-checker workflow | Model Serving, Lakebase, Unity Catalog |
| Vendor cost scenario modeling | Models margin impact of content-vendor repricing across product families and registers time-series cost forecasts for reuse | Model Serving, MLflow, Unity Catalog |
| Client profitability and churn prediction | Scores fully-loaded client margin and surfaces churn and upsell propensity from a registered model, with natural-language exploration of renewal strategy | Model Serving, Genie, Unity Catalog |
| Pricing approval workflow | Manages structured review and approval of pricing recommendations with transactional state tracked in a relational store and surfaced in a governed app | Lakebase, Databricks Apps, Unity Catalog |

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

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| genie_space | Natural-language analytics over the solution's gold tables |
| lakeview_dashboard | Curated dashboards over the gold tables |
| databricks_app | Interactive front end for the solution |
| job | Orchestrates the data build and scheduled runs |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Salesforce | Client contracts, entitlements, renewal and pricing records | Lakeflow Connect native connector | As configured per connector schedule |
| NetSuite | General ledger, revenue recognition, vendor invoices and cost records | Lakeflow Connect native connector | As configured per connector schedule |
| ServiceNow | Usage overage cases, maker-checker workflow events, support interactions | Lakeflow Connect native connector | As configured per connector schedule |
| Workday HCM | Headcount and personnel cost allocations | Lakeflow Connect native connector | As configured per connector schedule |
| Cloud billing exports (AWS / Azure / GCP) | Infrastructure and compute cost by product and environment | File export ingestion (cloud storage drop) | As configured per export schedule |
| API gateway logs | Per-product, per-client API call volumes and observed usage | File or streaming ingestion into bronze layer | Near-real-time / continuous |
| Content vendor cost feeds | Exchange feed, ESG provider, and alt-data vendor pricing and invoices | Synthetic in the demo; replace with direct vendor file or API feed in production | As configured per vendor cadence |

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
### Module 1 — Product P&L Command Center

**Purpose:** Give the CFO and finance leadership a real-time, product-level view of margin across the full data-licensing catalog. **Primary persona:** CFO / VP Finance.

**Functionality:** The module surfaces revenue, content acquisition cost, and gross margin by product family, drawing on live API gateway usage, contract entitlements, vendor cost records, and general ledger data unified in a governed product economics layer. Users explore margin drivers interactively through an embedded Genie space and a Lakeview dashboard, and can ask natural-language questions against curated product P&L metric views.

**Databricks products:** Lakeflow (declarative pipelines for bronze-to-gold transforms), Unity Catalog (governed Delta tables and metric views), Genie (natural-language analytics over the product P&L metric view), AI/BI Lakeview (dashboard), SQL Warehouse, Databricks Apps.

---

### Module 2 — Revenue Leakage and Overage Detection

**Purpose:** Identify clients consuming data beyond their contracted entitlements and surface under-utilized licenses before renewal. **Primary persona:** Revenue Operations / Finance Analyst.

**Functionality:** An ML model trained on entitlement and observed-usage signals flags overage and under-utilization anomalies; results are presented in an embedded Genie space so analysts can interrogate specific clients or products. Flagged overages enter a maker-checker review workflow backed by a Lakebase Postgres instance, allowing a reviewer to approve, adjust, or dismiss an overage credit before it is posted.

**Databricks products:** Lakeflow (usage ingestion pipeline), Unity Catalog (entitlement and usage Delta tables, registered anomaly-detection model), MLflow and UC Model Registry (overage anomaly model), Model Serving (batch scoring), Genie (natural-language analytics over the usage and revenue leakage metric view), Lakebase (transactional workflow state), Databricks Apps.

---

### Module 3 — Vendor Cost Scenario Modeling

**Purpose:** Let finance teams model the margin impact of content vendor re-pricing before committing to contract changes. **Primary persona:** CFO / Procurement Finance.

**Functionality:** Users adjust cost assumptions for vendor categories (exchange feeds, ESG data providers, alternative data suppliers) through the application interface; a time-series forecast model projects forward-looking cost and margin impact by product family under each scenario. Scenario outputs are registered in MLflow so assumptions and results are reproducible and auditable.

**Databricks products:** Lakeflow (vendor cost ingestion and transform), Unity Catalog (vendor cost and product margin Delta tables), MLflow and UC Model Registry (vendor cost forecast model), Model Serving (scenario scoring), Databricks Apps.

---

### Module 4 — Client Profitability and Churn Prediction

**Purpose:** Provide a fully-loaded, per-client margin view combined with ML-driven churn and upsell propensity scores to prioritize renewal and expansion conversations. **Primary persona:** CFO / Client Finance / Sales Finance.

**Functionality:** The module combines contract revenue, usage, support cost, and allocated infrastructure cost to compute fully-loaded client margin, then overlays churn and upsell propensity scores from a UC-registered model. An embedded Genie space allows analysts to ask natural-language questions about client economics and renewal risk; a deterministic Python orchestrator synthesizes the model outputs into prioritized renewal recommendations.

**Databricks products:** Lakeflow (client cost and revenue pipeline), Unity Catalog (client profitability Delta tables, registered propensity model), MLflow and UC Model Registry (churn and upsell propensity model), Model Serving (client scoring), Genie (natural-language analytics over the renewal strategy metric view), Databricks Apps.

---

### Module 5 — Pricing Approval Workflow

**Purpose:** Manage the end-to-end review and approval of custom or exception pricing decisions within a governed, auditable workflow. **Primary persona:** Finance Manager / Pricing Committee.

**Functionality:** Pricing proposals generated from client profitability analysis or renewal recommendations are submitted into a structured approval workflow; reviewers can approve, reject, or request revision, with each state transition persisted transactionally in Lakebase Postgres and federated back to Unity Catalog for reporting. The workflow enforces a maker-checker pattern so no pricing change is applied without an independent review step.

**Databricks products:** Lakebase (transactional workflow state and audit log), Unity Catalog (federated reporting back to Delta), Databricks Apps (workflow UI and Flask backend).

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.200+ (Asset Bundle support required); a Databricks workspace with Unity Catalog enabled, Lakebase (managed Postgres) available, Genie enabled, Databricks Apps enabled, and a SQL Warehouse for serving. MLflow and UC Model Registry must be active in the workspace. Set a configured CLI profile targeting the workspace before running any commands.

**Compute:** Serverless compute is used for the Databricks App and SQL Warehouse serving layer. The data-setup job runs notebooks and a Lakeflow (DLT) declarative pipeline; configure the pipeline and job clusters to match workspace quotas or use serverless job compute where available.

```bash
# 1. Clone the repository and confirm the CLI is authenticated
git clone <repo-url>
cd <repo-directory>
databricks auth status --profile <your-workspace-profile>   # confirm workspace connectivity

# 2. Pre-requisite: create a Lakebase Postgres instance in the workspace UI (or via the Database API),
#    then record its name in databricks.yml under the lakebase_instance_name variable.

# 3. Deploy all bundle resources (job, DLT pipeline, app definition, dashboard reference)
databricks bundle deploy --profile <your-workspace-profile>

# 4. Run the data-setup job: catalog/schema setup, synthetic-data generation, source-conform steps,
#    DLT pipeline execution, ML training (anomaly detection, vendor cost forecast, client propensity),
#    metric-view creation, Lakebase schema seeding, and serving-layer sync
databricks bundle run beacon_data_setup --profile <your-workspace-profile>

# 5. After the data-setup job completes, create the three Genie spaces manually in the workspace UI,
#    each pointed at the curated metric view produced in step 4 (Product P&L, Usage & Revenue Leakage,
#    Renewal Strategy). Copy each space ID into the corresponding *_genie_space_id variable in
#    databricks.yml (or pass via --var / DATABRICKS_BUNDLE_VAR_* environment variables).

# 6. Redeploy the bundle so the app picks up the Genie space IDs
databricks bundle deploy --profile <your-workspace-profile>

# 7. Deploy and start the Databricks App (Flask backend + Tailwind frontend)
databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>
```

**Validation:** Confirm the data-setup job completed with no failed tasks in the Databricks Jobs UI. Verify that the ML models (overage anomaly detection, vendor cost forecast, client propensity) appear as registered versions in the UC Model Registry. Open the deployed Databricks App and navigate each of the four scenes; every numeric metric must resolve from UC or Lakebase (no placeholder values). Confirm each embedded Genie space loads and returns answers to the pre-tested sample questions in `genie/sample_questions.md`. Check that the pricing-approval workflow round-trips correctly through Lakebase by submitting a test approval action in the Client Profitability scene.

**Components not deployable via Asset Bundles:** The following must be created manually before or immediately after the initial `bundle deploy`, then their identifiers wired back into `databricks.yml` as variables:

- **Lakebase Postgres instance** -- provision in the workspace UI or via the Database API; the bundle references it by name but does not create it.
- **Three Genie spaces** (Product P&L, Usage & Revenue Leakage, Renewal Strategy) -- Genie spaces are not a DAB resource type; create each space in the workspace UI over the metric views produced by the data-setup job, then supply the space IDs via the `*_genie_space_id` variables before the final app deploy.
- **AI/BI Lakeview dashboard** (optional) -- create or edit in the workspace UI and supply the resulting dashboard ID via the `dashboard_id` variable if used.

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
