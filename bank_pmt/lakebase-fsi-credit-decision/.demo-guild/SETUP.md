# Real-time FSI Credit Decisioning with Lakebase — Setup Guide

## Overview

This solution accelerator demonstrates how **Databricks Lakebase** collapses a traditionally fragmented credit decisioning stack — separate model training environment, external feature store, and model serving layer — into a single unified platform. It covers two financial services segments:

- **Banking**: Consumer credit decisioning with bureau signals, Open Banking cash-flow verification, PEP/AML compliance gating, fraud velocity, and bancassurance cross-sell propensity scoring.
- **Insurance**: Actuarial underwriting with risk-class segmentation, Open Insurance cross-insurer claims data, and rate-up logic for non-standard risks.

Both segments share the same Lakebase feature store, the same audit log, and the same Unity Catalog lineage.

**Databricks Products Used:**
- **Lakebase** — PostgreSQL-compatible OLTP endpoint for sub-15 ms p95 real-time feature serving
- **Delta Lake / Unity Catalog** — governed storage for raw features, engineered features, and the decision audit log; full lineage from raw data through model to decision
- **MLflow (Unity Catalog model registry)** — multi-model training, registration, champion/challenger alias management, and model governance metadata
- **Databricks Workflows (Jobs)** — orchestrated five-notebook pipeline run on Serverless compute
- **Databricks Apps** — interactive credit decisioning UI (Dash application) with built-in service principal identity and OAuth-based Lakebase authentication
- **Databricks Secrets** — secure storage of the Lakebase endpoint path and optional service principal credentials
- **Databricks Asset Bundles (DABs)** — infrastructure-as-code deployment of the pipeline job and App

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Databricks workspace with Unity Catalog enabled | All editions |
| **Lakebase instance** (created via UI — see Step 3) | Catalog Explorer → Lakebase → Create |
| DBR 15.4 ML LTS or later | `lightgbm`, `xgboost`, `scikit-learn`, `psycopg2-binary` pre-installed on ML runtimes |
| UC catalog with `USAGE` + `CREATE SCHEMA` privileges | Ask your workspace admin |
| Databricks CLI v0.200+ installed and authenticated | `pip install databricks-cli` or use the official installer |
| Python 3.9+ (local, for scripts) | Required for `scripts/run_pipeline.py` and `scripts/setup.sh` |

---

## Step-by-Step Setup

### Step 1 — Clone the Repository

```bash
git clone https://github.com/databricks-industry-solutions/lakebase-fsi-credit-decisioning.git
cd lakebase-fsi-credit-decisioning
```

### Step 2 — Authenticate the Databricks CLI

```bash
databricks auth login \
  --host https://<your-workspace>.cloud.databricks.com \
  --profile lakebase-demo
```

Verify authentication:

```bash
databricks auth describe --profile lakebase-demo
```

### Step 3 — Create a Lakebase Instance (UI — required before any notebook)

> **Note:** Lakebase instances are created through the Databricks UI only. There is no CLI or API to create an instance.

1. Open **Catalog Explorer** in the left sidebar
2. Click **Lakebase** → **Create Lakebase**
3. Choose a name (e.g., `lakebase-credit-demo`) and your cloud region
4. Wait approximately 2 minutes for provisioning
5. Click the instance → copy the **Host** value (format: `ep-xxxxx.database.<region>.cloud.databricks.com`)
6. Click **Generate credential** → copy the token (TTL: ~60 minutes for interactive use, ~14 minutes for pipeline use)
7. Copy the **Endpoint path** (format: `projects/<name>/branches/<branch>/endpoints/primary`) — needed for the secret scope

### Step 4 — Create the Databricks Secret Scope

The notebooks and the App use a secret scope named `lakebase-demo`. The `endpoint_path` key is the only required secret; it enables the Databricks SDK to exchange credentials automatically across all runtimes (interactive notebook, serverless job, Databricks App).

```bash
# Create the scope
databricks secrets create-scope lakebase-demo --profile lakebase-demo

# Store the Lakebase endpoint path (the only required secret)
# Format: projects/<project>/branches/<branch>/endpoints/primary
databricks secrets put-secret lakebase-demo endpoint_path \
  --string-value "<your-lakebase-endpoint-path>" \
  --profile lakebase-demo
```

> **Optional — Service Principal fallback** (only needed for NCC/private-endpoint environments where SDK credential resolution fails):
> ```bash
> databricks secrets put-secret lakebase-demo sp_client_id \
>   --string-value "<sp-uuid>" --profile lakebase-demo
> databricks secrets put-secret lakebase-demo sp_client_secret \
>   --string-value "<sp-secret>" --profile lakebase-demo
> ```
> See `docs/AUTHENTICATION.md` for when this is needed.

### Step 5 — Create Lakebase Postgres Roles (one-time per identity)

Before any identity can connect to Lakebase, it needs a Postgres role. This is the most commonly missed setup step. Connect to Lakebase using an admin credential (from the setup verification notebook or any PostgreSQL client) and run:

**For your user identity (interactive notebooks):**
```sql
CREATE EXTENSION IF NOT EXISTS databricks_auth;

SELECT databricks_create_role('<your-email@company.com>', 'user');

GRANT CONNECT ON DATABASE databricks_postgres TO "<your-email@company.com>";
GRANT USAGE ON SCHEMA public TO "<your-email@company.com>";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "<your-email@company.com>";
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "<your-email@company.com>";
```

> The App's service principal also needs a Postgres role — see Step 9 for those grants after the App is deployed.

---

## Running the Data Pipeline

### Option A — Interactive (Recommended for First Run)

#### Step 6a — Run the Setup/Verification Notebook

Open the setup verification notebook in the Databricks workspace UI. Fill the widgets:

| Widget | Value |
|---|---|
| `lakebase_host` | Host from Step 3 (e.g., `ep-xxxxx.database.<region>.cloud.databricks.com`) |
| `lakebase_user` | Your Databricks email address |
| `lakebase_pass` | Token from Step 3 (leave empty — auto-detected from session if running interactively) |
| `uc_catalog` | Your Unity Catalog name |
| `uc_schema` | Schema name (default: `lakebase_credit_demo`; will be created if missing) |

Run all cells to verify connectivity and create the UC schema.

#### Step 6b — Run Notebooks in Order

Run notebooks 01 through 05 in sequence. Each notebook accepts the same widgets as above.

| # | Notebook Function | What It Does | Approx. Time |
|---|---|---|---|
| 01 | Data generation | Generates 100K synthetic credit features → Delta (bronze) + Lakebase (`credit_features`, `credit_limits` tables) | ~5 min |
| 02 | Model training | Trains LightGBM (champion) + XGBoost (challenger) + isotonic-calibrated Logistic Regression → MLflow UC registry with AUC, Brier Score, KS Statistic comparison; sets `champion` alias | ~5 min |
| 03 | Feature store sync | Feature engineering in Spark → Delta (silver) → syncs enriched features to Lakebase; creates `feature_store_live` Delta table in UC via JDBC | ~2 min |
| 04 | Real-time serving benchmark | Benchmarks p50/p95/p99 latency at 1–500 concurrent requests; validates p99 < 50 ms SLA gate | ~10 min |
| 05 | Decision log | Simulates 10K decisions → Delta (`decision_log`) + Lakebase (`decision_log` table); demonstrates UC lineage | ~3 min |

### Option B — Automated via RUNME Notebook

Open the `RUNME` notebook in the Databricks workspace UI, fill the same widgets, and run all cells. This creates a multi-task Workflow (`lakebase-credit-pipeline`) that runs notebooks 01–05 in sequence on Serverless compute. Click the job link printed at the end and select **Run Now**.

### Option C — Automated via Setup Script

```bash
bash scripts/setup.sh \
  --profile lakebase-demo \
  --catalog <your_catalog> \
  --user <your-email@company.com> \
  --lakebase-host <your-lakebase-endpoint>.database.<region>.cloud.databricks.com
```

This script uploads all notebooks to the workspace and creates the pipeline job. Then trigger the pipeline with a fresh credential:

```bash
python3 scripts/run_pipeline.py
```

> The pipeline helper script generates a fresh Lakebase credential via the SDK, injects it into the job's parameters, and triggers a run. Credentials have a ~14-minute TTL; the script must be run immediately before triggering.

### Option D — Databricks Asset Bundles (DABs)

```bash
# Deploy the bundle (creates job and App resources)
databricks bundle deploy --target dev \
  --var="catalog=<your_catalog>" \
  --var="lakebase_host=<your-lakebase-endpoint>.database.<region>.cloud.databricks.com" \
  --var="lakebase_user=<your-email@company.com>" \
  --profile lakebase-demo

# Run the pipeline job
databricks bundle run credit_pipeline --target dev \
  --var="catalog=<your_catalog>" \
  --var="lakebase_host=<your-lakebase-endpoint>.database.<region>.cloud.databricks.com" \
  --var="lakebase_user=<your-email@company.com>" \
  --profile lakebase-demo
```

**Bundle variables** (defined in `databricks.yml`):

| Variable | Description | Default |
|---|---|---|
| `catalog` | Unity Catalog name | *(required)* |
| `schema` | UC schema name | `lakebase_credit_demo` |
| `lakebase_host` | Lakebase endpoint host | *(required)* |
| `lakebase_user` | Databricks email or SP client_id | *(required)* |
| `n_rows` | Synthetic dataset size | `100000` |
| `model_name` | Registered champion model name | `credit_scoring_v1` |

> **Serverless note:** The pipeline job runs on Serverless compute. Mid-notebook `%pip` installs are ignored on Serverless. All Python dependencies (`databricks-sdk>=0.80.0`, `lightgbm`, `xgboost`, `scikit-learn`, `scipy`, `psycopg2-binary`) are declared in the `environments` block in the job resource definition and are installed automatically.

---

## Data: Generation Approach

All data is **fully synthetic** — no real customer data is used. The data generation notebook produces realistic credit feature distributions using:

- **Log-normal distributions** for income and debt (reflecting real-world right-skewed distributions)
- **Beta distributions** for credit scores, payment history, utilization, and derogatory marks (skewed toward realistic population proportions)
- **Deterministic label derivation** from feature combinations (approximating how a rules-based scorecard would label historical applications)

The default dataset size is **100,000 rows**. To regenerate with a different size, re-run the data generation notebook with the `n_rows` widget set to the desired value (e.g., `1000000` for performance testing), then re-run all subsequent notebooks in order.

**To regenerate synthetic data from scratch:**
1. Re-run the data generation notebook — it uses `overwrite` mode and will replace existing Delta and Lakebase tables
2. Re-run notebooks 02–05 in order (each depends on outputs from the previous)

**Three Lakebase tables are created:**

| Table | Primary Key | Description |
|---|---|---|
| `credit_features` | `customer_id` | Feature vector (10 fields) — updated by feature pipeline |
| `credit_limits` | `customer_id` | Derived credit limit + tier — populated from features |
| `decision_log` | `(customer_id, decision_ts)` | Full audit trail — every decision with reason codes |

**Unity Catalog Delta tables created:**

| Table | Description |
|---|---|
| `{catalog}.{schema}.credit_features_bronze` | Raw synthetic features |
| `{catalog}.{schema}.credit_features_silver` | Engineered features with derived columns |
| `{catalog}.{schema}.feature_store_live` | UC-registered snapshot of Lakebase features (JDBC read) |
| `{catalog}.{schema}.decision_log` | Full audit trail, partitioned by decision |

**MLflow models registered in UC:**

| Model Name | Algorithm | Alias |
|---|---|---|
| `{catalog}.{schema}.credit_scoring_v1` | LightGBM (champion) | `champion` |
| `{catalog}.{schema}.credit_scoring_xgb` | XGBoost (challenger) | `champion` |
| `{catalog}.{schema}.credit_scoring_lr` | Isotonic-calibrated Logistic Regression (challenger) | `champion` |

---

## Deploying the Databricks App

### Step 7 — Upload App Source to Workspace

```bash
# Create workspace directory
databricks workspace mkdirs /Shared/lakebase-fsi-credit-decisioning/app \
  --profile lakebase-demo

# Upload application files
databricks workspace import /Shared/lakebase-fsi-credit-decisioning/app/app.py \
  --file 06_credit_app/app.py --format RAW --overwrite --profile lakebase-demo

databricks workspace import /Shared/lakebase-fsi-credit-decisioning/app/requirements.txt \
  --file 06_credit_app/requirements.txt --format RAW --overwrite --profile lakebase-demo
```

### Step 8 — Configure and Upload app.yaml

Create a local copy of the App configuration, fill in all placeholder values, and upload it. **Do not commit the filled-in file.**

```bash
cp 06_credit_app/app.yaml /tmp/app_deploy.yaml
# Edit /tmp/app_deploy.yaml — replace ALL <placeholder> values:
#   LAKEBASE_HOST       → your Lakebase endpoint host
#   LAKEBASE_USER       → your Databricks email or SP client_id
#   UC_CATALOG          → your Unity Catalog name
#   LAKEBASE_ENDPOINT_PATH → your Lakebase endpoint path
#   MODEL_NAME / MODEL_XGB_NAME / MODEL_LR_NAME → must match notebook 02 values

databricks workspace import /Shared/lakebase-fsi-credit-decisioning/app/app.yaml \
  --file /tmp/app_deploy.yaml --format RAW --overwrite --profile lakebase-demo
```

**App environment variables** (set in `app.yaml`):

| Variable | Description |
|---|---|
| `LAKEBASE_HOST` | Lakebase PostgreSQL endpoint host |
| `LAKEBASE_USER` | Databricks email (interactive) or SP client_id (background) |
| `LAKEBASE_DB` | Database name (default: `databricks_postgres`) |
| `LAKEBASE_PORT` | Port (default: `5432`) |
| `UC_CATALOG` | Unity Catalog name — must match notebooks |
| `UC_SCHEMA` | UC schema name — must match notebooks |
| `MODEL_NAME` | LightGBM champion model name |
| `MODEL_XGB_NAME` | XGBoost challenger model name |
| `MODEL_LR_NAME` | Logistic Regression challenger model name |
| `N_ROWS` | Must match the `n_rows` used in the data generation notebook |
| `LAKEBASE_ENDPOINT_PATH` | Lakebase endpoint path for SDK credential exchange |

> `DATABRICKS_HOST` is injected automatically by the Apps runtime — do not set it manually.

### Step 9 — Create and Deploy the App

```bash
# Create the App (idempotent — safe to re-run)
databricks apps create lakebase-credit-decisioning \
  --description "Real-time credit decisioning — Lakebase feature store" \
  --profile lakebase-demo

# Deploy (note: source-code-path requires the /Workspace/ prefix)
databricks apps deploy lakebase-credit-decisioning \
  --source-code-path /Workspace/Shared/lakebase-fsi-credit-decisioning/app \
  --profile lakebase-demo
```

### Step 10 — Grant the App's Service Principal Access

After deployment, find the App's service principal and grant it the necessary permissions.

**Find the App's SP:**
```bash
# Get the SP's numeric ID
SP_NUMERIC=$(databricks apps get lakebase-credit-decisioning --profile lakebase-demo \
  | grep service_principal_id | awk '{print $2}')

# Get the SP's client_id UUID
SP_CLIENT_ID=$(databricks --profile lakebase-demo api get \
  /api/2.0/preview/scim/v2/ServicePrincipals/$SP_NUMERIC \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['applicationId'])")

echo "App SP client_id: $SP_CLIENT_ID"
```

**Unity Catalog grants** (run in a notebook or via the SQL Statement Execution API):
```sql
GRANT USE CATALOG ON CATALOG {catalog} TO `<sp-client-id>`;
GRANT USE SCHEMA ON SCHEMA {catalog}.{schema} TO `<sp-client-id>`;
GRANT SELECT ON SCHEMA {catalog}.{schema} TO `<sp-client-id>`;
GRANT EXECUTE ON FUNCTION {catalog}.{schema}.credit_scoring_v1 TO `<sp-client-id>`;
```

**Lakebase Postgres role for the App's SP** (connect to Lakebase with an admin credential):
```sql
CREATE EXTENSION IF NOT EXISTS databricks_auth;
SELECT databricks_create_role('<sp-client-id>', 'SERVICE_PRINCIPAL');

GRANT CONNECT ON DATABASE databricks_postgres TO "<sp-client-id>";
GRANT USAGE ON SCHEMA public TO "<sp-client-id>";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "<sp-client-id>";
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "<sp-client-id>";
```

> **Why these grants?** The App's built-in SP must load the MLflow model from UC at startup and connect to Lakebase for background tasks. Missing UC grants → "Model not loaded" error. Missing Lakebase role → pool initialization fails.

### Step 11 — Open the App

Open the App URL shown in the deploy output. Log in with your Databricks SSO credentials. The App uses your browser session token (`X-Forwarded-Access-Token`) to connect to Lakebase on your behalf — no additional configuration needed after your Postgres role is created (Step 5).

---

## Authentication Summary

The solution uses a layered authentication approach. The shared authentication utility notebook is included via `%run` in all pipeline notebooks and implements the following priority order:

| Priority | Context | Mechanism |
|---|---|---|
| 0 | Any Databricks runtime | SDK `generate_database_credential` via `endpoint_path` secret |
| 1 | Interactive notebook | Notebook context token → direct connect or REST exchange |
| 2 | Serverless job / App | `DATABRICKS_TOKEN` env var + REST API exchange |
| 3 | SP-based automation | SP M2M OAuth client credentials → REST exchange |
| 4 | Manual override | `databricks_pat` secret (fallback) |

For the Databricks App specifically:
- **Browser sessions**: `X-Forwarded-Access-Token` (user's own OAuth token, injected by runtime) → exchanged for a Postgres credential
- **Startup / background**: SDK `generate_database_credential` using the App's built-in SP identity

See `docs/AUTHENTICATION.md` for the complete guide including NCC/private-endpoint configurations.

---

## Teardown

To remove all resources created by this accelerator:

```bash
bash scripts/teardown.sh \
  --catalog <your_catalog> \
  --profile lakebase-demo \
  [--drop-schema]   # add this flag to also drop the UC schema
```

This removes:
- UC Delta tables: bronze features, silver features, `feature_store_live`, `decision_log`
- UC registered models: all three model names
- The Databricks App
- The pipeline job

> Lakebase PostgreSQL tables are dropped and recreated idempotently within the notebooks themselves (using `DROP TABLE IF EXISTS`) and are not touched by the teardown script.

To redeploy after teardown, re-run from Step 6.

---

## Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `Connection refused` or `password authentication failed` | Credential expired (~60 min TTL for interactive, ~14 min for pipeline) | Generate a fresh credential from Catalog Explorer → Lakebase → Generate credential |
| `password authentication failed for user '<email>'` | Postgres role not created for this identity | Run `databricks_create_role` SQL from Step 5 |
| `Table not found` in notebooks 02–05 | Notebooks run out of order | Run notebooks strictly in order: 01 → 02 → 03 → 04 → 05 |
| App shows `Model not loaded` | UC catalog/schema in `app.yaml` doesn't match notebook 02, or SP missing UC grants | Verify `MODEL_NAME` alias `champion` exists in MLflow UI; check SP UC grants from Step 10 |
| App shows `DB pool ready` but queries fail | App's SP missing Postgres role | Run SP role creation SQL from Step 10 using `DATABRICKS_CLIENT_ID` as the client_id |
| Benchmark p99 > 50 ms | Cold Lakebase instance (first connection) | Re-run the benchmark notebook after a warmup pass |
| `generate_database_credential` fails in serverless job | SDK cannot auto-resolve workspace host in some NCC configurations | Use the pipeline helper script (`scripts/run_pipeline.py`) to pass the credential as a job parameter, or configure SP M2M OAuth (Step 4 optional secrets) |