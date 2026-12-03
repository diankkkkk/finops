# FI Research Intelligence Platform — Setup Guide

## Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Repository Structure](#repository-structure)
4. [Databricks Products Used](#databricks-products-used)
5. [Step-by-Step Setup](#step-by-step-setup)
   - [Step 1: Clone and Install Dependencies](#step-1-clone-and-install-dependencies)
   - [Step 2: Configure the Data Pipeline](#step-2-configure-the-data-pipeline)
   - [Step 3: Bootstrap Unity Catalog Resources](#step-3-bootstrap-unity-catalog-resources)
   - [Step 4: Fetch External Data](#step-4-fetch-external-data)
   - [Step 5: Upload Data to UC Volumes](#step-5-upload-data-to-uc-volumes)
   - [Step 6: Build the SQL Layers (D1–D10)](#step-6-build-the-sql-layers-d1d10)
   - [Step 7: Run the Story-Check Gate](#step-7-run-the-story-check-gate)
   - [Step 8: Run the MLflow Factor Sweep](#step-8-run-the-mlflow-factor-sweep)
   - [Step 9: Deploy the Data + ML Bundle](#step-9-deploy-the-data--ml-bundle)
   - [Step 10: Provision Manual Components](#step-10-provision-manual-components)
   - [Step 11: Deploy the App Bundle](#step-11-deploy-the-app-bundle)
   - [Step 12: Run the App Locally (Optional)](#step-12-run-the-app-locally-optional)
6. [Data Sourcing and Generation](#data-sourcing-and-generation)
7. [Regenerating Synthetic Data](#regenerating-synthetic-data)
8. [Teardown](#teardown)
9. [Troubleshooting](#troubleshooting)

---

## Overview

**FI Research Intelligence** is a full-stack Databricks App targeting fixed income quant research teams at large asset managers. It unifies siloed research workflows — credit spread analysis, SEC filing ingestion, NLP-augmented factor model experimentation, portfolio construction, and continuous strategy surveillance — into a single governed, AI-augmented platform.

The demo tells one coherent credit story: a single issuer (Boeing, used as an illustrative example throughout) deteriorates from investment-grade to high-yield across four application screens, with a stable-credit control issuer (Microsoft) for comparison. The NLP-augmented factor model flags the rating migration approximately two quarters before the formal downgrade event.

**Four screens:**

| Screen | Route | Databricks Capability Highlighted |
|---|---|---|
| Research Accelerator | `/research` | MLflow experiment tracking, UC model registry, persistent research memory via Lakebase |
| Strategy Sentinel | `/sentinel` | AI/BI Genie, MAS supervisor agent, maker-checker escalation |
| Alternative Signal Engine | `/altsig` | NLP signal extraction from real SEC filings + FOMC minutes, factor-model lift quantification |
| Portfolio Construction Agent | `/construction` | Agentic IPS-constrained optimization (Define → Constrain → Solve → Validate → Explain) |

---

## Prerequisites

Before beginning, ensure the following are available:

### Local tooling

| Tool | Minimum Version | Purpose |
|---|---|---|
| Python | 3.9+ | Data pipeline scripts |
| Node.js | 22+ | App build and local dev |
| npm | bundled with Node 22 | App dependency management |
| Databricks CLI | DABs-capable (v0.200+) | Bundle deploy, file uploads |
| `curl` | any recent | Used by the EDGAR fetcher internally |

Install Python dependencies:

```bash
pip install databricks-sdk requests mlflow==2.19.0
```

Install the Databricks CLI and authenticate:

```bash
# OAuth U2M (recommended)
databricks auth login --host https://{your-workspace-host}

# Or configure a named profile in ~/.databrickscfg
# [your-profile]
# host = https://{your-workspace-host}
```

### Databricks workspace requirements

The target workspace must have the following capabilities enabled:

- **Unity Catalog** — with an existing catalog where the demo schema will be created
- **Databricks SQL** — a SQL Warehouse (Serverless or Pro) for query execution
- **Databricks Apps** — to host the full-stack application
- **AI/BI Genie** — for natural-language data exploration spaces
- **MLflow** — for experiment tracking and the UC model registry
- **Model Serving** — for the AltSig factor model endpoint
- **Mosaic AI Agent Bricks** — for the Knowledge Assistant and Multi-Agent Supervisor
- **Lakebase** — for the app's OLTP state (saved experiments, escalation audit log)
- **UC Volumes** — for storing raw filings and staging files

### Network access

The data fetchers pull from public sources. The machine running them must have outbound HTTPS access to:

- `api.stlouisfed.org` (FRED — credit spreads, Treasury yields)
- `www.federalreserve.gov` (FOMC minutes)
- `efts.sec.gov` / `www.sec.gov` (SEC EDGAR filings)

In locked-down workspaces without egress, run the fetchers locally and upload the resulting files manually before executing the SQL build layers.

---

## Repository Structure

```
fi-research/
├── app/                        # Databricks App — React/TypeScript frontend + Express backend
│   ├── client/                 # React frontend (Vite, Tailwind CSS, shadcn/ui)
│   ├── server/                 # Express backend (AppKit SDK, SSE proxy, agent routes)
│   ├── config/queries/         # SQL query files consumed by the app at runtime
│   ├── databricks.yml          # App DAB bundle
│   └── app.yaml                # App runtime configuration (env var bindings)
├── data/                       # Data pipeline
│   ├── config.py               # Single source of truth for catalog/schema/warehouse/dates
│   ├── run_sql.py              # SQL executor with placeholder substitution
│   ├── build_spark.py          # Spark-based build utilities
│   ├── fetch_fred.py           # FRED credit spread + yield fetcher
│   ├── fetch_fomc.py           # FOMC minutes fetcher
│   ├── fetch_edgar.py          # SEC EDGAR filing fetcher (~30 min)
│   ├── gen_synthetic_ba_docs.py # Synthetic forward-looking document generator
│   ├── run_all_checks.sh       # Story-assertion gate runner (105 checks)
│   └── sql/                    # Ordered SQL generators (d0_bootstrap → d10_narrative)
├── notebooks/                  # MLflow AltSig factor sweep notebooks
├── resources/                  # DAB resource definitions
│   ├── uc.yml                  # UC schema, volumes, registered model
│   ├── jobs.yml                # Data-build job + MLflow train/eval job
│   └── model_serving.yml       # AltSig model-serving endpoint
├── databricks.yml              # Root DAB bundle (data + ML layer)
├── setup.sh                    # Idempotent end-to-end setup script
└── teardown.sh                 # Idempotent teardown script
```

---

## Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Governs all 48 Delta tables, two UC Volumes (filings, staging), and the registered AltSig factor model |
| **Delta Lake** | Storage format for all demo tables across bronze/silver/gold layers |
| **Databricks SQL** | SQL Warehouse executes all pipeline queries and serves the app's runtime queries |
| **AI/BI Genie** | Two Genie spaces: one for broad credit signal exploration, one embedded in the AltSig screen |
| **AI/BI Dashboards (Lakeview)** | Consolidated four-screen credit intelligence dashboard |
| **MLflow** | 72-run factor sweep experiment; champion model certified and registered in UC |
| **Model Serving** | Hosts the AltSig factor model endpoint for inference |
| **Mosaic AI Agent Bricks** | Knowledge Assistant over EDGAR/FOMC filings; Multi-Agent Supervisor for breach cascade |
| **Lakebase** | Managed Postgres for app OLTP state (saved experiments, escalation maker-checker log) |
| **Databricks Apps** | Hosts the full-stack React/Express application (AppKit framework) |
| **Databricks Asset Bundles (DABs)** | Packages and deploys the data+ML layer and the app layer |
| **Lakeflow (Jobs)** | Orchestrates the ordered data-build pipeline as a multi-task job |

---

## Step-by-Step Setup

### Step 1: Clone and Install Dependencies

```bash
git clone https://github.com/MikeHarrington15/dais-pm-workflow.git
cd dais-pm-workflow

# Python dependencies (data pipeline + MLflow notebooks)
pip install databricks-sdk requests mlflow==2.19.0

# Node.js dependencies (app)
cd app && npm install && cd ..
```

### Step 2: Configure the Data Pipeline

All pipeline configuration is centralized in `data/config.py`. Every script reads from this file; values can be overridden with environment variables.

| Config key | Environment variable | Description |
|---|---|---|
| `CATALOG` | `FI_CATALOG` | Unity Catalog catalog name |
| `SCHEMA` | `FI_SCHEMA` | Demo schema name |
| `WAREHOUSE_ID` | `FI_WAREHOUSE_ID` | SQL Warehouse ID |
| `PROFILE` | `FI_PROFILE` | Databricks CLI profile name |
| `DEMO_AS_OF` | `FI_DEMO_AS_OF` | Demo "today" anchor date |
| `START_DATE` | `FI_START_DATE` | Historical time-series start date |

Edit `data/config.py` directly, or export environment variables before running any pipeline script:

```bash
export FI_CATALOG={your_catalog}
export FI_SCHEMA={your_schema}
export FI_WAREHOUSE_ID={your_warehouse_id}
export FI_PROFILE={your_cli_profile}
export FI_DEMO_AS_OF="2026-06-03"   # illustrative demo anchor date
export FI_START_DATE="2023-01-01"
```

SQL files use `{{ns}}`, `{{vol}}`, `{{demo_as_of}}`, and `{{start_date}}` placeholders. The SQL executor script substitutes these from config before execution — no manual find-and-replace is needed.

### Step 3: Bootstrap Unity Catalog Resources

Create the demo schema and UC Volumes. This step is idempotent (`IF NOT EXISTS`):

```bash
python3 data/run_sql.py data/sql/d0_bootstrap.sql
```

This creates:
- The demo schema under `{catalog}`
- A `filings` volume for EDGAR/FOMC/synthetic documents
- A `staging` volume for CSV/Parquet handoff files

Alternatively, if deploying the root DAB bundle first (Step 9), the schema and volumes are created by `databricks bundle deploy` via `resources/uc.yml`.

### Step 4: Fetch External Data

Run the four data fetchers in order. Output is written to `data/out/` locally.

```bash
# FRED: IG/HY OAS credit spreads, Treasury yields (~1 min)
python3 data/fetch_fred.py

# FOMC minutes from the Federal Reserve (~2 min)
python3 data/fetch_fomc.py

# SEC EDGAR 8-K and 10-K filings for ~28 issuers (~30 min)
# Uses a declared User-Agent header as required by SEC fair-access policy
python3 data/fetch_edgar.py

# Synthetic forward-looking Boeing documents (no network required)
python3 data/gen_synthetic_ba_docs.py
```

> **Note on EDGAR fetch time:** The EDGAR fetcher respects SEC rate limits and may take up to 30 minutes. Do not interrupt it. If re-running, it is safe to re-execute — existing files are overwritten.

### Step 5: Upload Data to UC Volumes

Upload the locally fetched files into the UC Volumes created in Step 3. Replace `{profile}` with your CLI profile name and `{vol}` with the volume path resolved from your config (e.g. `/Volumes/{catalog}/{schema}/`).

```bash
# CSV metadata files → staging volume
for csv in macro fomc_meta edgar_meta synth_meta; do
  databricks fs cp "data/out/$csv.csv" "dbfs:{vol}/staging/$csv.csv" \
    -p {profile} --overwrite
done

# Document text → filings volume (recursive)
databricks fs cp data/out/fomc  "dbfs:{vol}/filings/fomc"  -p {profile} -r --overwrite
databricks fs cp data/out/edgar "dbfs:{vol}/filings/edgar" -p {profile} -r --overwrite
```

> **Tip:** The `setup.sh` script resolves `{vol}` automatically from `data/config.py` and runs all upload commands for you. See the [automated setup](#automated-setup) note below.

### Step 6: Build the SQL Layers (D1–D10)

Execute the ordered SQL generators. Each layer depends on the previous; do not skip or reorder. The SQL executor script handles placeholder substitution automatically.

```bash
# D1 — Dimensions
python3 data/run_sql.py data/sql/d1_dim_issuer.sql
python3 data/run_sql.py data/sql/d1_dim_bond.sql
python3 data/run_sql.py data/sql/d1_dim_date.sql
python3 data/run_sql.py data/sql/d1_dim_strategy_benchmark.sql

# D2 — Bronze macro and FOMC
python3 data/run_sql.py