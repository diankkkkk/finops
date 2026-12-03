# Knowledge Intelligence Hub — Setup Guide

## Overview

The **Knowledge Intelligence Hub** is a Databricks App that turns a consulting firm's scattered, sensitive engagement work into governed, reusable knowledge. It demonstrates an AI-assisted lifecycle — **Intake → Sanitize → Manage & Measure → Discover** — with an Ask assistant powered by Genie and Vector Search. All data is fully synthetic (a fictional firm, "Meridian Advisory").

**Databricks products used:**
- Databricks Apps (React + Express full-stack application)
- Unity Catalog (governance, entitlements, lineage)
- Lakebase (PostgreSQL-compatible app state and AI tags)
- Delta Live Tables / SDP Pipeline (Bronze → Silver → Gold)
- Lakeflow Jobs (orchestration and weekly model retraining)
- SQL Warehouse (serverless, analytics and AI Functions)
- Vector Search (semantic document discovery)
- Model Serving (real-time triage classifier endpoint)
- MLflow (experiment tracking, tracing, human feedback)
- AI Functions (`ai_classify`, `ai_parse_document`, etc.)
- Genie (natural-language analytics over the knowledge base)

---

## Architecture Summary

```
Sources (SharePoint, Box, iManage, KM Portal, PDF uploads)
  → SDP Pipeline (Bronze → Silver → Gold, Delta tables in Unity Catalog)
  → SQL Warehouse + AI Functions (classify, extract, sanitize)
  → Metric View (knowledge health KPIs)
  → Triage Classifier (Model Serving, real-time endpoint)
  → Genie Space (NL analytics over Gold tables + document text)
  → Vector Search Index (semantic document retrieval)
  → Lakebase (app state: conversations, taxonomy, feedback, scope config)
  → Databricks App (React client + Express server)
       ↕ Genie One (embedded analytics)
       ↕ Users (Knowledge Admin, Knowledge Hub Owner, Consultant, Auditor)
```

Orchestration and weekly retraining are managed by Lakeflow Jobs. Unity Catalog governs all tables, volumes, and the registered triage model.

---

## Prerequisites

### Databricks Workspace
- Unity Catalog enabled
- Serverless compute available
- A **serverless SQL warehouse** (note its ID)
- Databricks Apps enabled
- Lakebase enabled
- Vector Search enabled
- Model Serving enabled
- AI Functions available (requires a warehouse)
- Genie enabled

### Local Machine
| Tool | Version |
|---|---|
| Databricks CLI | v1.0+ (DAB support) |
| Node.js | 20+ |
| Python | 3.11+ |
| `psql` | any recent version |

### Databricks CLI Authentication
Configure a profile in `~/.databrickscfg` or use environment variables. All commands below accept `-p <profile>` to select a non-default profile.

---

## Step-by-Step Setup

### Step 1 — Clone the Repository

```bash
git clone <repo-url>
cd knowledge-intelligence-hub
```

---

### Step 2 — Create a Python Virtual Environment for Data Generation

```bash
python3 -m venv .venv-datagen
source .venv-datagen/bin/activate
pip install databricks-sdk pandas faker
```

---

### Step 3 — Generate Synthetic Data and Upload to Unity Catalog

The data generation scripts create all synthetic Meridian Advisory content (engagement records, assets, people, documents) and upload them as Parquet files into a Unity Catalog Volume. The pipeline reads from this volume.

```bash
# Generate synthetic engagement/asset data and upload raw Parquet to the volume
python data_generation/generate_data.py \
  --catalog {catalog} \
  --schema {schema} \
  --profile <profile>
```

This script:
- Creates the Unity Catalog schema `{catalog}.{schema}` if it does not exist
- Creates a `raw_data` volume within that schema
- Uploads synthetic Parquet files for engagements, assets, people, and taxonomy

> **Note:** The SDP pipeline reads raw Parquet from hardcoded volume paths under `{catalog}.{schema}`. If you deploy to a different catalog or schema, you must regenerate the data into that location.

---

### Step 4 — Generate Document Previews and the Meridian Corpus

```bash
# Generate slide/document preview images (PNG thumbnails for the UI)
python data_generation/generate_previews.py \
  --catalog {catalog} \
  --schema {schema} \
  --profile <profile>

# Generate the Meridian document corpus (full-text synthetic engagement documents)
python data_generation/generate_demo_docs.py \
  --catalog {catalog} \
  --schema {schema} \
  --profile <profile>

# Generate engagement page content
python data_generation/generate_engagement_pages.py \
  --catalog {catalog} \
  --schema {schema} \
  --profile <profile>

# Generate reusable framework/template slides
python data_generation/generate_templates.py \
  --catalog {catalog} \
  --schema {schema} \
  --profile <profile>
```

---

### Step 5 — Create the Lakebase Project and Database

Lakebase is provisioned out-of-band (not managed by the bundle) using the helper scripts in `app/scripts/`.

```bash
# Create the Lakebase project, branch, and database
bash app/scripts/lakebase_setup_db.sh \
  --project-id {lakebase_project_id} \
  --profile <profile>
```

Note the following values from the output — you will need them for the bundle variables and the app's `.env`:
- Lakebase project ID
- Lakebase branch ID
- Lakebase database ID
- Lakebase endpoint resource path (`projects/.../branches/.../endpoints/...`)
- Lakebase PostgreSQL hostname (`PGHOST`)

---

### Step 6 — Configure Bundle Variables

The bundle (`databricks.yml`) is parameterized. You can pass variables at deploy time or set defaults. The key variables are:

| Variable | Description |
|---|---|
| `catalog` | Unity Catalog name |
| `schema` | Schema within the catalog |
| `warehouse_id` | Serverless SQL warehouse ID |
| `app_name` | Unique Databricks App name in the workspace |
| `triage_endpoint_name` | Model Serving endpoint name for the triage classifier |
| `vs_endpoint_name` | Vector Search endpoint name |
| `genie_space_id` | Genie Space ID (populated after Step 8) |
| `lakebase_project_id` | Lakebase project ID (from Step 5) |
| `lakebase_branch_id` | Lakebase branch ID (from Step 5) |
| `lakebase_database_id` | Lakebase database resource ID (from Step 5) |
| `app_service_principal` | Service principal that runs the app (gets `CAN_QUERY` on the triage endpoint) |

---

### Step 7 — Build the Application

The build step compiles the TypeScript server and React client locally. The outputs (`dist/server.js` and `client/dist/`) are synced to the workspace by the bundle.

```bash
cd app
npm install --include=dev
npm run build:source
cd ..
```

---

### Step 8 — Deploy the Bundle

```bash
databricks bundle deploy \
  --var="catalog={catalog}" \
  --var="schema={schema}" \
  --var="warehouse_id={warehouse_id}" \
  --var="app_name={app_name}" \
  --var="lakebase_project_id={lakebase_project_id}" \
  --var="lakebase_branch_id={lakebase_branch_id}" \
  --var="lakebase_database_id={lakebase_database_id}" \
  -t dev \
  -p <profile>
```

This deploys:
- The SDP pipeline (Bronze → Silver → Gold)
- The setup job (`firm_knowledge_setup`)
- The weekly triage retrain job (`triage_retrain`)
- The sanitization validation job (`firm_knowledge_sanitization_validation`)
- The Databricks App resource

---

### Step 9 — Run the Setup Job

The setup job orchestrates the full pipeline and all downstream deployment steps:

```bash
databricks bundle run firm_knowledge_setup \
  -t dev \
  -p <profile>
```

This job runs the following tasks in order:

| Task | What it does |
|---|---|
| `run_pipeline` | Executes the SDP pipeline: Bronze (raw Parquet ingest) → Silver (AI classify + sanitize) → Gold (cleared assets + health scores) |
| `create_metric_view` | Creates a Metric View over the Gold tables for knowledge health KPIs (used by Genie) |
| `train_triage_model` | Trains an XGBoost triage classifier on the synthetic labels, registers it in Unity Catalog, deploys a real-time Model Serving endpoint, and grants `CAN_QUERY` to the app service principal |
| `deploy_genie` | Creates (or updates) the Genie Space over the Gold tables and metric view; outputs the space ID |
| `deploy_vector_search` | Creates the Vector Search endpoint and indexes the document text table for semantic discovery |

> **After the job completes:** note the Genie Space ID from the `deploy_genie` task output. You will need it in the next step.

---

### Step 10 — Update the Genie Space ID and Redeploy

If the Genie Space ID changed (first deploy or after teardown), update the bundle variable and redeploy:

```bash
databricks bundle deploy \
  --var="genie_space_id={genie_space_id}" \
  ... (other vars) \
  -t dev \
  -p <profile>
```

---

### Step 11 — Grant the App Credential to Lakebase

The app connects to Lakebase using OAuth. Grant the app's service principal access:

```bash
bash app/scripts/lakebase_grant_app_credential.sh \
  --project-id {lakebase_project_id} \
  --app-sp {app_service_principal} \
  --profile <profile>
```

---

### Step 12 — Configure and Start the App

#### Configure `app.yaml`

The `app/app.yaml` file wires environment variables into the running app container. Update the following values (these are injected at runtime by the Apps platform from the bundle's resource bindings):

| Variable | Source |
|---|---|
| `DATABRICKS_WORKSPACE_ID` | Your workspace numeric ID |
| `VS_INDEX_NAME` | `{catalog}.{schema}.vs_asset_index` |
| `DATABRICKS_WAREHOUSE_ID` | Bound from the `sql-warehouse` resource |
| `LAKEBASE_ENDPOINT` | Bound from the `postgres` resource |

#### Start the App

```bash
databricks bundle run firm_knowledge_app \
  -t dev \
  -p <profile>
```

The app will be available at the Databricks Apps URL shown in the workspace UI.

---

## Local Development

For local development, copy the environment template and fill in values:

```bash
cd app
cp .env.template .env
# Edit .env with your workspace values (see below)
./start.sh
```

### Required `.env` Values

| Variable | Description |
|---|---|
| `DATABRICKS_HOST` | Workspace URL, e.g. `https://{workspace}.azuredatabricks.net` (no trailing slash) |
| `DATABRICKS_WAREHOUSE_ID` | Serverless SQL warehouse ID |
| `LAKEBASE_ENDPOINT` | Resource path: `projects/{id}/branches/{id}/endpoints/{id}` |
| `PGHOST` | Lakebase PostgreSQL hostname (DNS name, not a resource path) |
| `PGDATABASE` | Lakebase database name |
| `PGPORT` | `5432` |
| `PGSSLMODE` | `require` |
| `DATABRICKS_WORKSPACE_ID` | Workspace numeric ID |
| `VS_INDEX_NAME` | `{catalog}.{schema}.vs_asset_index` |

> **Common mistakes:**
> - `LAKEBASE_ENDPOINT` must be a resource path starting with `projects/`, not a hostname
> - `PGHOST` must be a bare DNS hostname, not a resource path and not prefixed with `https://`
> - `DATABRICKS_HOST` must start with `https://` and must not have a trailing slash
> - Do not set `PGPASSWORD` — Lakebase uses OAuth token authentication

The `start.sh` script validates all of these on startup and prints actionable error messages if any are wrong.

---

## Data Generation Details

### What is Generated

All data is fully synthetic. No real client content is used. The fictional firm "Meridian Advisory" provides the narrative context.

| Script | What it generates |
|---|---|
| Data generation script (engagement/asset data) | Synthetic engagement records, asset metadata, people profiles, taxonomy entries — uploaded as Parquet to the Unity Catalog volume |
| Document corpus generation script | Full-text synthetic engagement documents (PDF-like content) stored in a Unity Catalog volume |
| Preview generation script | PNG thumbnail images for the document viewer UI |
| Engagement page generation script | Synthetic engagement summary pages |
| Template generation script | Reusable framework and template slide content |

### Regenerating Data

To regenerate all synthetic data (e.g. after a teardown or for a new catalog/schema):

```bash
source .venv-datagen/bin/activate
python data_generation/generate_data.py --catalog {catalog} --schema {schema} --profile <profile>
python data_generation/generate_demo_docs.py --catalog {catalog} --schema {schema} --profile <profile>
python data_generation/generate_previews.py --catalog {catalog} --schema {schema} --profile <profile>
python data_generation/generate_engagement_pages.py --catalog {catalog} --schema {schema} --profile <profile>
python data_generation/generate_templates.py --catalog {catalog} --schema {schema} --profile <profile>
```

Then re-run the setup job (Step 9).

---

## Updating a Running Deployment

```bash
# Rebuild the app from source
cd app && npm run build:source && cd ..

# Redeploy the bundle
databricks bundle deploy -t dev -p <profile>

# Restart the app
databricks bundle run firm_knowledge_app -t dev -p <profile>
```

---

## Scheduled Jobs

The bundle deploys two additional jobs beyond the one-time setup:

| Job | Schedule | Purpose |
|---|---|---|
| `triage_retrain` | Sundays 06:00 UTC | Retrains the sanitization triage classifier on human-confirmed labels from the app; gates promotion on recall; redeploys the serving endpoint |
| `firm_knowledge_sanitization_validation` | 08:00 daily (paused by default) | Validates detected-entity data quality, logs sanitization coverage/leakage metrics, keeps the Vector Search index converged |

To enable the validation job, unpause it in the Databricks Jobs UI or update the `pause_status` in `databricks.yml`.

---

## Teardown

The teardown script is idempotent — already-deleted resources are skipped safely.

```bash
# Dry run — list what would be deleted
./teardown.sh -p <profile>

# Delete everything
./teardown.sh -p <profile> --yes

# Keep the Unity Catalog schema (tables, volumes, model)
./teardown.sh -p <profile> --yes --keep-data

# Keep the Lakebase project (app state)
./teardown.sh -p <profile> --yes --keep-lakebase
```

The teardown removes (in order):
1. The Databricks App
2. Bundle jobs, pipeline, and workspace files
3. The triage Model Serving endpoint
4. Vector Search indexes and endpoint
5. The Genie Space
6. The Unity Catalog schema (CASCADE)
7. The Lakebase project

---

## Repository Layout

| Directory / File | Contents |
|---|---|
| `app/` | Databricks App — React client (Vite + Tailwind) + Express server |
| `app/server/` | Express routes, agent tools (Genie, Vector Search), Lakebase queries, MLflow tracing |
| `app/client/` | React views: Intake, Sanitize (Operations), Manage & Measure, Discover, Ask assistant |
| `app/config/app.json` | App-level configuration (branding, assistant script, feature flags) |
| `app/drizzle/` | Lakebase schema migrations (applied at app startup) |
| `data_generation/` | Synthetic data, document corpus, preview images, Meridian manifest |
| `pipeline/` | SDP pipeline SQL: `01_bronze.sql`, `02_silver.sql`, `03_gold.sql` |
| `ml/` | Triage classifier training and scoring notebook |
| `genie/` | Genie Space creation and document addition scripts |
| `src/deploy/` | Deployment scripts: governance, knowledge base chunks, document tables, Genie, Vector Search, metric view |
| `src/measure/` | Coverage metrics notebook |
| `src/validate/` | Entity DQ and Vector Search sync validation notebooks |
| `databricks.yml` | Databricks Asset Bundle definition |
| `teardown.sh` | Idempotent teardown script |
| `enablement/` | Demo script (15 min) and Q&A guide (5 min) |
| `docs/` | Detailed deploy, features, and reference documentation |
| `architecture.md` | Architecture diagram definition |

---

## Additional Resources

- **Pitch deck:** https://docs.google.com/presentation/d/1huCTHNajdazHxPQ6XryNQ-mFgdDmSTG5/edit
- **Demo script (15 min):** `enablement/demo_script.md`
- **Demo Q&A (5 min):** `enablement/demo_qa.md`
- **Detailed deploy guide:** `docs/deploy.md`
- **Feature reference:** `docs/features.md`
- **Stack and configuration reference:** `docs/reference.md`