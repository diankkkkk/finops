# Intelligent Personalization for Life Insurance
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: life-ins-hyper-personalization demo.

| Overview |  |
|---|---|
| What it is | An end-to-end Customer 360 demo for life insurers that unifies structured policy/transaction data with unstructured call transcripts and policy documents, applies ML-based cross-sell propensity scoring and behavioral clustering with LLM-generated persona labels, and surfaces next-best-action recommendations through an AI/BI dashboard, a Genie data assistant, and a Streamlit activation app. |
| Intended audience | Teams pursuing Customer Segmentation; Cross-Sell / Upsell Propensity, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Data Warehousing (Databricks SQL), AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Machine Learning (MLflow)). |
| Time to deploy | About 1.5 to 2 hours for the demo (including data generation, model training, and manual Genie and dashboard setup); 3 to 6 months to a production deployment. |
| Built with | Data Engineering (Lakeflow), Data Warehousing (Databricks SQL), AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Machine Learning (MLflow) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Life insurance personalization fails when structured policy data, unstructured call transcripts, and third-party enrichment data live in separate systems with no shared governance layer. Databricks solves this by providing a single Data Intelligence Platform where Lakeflow pipelines ingest and unify all three signal types, Databricks SQL and AI/BI Dashboards deliver operational reporting, and Mosaic AI runs both clustering and propensity models tracked in MLflow. Unity Catalog enforces consistent access controls and lineage across every asset, from raw ingestion through scored output, so there is no governance gap between the data and the AI layer. A Genie space exposes the resulting customer intelligence to agents in natural language, and a Databricks App surfaces next-best-action recommendations in a governed, user-authenticated interface, eliminating the stitched-together stack that typically separates data engineering, ML, and activation.

**The problem this solves:**

Life insurers hold rich customer signals across policy systems, agent call transcripts, and demographic enrichment sources, but those signals rarely converge into a single actionable view. Without that unified layer, agents rely on intuition rather than evidence when deciding which customers to approach and with which product. Cross-sell and upsell opportunities are missed, marketing personalization stays generic, and targeting cycles are slow. This solution unifies structured and unstructured data under a governed Gold customer layer, applies ML-based segmentation and propensity scoring, and delivers ranked, explainable next-best-action guidance directly to the agents and marketers who act on it.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Policy, transcript, and enrichment data sit in separate systems, preventing any unified view of the customer. | Lakeflow pipelines consolidate all signal types into a governed, unified customer layer under Unity Catalog. |
| Agents rely on gut feel to identify cross-sell or upsell candidates, resulting in missed conversions and generic outreach. | ML propensity models and behavioral segmentation surface ranked, explainable next-best-action recommendations for each customer. |
| Querying customer data requires analyst intervention, slowing down agent response and campaign cycles. | A Genie space and a Databricks App give agents and marketers self-serve, natural-language access to customer intelligence in real time. |

## 2. Solution Components
The solution delivers five integrated capabilities that take a life insurer from raw, siloed data to personalized, agent-ready next-best-action recommendations.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Customer Segmentation | Cluster policyholders into behavioral personas using K-means and HDBSCAN, with LLM-generated human-readable persona labels | Lakeflow, Model Serving, Unity Catalog |
| Cross-Sell / Upsell Propensity Scoring | Train and serve an ML model that ranks customers by likelihood to purchase additional or upgraded products | Lakeflow, Model Serving, Unity Catalog |
| Next-Best-Action Targeting | Combine segment membership and propensity scores into a ranked, explainable activation layer agents can act on | Lakeflow, Unity Catalog, Databricks Apps |
| Conversational Data Analytics | Let agents and analysts query the customer data layer in natural language without writing SQL | Genie, AI/BI Dashboards |
| Insurance Customer 360 | Unify structured policy and transaction records with unstructured call transcripts and third-party enrichment data under a single governed gold layer | Lakeflow, Unity Catalog, Databricks Apps |

## 3. Reference Architecture
*(Bound reference architecture: `arch_bi_genie_analytics` — scaffold_review @ LOW.)*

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
|--------|---------------|-----------------|---------|
| Synthetic customer and policy data (demo-only) | Customer profiles, policy records, transaction history, call transcripts, and policy documents modeled after realistic life-insurance patterns | Generated in-workspace by data-generation notebooks; no external connection required | On-demand, re-run notebooks to regenerate |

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
### Module 1 — Customer 360 Data Unification
**Purpose:** Consolidate structured policy and transaction records, unstructured call transcripts and policy documents, and third-party demographic enrichment into a single governed customer layer. **Primary persona:** Data Engineer.
**Functionality:** Lakeflow pipelines ingest and join all source domains, applying medallion-layer transformations to produce a clean, enriched customer profile that downstream models and analytics consume. Unity Catalog governs access and lineage across every layer.
**Databricks products:** Lakeflow, Unity Catalog, Delta Lake, SQL Warehouse

---

### Module 2 — Behavioral Customer Segmentation
**Purpose:** Group customers into statistically meaningful behavioral personas using unsupervised clustering. **Primary persona:** Data Scientist.
**Functionality:** K-means and HDBSCAN clustering run over the unified customer feature set to produce stable segment assignments; a generative AI model then converts each cluster's statistical profile into a human-readable persona label, making segments immediately interpretable by business users.
**Databricks products:** Mosaic AI Model Training, MLflow, Model Serving, Unity Catalog

---

### Module 3 — Cross-Sell and Upsell Propensity Scoring
**Purpose:** Rank customers by their likelihood to purchase an additional or upgraded insurance or investment product. **Primary persona:** Data Scientist / Marketing Analyst.
**Functionality:** A supervised propensity model trained on historical policy and behavioral signals scores every customer in the 360 layer; scores are written back to the Gold layer so they are available to agents and downstream activation workflows in near real time.
**Databricks products:** Mosaic AI Model Training, MLflow, Model Serving, Unity Catalog, Lakeflow

---

### Module 4 — Next-Best-Action Targeting
**Purpose:** Surface a ranked, explainable recommendation for which product to offer each customer and through which channel. **Primary persona:** Marketing Analyst / Sales Agent.
**Functionality:** Segment membership, propensity scores, and persona labels are combined into a prioritized action layer that agents can filter and act on; the output ties each recommendation to the underlying signals so agents can explain the suggestion to the customer.
**Databricks products:** Mosaic AI Model Serving, MLflow, Lakeflow, Unity Catalog, AI/BI Dashboard

---

### Module 5 — Conversational Data Analytics
**Purpose:** Let business users query customer, segment, and propensity data in natural language without writing SQL. **Primary persona:** Sales Agent / Business Analyst.
**Functionality:** A Genie space connected to the Gold customer layer answers free-form questions about segments, scores, and policy trends, returning results as tables or summaries; this removes the analyst bottleneck for ad-hoc exploration during customer conversations or campaign planning.
**Databricks products:** Genie, SQL Warehouse, Unity Catalog

---

### Module 6 — Agent Activation Front End
**Purpose:** Provide a unified, browser-based interface where agents access the Customer 360 view, embedded analytics, and the conversational assistant in one place. **Primary persona:** Sales Agent / Customer Success Manager.
**Functionality:** A Databricks App brings together the AI/BI dashboard, the Genie data assistant, and the next-best-action output into a single authenticated experience; the app authenticates as the signed-in user so data access respects Unity Catalog permissions without additional credential management.
**Databricks products:** Databricks Apps, Genie, AI/BI Dashboard, SQL Warehouse, Unity Catalog

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI (bundle-capable version) installed and authenticated against the target workspace; Unity Catalog enabled with a catalog and schema available for the demo; a SQL Warehouse (serverless recommended); workspace permissions to create Databricks Apps, Genie spaces, and AI/BI dashboards.

**Compute:** Serverless SQL Warehouse recommended for the pipeline job and app queries. Notebook-based data generation and model training steps run on interactive or job compute in the workspace.

```bash
# 1. Clone the repository and navigate to the project root
git clone <repo-url>
cd <repo-root>

# 2. Build the data foundation and train models
#    Run notebooks 1 through 5 in order (interactive or via job):
#      - Notebook 1:  Kaggle data EDA
#      - Notebook 2a: Structured data generation
#      - Notebook 2b: Unstructured data generation
#      - Notebook 2c: Dashboard source data generation
#      - Notebook 3a: Structured data processing and ETL
#      - Notebook 3b: Unstructured data processing and ETL
#      - Notebook 4a: High-propensity model training
#      - Notebook 4b: Clustering with persona labeling (use the corrected variant)
#      - Notebook 5:  Output and activation layer
#    Alternatively, run the idempotent setup script:
python setup/setup.py

# 3. Deploy the Asset Bundle (pipeline job and Streamlit app)
databricks bundle deploy -t dev --var host=<workspace-url>

# 4. Run the pipeline job to populate all tables
databricks bundle run life_ins_pipeline -t dev

# 5. Create the Genie space manually (not DAB-deployable):
#    In the workspace UI, create a Genie space over the demo schema tables,
#    then copy the resulting space ID.

# 6. Import the AI/BI dashboard manually (not DAB-deployable):
#    In the workspace UI: Dashboards -> Create -> Import,
#    select the .lvdash.json file from the dashboard/ directory.
#    Bind it to a SQL Warehouse and copy the published dashboard ID.

# 7. Set required environment variables on the deployed Databricks App:
#    DATABRICKS_WAREHOUSE_ID   -> your SQL Warehouse ID
#    DATABRICKS_GENIE_SPACE_ID -> Genie space ID from step 5
#    DATABRICKS_DASHBOARD_ID   -> dashboard ID from step 6
#    DATABRICKS_WORKSPACE_ID   -> numeric workspace ID (o=)
#    (DATABRICKS_HOST is injected automatically by Databricks Apps at runtime)
```

**Validation:** Confirm the pipeline job completed successfully in the bundle run output (no failed tasks). Verify that the Gold-layer tables are present in the target Unity Catalog schema. Open the deployed Databricks App and confirm all three tabs load: the activation view (propensity scores and segments), the embedded AI/BI dashboard, and the Genie space data assistant. If any tab shows a configuration error, recheck the corresponding environment variable on the app.

> **Note:** Two components cannot be deployed via Asset Bundle and require manual setup: the Genie space (created through the workspace UI) and the AI/BI dashboard (imported from the `dashboard/` directory via the Dashboards UI). Both must be completed before the app environment variables are finalized. To tear down the demo, run `setup/teardown.py` to drop the demo schema, then run `databricks bundle destroy` to remove the job and app, and delete the Genie space and dashboard manually.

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
