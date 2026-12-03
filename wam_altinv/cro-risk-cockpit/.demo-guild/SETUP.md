# Global Risk Cockpit — Setup Guide

> **Audience:** FINS Demo Guild — general, reusable reference for deploying the Global Risk Cockpit demo from scratch on any Databricks workspace.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture Summary](#architecture-summary)
3. [Prerequisites](#prerequisites)
4. [Repository Structure](#repository-structure)
5. [Configuration & Environment Variables](#configuration--environment-variables)
6. [Step-by-Step Setup](#step-by-step-setup)
   - [Step 1 — Clone & Configure](#step-1--clone--configure)
   - [Step 2 — Build the React Frontend](#step-2--build-the-react-frontend)
   - [Step 3 — Deploy the Databricks Asset Bundle](#step-3--deploy-the-databricks-asset-bundle)
   - [Step 4 — Seed Synthetic Data](#step-4--seed-synthetic-data)
   - [Step 5 — Provision the Liquidity Lakeflow Pipeline](#step-5--provision-the-liquidity-lakeflow-pipeline)
   - [Step 6 — Set Up Op Risk AI (Vector Search)](#step-6--set-up-op-risk-ai-vector-search)
   - [Step 7 — Register ML Models & Serving Endpoints](#step-7--register-ml-models--serving-endpoints)
   - [Step 8 — Configure Genie Spaces](#step-8--configure-genie-spaces)
   - [Step 9 — Upload Workspace Notebooks](#step-9--upload-workspace-notebooks)
   - [Step 10 — Launch the Databricks App](#step-10--launch-the-databricks-app)
7. [One-Shot Setup Script](#one-shot-setup-script)
8. [Data: Sources, Generation, and Regeneration](#data-sources-generation-and-regeneration)
   - [Delta Lake Tables (Unity Catalog)](#delta-lake-tables-unity-catalog)
   - [Lakebase (Postgres) Schema](#lakebase-postgres-schema)
   - [ETF Ingestion Pipeline](#etf-ingestion-pipeline)
   - [Regenerating Synthetic Data](#regenerating-synthetic-data)
9. [Running the App Locally](#running-the-app-locally)
10. [Teardown](#teardown)
11. [Troubleshooting](#troubleshooting)

---

## Overview

The **Global Risk Cockpit** is a BarraOne-style institutional portfolio risk management platform built entirely on Databricks. It demonstrates:

- **Databricks Apps** — serverless hosting of a FastAPI + React SPA
- **Unity Catalog / Delta Lake** — governed data layer for all risk tables
- **Lakeflow Declarative Pipelines** — Bronze → Silver → Gold ETF ingestion and liquidity pipeline
- **Databricks Genie (AI/BI)** — natural-language risk Q&A grounded in Delta Lake SQL
- **Databricks Model Serving** — Monte Carlo stress-test model and ETF risk engine (MLflow pyfunc)
- **Mosaic AI / Foundation Models** — Llama 3.3 70B for response formatting and AI recommendations
- **Databricks Vector Search** — semantic similarity for op risk incident triage
- **Lakebase (Postgres)** — persistent chat conversation history

The demo covers eleven funds across four tiers (active equity, ETF, fixed income, and Scotia GBM trading books) and eight risk domains: Market, Liquidity, IRRBB, Op Risk, Capital, CCAR, Regulatory Reporting, and CRO cross-risk.

---

## Architecture Summary

```
Browser (React SPA)
    │
    ▼
Databricks App (FastAPI)
    ├── /api/* routes → SQL Statement Execution API → Unity Catalog Delta Lake
    ├── /api/chat    → Genie AI/BI spaces + Llama 3.3 70B (formatting)
    │                  → Lakebase Postgres (conversation persistence)
    ├── /api/stress  → Model Serving endpoint (Monte Carlo pyfunc)
    ├── /api/risk    → Model Serving endpoint (ETF Risk Engine pyfunc)
    └── /api/news    → yfinance + VADER sentiment
```

**Key Databricks products used:**

| Layer | Product |
|---|---|
| App hosting | Databricks Apps (serverless) |
| Data storage | Delta Lake, Unity Catalog |
| Data ingestion | Lakeflow Declarative Pipelines (DLT) |
| Conversational AI | Genie AI/BI, Foundation Model APIs (Llama 3.3 70B) |
| ML / stress testing | MLflow, Databricks Model Serving (scale-to-zero) |
| Semantic search | Databricks Vector Search |
| Chat persistence | Lakebase (managed Postgres) |
| Auth | M2M OAuth (app runtime), PAT (local dev) |

---

## Prerequisites

### Databricks Workspace

- Databricks workspace with **Unity Catalog** enabled
- **Serverless compute** enabled (for Databricks Apps, serverless jobs, and serverless DLT pipelines)
- A **SQL Warehouse** (serverless recommended) — note its warehouse ID
- A **Lakebase instance** provisioned and accessible from the workspace
  - The app's service principal must have a Postgres role created via the Databricks API (`identity_type: SERVICE_PRINCIPAL`) — **not** via raw `CREATE ROLE` SQL
  - The instance must have `enable_pg_native_login: true`
- Permissions to create catalogs/schemas, register models, create serving endpoints, and create Genie spaces

### Local Machine

- [Databricks CLI v0.200+](https://docs.databricks.com/dev-tools/cli/install.html) installed and authenticated
- Python 3.11+
- Node.js 18+ and npm (for building the React frontend)
- A configured CLI profile pointing to your target workspace (referred to as `{your-profile}` below)

### Workspace Permissions

The identity running setup needs:
- `CREATE CATALOG` / `CREATE SCHEMA` / `CREATE TABLE` on the target catalog
- `CREATE MODEL` on the Unity Catalog schema
- `CAN_MANAGE` on Databricks Apps
- `CAN_USE` on the SQL Warehouse
- Ability to create Vector Search endpoints and Genie spaces

---

## Repository Structure

```
cro-demo/
├── app.py                        # FastAPI entry point (served by Databricks Apps)
├── app.yaml                      # Databricks Apps manifest
├── databricks.yml                # Databricks Asset Bundle (DAB) definition
├── requirements.txt              # Python dependencies
├── schema.sql                    # Lakebase Postgres schema
├── genie_spaces.json             # Genie space IDs (written by setup script)
├── 00_setup/
│   └── setup_all.sh              # One-shot idempotent setup script
├── 01_schema_sql/
│   └── aggregation_views.sql     # Aggregation views over position history
├── 02_data_seeding/              # Synthetic data generation scripts (one per domain)
├── 03_setup_provisioning/        # Genie, Vector Search, ML model registration scripts
├── 04_pipelines/                 # Lakeflow DLT pipeline definitions (ETF + Liquidity)
├── 05_notebooks/                 # Op Risk AI classification notebook (SQL)
├── 06_risk_engine/               # Monte Carlo and Risk Engine model registration
├── 07_architecture/              # Architecture diagrams
├── 08_docs/                      # Genie space instruction documents
├── 09_teardown/                  # Teardown scripts
├── frontend/                     # React + TypeScript + Vite SPA
└── server/                       # FastAPI routes, ML models, data access layer
```

---

## Configuration & Environment Variables

Copy the example environment file and fill in your values:

```bash
cp cro-demo/.env.example cro-demo/.env
```

The key variables are:

| Variable | Description | Example |
|---|---|---|
| `DATABRICKS_HOST` | Workspace URL | `https://{workspace}.cloud.databricks.com` |
| `DATABRICKS_CLIENT_ID` | App service principal client ID (M2M OAuth) | *(from SP credentials)* |
| `DATABRICKS_CLIENT_SECRET` | App service principal client secret | *(from SP credentials)* |
| `DATABRICKS_TOKEN` | PAT for local development only | *(local dev fallback)* |
| `DATABRICKS_WAREHOUSE_ID` | SQL Warehouse ID | `{warehouse-id}` |
| `CATALOG` | Unity Catalog catalog name | `{catalog}` |
| `SCHEMA` | Unity Catalog schema name | `{schema}` |
| `WORKSPACE_USER` | Workspace user email (for experiment paths) | `{user}@{domain}` |
| `DATABRICKS_PROFILE` | CLI profile name | `{your-profile}` |

The `databricks.yml` bundle also accepts these as overridable variables:

```bash
# Override catalog/schema at deploy time
databricks bundle deploy \
  --target dev \
  --profile {your-profile} \
  --var catalog={catalog} \
  --var schema={schema}
```

---

## Step-by-Step Setup

### Step 1 — Clone & Configure

```bash
git clone <repo-url>
cd cro-demo

# Copy and edit environment config
cp .env.example .env
# Edit .env with your workspace values

# Verify CLI authentication
databricks auth status --profile {your-profile}
```

### Step 2 — Build the React Frontend

The Databricks App serves the compiled React SPA from `frontend/dist/`. This directory is git-ignored but must be present before deploying the bundle.

```bash
cd frontend
npm install
npm run build
cd ..
```

> **Note:** The `databricks.yml` bundle includes `frontend/dist/**` in its `sync.include` block so the built assets are uploaded to the workspace alongside the Python server code.

### Step 3 — Deploy the Databricks Asset Bundle

The bundle deploys:
- The **Databricks App** (`global-risk-cockpit-{target}`)
- The **ETF ingestion DLT pipeline** (Bronze → Silver → Gold, serverless)
- The **ETF daily ingestion job** (scheduled 6 AM UTC)
- The **data generation job** (on-demand, seeds all Delta tables)

```bash
# Validate the bundle first
databricks bundle validate --profile {your-profile}

# Deploy to dev target
databricks bundle deploy --target dev --profile {your-profile}
```

To deploy with custom catalog/schema:

```bash
databricks bundle deploy \
  --target dev \
  --profile {your-profile} \
  --var catalog={catalog} \
  --var schema={schema}
```

### Step 4 — Seed Synthetic Data

Run the data generation job. This executes all seed scripts as a dependency-ordered serverless job (the DAG is defined in `databricks.yml`):

```bash
databricks bundle run data_generation_job \
  --target dev \
  --profile {your-profile}
```

**What gets seeded (in dependency order):**

| Task | What it creates |
|---|---|
| Foundation seed script | Schema (`CREATE SCHEMA IF NOT EXISTS`), core tables: `fund_metrics`, `positions`, `var_history`, `risk_limits`, `risk_limit_breaches`, `news_sentiment` — plus 7 base funds (3 active equity + 4 ETF) |
| Capital & CCAR seed script | `rwa_components`, `capital_stack`, `ccar_scenarios`, `ccar_projections`, `capital_actions_plan`, `ccar_submission_history`, `stress_capital_impact` |
| Banking book seed script | `liquidity_daily`, `funding_sources`, `cashflow_ladder`, `intraday_liquidity_obs`, `irrbb_scenarios`, `irrbb_eve_sensitivity`, `irrbb_nii_projection`, `repricing_gap`, `nmd_assumptions` |
| Regulatory & Op Risk seed script | `regulatory_liquidity_daily`, `funding_concentrations`, `regulatory_intraday_supp`, `regulatory_submission_status`, `op_loss_events`, `key_risk_indicators`, `op_risk_capital` |
| Yield curves seed script | `yield_curves` (90 days × 5 currencies × 7 tenors) |
| Risk signals seed script | `risk_signals` (market-domain signals for Scotia GBM books) |
| Cross-risk signals seed script | Extends `risk_signals` with Liquidity/IRRBB/Op/Capital/Compliance signals; creates `risk_signal_recommendations` |
| FI funds seed script | Positions, metrics, VaR history, and limits for `US_CORE_AGG` and `GLOBAL_CREDIT_OPP` |
| Scotia funds seed script | Positions, metrics, VaR history, and limits for `SCOTIA_GBM_RATES` and `SCOTIA_GBM_LATAM` (adds `dv01`, `cs01`, `quantity`, `issuer`, `issuer_type`, `rating`, `maturity_bucket`, `currency`, `coupon` columns) |
| Position VaR history seed script | `position_var_history` — 252-day daily snapshot per position (denormalized for dimensional aggregation) |
| Trades seed script | `trades` and `order_book` (Scotia GBM trade flow) |
| DV01/CS01 backfill script | Backfills `dv01`, `cs01`, `currency`, `issuer` for all Fixed Income positions across all 11 funds; refreshes materialized views |

After seeding, create the aggregation views:

```bash
# Run the aggregation views SQL against your warehouse
databricks api post /api/2.0/sql/statements/ \
  --profile {your-profile} \
  --json '{
    "statement": "<contents of 01_schema_sql/aggregation_views.sql>",
    "warehouse_id": "{warehouse-id}",
    "catalog": "{catalog}",
    "schema": "{schema}",
    "wait_timeout": "50s"
  }'
```

Or paste the SQL directly into the Databricks SQL Editor.

### Step 5 — Provision the Liquidity Lakeflow Pipeline

This step creates Unity Catalog volumes for raw data drops, generates 14 days of simulated source-system files (treasury holdings CSV, funding sources CSV, intraday JSONL), registers the Lakeflow Declarative Pipeline, and triggers a full-refresh run:

```bash
cd cro-demo
python3 03_setup_provisioning/setup_liquidity_pipeline.py
```

The script provisions:
- UC Volume `{catalog}.{schema}.liquidity_raw` — raw data landing zone
- UC Volume `{catalog}.{schema}.liquidity_pipeline_state` — Auto Loader checkpoints
- Lakeflow pipeline `grc-liquidity-pipeline` with Bronze/Silver/Gold layers
- Gold tables: `gold_liquidity_daily`, `gold_intraday_peaks_daily`

### Step 6 — Set Up Op Risk AI (Vector Search)

This step enables Change Data Feed on the op loss events table, creates a Vector Search endpoint, and creates a Delta Sync index embedding the `description` column using `databricks-gte-large-en`:

```bash
python3 03_setup_provisioning/setup_op_risk_ai.py
```

The script polls until the index reaches `ONLINE` status (up to 10 minutes). The Vector Search endpoint and index are used by the Op Risk AI Triage panel in the app.

### Step 7 — Register ML Models & Serving Endpoints

Three models must be registered in the Unity Catalog Model Registry and deployed to Model Serving endpoints.

#### Monte Carlo Risk Model

Calibrates EWMA volatilities from `var_history`, registers a multivariate normal pyfunc model:

```bash
python3 06_risk_engine/register_mc_model.py
```

Registers to: `{catalog}.{schema}.monte_carlo_risk_model`

#### ETF Risk Engine

Computes real risk metrics (VaR, tracking error, beta, factor decomposition, MCTR) from live Yahoo Finance price data:

```bash
python3 06_risk_engine/register_risk_engine.py
```

Registers to: `{catalog}.{schema}.risk_engine`

Alternatively, submit as a serverless job using the job definition file in the risk engine folder:

```bash
# Edit the job definition file to replace {WORKSPACE_USER} with your user path
databricks jobs create \
  --json @06_risk_engine/register_risk_engine_job.json \
  --profile {your-profile}

databricks jobs run-now --job-id {job-id} --profile {your-profile}
```

#### CCAR Projection Model

```bash
python3 03_setup_provisioning/register_ccar_model.py
```

Registers to: `{catalog}.{schema}.ccar_projection_model`

#### Deploy Serving Endpoints

After model registration, create serving endpoints for the Monte Carlo and Risk Engine models. Use the Databricks UI (**Serving → Create endpoint**) or the API:

```bash
# Monte Carlo endpoint (illustrative example — adjust entity_name and version)
databricks api post /api/2.0/serving-endpoints \
  --profile {your-profile} \
  --json '{
    "name": "{mc-endpoint-name}",
    "config": {
      "served_entities": [{
        "entity_name": "{catalog}.{schema}.monte_carlo_risk_model",
        "entity_version": "1",
        "workload_size": "Small",
        "scale_to_zero_enabled": true
      }]
    }
  }'
```

> **Note:** Endpoints are scale-to-zero by default. The first invocation after an idle period takes ~60 seconds to warm up. The app includes background keep-alive tasks that ping both the SQL warehouse and the Llama endpoint every 270 seconds to minimize cold-start latency.

After creating endpoints, update your `.env` with the endpoint names so the server routes can find them.

### Step 8 — Configure Genie Spaces

The demo uses five Genie spaces (wide/fallback, market, liquidity, capital, oprisk). The setup script creates or patches each space with the correct table identifiers, sample questions, and app service principal permissions:

```bash
python3 03_setup_provisioning/setup_genie_space.py
```

Space IDs are written to `genie_spaces.json` at the repo root. The app reads this file at runtime to route chat questions to the correct domain space.

**Manual step — paste instructions:** The `text_instructions` block (Genie's routing rules) must be pasted manually into each space's Settings → Instructions panel. The instruction documents are in the `08_docs/` folder, one per domain. The setup script prints the workspace URL for each space after running.

### Step 9 — Upload Workspace Notebooks

Upload the Op Risk AI classification notebook to the workspace so it is runnable from the UI:

```bash
python3 03_setup_provisioning/upload_notebooks.py
```

This uploads all `.sql`, `.py`, and `.ipynb` files from the `05_notebooks/` directory to `{workspace-base}/notebooks/` using `--overwrite` (idempotent).

### Step 10 — Launch the Databricks App

The app is deployed as part of the bundle (Step 3). To start it:

```bash
# Via the Databricks UI: Apps → global-risk-cockpit-dev → Start
# Or via CLI:
databricks apps start global-risk-cockpit-dev --profile {your-profile}
```

The app URL will be shown in the Apps UI. The FastAPI server starts automatically via the command defined in `app.yaml`:

```yaml
command: ['python', 'app.py']
```

The server serves the compiled React SPA from `frontend/dist/` and all `/api/*` routes.

---

## One-Shot Setup Script

All steps above are orchestrated by a single idempotent shell script:

```bash
cd cro-demo/00_setup

# Preview all steps (dry run — no changes)
./setup_all.sh

# Execute all steps
./setup_all.sh --confirm
```

The script accepts environment variable overrides:

```bash
TARGET=prod \
DATABRICKS_PROFILE={your-profile} \
CATALOG={catalog} \
SCHEMA={schema} \
DATABRICKS_WAREHOUSE_ID={warehouse-id} \
WORKSPACE_USER={user}@{domain} \
./setup_all.sh --confirm
```

The script is safe to re-run: seed scripts use `DELETE + INSERT` or `CREATE OR REPLACE`; provisioning scripts are upsert-style; the bundle deploy is idempotent.

---

## Data: Sources, Generation, and Regeneration

### Delta Lake Tables (Unity Catalog)

All risk data lives in a single Unity Catalog schema (`{catalog}.{schema}`). The data is **entirely synthetic** — generated deterministically by the seed scripts in `02_data_seeding/`. No real portfolio data is used.

**Generation approach:**

- **Active equity funds** (`GLOBAL_ALPHA`, `MACRO_OPP`, `CREDIT_STRAT`): random sampling from a 52-ticker template covering equities, fixed income, FX, commodities, and derivatives. Weights, P&L, and VaR contributions are randomly generated with realistic distributions.
- **ETF funds** (`GLOBAL_CORE_EQ`, `WORLD_QUALITY`, `FINANCIALS_TILT`, `MULTI_MANAGER`): positions derived from real ETF compositions (URTH, SWDA, SPDW, VFH) with weights applied to canonical NAVs. The Lakeflow ETF pipeline fetches live holdings from public sources (with authoritative fallbacks).
- **Fixed income funds** (`US_CORE_AGG`, `GLOBAL_CREDIT_OPP`): curated position lists with realistic Bloomberg-style sector buckets, ratings, and durations.
- **Scotia GBM books** (`SCOTIA_GBM_RATES`, `SCOTIA_GBM_LATAM`): hand-crafted multi-currency rates and EM credit books with realistic DV01/CS01 sensitivities, issuer types, ratings, and maturity buckets.
- **Banking book** (IRRBB, Liquidity, Capital, Op Risk): bank-level synthetic data modeled on a ~$60B BHC with Basel III-compliant ratios.
- **VaR history**: 252-day random walk per fund, with sinusoidal volatility regime modulation.
- **Position VaR history**: 252-day daily snapshot per position, derived from current positions with multiplicative random walk.
- **Trades**: back-derived from Scotia GBM positions (3–6 historical trades per position summing to current market value).
- **Risk signals**: pre-computed macro/credit/operational signals with dollar impact estimates.

**Random seeds** are fixed per script (e.g., `random.seed(42)`) so regeneration produces identical data.

### Lakebase (Postgres) Schema

The Lakebase schema (`schema.sql`) stores chat conversation history. It is applied once at Lakebase instance setup. Tables:

- `chat_conversations` — one row per conversation (user, fund, timestamps)
- `chat_messages` — one row per turn (role, content, SQL used, source, error flag)

Additional tables in `schema.sql` (`realtime_pnl`, `positions`, `risk_limits`, etc.) are legacy Postgres definitions; the live app reads from Delta Lake via the SQL Statement Execution API, not from Postgres.

### ETF Ingestion Pipeline

The Lakeflow ETF pipeline (`04_pipelines/`) runs daily at 6 AM UTC (scheduled job). It:

1. **Bronze** — fetches ETF holdings from public sources (iShares, justetf, SPDR, Vanguard) via HTTP; falls back to authoritative static holdings if the live fetch fails
2. **Silver** — normalizes holdings to the positions schema, applies `@dlt.expect` data quality rules
3. **Gold** — computes fund-level KPIs (`gold_etf_fund_metrics`), production positions (`gold_etf_positions`), and daily VaR history (`gold_etf_var_history`)

To trigger a manual run:

```bash
databricks bundle run etf_daily_ingestion_job \
  --target dev \
  --profile {your-profile}
```

### Regenerating Synthetic Data

To reset all synthetic data to a clean state:

```bash
# Re-run the data generation job (DELETE + INSERT — idempotent)
databricks bundle run data_generation_job \
  --target dev \
  --profile {your-profile}
```

To regenerate a specific domain only, run the corresponding seed script directly as a serverless Python task:

```bash
# Example: regenerate only the Scotia GBM positions
databricks runs submit \
  --profile {your-profile} \
  --json '{
    "run_name": "reseed-scotia",
    "tasks": [{
      "task_key": "seed_scotia",
      "spark_python_task": {
        "python_file": "./02_data_seeding/seed_scotia_funds.py"
      },
      "environment_key": "seed_env"
    }],
    "environments": [{"environment_key": "seed_env", "spec": {"client": "3"}}]
  }'
```

---

## Running the App Locally

For local development, the app falls back to a PAT for authentication and uses mock data if the SQL warehouse is unreachable.

```bash
cd cro-demo

# Install Python dependencies
pip install -r requirements.txt

# Set local environment variables
export DATABRICKS_HOST=https://{workspace}.cloud.databricks.com
export DATABRICKS_TOKEN={your-pat}
export DATABRICKS_WAREHOUSE_ID={warehouse-id}
export CATALOG={catalog}
export SCHEMA={schema}

# Build the frontend (required for the app to serve the UI)
cd frontend && npm install && npm run build && cd ..

# Start the FastAPI server
python app.py
```

The server starts on port 8000 by default (or `$DATABRICKS_APP_PORT` / `$PORT` if set). The React dev server proxies `/api` to `localhost:8000` (configured in `frontend/vite.config.ts`).

For frontend hot-reload during development:

```bash
# Terminal 1: backend
python app.py

# Terminal 2: frontend dev server (proxies /api to backend)
cd frontend && npm run dev
```

---

## Teardown

A full teardown script removes all provisioned resources:

```bash
cd cro-demo/09_teardown

# Preview teardown (dry run)
./teardown_all.sh

# Execute teardown
./teardown_all.sh --confirm
```

Individual teardown steps:

```bash
# 1. Destroy bundle (app, pipeline, jobs)
./teardown_bundle.sh --confirm

# 2. Remove UC registered models and Vector Search index
python teardown_models.py --confirm

# 3. Remove serving endpoints and Vector Search endpoint
python teardown_endpoints.py --confirm

# 4. Remove Genie spaces (best-effort)
python teardown_genie.py --confirm

# 5. Drop all Delta tables and UC volumes (DROP SCHEMA CASCADE)
python teardown_data.py --confirm
```

All teardown scripts accept the same environment variable overrides as setup:

```bash
CATALOG={catalog} SCHEMA={schema} DATABRICKS_PROFILE={your-profile} \
./teardown_all.sh --confirm
```

> ⚠️ **Not covered by teardown:** The Lakebase instance and its database are shared infrastructure not created by this demo. Delete them manually if needed.

---

## Troubleshooting

### App shows mock data instead of live Delta Lake data

The app uses per-request live → mock fallback. Check the debug endpoint:

```
GET /api/_debug/auth
```

This returns the current auth state, warehouse ID, and a live probe result. Common causes:
- `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` not set in the app environment
- SQL Warehouse is stopped — the app's keep-alive task will restart it within 270 seconds
- The app service principal lacks `CAN_USE` on the warehouse

### Chat returns errors or falls back to LLM-only mode

Check the Lakebase connectivity debug endpoint:

```
GET /api/_debug/chat
```

Common causes:
- The app SP's Postgres role was created via raw SQL (`CREATE ROLE`) instead of the Databricks API — this produces a `PG_ONLY` role that fails OAuth password auth. Re-create via `POST /api/2.0/database/instances/{instance}/roles` with `identity_type: SERVICE_PRINCIPAL`.
- `enable_pg_native_login` is not set to `true` on the Lakebase instance.
- `genie_spaces.json` is missing or has stale space IDs — re-run the Genie setup script.

### Monte Carlo / Risk Engine endpoint cold start (~60s first call)

This is expected behavior for scale-to-zero endpoints. The app's background keep-alive task pings both endpoints every 270 seconds to keep them warm. For demos, trigger a warm-up call before the session by clicking any scenario card on the Stress Tests page.

### ETF pipeline fails to fetch live holdings

The Bronze notebooks include authoritative static fallback holdings for all ETFs. If the live HTTP fetch fails (rate limiting, network issues), the pipeline automatically uses the fallback data. Check the pipeline event log in the Databricks UI for details.

### Genie routes to the wrong domain space

Run the router evaluation script to identify misroutes:

```bash
python3 03_setup_provisioning/eval_genie_router.py \
  --host https://{app-url}
```

This runs 30+ representative questions and reports routing accuracy. Common fixes:
- Ensure the `text_instructions` block has been pasted into each Genie space (the setup script only configures table identifiers and sample questions via API; instructions require a manual paste).
- Re-run `setup_genie_space.py` to refresh table identifiers if the schema changed.

### `frontend/dist` missing after bundle deploy

The `frontend/dist/` directory is git-ignored. It must be built locally before deploying:

```bash
cd frontend && npm run build && cd ..
databricks bundle deploy --target dev --profile {your-profile}
```

The `databricks.yml` `sync.include` block ensures the built assets are included in the workspace sync.