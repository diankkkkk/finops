# PE Portfolio Monitor — Demo Setup Guide

> **Fictional-name disclaimer:** "Ironshore Capital Partners" is a fictional company name used purely for demo purposes. All data in this demo is synthetic.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture Summary](#architecture-summary)
3. [Prerequisites](#prerequisites)
4. [Step-by-Step Setup](#step-by-step-setup)
   - [Step 1 — Clone the Repository](#step-1--clone-the-repository)
   - [Step 2 — Authenticate the Databricks CLI](#step-2--authenticate-the-databricks-cli)
   - [Step 3 — Run the Idempotent Setup Script](#step-3--run-the-idempotent-setup-script)
   - [Step 4 — (Optional) Manual Sub-Steps](#step-4--optional-manual-sub-steps)
   - [Step 5 — Start the App](#step-5--start-the-app)
5. [Data Generation](#data-generation)
   - [What Is Generated](#what-is-generated)
   - [How to Regenerate Synthetic Data](#how-to-regenerate-synthetic-data)
   - [Uploading Data to Unity Catalog Volumes](#uploading-data-to-unity-catalog-volumes)
6. [Bundle Deploy Reference](#bundle-deploy-reference)
7. [Environment Variables and Overrides](#environment-variables-and-overrides)
8. [Verifying App Permissions](#verifying-app-permissions)
9. [Lakehouse Federation Setup](#lakehouse-federation-setup)
10. [Teardown](#teardown)
11. [Non-DAB Components](#non-dab-components)
12. [Demo App Local Development](#demo-app-local-development)
13. [Troubleshooting](#troubleshooting)

---

## Overview

This demo showcases a **Private Equity portfolio monitoring platform** built entirely on Databricks. It demonstrates:

- **Medallion lakehouse** (Bronze → Silver → Gold) ingesting data from nine simulated source systems via Auto Loader and Lakeflow Declarative Pipelines
- **Document intelligence** — 210 synthetic quarterly-package PDFs parsed with `ai_parse_document`, `ai_classify`, and `ai_extract` AI Functions inside a DLT pipeline
- **ML credit-risk early warning** — a LightGBM model trained on Feature Store features, served via Model Serving, and triggered on-demand from the app
- **Multi-agent AI supervisor** — a LangGraph ChatAgent routing between a Genie Space (NL→SQL) and a document-search tool, served on Model Serving
- **Databricks App** — a React + FastAPI portfolio monitor with nine tabs covering analytics, covenant monitoring, credit risk, quant analytics, document intelligence, and AI agent chat
- **Unity Catalog governance** — lineage, column masking (`SET MASK`), and SQL Alerts for covenant breach, headroom warnings, extraction confidence, and high-risk scores
- **Lakehouse Federation** — a Lakebase PostgreSQL instance simulating two legacy data warehouses, queryable via a foreign catalog

Everything deploys from a single Databricks Asset Bundle (`databricks.yml`).

---

## Architecture Summary

```
Sources (parquet drops + PDFs + legacy DW)
┌──────────────────────────────────────────┐
│ SEI · Bloomberg · Charles River ·        │
│ Addepar · GoldenSource · Salesforce ·    │
│ Seismic · Quarterly PDFs (210)           │
│ Legacy DW (Lakebase PostgreSQL)          │
└──────────────┬───────────────────────────┘
               │ Auto Loader / UC Volumes
               ▼
┌─────────────────────────────────────────────────────────────┐
│  Lakeflow Declarative Pipelines                             │
│  Bronze (14 streaming tables + 3 AI-parsed doc tables)      │
│  Silver (12 SQL assets + SCD2 securities master)            │
│  Gold   (9 materialized views powering the app)             │
│  ML     (credit_risk_features materialized view)            │
└──────────────┬──────────────────────────────────────────────┘
               │
   ┌───────────┼────────────────────────────┐
   ▼           ▼                            ▼
ML Training  Model Serving (3 endpoints)  Genie Space
Feature Store  credit-risk scorer          NL→SQL over gold
               supervisor agent            7 gold tables
               (LangGraph + Claude)
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│  Databricks App — React + FastAPI                           │
│  9 tabs: Portfolio · Covenants · Credit Risk · Quant ·      │
│  Pricing Feed · Document Intelligence · AI Agent ·          │
│  Agent Orchestration · Platform & Federation                │
└─────────────────────────────────────────────────────────────┘
               │
Unity Catalog: lineage · column masking · SQL Alerts
```

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Databricks workspace (AWS or Azure) | Serverless compute enabled; Unity Catalog enabled |
| SQL Warehouse | Serverless PRO, Small size recommended |
| Permissions | Ability to create catalogs, run serverless jobs/pipelines, deploy Apps and Model Serving endpoints |
| [Databricks CLI](https://docs.databricks.com/dev-tools/cli/) ≥ 0.281 | Authenticated against your target workspace |
| Python 3.10+ (local) | Required for data generation scripts (`pandas`, `pyarrow`, `reportlab`/`weasyprint`, `faker`, `jinja2`) |
| Node.js / Bun (local, optional) | Only needed for local frontend development; the deployed app builds server-side |
| `psql` client (optional) | Only needed if rebuilding the Lakebase federation manually |

Install Python dependencies for data generation:

```bash
pip install pandas pyarrow faker jinja2 weasyprint reportlab yfinance
```

---

## Step-by-Step Setup

### Step 1 — Clone the Repository

```bash
git clone <repo-url>
cd <repo-directory>
```

### Step 2 — Authenticate the Databricks CLI

The bundle uses a named CLI profile. The default profile name used in the repo is an illustrative example — substitute your own profile name pointing at your demo workspace:

```bash
databricks auth login \
  --host https://{your-workspace}.cloud.databricks.com \
  --profile {your-profile-name}
```

Verify authentication:

```bash
databricks current-user me --profile {your-profile-name}
```

You can override the profile at any time with the `DATABRICKS_PROFILE` environment variable:

```bash
export DATABRICKS_PROFILE={your-profile-name}
```

### Step 3 — Run the Idempotent Setup Script

The `setup/setup.sh` script performs every setup step in order and is safe to re-run:

```bash
./setup/setup.sh
```

**What it does, in order:**

1. **Creates Unity Catalog objects** — catalog, schemas (`bronze`, `silver`, `gold`, `ml`, `document_intelligence`), and UC Volumes (`bronze/landing`, `document_intelligence/quarterly_packages`) using `IF NOT EXISTS` guards (see `setup_workspace.sql`)
2. **Generates synthetic data** — runs the data-generation script to produce 16 Parquet files in `generated_data/` and the PDF-generation script to produce ~210 PDFs in `generated_docs/`
3. **Uploads data to UC Volumes** — uploads Parquet files to the Auto Loader landing zone and PDFs to the document intelligence volume
4. **Deploys the bundle** — runs `databricks bundle deploy` to create/update all DAB-managed resources (pipelines, jobs, alerts, Model Serving endpoints, Databricks App)
5. **Triggers the pipeline and training run** — starts the Lakeflow Declarative Pipeline to populate bronze → silver → gold, then runs the credit-risk training notebook
6. **Applies column masking** — executes `setup_column_masking.sql` to create masking functions and apply `SET MASK` on sensitive columns in the client accounts table
7. **Grants app service principal permissions** — runs the permissions verification/repair script to ensure the app's service principal can access the SQL warehouse, jobs, serving endpoints, and Unity Catalog schemas
8. **Creates the Genie Space** — runs `setup/genie_space.py` to create or update the Genie Space via the REST API from the checked-in definition

**Environment overrides accepted by `setup.sh`:**

```bash
DATABRICKS_PROFILE={your-profile-name} \
WAREHOUSE_ID={your-warehouse-id} \
CATALOG={your-catalog-name} \
BUNDLE_TARGET=dev \
./setup/setup.sh
```

**Partial rebuild flags:**

```bash
# Skip data generation and model training (keep existing data and models)
./setup/setup.sh --skip-data --skip-models
```

### Step 4 — (Optional) Manual Sub-Steps

If you need to run individual steps outside of `setup.sh`:

**Create Unity Catalog schemas and volumes only:**
```bash
databricks sql execute \
  --warehouse-id {your-warehouse-id} \
  --statement "$(cat setup_workspace.sql)" \
  --profile {your-profile-name}
```

**Generate synthetic data only:**
```bash
python generate_data.py
python generate_pdfs.py
```

**Upload data to UC Volumes only:**
```bash
python upload_to_volumes.py --all --profile {your-profile-name}
```

**Deploy the bundle only:**
```bash
databricks bundle deploy --profile {your-profile-name}
# or for a specific target:
databricks bundle deploy --target dev --profile {your-profile-name}
```

**Apply column masking only:**
```bash
databricks sql execute \
  --warehouse-id {your-warehouse-id} \
  --statement "$(cat setup_column_masking.sql)" \
  --profile {your-profile-name}
```

**Create or update the Genie Space only:**
```bash
python3 setup/genie_space.py create \
  --warehouse-id {your-warehouse-id} \
  --profile {your-profile-name}
```

**Rebuild Lakehouse Federation (Lakebase PostgreSQL) only:**
```bash
bash rebuild_federation.sh
```

### Step 5 — Start the App

After the bundle is deployed and the pipeline has completed at least one run:

```bash
databricks bundle run ironshore_portfolio_monitor --profile {your-profile-name}
```

The app URL is printed by the CLI after deployment. It follows the pattern:

```
https://{workspace-subdomain}-{app-name}.{region}.databricksapps.com
```

---

## Data Generation

### What Is Generated

The demo uses **entirely synthetic data** shaped to resemble real PE credit firm source systems. Two scripts produce all demo data locally before it is uploaded to Unity Catalog Volumes.

#### Structured Data (Parquet) — 16 files

| File | Simulated Source | Contents |
|---|---|---|
| `01_sei_fund_accounting.parquet` | SEI | Fund accounting: NAV, capital calls, distributions, positions |
| `02_bloomberg_reference.parquet` | Bloomberg | Security reference data and daily pricing (~500-security universe) |
| `03_addepar_portfolios.parquet` | Addepar | Portfolio structures and returns |
| `04_goldensource_securities.parquet` | GoldenSource | Securities master with SCD Type 2 history |
| `05_salesforce_deals.parquet` | Salesforce | Deal pipeline and CRM data |
| `06_charles_river_positions.parquet` | Charles River / Aladdin | IBOR positions per fund account |
| `07_charles_river_orders.parquet` | Charles River / Aladdin | Trade orders and executions |
| `08_charles_river_compliance.parquet` | Charles River / Aladdin | Pre/post-trade compliance checks |
| `09_extracted_financials.parquet` | Mosaic AI (simulated output) | AI-extracted financial KPIs from quarterly PDFs |
| `10_extracted_covenants.parquet` | Mosaic AI (simulated output) | AI-extracted covenant tests from compliance certificates |
| `11_extracted_commentary.parquet` | Mosaic AI (simulated output) | AI-extracted management commentary themes and sentiment |
| `12_document_ingestion_log.parquet` | Pipeline audit | Processing status per document per quarter |
| `13_quarterly_documents.parquet` | UC Volumes metadata | PDF document catalog |
| `14_seismic_content.parquet` | Seismic | Sales enablement content metadata |
| `18_legacy_dw1_historical_fund_performance.parquet` | Legacy DW | Historical fund performance (for Federation demo) |
| `19_legacy_dw2_client_accounts.parquet` | Legacy DW | Client accounts with PII columns (for column masking demo) |

All structured source systems share a consistent 500-security universe with common identifiers (CUSIP, ISIN, SEDOL, FIGI). The data covers **16 quarters** (illustrative example range) across **3 funds** and **14 portfolio companies**.

#### Unstructured Data (PDFs) — ~210 files

| Category | Count | Contents |
|---|---|---|
| `financial_statements/` | 56 | Quarterly income statements, balance sheets, cash flow summaries, credit metrics |
| `compliance_certificates/` | 56 | Covenant test certificates with threshold, tested value, headroom, cure right references |
| `management_letters/` | 56 | Management commentary with PE-specific themes and sentiment |
| `credit_agreements/` | 14 | One per portfolio company — covenant definitions, cure right provisions |
| `investment_memos/` | ~26 | IC memos and investment theses |

PDFs are generated from Jinja2 HTML templates rendered via WeasyPrint. Each PDF is consistent with the corresponding structured Parquet data for the same company and quarter.

### How to Regenerate Synthetic Data

```bash
# Regenerate all structured Parquet data
python generate_data.py

# Regenerate all PDFs (requires WeasyPrint)
python generate_pdfs.py

# Regenerate only management commentary (curated PE-specific themes)
python regenerate_commentary.py
```

After regeneration, re-upload to UC Volumes and re-run the pipeline:

```bash
python upload_to_volumes.py --all --profile {your-profile-name}
databricks bundle run ironshore_lakehouse_pipeline --profile {your-profile-name}
```

### Uploading Data to Unity Catalog Volumes

The upload script stages data so the Lakeflow pipeline's Auto Loader can pick it up:

```bash
# Upload everything (Parquet + PDFs)
python upload_to_volumes.py --all --profile {your-profile-name}

# Upload Parquet files only
python upload_to_volumes.py --data --profile {your-profile-name}

# Upload PDFs only
python upload_to_volumes.py --pdfs --profile {your-profile-name}
```

**Volume paths used:**

| Purpose | Volume path |
|---|---|
| Auto Loader landing zone (Parquet) | `/Volumes/{catalog}/bronze/landing/` |
| Document intelligence (PDFs) | `/Volumes/{catalog}/document_intelligence/quarterly_packages/` |

Each Parquet file is uploaded to a named subdirectory under the landing zone (e.g., `sei_fund_accounting/`, `bloomberg_reference/`) so Auto Loader can track each source independently.

---

## Bundle Deploy Reference

The bundle (`databricks.yml`) manages the following resources, defined in `resources/*.yml`:

| Resource file | What it deploys |
|---|---|
| `resources/pipelines.yml` | Two Lakeflow Declarative Pipelines: the main lakehouse pipeline (bronze→silver→gold) and the AI enrichment pipeline (document parsing + `ai_gen` commentary) |
| `resources/jobs.yml` | Five Lakeflow Jobs: credit-risk training, batch scoring, quant analytics, daily pricing refresh, and quarterly orchestration |
| `resources/alerts.yml` | Four SQL Alerts: covenant breach, covenant headroom warning (<0.5x), extraction confidence (<85%), and high credit-risk score (>75%) |
| `resources/model_serving.yml` | Three Model Serving endpoints: credit-risk scorer, supervisor agent, financial-expert agent |
| `resources/app.yml` | Databricks App with service-principal resource grants; environment variables injected via `valueFrom` from bundle resources |

**Deploy commands:**

```bash
# Deploy to dev (default target)
databricks bundle deploy --profile {your-profile-name}

# Deploy to prod
databricks bundle deploy --target prod --profile {your-profile-name}

# Validate the bundle without deploying
databricks bundle validate --profile {your-profile-name}

# Run a specific job after deploy
databricks bundle run {job-name} --profile {your-profile-name}

# Run the app
databricks bundle run ironshore_portfolio_monitor --profile {your-profile-name}
```

**Bundle variables** (override with `--var` or environment variables):

| Variable | Default | Override |
|---|---|---|
| `catalog` | *(illustrative example catalog name)* | `--var="catalog={your-catalog}"` or `CATALOG` env var |
| `warehouse_id` | *(illustrative example warehouse ID)* | `--var="warehouse_id={your-id}"` or `WAREHOUSE_ID` env var |
| `supervisor_model_version` | `1` | `--var="supervisor_model_version=2"` |
| `credit_risk_model_version` | `1` | `--var="credit_risk_model_version=2"` |

---

## Environment Variables and Overrides

The following environment variables are respected by `setup.sh`, `rebuild_federation.sh`, and the bundle:

| Variable | Used by | Purpose |
|---|---|---|
| `DATABRICKS_PROFILE` | All scripts, bundle | CLI profile name |
| `DATABRICKS_HOST` | `rebuild_federation.sh`, app runtime | Workspace URL |
| `WAREHOUSE_ID` | `setup.sh`, `rebuild_federation.sh` | SQL warehouse ID |
| `CATALOG` | `setup.sh`, `rebuild_federation.sh`, bundle | Unity Catalog catalog name |
| `BUNDLE_TARGET` | `setup.sh` | Bundle target (`dev` or `prod`) |

The Databricks App runtime automatically injects `DATABRICKS_HOST`. All other app environment variables are injected from bundle resource references via `valueFrom` in `App/app.yaml` — no hardcoded workspace-specific IDs are needed in the app configuration.

---

## Verifying App Permissions

The app runs under its own service principal. After deployment, verify and optionally repair all required permissions:

```bash
# Verify only (read-only check)
python3 ensure_app_permissions.py --profile {your-profile-name}

# Verify and repair missing permissions
python3 ensure_app_permissions.py --profile {your-profile-name} --apply
```

The script checks and optionally grants:

- Service principal membership in the workspace `admins` group
- `CAN_USE` on the SQL warehouse
- `CAN_MANAGE_RUN` on the batch-scoring and quant-analytics jobs
- `CAN_QUERY` on the credit-risk scorer and supervisor agent serving endpoints
- Unity Catalog grants: `USE CATALOG`, `USE SCHEMA` + `SELECT` on `gold` and `ml` schemas, `USE SCHEMA` + `READ VOLUME` on `document_intelligence`, `USE SCHEMA` + `SELECT` on the legacy DW schema

The `setup.sh` script calls this automatically. Run it manually after any redeployment that changes the app's service principal.

---

## Lakehouse Federation Setup

The demo includes a Lakebase PostgreSQL instance simulating two legacy Oracle data warehouses. This is used in the **Platform & Federation** tab of the app to demonstrate cross-catalog queries joining live gold tables with historical legacy data.

```bash
# Full rebuild (idempotent)
bash rebuild_federation.sh
```

**What the script creates:**

1. A Lakebase PostgreSQL instance (illustrative example name: `legacy-datawarehouse`)
2. A `legacy_dw` database with two tables: `historical_fund_performance` and `client_accounts`
3. Data loaded from the generated Parquet files
4. Delta tables in Unity Catalog under `{catalog}.legacy_dw` schema (for app queries)

**Override environment variables:**

```bash
DATABRICKS_PROFILE={your-profile-name} \
WAREHOUSE_ID={your-warehouse-id} \
DATABRICKS_HOST=https://{your-workspace}.cloud.databricks.com \
CATALOG={your-catalog-name} \
bash rebuild_federation.sh
```

The `setup/teardown.sh` script removes the Lakebase instance and UC schema automatically.

---

## Teardown

```bash
# Full teardown (removes all bundle resources, Genie Space, Lakebase, and catalog)
./setup/teardown.sh

# Teardown but keep the catalog and data
./setup/teardown.sh --keep-catalog
```

Teardown is the mirror image of setup and tolerates already-missing resources at every step. The verified cycle is: `setup → teardown → setup` ends in a clean, working state.

---

## Non-DAB Components

All components are either DAB-managed or fully scripted. Nothing requires manual UI steps.

| Component | How it deploys | Notes |
|---|---|---|
| Lakeflow pipelines, jobs, alerts, Model Serving endpoints, App | `databricks bundle deploy` | Fully DAB-managed via `resources/*.yml` |
| Genie Space | `python3 setup/genie_space.py create` | Not a DAB resource type; scripted via Genie REST API; wired into `setup.sh` and `teardown.sh` |
| Lakebase legacy DW + UC federation | `bash rebuild_federation.sh` | Scripted; removed by `teardown.sh` |
| Column masking functions | `setup_column_masking.sql` | Applied by `setup.sh`; the app can toggle masks live via `SET MASK` / `UNSET MASK` |
| App service principal grants | `ensure_app_permissions.py --apply` | Applied by `setup.sh`; re-run after any redeployment |

> **Note:** No Vector Search endpoint or index is used in this demo. Document Q&A capability is handled by the supervisor agent's `search_documents` tool. The standalone Knowledge Assistant endpoint referenced in some comments has been superseded by the supervisor agent.

---

## Demo App Local Development

To run the app locally for development:

```bash
cd App

# Start both frontend (port 5173) and backend (port 8000) with hot reload
./watch.sh

# Start in production mode (builds frontend, serves via FastAPI on port 8000)
./watch.sh --prod

# Stop all local servers
./watch.sh --kill

# Check server status
./watch.sh --status
```

The frontend proxies `/api` requests to the FastAPI backend at `localhost:8000`. The backend authenticates to Databricks using the CLI profile configured in `App/.env.local`.

**Required `App/.env.local` for local development:**

```bash
DATABRICKS_APP_NAME={your-app-name}
DATABRICKS_AUTH_TYPE=profile          # or "pat"
DATABRICKS_CONFIG_PROFILE={your-profile-name}
DBA_SOURCE_CODE_PATH=/Workspace/Users/{your-user}/.bundle/{bundle-name}/dev/files/App
SQL_WAREHOUSE_ID={your-warehouse-id}
DATABRICKS_CATALOG={your-catalog-name}
CREDIT_RISK_SERVING_ENDPOINT={your-credit-risk-endpoint-name}
SUPERVISOR_SERVING_ENDPOINT={your-supervisor-endpoint-name}
BATCH_SCORING_JOB_ID={your-batch-scoring-job-id}
QUANT_ANALYTICS_JOB_ID={your-quant-analytics-job-id}
```

**To deploy the app from the `App/` directory directly** (without the full bundle):

```bash
cd App
./deploy.sh --profile {your-profile-name}

# First-time deploy (creates the app if it doesn't exist)
./deploy.sh --create --profile {your-profile-name}
```

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `bundle deploy` fails with auth error | Wrong CLI profile | Set `DATABRICKS_PROFILE` or pass `--profile {your-profile-name}` explicitly |
| Pipeline fails on first run | Data not yet uploaded to volumes | Run `python upload_to_volumes.py --all` before triggering the pipeline |
| App returns 401 on API calls | Service principal missing permissions | Run `python3 ensure_app_permissions.py --apply` |
| Model Serving endpoint cold-start timeout | Scale-to-zero endpoint not warmed | Send a warm-up request ~15 minutes before the demo; first call takes 30–60 seconds |
| Genie Space not found by supervisor agent | `GENIE_SPACE_ID` env var not set | Re-run `python3 setup/genie_space.py create` and note the printed `space_id`; set it in the app environment |
| PDF viewer blank in Document Intelligence tab | UC Volume path mismatch | Verify PDFs are uploaded to `/Volumes/{catalog}/document_intelligence/quarterly_packages/` |
| `rebuild_federation.sh` fails on `psql` | `psql` client not installed | `brew install postgresql@16` (macOS) or equivalent |
| Column masking not visible in Catalog Explorer | Masking SQL not yet applied | Run `setup_column_masking.sql` against your SQL warehouse |
| `setup.sh` errors on re-run | Non-idempotent step | All setup steps use `IF NOT EXISTS` / `OR REPLACE` / `bundle deploy` — re-running is safe; check the specific error message |

For questions or issues, open a GitHub issue on the repo or contact the demo owner listed in `README.md`.