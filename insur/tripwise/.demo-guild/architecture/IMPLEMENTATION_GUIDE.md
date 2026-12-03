# TripWise: Usage-Based Insurance Agent Portal
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: tripwise demo.

| Overview |  |
|---|---|
| What it is | An end-to-end usage-based (telematics) insurance demo that scores driver behavior from trip telemetry, surfaces contextual per-trip embedded insurance offers, predicts fair premium discounts with a governed ML model, and lets agents act on everything from a single portal with natural-language analytics. The demo deploys as a Databricks Asset Bundle and covers the full carrier loop: risk scoring, embedded distribution, and conversion analytics. |
| Intended audience | Teams pursuing Usage-based / telematics insurance pricing; Embedded insurance offer targeting and conversion, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Data Warehousing (Databricks SQL), AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 45–60 minutes for the demo (including data generation, model training, and the manual pre-deploy steps for Genie, Lakebase, and secrets); 3–6 months to a production deployment. |
| Built with | Data Engineering (Lakeflow), Data Warehousing (Databricks SQL), AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Usage-based insurance demands a single governed platform that can move from raw trip telemetry to a scored ML prediction to a natural-language business question without data ever leaving a controlled lineage boundary. Databricks delivers exactly that. Lakeflow pipelines land and transform telematics data; Databricks SQL powers the aggregations and KPI queries that feed the portal; an XGBoost premium-forecast model is trained, tracked in MLflow, registered in Unity Catalog, and served at scale-to-zero latency via Model Serving, all under the same governance layer. AI/BI Dashboards surface conversion-funnel analytics, while a Genie space lets business users ask questions in plain language over the same governed tables. Mosaic AI ties it together with an LLM endpoint for personalized customer communications. No stitched stack, no duplicated data, no separate governance tool.

**The problem this solves:**

Carriers operating usage-based insurance programs typically manage pricing models, telematics pipelines, offer-distribution logic, and analytics in separate systems, creating lag between a driver's behavior and the premium or offer they actually see. Underwriters cannot act on behavioral signals in real time, embedded offers are decoupled from the moment of risk, and conversion analytics live in a different tool from the model that drives pricing. This solution closes that loop: a single agent portal connects live device registrations, a governed ML-predicted discount, contextual embedded offers, and natural-language analytics so that pricing, distribution, and performance measurement operate from one coherent, governed surface.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Telematics data, pricing models, and offer logic live in separate systems with no shared governance, creating lag between driver behavior and pricing action. | Lakeflow pipelines, Unity Catalog governance, and Model Serving unify telemetry ingestion, ML-predicted discounts, and offer targeting in a single governed platform. |
| Underwriters and product managers query disconnected BI tools and cannot ask ad-hoc questions against the same data driving the model. | An AI/BI Dashboard and an embedded Genie space give business users self-service analytics and natural-language querying over the same governed tables the model consumes. |
| Personalized customer communications require manual drafting or a separate CRM integration outside the pricing workflow. | An LLM endpoint via Mosaic AI generates personalized premium-adjustment emails directly within the agent portal, triggered by the same discount prediction workflow. |

## 2. Solution Components
This solution combines Databricks data, ML, and AI products into a single usage-based insurance portal that takes a carrier from raw telematics to agent action.

| Capability | Purpose | Databricks products |
|---|---|---|
| Telematics-driven risk scoring and pricing | Score driver behavior from trip telemetry and translate it into actuarially grounded premium inputs | Lakeflow pipelines, Unity Catalog |
| ML-driven premium discount prediction | Predict a fair, personalized discount for a selected driver using a governed XGBoost model | Model Serving, Unity Catalog (model registry) |
| Embedded insurance offer targeting | Surface contextual per-trip riders at the moment of risk and track offer-to-conversion funnel by trigger, product, and geography | Lakeflow pipelines, Unity Catalog |
| Real-time device registration and streaming | Ingest and expose live device-registration events to the portal with low latency | Lakebase, Lakeflow pipelines |
| Natural-language analytics for agents | Let insurance agents query driver, policy, and conversion data in plain English without writing SQL | Genie |
| Agent portal and personalized communication | Provide a unified front end for KPI monitoring, premium actions, and LLM-generated customer emails | Databricks Apps, AI Gateway, Lakeview dashboards |

## 3. Reference Architecture
*(Bound reference architecture: `arch_ml_risk_scoring` — bind_with_review @ MED.)*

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
|--------|--------------|-----------------|---------|
| Synthetic telemetry and insurance data (demo-only) | Driver profiles, policies, trip records, offer events, and conversion facts | Generated by a data-generation notebook that writes directly to Unity Catalog; idempotent and re-runnable via the bundle setup job | One-time load at setup; re-run the setup job to refresh |
| Lakebase (autoscaling Postgres instance) | Real-time device registrations including device ID, driver name, registration coordinates, and activity timestamps | A streaming notebook populates the `devices` table; the app reads it live via the Databricks Postgres credentials API | Continuous stream; app queries on demand |
| Optional live telemetry ingest (demo-only, requires external connection) | Raw trip telemetry from an external ingest bus | A separate ingest notebook reads connection credentials from a Databricks secret scope and lands records into Unity Catalog | Near-real-time; only active when the optional secret scope is configured |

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
### Module 1 — Telematics Data Pipeline and Feature Engineering
**Purpose:** Ingest raw trip telemetry, build aggregated driver-behavior tables, and produce a governed ML feature table ready for model training. **Primary persona:** Data engineer / ML engineer.
**Functionality:** Lakeflow pipelines run a sequence of notebooks that generate and land telemetry history, compute per-driver aggregates, and write a premium-feature table into Unity Catalog, providing a reproducible, idempotent foundation for all downstream scoring and analytics.
**Databricks products:** Lakeflow (pipeline orchestration via Databricks Asset Bundle jobs), Unity Catalog

---

### Module 2 — ML-Driven Premium Discount Prediction
**Purpose:** Train, register, and serve an XGBoost model that predicts a fair premium discount from a driver's behavioral features. **Primary persona:** Actuary / underwriter.
**Functionality:** A training notebook fits the model against the feature table and registers it in Unity Catalog; the registered model is then deployed to a scale-to-zero Model Serving endpoint so the agent portal can request a real-time discount prediction for any selected driver.
**Databricks products:** Unity Catalog (model registry), Model Serving, Lakeflow (setup job)

---

### Module 3 — Real-Time Device Registration and Streaming
**Purpose:** Capture live device-registration events from connected vehicles and make them immediately queryable in the portal. **Primary persona:** Operations / telematics engineer.
**Functionality:** A streaming notebook continuously writes device-registration records from a Lakebase (autoscaling Postgres) instance, populating a live registration table that the portal reads to display current device status and geographic distribution.
**Databricks products:** Lakebase, Lakeflow (streaming notebook)

---

### Module 4 — Embedded Insurance Offer Targeting and Conversion Tracking
**Purpose:** Surface contextual per-trip insurance offers at the moment of risk and record conversion outcomes for performance analysis. **Primary persona:** Product manager / distribution analyst.
**Functionality:** Offer and conversion fact tables, built from trip telemetry and contextual triggers (weather, zone, road-condition riders), feed both the portal's funnel visualizations and a Lakeview dashboard that tracks offer-shown-to-conversion rates by trigger type, product, and geography.
**Databricks products:** Unity Catalog, Lakeview (embedded dashboard), Databricks Apps

---

### Module 5 — Conversion and Offer Performance Analytics
**Purpose:** Give business users a visual, self-service view of the full offer-to-conversion funnel and key UBI performance indicators. **Primary persona:** Business analyst / product manager.
**Functionality:** An embedded Lakeview dashboard renders KPI tiles, a conversion funnel, offer-performance charts, and a US registration map, all sourced from Unity Catalog aggregation tables and refreshed on demand through a SQL warehouse.
**Databricks products:** Lakeview, Unity Catalog, SQL Warehouse, Databricks Apps

---

### Module 6 — Natural-Language Analytics for Insurance Agents
**Purpose:** Let agents and analysts query driver, policy, offer, and conversion data in plain English without writing SQL. **Primary persona:** Insurance agent / business analyst.
**Functionality:** A Genie space backed by the core UBI tables is embedded directly in the agent portal; users type free-form questions and receive answers drawn from live Unity Catalog data, with no SQL authoring required.
**Databricks products:** Genie, Unity Catalog, SQL Warehouse, Databricks Apps

---

### Module 7 — Agent Premium Action and Personalized Communication
**Purpose:** Enable an agent to act on model predictions by adjusting a driver's premium and generating a personalized outreach email in a single workflow. **Primary persona:** Insurance agent / underwriter.
**Functionality:** The portal calls the Model Serving endpoint to retrieve a predicted discount for a selected driver, allows the agent to review and override the value, then invokes a foundation model via the AI Gateway to draft a personalized customer email reflecting the agreed premium terms.
**Databricks products:** Model Serving, AI Gateway (LLM endpoint), Databricks Apps

---

### Module 8 — Unified Agent Portal
**Purpose:** Consolidate all UBI capabilities into a single, governed web application that agents access from the Databricks workspace. **Primary persona:** Insurance agent / portal administrator.
**Functionality:** A Databricks App hosts the full portal, routing agent interactions to the SQL warehouse for data queries, to Model Serving and the AI Gateway for scoring and generation, to Lakebase for live device data, and to the embedded Lakeview dashboard and Genie space, with all configuration managed through Asset Bundle variables so the app is portable across workspaces.
**Databricks products:** Databricks Apps, SQL Warehouse, Model Serving, AI Gateway, Lakebase, Lakeview, Genie, Unity Catalog, Databricks Asset Bundles

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI ≥ 1.4 authenticated to the target workspace (`databricks auth login`). A SQL warehouse ID. Three manual components created before bundle deploy: a Genie space (Genie spaces cannot be expressed as bundle resources), an autoscaling Lakebase instance with a federated service-principal Postgres role, and — only for the optional live telemetry ingest — a `zerobus` secret scope. See `MANUAL_DEPLOY.md` for the full per-component instructions.

**Compute:** The setup job runs notebooks on cluster compute provisioned by the bundle; the app and serving endpoint are serverless / scale-to-zero. No pinned Databricks Runtime is required beyond what the bundle specifies.

```bash
# 1. Clone the repository and authenticate the CLI
git clone <repo-url> && cd <repo-dir>
databricks auth login

# 2. Create manual prerequisites (once per workspace, before bundle deploy)
#    a. Genie space: create via workspace UI (Genie → New space), add the demo tables,
#       copy the space ID from the URL.
#    b. Lakebase: confirm the autoscaling instance exists, populate the devices table
#       by running the device-registration streaming notebook, then federate the app SP:
databricks postgres create-role \
  --instance-name <lakebase_instance_name> \
  --principal <app-service-principal-application-id>
#    c. (Optional) zerobus secret scope for live telemetry ingest:
databricks secrets create-scope zerobus
databricks secrets put-secret zerobus ingest_url
databricks secrets put-secret zerobus workspace_url
databricks secrets put-secret zerobus client_id
databricks secrets put-secret zerobus client_secret

# 3. Configure bundle variables
#    Edit targets.dev.variables in databricks.yml (or pass --var flags below):
#    warehouse_id, genie_space_id, lakebase_host, lakebase_instance_name,
#    lakebase_endpoint, lakebase_user, lakebase_schema

# 4. Validate and deploy the bundle (app, setup/teardown jobs, Lakeview dashboard)
databricks bundle validate -t dev
databricks bundle deploy   -t dev

# 5. Build the data foundation, ML feature table, and model serving endpoint
#    (idempotent — safe to re-run; UC setup script runs first, then aggregates,
#     feature engineering, XGBoost training, and endpoint deployment)
databricks bundle run tripwise_setup -t dev

# 6. Grant the app service principal post-deploy access
#    CAN_USE on the SQL warehouse
#    CAN_QUERY on the model serving endpoint (created by tripwise_setup)
#    SELECT on the Unity Catalog tables
#    CAN_USE/query on the Genie space
#    USAGE/SELECT/INSERT on the Lakebase schema via the federated Postgres role
#    (See MANUAL_DEPLOY.md §4 for the full grant list)
```

**Validation:** After the setup job completes, open the deployed app from the workspace Apps page. Confirm the KPI tiles, conversion funnel, and US registration map load, that the premium-discount prediction returns a value for a selected driver (confirming the model serving endpoint is reachable), that the Genie assistant responds to a natural-language query, and that the embedded Lakeview dashboard renders. A clean `databricks bundle run tripwise_teardown -t dev` followed by `tripwise_setup` re-run should return the environment to a fully working state, confirming idempotency.

**Note on components not deployable via Asset Bundles:** The Genie space and the autoscaling Lakebase instance (including its service-principal Postgres role federation) must be created manually before `databricks bundle deploy`. These components cannot be expressed as bundle resources. All workspace-specific identifiers for these components are then passed into the bundle as variables so no values are hardcoded in app or notebook code.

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
