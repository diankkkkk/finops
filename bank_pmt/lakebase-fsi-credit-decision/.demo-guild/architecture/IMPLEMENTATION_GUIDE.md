# Real-Time FSI Credit Decisioning with Lakebase
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: lakebase-fsi-credit-decision demo.

| Overview |  |
|---|---|
| What it is | Demonstrates how Databricks Lakebase collapses a fragmented multi-system credit decisioning stack (separate training, feature store, and model serving) into a single platform. The accelerator covers banking (consumer credit scoring with champion/challenger models) and insurance (actuarial underwriting) segments, with sub-15ms feature lookups, full Unity Catalog lineage, and a Databricks App for interactive decisioning and risk officer portfolio views. |
| Intended audience | Teams pursuing Real-time credit decisioning; Champion/challenger model governance, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Lakebase, Machine Learning (MLflow), Unity Catalog (Governance), Databricks Apps, Delta Lake, Data Engineering (Lakeflow)). |
| Time to deploy | About 30 minutes for the demo (including data generation and pipeline runs); 3 to 6 months to a production deployment. |
| Built with | Lakebase, Machine Learning (MLflow), Unity Catalog (Governance), Databricks Apps, Delta Lake, Data Engineering (Lakeflow) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Credit decisioning has historically required three separate systems: a training environment, an external feature store, and a model serving layer. Each boundary introduces latency, breaks lineage, and multiplies operational overhead. Databricks collapses all three into one governed platform. Lakebase provides sub-15ms p95 transactional feature serving directly inside the Databricks environment, eliminating the external feature store entirely. Delta Lake and Lakeflow pipelines handle raw-to-enriched data movement with native lineage. MLflow tracks champion and challenger models through training, evaluation, and promotion. Unity Catalog enforces governance across every asset, from raw features to model versions to decision logs, so a single lineage graph answers a regulatory audit question that would otherwise require correlating three separate system logs. A Databricks App surfaces the decisioning interface without leaving the platform.

**The problem this solves:**

Banks and payment providers running credit decisioning on fragmented stacks face compounding costs: feature pipelines that drift from training data, external feature stores with no native lineage, and model serving hops that consume latency budget before a bureau call is even made. When a regulator asks why a specific application was declined, teams reconstruct lineage manually across systems, a process that can take weeks. This solution replaces that fragmented stack with a single platform where every feature lookup, model inference, and decision outcome is logged, versioned, and traceable through Unity Catalog from the moment raw data lands to the moment an approve or decline is issued.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Feature store, model training, and inference run on separate systems, requiring manual lineage reconstruction for every regulatory audit. | Lakebase, MLflow, and Unity Catalog share one lineage graph, so any decision is fully traceable end-to-end without cross-system correlation. |
| External feature stores add infrastructure overhead and introduce serving latency that competes with real-time SLA requirements. | Lakebase serves enriched features at sub-15ms p95 latency from within the Databricks platform, with no external infrastructure to operate. |
| Champion model promotion and challenger evaluation are managed outside the data platform, creating governance gaps between model versions and the decisions they produced. | MLflow tracks every model version and alias inside Unity Catalog, so the exact model artifact behind any historical decision is auditable alongside the feature vector that drove it. |

## 2. Solution Components
This solution assembles six Databricks capabilities into a single, lineage-complete decisioning platform spanning consumer credit, insurance underwriting, and bancassurance cross-sell.

| Capability | Purpose | Databricks products |
|---|---|---|
| Real-time credit decisioning | Sub-15ms feature lookup, model inference, and approve/decline output in a single request path | Lakebase, Model Serving, Databricks Apps |
| Champion/challenger model governance | Side-by-side evaluation of multiple model candidates with promotion-ready alias management | MLflow, Unity Catalog |
| Regulatory audit trail | Immutable, lineage-linked record of every decision with reason codes, model version, and feature vector | Lakebase, Unity Catalog, Delta |
| Insurance underwriting automation | Actuarial risk scoring, risk-class segmentation, and rate-up logic for non-standard risks | Lakeflow, Model Serving, Databricks Apps |
| Bancassurance cross-sell propensity | Post-approval propensity scores across insurance product lines surfaced inline with the credit decision | Model Serving, Databricks Apps, Genie |

## 3. Reference Architecture
*(Bound reference architecture: `arch_ml_risk_scoring` — bind @ HIGH.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | Data + model registry, lineage source→feature→model→prediction, audit |
| Store | Delta Lake / UC gold + feature tables | Training features + prediction outputs |
| Features | Feature Engineering (UC) | Consistent train/serve features |
| Train | MLflow · AutoML | Tracked experiments, evaluation, champion selection |
| Serve | Model Serving · batch jobs | Real-time endpoint or scheduled batch scoring |
| Orchestrate | Workflows | Feature build → train → evaluate → register → score |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | (upstream) raw → conformed | (from bound ingestion pattern) |
| Gold — features | Engineered, point-in-time-correct features | customer_features |
| Gold — predictions | Model outputs written back, versioned by model | risk_scores, fraud_flags |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic credit applicant data (demo-only) | Customer feature vectors including bureau score, income, debt-to-income, employment tenure, derogatory marks, and related credit attributes for both banking and insurance segments | Generated programmatically by a data-generation notebook; written directly to Delta (Bronze/Silver) and synced to Lakebase via JDBC | One-time generation during pipeline setup; re-runnable on demand |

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
### Module 1 — Real-Time Credit Feature Serving
**Purpose:** Serve a low-latency feature vector for every credit or underwriting decision without leaving the Databricks platform. **Primary persona:** Platform / ML Engineer.
**Functionality:** A Lakebase (PostgreSQL-compatible OLTP) instance stores the enriched feature set and derived credit limits, returning a complete feature vector per applicant at sub-15 ms p95 under concurrent load. A Lakeflow pipeline keeps the feature store current by syncing the Silver Delta layer into Lakebase on a scheduled cadence.
**Databricks products:** Lakebase, Lakeflow, Delta (Silver layer), Unity Catalog

---

### Module 2 — Multi-Model Champion/Challenger Training and Governance
**Purpose:** Train, compare, and promote competing scoring models under a governed registry so risk teams can validate model selection with auditable evidence. **Primary persona:** Model Risk Manager / Data Scientist.
**Functionality:** A training notebook trains a champion model alongside challenger alternatives, logging AUC, Brier Score, and KS Statistic for each to MLflow; models are registered in the Unity Catalog model registry with aliases (champion/challenger) and MRM status metadata that the decisioning app reads at runtime. The app exposes a model-selector control so analysts can compare live scores across all registered versions.
**Databricks products:** MLflow (experiment tracking and UC model registry), Unity Catalog, Databricks Notebooks (DBR ML runtime)

---

### Module 3 — Real-Time Credit Decisioning Application
**Purpose:** Give credit analysts and underwriters a single interface to retrieve a decision, inspect the full feature vector, and act on reason codes in real time. **Primary persona:** Technical Analyst / Underwriting Analyst.
**Functionality:** A Databricks App presents a customer lookup that fetches the Lakebase feature vector, runs the registered scoring model, applies compliance gates (KYC/PEP check, fraud velocity, Open Banking income verification for banking; Open Insurance claims data for insurance), and returns an APPROVE/DECLINE decision with labeled reason codes, a 5 Cs of Credit feature breakdown, and a pipeline trace showing model version and latency. In the demo, the banking segment illustrates bureau-plus-Open-Banking enrichment and the insurance segment illustrates actuarial risk-class assignment (Preferred / Standard / Substandard) with rate-up logic.
**Databricks products:** Databricks Apps, Lakebase, MLflow (model loading), Unity Catalog

---

### Module 4 — Regulatory Audit Trail
**Purpose:** Capture every decision with its full feature vector, model version, and reason codes in a durable, lineage-linked log that satisfies regulatory examination requirements. **Primary persona:** Compliance Officer / Regulatory Auditor.
**Functionality:** Each decision is written simultaneously to a Lakebase audit table (for low-latency operational queries) and to a Unity Catalog Delta table (for governed SQL access and full data lineage), so a regulator or internal auditor can reconstruct any decision from feature inputs through model version to outcome without correlating separate systems. Unity Catalog lineage links the audit records back to the feature pipeline and the registered model.
**Databricks products:** Lakebase, Delta, Unity Catalog (lineage and governance), Lakeflow

---

### Module 5 — Portfolio Risk and Anomaly Monitoring
**Purpose:** Give risk officers a live portfolio view with approval-rate trending and anomaly detection so they can identify decisioning drift before it becomes a regulatory finding. **Primary persona:** Risk Officer.
**Functionality:** A Risk Officer dashboard within the Databricks App reads live from Lakebase and the audit Delta table to surface portfolio KPIs (approval rate, score distribution by credit tier, top decline reasons), an approval-rate trend with anomaly callout, a clickable decision-mix breakdown by segment, and a manual review queue. All metrics reflect the current state of the feature store without a separate BI extract.
**Databricks products:** Databricks Apps, Lakebase, Delta, Unity Catalog

---

### Module 6 — Insurance Underwriting Automation
**Purpose:** Extend the same decisioning platform to actuarial underwriting, applying risk-class segmentation and rate-up logic without a separate insurance-specific stack. **Primary persona:** Underwriting Analyst.
**Functionality:** When the insurance segment is selected, the app retrieves an actuarial feature vector (including cross-insurer claims history sourced via Open Insurance data standards), computes a risk score, assigns a risk class, and flags Substandard applicants for rate-up; the same Lakebase feature store, MLflow registry, and Unity Catalog audit trail used for banking serve the insurance workflow with no additional infrastructure.
**Databricks products:** Databricks Apps, Lakebase, MLflow (UC model registry), Unity Catalog, Lakeflow

---

### Module 7 — Bancassurance Cross-Sell Propensity Scoring
**Purpose:** Surface insurance product propensity scores at the moment of a credit approval to enable bankers to act on cross-sell opportunities within the same decisioning workflow. **Primary persona:** Relationship Banker / Technical Analyst.
**Functionality:** When a credit decision resolves to APPROVE, the app automatically retrieves propensity scores for relevant insurance products (in the demo, credit protection, auto, and life insurance) from the same registered model set, presenting them inline on the decision screen so no separate campaign or CRM lookup is required.
**Databricks products:** Databricks Apps, Lakebase, MLflow (UC model registry), Unity Catalog

---

### Module 8 — Latency Benchmarking and SLA Validation
**Purpose:** Give platform engineers reproducible, environment-specific evidence that the end-to-end decisioning loop meets the sub-50 ms p99 SLA before production promotion. **Primary persona:** Platform / ML Engineer.
**Functionality:** A dedicated benchmarking notebook executes parameterized concurrency sweeps (from single-digit to several hundred simultaneous requests), records p50/p95/p99 latency and throughput for the full decision loop (Lakebase feature lookup plus model inference plus reason-code generation), and emits a pass/fail SLA gate that can be incorporated into a Lakeflow job or CI check.
**Databricks products:** Lakebase, Databricks Notebooks (DBR ML runtime), Lakeflow (job orchestration)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace with Unity Catalog enabled (all editions); a Lakebase instance provisioned through Catalog Explorer (UI-only step, no CLI or API available); DBR 15.4 ML LTS or later (provides `lightgbm`, `xgboost`, `scikit-learn`, and `psycopg2-binary` pre-installed); Databricks CLI installed (`pip install databricks-cli`); UC catalog with USAGE and CREATE privileges.

**Compute:** Notebooks run on DBR 15.4 ML LTS (interactive) or Databricks Serverless (automated job via Asset Bundles). The serverless job path resolves Python dependencies from the `environments` block in the job definition rather than from in-notebook `%pip` calls.

```bash
# 1. Clone the repository
git clone https://github.com/databricks-industry-solutions/lakebase-fsi-credit-decisioning.git
cd lakebase-fsi-credit-decisioning

# 2. Authenticate the Databricks CLI
databricks auth login \
  --host https://<your-workspace>.cloud.databricks.com \
  --profile lakebase-demo

# 3. Create the Lakebase instance (UI — must be done before any notebook runs)
#    Catalog Explorer → Lakebase → Create Lakebase
#    After provisioning (~2 min), copy the Host and Endpoint path values from the instance detail page.

# 4. Create the secret scope and store the Lakebase endpoint path
databricks secrets create-scope lakebase-demo --profile lakebase-demo

databricks secrets put-secret lakebase-demo endpoint_path \
  --string-value "<your-lakebase-endpoint-path>" \
  --profile lakebase-demo
# Format: projects/<project>/branches/<branch>/endpoints/primary
# sp_client_id and sp_client_secret are optional fallbacks for NCC/private-endpoint environments only.

# 5. Upload notebooks and create the pipeline job
bash scripts/setup.sh --profile lakebase-demo
# Uploads all notebooks to the workspace and registers the sequential pipeline job (notebooks 00→05).

# 6. Run the data-foundation pipeline
#    Option A — Interactive (recommended first run): open each notebook in the workspace UI,
#    fill the lakebase_host, lakebase_user, lakebase_pass, and uc_catalog widgets, then run 00→05 in order.
#
#    Option B — Automated via Asset Bundles:
databricks bundle deploy --target dev \
  --var="catalog=<your_catalog>" \
  --var="lakebase_host=<your-lakebase-endpoint>.database.<region>.cloud.databricks.com" \
  --var="lakebase_user=<your-email>"

databricks bundle run credit_pipeline --target dev \
  --var="catalog=<your_catalog>" \
  --var="lakebase_host=<your-lakebase-endpoint>.database.<region>.cloud.databricks.com" \
  --var="lakebase_user=<your-email>"

# 7. Deploy the Databricks App

# 7a. Create the workspace directory and upload app source files
databricks workspace mkdirs /Shared/lakebase-fsi-credit-decisioning/app --profile lakebase-demo

databricks workspace import /Shared/lakebase-fsi-credit-decisioning/app/app.py \
  --file 06_credit_app/app.py --format RAW --overwrite --profile lakebase-demo

databricks workspace import /Shared/lakebase-fsi-credit-decisioning/app/requirements.txt \
  --file 06_credit_app/requirements.txt --format RAW --overwrite --profile lakebase-demo

# 7b. Populate the app configuration file with your values (do not commit this file)
cp 06_credit_app/app.yaml /tmp/app_deploy.yaml
# Edit /tmp/app_deploy.yaml: replace all <placeholder> values with your catalog, host, and model details.
databricks workspace import /Shared/lakebase-fsi-credit-decisioning/app/app.yaml \
  --file /tmp/app_deploy.yaml --format RAW --overwrite --profile lakebase-demo

# 7c. Create and deploy the App
databricks apps create lakebase-credit-decisioning \
  --description "Real-time credit decisioning — Lakebase feature store" \
  --profile lakebase-demo

databricks apps deploy lakebase-credit-decisioning \
  --source-code-path /Workspace/Shared/lakebase-fsi-credit-decisioning/app \
  --profile lakebase-demo

# 7d. Grant the App's service principal access to UC and Lakebase
SP_NUMERIC=$(databricks apps get lakebase-credit-decisioning --profile lakebase-demo \
  | grep service_principal_id | awk '{print $2}')

SP_CLIENT_ID=$(databricks --profile lakebase-demo api get \
  /api/2.0/preview/scim/v2/ServicePrincipals/$SP_NUMERIC \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['applicationId'])")

echo "App SP client_id: $SP_CLIENT_ID"

# Then run the following in a notebook or via the SQL Statement Execution API,
# substituting your catalog, schema, and the SP client_id printed above:
#
#   GRANT USE CATALOG ON CATALOG <your_catalog> TO `<sp-client-id>`;
#   GRANT USE SCHEMA ON SCHEMA <your_catalog>.<your_schema> TO `<sp-client-id>`;
#   GRANT SELECT ON SCHEMA <your_catalog>.<your_schema> TO `<sp-client-id>`;
#   GRANT EXECUTE ON FUNCTION <your_catalog>.<your_schema>.credit_scoring_v1 TO `<sp-client-id>`;
#
# Then connect to Lakebase with an admin credential and run:
#
#   CREATE EXTENSION IF NOT EXISTS databricks_auth;
#   SELECT databricks_create_role('<sp-client-id>', 'SERVICE_PRINCIPAL');
#   GRANT CONNECT ON DATABASE databricks_postgres TO "<sp-client-id>";
#   GRANT USAGE ON SCHEMA public TO "<sp-client-id>";
#   GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "<sp-client-id>";
```

**Validation:** Run the connection-verification and schema-creation notebook (notebook 00) first; a clean run confirms Lakebase connectivity and UC schema availability. After the full pipeline completes, run the latency benchmark notebook (notebook 04) and confirm the SLA gate: p99 latency below 50 ms at 100 concurrent requests. Once the App is deployed, open its URL and verify the landing page loads with live benchmark stats, then submit a sample decision to confirm the feature lookup, model inference, and decision log write all succeed end-to-end.

> **Note:** The Lakebase instance itself cannot be created via CLI or Asset Bundle -- it must be provisioned through the Catalog Explorer UI before any other step. The UC and Lakebase permission grants for the App's service principal (step 7d) must also be applied manually after the App is first deployed, as they depend on the App's auto-generated service principal identity.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Operational Excellence** — MLflow tracking + UC registry make training reproducible and certifiable.
- **Reliability** — champion/challenger + governed serving; consistent train/serve features.
- **Performance Efficiency / Cost** — serverless training + serving instead of a standing grid.
- **Production gap-fill (for IGs):** monitoring/drift, retraining cadence, feature-store adoption,
  A/B or shadow serving, model-risk documentation.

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
