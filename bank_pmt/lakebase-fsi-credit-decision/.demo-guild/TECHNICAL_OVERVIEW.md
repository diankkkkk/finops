# Technical Overview: Real-time FSI Credit Decisioning with Lakebase

## Table of Contents

1. [Business Context](#1-business-context)
2. [Solution Summary](#2-solution-summary)
3. [Databricks Products Used](#3-databricks-products-used)
4. [Architecture](#4-architecture)
5. [Data Flow and Medallion Layers](#5-data-flow-and-medallion-layers)
6. [Component Deep-Dives](#6-component-deep-dives)
7. [Authentication Architecture](#7-authentication-architecture)
8. [Databricks App](#8-databricks-app)
9. [Multi-Model Champion/Challenger Framework](#9-multi-model-championchallenger-framework)
10. [Benchmark and SLA Gate](#10-benchmark-and-sla-gate)
11. [Regulatory and Governance Coverage](#11-regulatory-and-governance-coverage)
12. [Prerequisites](#12-prerequisites)
13. [Deployment Overview](#13-deployment-overview)
14. [Limitations and Scope Boundaries](#14-limitations-and-scope-boundaries)

---

## 1. Business Context

Banks and insurers running credit or underwriting decisioning on fragmented multi-system stacks face three structural problems:

| Problem | Root Cause |
|---|---|
| Broken lineage | Training data in one system, features served from another (e.g., Redis, Cassandra), audit logs in a third |
| Regulatory audit burden | Answering "why was customer X declined?" requires correlating three separate logs under deadline pressure |
| Training-serving skew | Features computed differently at training time vs. inference time because they live in separate systems |

This demo addresses all three by collapsing the training platform, feature store, and model serving layer into a single Databricks platform, using **Databricks Lakebase** as the unified OLTP feature store.

Two business segments are demonstrated:

- **Banking** — consumer credit decisioning with bureau signals, Open Banking cash flow verification, PEP/AML compliance gating, fraud velocity, and bancassurance cross-sell propensity
- **Insurance** — actuarial underwriting with risk class segmentation (Preferred / Standard / Substandard), Open Insurance cross-insurer claims data, and rate-up logic for non-standard risks

Both segments share the same Lakebase feature store, the same audit log, and the same Unity Catalog lineage graph.

---

## 2. Solution Summary

```
One platform. One catalog. Full lineage from raw data to regulatory audit.

  Raw Data → Delta (Bronze/Silver) → Lakebase (real-time serving) → MLflow Model → Decision → Audit Log
                                            ↑                            ↑               ↓
                                       sub-15ms p95                 champion         UC Lineage
                                      (serverless)                  (MLflow)        (full trail)
```

The demo eliminates the need for any external feature store infrastructure. Lakebase provides a PostgreSQL-compatible OLTP endpoint with B-tree indexed point lookups, achieving p95 < 15 ms for single-row feature retrieval — within the budget of a sub-50 ms end-to-end credit decision.

---

## 3. Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Databricks Lakebase** | OLTP PostgreSQL-compatible feature store; serves real-time feature lookups, credit limit checks, and decision audit writes at sub-15 ms p95 |
| **Delta Lake / Unity Catalog** | Bronze and silver feature tables; decision log; model registry; full lineage graph across the pipeline |
| **MLflow (Unity Catalog–backed)** | Model training, experiment tracking, model registration, versioning, aliasing (`champion`/challenger), and governance metadata |
| **Databricks Workflows (Lakeflow)** | Multi-task pipeline job orchestrating the five notebooks in sequence; declared as a DABs bundle resource |
| **Databricks Apps** | Interactive credit decisioning UI (Dash application); two segments (Banking / Insurance), two personas (Analyst / Risk Officer), model selector, cross-sell panel |
| **Databricks Asset Bundles (DABs)** | Infrastructure-as-code for the pipeline job and App; parameterized deployment via `databricks.yml` |
| **Databricks Secrets** | Secure storage of the Lakebase endpoint path; used by all runtimes (notebooks, jobs, App) for credential exchange |
| **Serverless Compute** | Pipeline job runs on serverless; App runs on serverless App runtime |
| **Unity Catalog (governance)** | Table-level and model-level access control; lineage tracking from raw features through model to decision log; `GRANT` statements for users and service principals |

> **Note:** This demo does **not** use Databricks Vector Search, Genie, or Agent Framework. It does not use a Databricks Model Serving endpoint — the MLflow model is loaded in-process within the Databricks App at startup, not served via a REST endpoint.

---

## 4. Architecture

### High-Level Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS PLATFORM                                  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    UNITY CATALOG (Governance Layer)                   │  │
│  │   Lineage · Access Control · Model Registry · Table Governance        │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌────────────┐  │
│  │   NOTEBOOK  │    │   NOTEBOOK  │    │   NOTEBOOK  │    │  NOTEBOOK  │  │
│  │  01: Data   │───▶│  02: Model  │───▶│  03: Feature│───▶│ 04: Bench  │  │
│  │  Generation │    │  Training   │    │    Store    │    │  mark      │  │
│  └─────────────┘    └─────────────┘    └─────────────┘    └────────────┘  │
│         │                  │                  │                  │          │
│         ▼                  ▼                  ▼                  ▼          │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌────────────┐  │
│  │ Delta Lake  │    │   MLflow    │    │  Lakebase   │    │  Decision  │  │
│  │  (Bronze /  │    │  UC Model   │    │  (OLTP PG   │    │    Log     │  │
│  │   Silver)   │    │  Registry   │    │  Endpoint)  │    │  (Delta)   │  │
│  └─────────────┘    └─────────────┘    └─────────────┘    └────────────┘  │
│                                               │                             │
│                                               │ psycopg2 / JDBC             │
│                                               ▼                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    DATABRICKS APP (Serverless)                        │  │
│  │                                                                       │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────────┐   │  │
│  │  │  Segment     │  │  Model       │  │  Decision Pipeline        │   │  │
│  │  │  Selector    │  │  Selector    │  │  (Lakebase lookup →       │   │  │
│  │  │  Banking /   │  │  LightGBM /  │  │   KYC/PEP/Fraud →        │   │  │
│  │  │  Insurance   │  │  XGBoost /   │  │   Model inference →       │   │  │
│  │  └──────────────┘  │  Logistic Reg│  │   APPROVE/DECLINE)        │   │  │
│  │                    └──────────────┘  └──────────────────────────┘   │  │
│  │                                                                       │  │
│  │  ┌──────────────────────────────────────────────────────────────┐   │  │
│  │  │  Risk Officer Dashboard (portfolio KPIs, live decision feed)  │   │  │
│  │  └──────────────────────────────────────────────────────────────┘   │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │              DATABRICKS WORKFLOWS (Lakeflow)                          │  │
│  │  Job: 01 → 02 → 03 → 04 → 05  (serverless, DABs-managed)            │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘

External (mocked in demo):
  Bureau API · Cash Flow API · KYC/AML · PEP Screening · Open Banking · Open Insurance
```

### Lakebase Data Model

Three tables behind a single PostgreSQL endpoint:

```
credit_features ──────────────────────────────────────────────────────────
  customer_id (PK, B-tree)
  age, income_monthly, credit_score, open_accounts, total_debt,
  payment_history, utilization, months_employed, derogatory_marks,
  debt_to_income, income_band, score_band, risk_tier,
  feature_version, pipeline_ts, last_updated

credit_limits ─────────────────────────────────────────────────────────────
  customer_id (PK, FK → credit_features)
  credit_limit, available, utilization, tier, last_updated

decision_log ──────────────────────────────────────────────────────────────
  (customer_id, decision_ts) (composite PK)
  features_snapshot (JSON), model_version, score, decision,
  reason_codes, latency_ms
  Indexes: customer_id, decision_ts DESC
```

---

## 5. Data Flow and Medallion Layers

### Pipeline Sequence

The pipeline is orchestrated as a five-task Databricks Workflow. Each notebook is a discrete stage with explicit dependencies:

```
[01 Data Generation]
        │
        ▼
[02 Model Training]
        │
        ▼
[03 Feature Store]
        │
        ▼
[04 Benchmark]
        │
        ▼
[05 Decision Log]
```

### Bronze Layer

**Produced by:** Data generation notebook  
**Storage:** Delta table in Unity Catalog (`{catalog}.{schema}.credit_features_bronze`)  
**Content:** 100,000 rows of synthetic credit features generated with realistic statistical distributions (log-normal income, beta-distributed credit scores, etc.). Simultaneously written to Lakebase (`credit_features` table) as the initial serving layer population.

Schema: `customer_id`, `age`, `income_monthly`, `credit_score`, `open_accounts`, `total_debt`, `payment_history`, `utilization`, `months_employed`, `derogatory_marks`, `last_updated`

### Silver Layer

**Produced by:** Feature store notebook  
**Storage:** Delta table in Unity Catalog (`{catalog}.{schema}.credit_features_silver`)  
**Content:** Enriched features computed in Spark from the bronze table. Derived columns added: `debt_to_income`, `income_band`, `score_band`, `risk_tier`, `feature_version`, `pipeline_ts`.

The silver table is the source of truth for both batch analytics and the Lakebase sync. After the silver table is written, the derived columns are pushed back to Lakebase via a batch UPDATE, keeping the OLTP serving layer in sync with the Delta lineage.

### Gold / Serving Layer

**Produced by:** Feature store notebook (Lakebase sync) and decision log notebook  
**Storage (features):** Lakebase PostgreSQL endpoint (`credit_features` table, enriched)  
**Storage (audit):** Delta table (`{catalog}.{schema}.decision_log`) + Lakebase (`decision_log` table)  
**Content:** The Lakebase `credit_features` table is the real-time serving layer. The `decision_log` captures every decision with the full feature snapshot, model version, score, decision outcome, reason codes, and latency.

A Unity Catalog Delta table (`{catalog}.{schema}.feature_store_live`) is also created by reading from Lakebase via Spark JDBC and writing to Delta. This gives risk analysts governed SQL access to the live feature set with full UC lineage, without requiring a direct PostgreSQL connection.

### Lineage Graph

```
{catalog}.{schema}.credit_features_bronze (Delta)
        │
        ▼  [Feature store notebook — Spark transforms]
{catalog}.{schema}.credit_features_silver (Delta)
        │
        ├──▶ {catalog}.{schema}.feature_store_live (Delta, UC view over Lakebase)
        │
        ▼  [Model training notebook — MLflow]
{catalog}.{schema}.credit_scoring_v1 (MLflow UC Model Registry)
{catalog}.{schema}.credit_scoring_xgb
{catalog}.{schema}.credit_scoring_lr
        │
        ▼  [Decision log notebook + App]
{catalog}.{schema}.decision_log (Delta, partitioned by decision)
```

All nodes in this graph are visible in the Unity Catalog Explorer lineage view.

---

## 6. Component Deep-Dives

### 6.1 Data Generation Notebook

Generates synthetic credit features using statistically realistic distributions:
- Log-normal income distribution
- Beta-distributed credit scores (right-skewed toward lower scores)
- Beta-distributed derogatory marks (most customers have zero)

Data is written to both Delta (for training and batch analytics) and Lakebase (for real-time serving) in the same notebook run. Row counts are cross-validated between both systems before the notebook completes.

A second Lakebase table (`credit_limits`) is populated via a server-side `INSERT … SELECT` from `credit_features`, deriving credit limit, available balance, and tier from the feature values.

### 6.2 Model Training Notebook

Trains three models on the silver feature table using MLflow experiment tracking:

| Model | Algorithm | Calibration | UC Alias |
|---|---|---|---|
| Champion | LightGBM (gradient boosting) | None (raw probabilities) | `champion` |
| Challenger 1 | XGBoost (sklearn API) | None | `champion` |
| Challenger 2 | Logistic Regression + isotonic calibration | Isotonic (Platt scaling via `CalibratedClassifierCV`) | `champion` |

All three models are registered in Unity Catalog with the `champion` alias. The App loads all three at startup and uses the model selector to route inference.

**Label derivation:** A binary label (approve/decline) is derived deterministically from the feature combination using a rules-based scorecard. In production this would come from observed default/repayment outcomes.

**Metrics logged to MLflow:** AUC-ROC, Brier Score, KS Statistic, precision, recall, F1. Feature importance (gain-based) is logged as a JSON artifact.

**Why isotonic calibration matters:** IFRS 9, CECL, and Basel IV IRB require Probability of Default (PD) estimates aligned to observed default frequencies. A model with high AUC but poor calibration ranks risks correctly but cannot produce reliable loss forecasts. The calibrated Logistic Regression challenger demonstrates this explicitly.

### 6.3 Feature Store Notebook

Performs three operations:

1. **Silver layer creation** — Spark transforms on the bronze table produce derived features (`debt_to_income`, `income_band`, `score_band`, `risk_tier`) and write to a silver Delta table.

2. **Lakebase sync** — The derived columns are pushed to the Lakebase `credit_features` table via `psycopg2.extras.execute_batch` in pages of 5,000 rows. This keeps the OLTP serving layer in sync with the Delta lineage without a separate ETL pipeline.

3. **UC view creation** — The Lakebase table is read back via Spark JDBC and written as a Delta table in Unity Catalog (`feature_store_live`). This exposes the live feature set to SQL analysts under UC governance with full lineage, without requiring a direct PostgreSQL connection.

### 6.4 Benchmark Notebook

Measures end-to-end credit decisioning latency across concurrency levels (1, 10, 50, 100, 500 concurrent requests) using Python `ThreadPoolExecutor`.

Each request executes the full decision loop:
1. Point lookup in Lakebase (`credit_features` + `credit_limits`) via connection pool
2. LightGBM inference (in-process, model loaded in memory)
3. Business rules evaluation (score threshold + limit availability + reason codes)

**SLA gate:** p99 < 50 ms at 100 concurrent requests. Reference results (AWS us-east-1, serverless Lakebase, 100K rows): p50 ≈ 7 ms, p95 ≈ 14 ms, p99 ≈ 22 ms at 100 concurrent — **PASS**.

A separate latency breakdown measures DB time vs. model inference time independently. LightGBM inference is typically < 1 ms in-process; the Lakebase lookup accounts for the majority of end-to-end latency.

> **Note:** End-to-end latency in the benchmark uses mock bureau and KYC APIs. Production latency will vary based on external API round-trip time (real bureau calls typically add 80–300 ms).

### 6.5 Decision Log Notebook

Simulates 10,000 credit decisions and writes the full audit trail to:
- **Delta table** (`{catalog}.{schema}.decision_log`) — partitioned by `decision` (APPROVE/DECLINE), queryable via SQL with UC lineage
- **Lakebase** (`decision_log` table) — composite primary key `(customer_id, decision_ts)`, indexed on `customer_id` and `decision_ts DESC` for real-time audit queries

Each decision record includes: `customer_id`, `features_snapshot` (full JSON feature vector at decision time), `model_version`, `score`, `decision`, `reason_codes`, `latency_ms`, `decision_ts`.

The audit reconstruction query demonstrates that a regulator asking "why was customer X declined?" can be answered from a single catalog without joining external systems.

---

## 7. Authentication Architecture

The demo implements a layered credential resolution strategy that works across all Databricks execution contexts without requiring static passwords.

### Credential Resolution Priority (Notebooks and Jobs)

A shared authentication utility notebook is included via `%run` in all pipeline notebooks. It resolves credentials in the following priority order:

| Priority | Context | Mechanism |
|---|---|---|
| 0 (preferred) | Any Databricks runtime | Databricks SDK `generate_database_credential` via Lakebase endpoint path stored in Databricks Secrets |
| 1 | Interactive notebook | Notebook context token → direct PostgreSQL connect (public endpoints) |
| 2 | Serverless job / App | `DATABRICKS_TOKEN` env var → REST credential exchange |
| 3 | SP-based automation | Service Principal M2M OAuth (client credentials flow) → REST credential exchange |
| 4 | Manual override | Stored PAT in Databricks Secrets |

**Required secret:** A Databricks secret scope (named `lakebase-demo` in the demo) must contain the Lakebase endpoint path (`endpoint_path` key). This is the only required secret for interactive and App contexts. Service Principal credentials (`sp_client_id`, `sp_client_secret`) are optional fallbacks for NCC/private-endpoint environments.

### App Authentication (Two-Tier)

The Databricks App uses a two-tier approach:

1. **User identity (browser sessions):** The Apps runtime injects `X-Forwarded-Access-Token` with the user's own OAuth token on every page request. The App captures this and exchanges it for a Lakebase-specific credential via the Databricks REST API. Each user connects to Lakebase under their own identity.

2. **SDK fallback (startup / background):** At App startup and for non-browser requests, the App's built-in service principal uses the Databricks SDK `generate_database_credential` method. The SP's `client_id` is available as an environment variable injected by the Apps runtime.

**No static passwords are stored in the App.** The `LAKEBASE_ENDPOINT_PATH` environment variable is the only Lakebase-specific configuration value required.

### PostgreSQL Role Requirement

Before any identity (human user or service principal) can authenticate to Lakebase, a PostgreSQL role must be created for that identity using the `databricks_create_role` SQL function. This is a one-time setup step per identity. Granting `CAN_USE` in the Databricks UI is not sufficient — the PostgreSQL role must be created explicitly.

---

## 8. Databricks App

The App is a Dash application deployed on Databricks Apps (serverless). It loads all three MLflow models at startup from Unity Catalog and maintains a PostgreSQL connection pool to Lakebase.

### Personas and Views

**Technical Analyst (Banking)**
- Customer ID lookup → Lakebase feature retrieval
- Feature vector displayed in 5 Cs of Credit grouping (Character, Capacity, Capital, Conditions, Profile)
- External enrichment panel: bureau score, cash flow score, KYC/AML status, PEP screening, fraud velocity, Open Banking income verification (all mocked with realistic latency)
- Decision pipeline trace with per-step latency
- Model score vs. cutoff display with labeled tier and KYC chips
- Model governance panel: model name, version, alias, MRM status
- Model comparison chart: scores from all three models side by side
- Feature contributions
- Bancassurance cross-sell propensity panel (Credit Protection, Auto Insurance, Life Insurance) — shown on APPROVE decisions only

**Underwriting Analyst (Insurance)**
- Same customer lookup with actuarial risk score (0–100) and risk class (Preferred / Standard / Substandard)
- Open Insurance data panel: cross-insurer claims count (3yr), policy count, loss ratio
- Feature vector in actuarial groupings (Risk Profile, Financial Health, Policyholder)
- Rate-up indicator for Substandard risks (+20% premium surcharge)

**Risk Officer (both segments)**
- Portfolio KPIs: approval rate, total credit portfolio, tier distribution
- Approval rate trend with anomaly callout (flags drops > 5 pp over last 10 decisions)
- Score distribution in FICO bands (300–850)
- Decision Mix donut chart (drills into top reason codes per segment on click)
- Live decision feed
- Manual review queue (borderline declines within 10 pp of cutoff)

### App Configuration

The App is configured via environment variables in an `app.yaml` file. Required values include the Lakebase host, Lakebase endpoint path (for credential exchange), Unity Catalog coordinates, and MLflow model names. All values are placeholders in the committed file; real values are substituted at deploy time.

---

## 9. Multi-Model Champion/Challenger Framework

The demo implements a working champion/challenger infrastructure as required by model risk management frameworks (SR 26-2, CMN 4.557):

- **Champion model** (LightGBM): highest AUC, drives production decisions
- **Challenger 1** (XGBoost): alternative gradient boosting implementation
- **Challenger 2** (Logistic Regression + isotonic calibration): probability-calibrated baseline for IFRS 9 PD estimation

All three models are registered in Unity Catalog with the `champion` alias on their respective model names. The App loads all three at startup. The model selector in the sidebar routes inference to the selected model without reloading the page.

The model comparison panel shows scores from all three models side by side for any customer lookup, enabling side-by-side validation without exporting data to an external environment.

---

## 10. Benchmark and SLA Gate

The benchmark notebook measures the full decision loop (not just the database query) at multiple concurrency levels. The SLA gate is evaluated at 100 concurrent requests:

| Concurrency | p50 | p95 | p99 | Throughput |
|---|---|---|---|---|
| 1 req/s | ~4 ms | ~8 ms | ~12 ms | — |
| 10 req/s | ~5 ms | ~10 ms | ~14 ms | ~200/s |
| 50 req/s | ~6 ms | ~12 ms | ~18 ms | ~800/s |
| 100 req/s | ~7 ms | ~14 ms | ~22 ms | ~1,400/s |

> These are illustrative reference results from a specific environment (AWS us-east-1, serverless Lakebase). Run the benchmark notebook in your own environment to measure actual results.

**SLA gate:** p99 < 50 ms at 100 concurrent — PASS in the reference environment.

If the gate fails, the notebook recommends adding an in-memory cache for hot features (top 10% of customer IDs) as a hybrid architecture.

---

## 11. Regulatory and Governance Coverage

The demo surfaces regulatory framing for both segments. The following frameworks are referenced in the documentation and demo talk tracks:

**Banking**
- SR 26-2 (US Federal Reserve / OCC) — model inventory, champion/challenger tracking
- CMN 4.966/2021 (Brazil BACEN, IFRS 9) — PD calibration, auditability
- LGPD Art. 20 / FCRA / GDPR Art. 22 — right to explanation, adverse reason codes
- Open Finance Brazil (BCB) — real-time cash flow data from consented bank accounts
- FATF Recommendation 12 — PEP = Enhanced Due Diligence, not auto-decline
- BACEN BCB 303 — full explainability, audit trail retention

**Insurance**
- CNSP 321/2015 (Brazil SUSEP) — actuarial technical note, model documentation
- SUSEP OPIN Circular 635 + 662 — Open Insurance cross-insurer data sharing
- Solvency II / EIOPA ORSA — internal models, risk calibration, capital adequacy
- EU AI Act Annex III (effective August 2026) — insurance underwriting as high-risk AI
- MAS Notice 126 (Singapore) — fair dealing, documented underwriting basis

**Unity Catalog as the audit artifact:** The lineage graph from raw features through model to decision log is the evidence base for regulatory audit requests. A single URL in the UC Explorer answers "where did this decision come from?"

---

## 12. Prerequisites

| Requirement | Details |
|---|---|
| Databricks workspace with Unity Catalog enabled | All editions |
| Lakebase instance | Created via Catalog Explorer → Lakebase → Create (UI only; no CLI/API for instance creation) |
| DBR 15.4 ML LTS or later | `lightgbm`, `xgboost`, `scikit-learn`, `psycopg2-binary` pre-installed on ML runtimes |
| Unity Catalog with `USAGE` + `CREATE SCHEMA` privileges | Required on the target catalog |
| Databricks CLI | For setup script and DABs deployment |
| Databricks secret scope | Named `lakebase-demo` with `endpoint_path` key set to the Lakebase endpoint path |
| PostgreSQL role per identity | One-time setup per human user and service principal via `databricks_create_role` SQL function |

### Python Dependencies

The pipeline notebooks use:
- `lightgbm >= 4.0.0`
- `xgboost >= 2.0.0`
- `scikit-learn >= 1.3.0`
- `mlflow >= 2.13.0`
- `psycopg2-binary >= 2.9.0`
- `numpy >= 1.24.0`
- `pandas >= 2.0.0`
- `databricks-sdk >= 0.80.0` (required for `generate_database_credential` — declared in the job environment spec, not via `%pip` in notebooks)

The App additionally requires:
- `dash == 2.18.2`
- `dash-bootstrap-components == 1.6.0`
- `plotly == 5.22.0`

---

## 13. Deployment Overview

### Setup Path

1. **Create Lakebase instance** — UI only (Catalog Explorer → Lakebase → Create). Copy the host and endpoint path.
2. **Create secret scope** — Store the Lakebase endpoint path in a Databricks secret scope.
3. **Deploy pipeline** — Either run the setup notebook interactively (creates a multi-task Workflow automatically) or use `databricks bundle deploy` with the DABs configuration.
4. **Run pipeline** — Execute notebooks 00 → 05 in order (interactive) or trigger the Workflow job.
5. **Deploy App** — Upload App source to the workspace, fill environment variable placeholders in the App configuration file, create and deploy the App via CLI.
6. **Grant App service principal access** — After App deployment, grant the App's built-in SP access to Unity Catalog (USE CATALOG, USE SCHEMA, SELECT, EXECUTE) and create its PostgreSQL role in Lakebase.

### DABs Configuration

The bundle (`databricks.yml`) declares the following parameterized variables:
- `catalog` — Unity Catalog name
- `schema` — UC schema name (default: `lakebase_credit_demo`)
- `lakebase_host` — Lakebase endpoint host
- `lakebase_user` — Databricks email or SP client ID
- `n_rows` — Synthetic dataset size (default: 100,000)
- `model_name` — Registered champion model name

Two targets are defined: `dev` (default, development mode) and `prod` (production mode).

### Teardown

A teardown script removes all created resources idempotently: UC Delta tables, UC registered models, the Databricks App, and the pipeline job. The UC schema is dropped only if explicitly requested via a flag. Lakebase PostgreSQL tables are managed within the notebooks themselves (idempotent `DROP TABLE IF EXISTS` at the start of each relevant notebook).

---

## 14. Limitations and Scope Boundaries

The following are explicitly **not** present in this demo:

- **No Databricks Vector Search** — the demo does not use embeddings or semantic search
- **No Genie / AI/BI** — no natural language query interface over the decision data
- **No Agent Framework** — no multi-step agentic workflows
- **No Model Serving endpoint** — the MLflow model is loaded in-process within the App, not deployed as a REST endpoint via Databricks Model Serving
- **No real bureau or KYC APIs** — all external enrichment (bureau, cash flow, KYC, PEP, fraud velocity, Open Banking, Open Insurance, actuarial) is mocked with realistic latency distributions
- **No real customer data** — all 100,000 customer records are synthetically generated
- **No Lakeflow pipelines (DLT)** — the pipeline uses standard Databricks Workflows with notebook tasks, not Delta Live Tables
- **Lakebase instance creation is UI-only** — there is no CLI or API to create a Lakebase instance; this step must be performed in the browser before running any notebook