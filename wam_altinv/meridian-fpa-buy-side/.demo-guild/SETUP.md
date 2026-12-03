# Meridian FP&A Command Center (Buy-Side) — Setup Guide

This document is a **general, reusable** setup reference for the **Meridian FP&A Command Center** demo (buy-side asset manager FP&A). It covers deploying the demo end-to-end on Databricks using **Databricks Asset Bundles (DAB)** and running the **Databricks App** backed by **Unity Catalog** + **Databricks SQL**.

> **What this repo includes**
>
> - A deployable **Databricks App** (React SPA + FastAPI backend) that queries a **serverless SQL warehouse**
> - Deterministic **synthetic FP&A datasets** generated locally, then loaded into **Unity Catalog** as Delta tables
> - A SQL-built **semantic layer** (views + Unity Catalog functions), plus **`ai_forecast()`** reforecasting and **AI Functions** narratives
> - Optional setup for an **AI/BI Genie** space (scripted)
>
> **What is *not* fully automated in this repo**
>
> - Creating and wiring a **Mosaic AI Supervisor Agent** / agent serving endpoint is **not** fully provisioned by the one-command setup. The app supports optional environment variables for agent endpoints, but endpoint creation is not included as an automated step.

---

## 1) Architecture at a Glance (Databricks Products)

### Core products used
- **Unity Catalog**: governed storage for all synthetic facts/dimensions, semantic views, and UC functions.
- **Delta Lake**: table format for all generated data loaded into UC.
- **Databricks SQL (Serverless SQL Warehouse)**: query engine used by the app backend via the SQL connector.
- **Databricks Apps**: hosts the demo UI (React) and API (FastAPI) behind workspace SSO/OAuth.
- **Databricks Asset Bundles (DAB)**: one-command deployment of the Databricks App and its attached SQL warehouse resource.
- **AI Functions** (`ai_query`) and **`ai_forecast()`**: used in SQL to generate narratives and forecasts (requires SQL capabilities that support these functions).
- **AI/BI Genie** (optional): a natural-language analytics space over governed assets (created via script).

### Use case framing (buy-side FP&A)
- Expense ratio (bps) monitoring and driver decomposition
- Budget vs actual variance analysis with grounded narratives
- Continuous reforecasting with confidence intervals
- Investor Day “studio” workflow (document assembly + sign-off patterns)
- Optional NL Q&A via Genie over governed metrics

---

## 2) Prerequisites

### Databricks workspace prerequisites
You need:
- A Databricks workspace you can deploy Apps into
- A **serverless SQL warehouse** (or SQL warehouse) you can use, and its **warehouse id**
- Permissions to create objects in Unity Catalog:
  - **CREATE SCHEMA** in the target catalog
  - **CREATE TABLE / VIEW / FUNCTION** in the target schema
  - If you want the setup script to create the catalog: **CREATE CATALOG** (often metastore-admin gated)

> If you **do not** have CREATE CATALOG, you can still run the demo by using an existing catalog and passing `--skip-catalog`.

### Local machine prerequisites
- **Databricks CLI** installed and authenticated
- **Python 3** with a virtual environment
- **Node.js 18+** and **npm** (frontend build)

---

## 3) Clone + Local Environment Setup

### 3.1 Create a Python virtual environment
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
```

### 3.2 Confirm Node/npm
```bash
node --version
npm --version
```

---

## 4) Authenticate Databricks CLI

Authenticate to your target workspace using a CLI profile:

```bash
databricks auth login --host <your-workspace-host> --profile <your-profile>
```

You will use `<your-profile>` in all subsequent commands.

---

## 5) Choose Deployment Variables (No hardcoded names)

This repo is parameterized via bundle variables and setup flags. You must provide:

- `{catalog}`: Unity Catalog catalog to hold the demo schema
- `{schema}`: schema for demo tables/views/functions
- `{warehouse_id}`: SQL warehouse id used by the app
- `{app_name}`: Databricks App display name (optional override)

> Use placeholders like `{catalog}.{schema}` in your notes and commands.  
> Any concrete values below are **illustrative examples** only.

---

## 6) One-Command Setup (Recommended)

The repo provides an idempotent orchestrator that:
1) Generates synthetic data locally  
2) Loads it into Unity Catalog tables  
3) Runs SQL to build semantic layer + forecasts + narratives  
4) Builds the frontend  
5) Deploys and starts the Databricks App via DAB  

Run:

```bash
python3 setup/setup.py \
  --profile <your-profile> \
  --warehouse-id <your-warehouse-id> \
  --catalog <your-catalog> \
  --schema <your-schema> \
  --app-name <your-app-name>
```

### Common options
- If the catalog already exists or you lack CREATE CATALOG:
```bash
python3 setup/setup.py ... --skip-catalog
```

- If you only want data + UC objects (no app build/deploy):
```bash
python3 setup/setup.py ... --skip-app
```

### Idempotency guarantees
Re-running setup is safe because:
- Synthetic generation is deterministic (seeded)
- UC loads use `CREATE OR REPLACE TABLE`
- SQL assets use `CREATE OR REPLACE`
- DAB deploy/run is idempotent

---

## 7) What Data Is Generated (and How)

### 7.1 Data sourcing approach
All data is **synthetic** and generated locally. There are **no external data sources**.

The generator produces a realistic, internally consistent FP&A dataset at **monthly grain**, including:
- Dimensions (funds, strategies, cost centers, vendors, employees)
- Facts (AUM, flows, GL, allocations, headcount, cloud billing, budgets, scenarios, investor-day targets, etc.)

### 7.2 Deterministic regeneration
To regenerate the parquet outputs (deterministic seed), run:

```bash
.venv/bin/python src/generate_data.py
```

This writes parquet files and a reconciliation report under the repo’s generated output area.

### 7.3 Reconciliation / tie-out
The generator emits a reconciliation report (JSON) proving key tie-outs (e.g., allocations to GL, comp to headcount, cloud billing to GL). Use this as a validation artifact after reloads.

---

## 8) Load Data into Unity Catalog (Standalone)

If you want to run steps manually (instead of `setup/setup.py`), you can load the generated parquet tables into UC using the SQL warehouse:

```bash
.venv/bin/python src/load_to_uc.py \
  --profile <your-profile> \
  --warehouse <your-warehouse-id> \
  --catalog <your-catalog> \
  --schema <your-schema>
```

If you cannot create catalogs:
```bash
.venv/bin/python src/load_to_uc.py ... --skip-catalog
```

This creates:
- `{catalog}` (optional, if permitted)
- `{catalog}.{schema}`
- Tables in `{catalog}.{schema}` using `CREATE OR REPLACE TABLE`

---

## 9) Build the Semantic Layer + Forecasting + Narratives (SQL)

The demo’s governed semantic layer is built from a sequence of SQL files that create:
- KPI views (expense ratio, unit economics, variance, TCO)
- UC functions (e.g., QoQ waterfall)
- Reforecast tables/views using **`ai_forecast()`**
- Precomputed AI narratives using **AI Functions** (`ai_query`)
- Investor Day assembly functions and cached narratives

To run a SQL file with catalog/schema substitution:

```bash
.venv/bin/python src/run_sql.py <sql-file> \
  --profile <your-profile> \
  --warehouse <your-warehouse-id> \
  --catalog <your-catalog> \
  --schema <your-schema>
```

The setup orchestrator runs the full ordered set automatically; manual execution is mainly useful for debugging or partial rebuilds.

---

## 10) Deploy the Databricks App with DAB (Manual Path)

If you prefer to deploy via DAB directly (instead of the setup orchestrator), you must first build the frontend (see next section), then run:

```bash
databricks bundle deploy -t dev -p <your-profile> \
  --var="catalog=<your-catalog>" \
  --var="schema=<your-schema>" \
  --var="warehouse_id=<your-warehouse-id>" \
  --var="app_name=<your-app-name>"
```

Then start the app:

```bash
databricks bundle run meridian_fpa_app -t dev -p <your-profile> \
  --var="catalog=<your-catalog>" \
  --var="schema=<your-schema>" \
  --var="warehouse_id=<your-warehouse-id>" \
  --var="app_name=<your-app-name>"
```

> The bundle defines a Databricks App resource and attaches the SQL warehouse as an app resource so the warehouse id is injected into the app environment at runtime.

---

## 11) Build and Run the App

### 11.1 Frontend build (required for deployment)
The React app is built with Vite and outputs to a folder named `static` (this is important for Databricks Apps packaging in this repo).

Build:

```bash
cd app/frontend
npm install
npm run build
```

### 11.2 Find the deployed app URL
After deployment, list apps:

```bash
databricks apps list --profile <your-profile>
```

Then open the URL for your app.

### 11.3 Health check endpoint
The backend exposes:

- `GET /api/health` — returns configuration status (warehouse configured, Genie configured, agent configured, etc.)

---

## 12) Optional: Create and Benchmark an AI/BI Genie Space

This repo includes a script that can:
- Create a Genie space over governed tables/views
- Run a benchmark question set and write grades to a JSON output

### 12.1 Create the Genie space
```bash
.venv/bin/python src/setup_genie.py create --warehouse <your-warehouse-id>
```

This returns a `space_id`. To wire it into the app, set the app environment variable for the Genie space id (how you do this depends on your deployment workflow; the bundle supports variables for it, but the one-command setup does not automatically create and inject it).

### 12.2 Run the benchmark
```bash
.venv/bin/python src/setup_genie.py benchmark --space <space_id>
```

The script writes benchmark grades to a generated JSON output file.

> Note: The Genie script uses Databricks REST APIs via the SDK and a CLI profile. Ensure your environment variables / profile align with your target workspace.

---

## 13) Local Development (Optional)

You can run the backend and frontend locally for iterative development.

### 13.1 Backend (FastAPI)
```bash
.venv/bin/uvicorn app.backend.app:app --reload --port 8000
```

### 13.2 Frontend (Vite dev server)
```bash
cd app/frontend
npm run dev
```

The dev server proxies `/api` to `http://localhost:8000`.

---

## 14) Teardown (Clean Removal)

To remove the deployed app and drop the UC schema (and everything in it):

```bash
python3 setup/teardown.py \
  --profile <your-profile> \
  --warehouse-id <your-warehouse-id> \
  --catalog <your-catalog> \
  --schema <your-schema> \
  --app-name <your-app-name> \
  --yes
```

### Optional: also drop the catalog
Only if the catalog is dedicated to this demo:

```bash
python3 setup/teardown.py ... --drop-catalog --yes
```

Teardown is idempotent and best-effort:
- Destroys bundle-managed resources via `databricks bundle destroy`
- Drops `{catalog}.{schema} CASCADE`

---

## 15) Troubleshooting Notes (Common Issues)

### Missing CREATE CATALOG permission
- Use an existing catalog and run setup with `--skip-catalog`.

### `ai_forecast()` / AI Functions not available
- The SQL steps rely on `ai_forecast()` and `ai_query`. If your workspace/warehouse does not support these, the SQL build will fail. The repo does not include a non-AI fallback path.

### App loads but shows no data
- Confirm the app has a valid SQL warehouse resource attached (warehouse id injected).
- Confirm `{catalog}.{schema}` exists and contains the expected views/tables.
- Use `/api/health` to confirm configuration.

---

## 16) Minimal “From Scratch” Checklist

1. Authenticate CLI:
   ```bash
   databricks auth login --host <host> --profile <profile>
   ```
2. Create venv + install deps:
   ```bash
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements-dev.txt
   ```
3. Run one-command setup:
   ```bash
   python3 setup/setup.py --profile <profile> --warehouse-id <warehouse_id> \
     --catalog <catalog> --schema <schema> --app-name <app_name>
   ```
4. Get app URL:
   ```bash
   databricks apps list --profile <profile>
   ```

---