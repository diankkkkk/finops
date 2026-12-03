# INSTALLATION.md — fi-research-intel (Fixed Income Research Demo)

> **Demo:** Fixed Income Research Intelligence Platform
> **Sub-industry:** WAM / Alternative Investments
> **Use case:** Fixed Income Research — eliminating siloed quant workflows
> **Submitter:** michael.harrington@databricks.com
> **Target workspace:** `fevm-state-street-demo` · `${WORKSPACE_HOST}`
>
> `${WORKSPACE_HOST}` throughout = your deployed workspace URL (e.g. `https://<workspace>.cloud.databricks.com`); the bundle reads it from your CLI profile, not from a committed literal.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Prerequisites](#2-prerequisites)
3. [Repository Setup](#3-repository-setup)
4. [Data Pipeline Setup](#4-data-pipeline-setup)
   - 4.1 [Configuration](#41-configuration)
   - 4.2 [External Data Fetchers](#42-external-data-fetchers)
   - 4.3 [SQL Build Order (D1–D10)](#43-sql-build-order-d1d10)
   - 4.4 [Story-Assertion Gate](#44-story-assertion-gate)
5. [MLflow Artifacts (AltSig Factor Sweep)](#5-mlflow-artifacts-altsig-factor-sweep)
6. [Databricks Asset Bundle (DAB) Deployment](#6-databricks-asset-bundle-dab-deployment)
   - 6.1 [Authenticate the CLI](#61-authenticate-the-cli)
   - 6.2 [Configure Bundle Variables](#62-configure-bundle-variables)
   - 6.3 [Validate the Bundle](#63-validate-the-bundle)
   - 6.4 [Deploy the Bundle](#64-deploy-the-bundle)
   - 6.5 [Run / Start the App](#65-run--start-the-app)
7. [Local Development](#7-local-development)
   - 7.1 [Install Node Dependencies](#71-install-node-dependencies)
   - 7.2 [Environment Variables](#72-environment-variables)
   - 7.3 [Run Dev Server](#73-run-dev-server)
   - 7.4 [Build for Production](#74-build-for-production)
8. [Required Databricks Resources](#8-required-databricks-resources)
9. [Verifying the Deployment](#9-verifying-the-deployment)
10. [Migrating to a New Workspace](#10-migrating-to-a-new-workspace)
11. [Known Limitations and Caveats](#11-known-limitations-and-caveats)

---

## 1. Overview

This demo deploys a full-stack **Databricks App** (`fi-research-intel`) built with [AppKit](https://databricks.github.io/appkit/). It surfaces four fixed-income use-case screens backed by 48 Delta tables, two AI agent endpoints, a Genie space, an MLflow experiment, and a Lakebase (Postgres) instance:

| Screen | Route | Status |
|---|---|---|
| Research Accelerator | `/research` | Live |
| Strategy Sentinel | `/sentinel` | Live |
| Alternative Signal Engine | `/altsig` | Live |
| Portfolio Construction Agent | `/construction` | Live |

The narrative arc follows a **Boeing fallen-angel credit event** (door-plug 2024 → CreditWatch 2025 → IG→HY downgrade on `DEMO_AS_OF` 2026-06-03) with MSFT as a stable control.

The app source lives entirely under `app/`. The data pipeline lives under `data/`. These are independent steps — complete the data pipeline first, then deploy the app.

---

## 2. Prerequisites

### Local machine

| Tool | Version | Notes |
|---|---|---|
| **Git** | any recent | to clone the repo |
| **Python** | 3.9+ | for data pipeline scripts |
| **Node.js** | **v22+** | required by AppKit; check with `node --version` |
| **npm** | bundled with Node 22 | check with `npm --version` |
| **Databricks CLI** | v0.200+ (DABs-capable) | install: `pip install databricks-cli` or via [official docs](https://docs.databricks.com/dev-tools/cli/install.html) |

### Python packages (data pipeline only)

```bash
pip install databricks-sdk requests
```

The fetcher scripts (`fetch_fred.py`, `fetch_fomc.py`, `fetch_edgar.py`, `gen_synthetic_ba_docs.py`) and `run_sql.py` use the Databricks SDK and standard library only. No additional `requirements.txt` is present in the repo; install the SDK manually as shown above.

### Databricks workspace

You need access to a Databricks workspace with:

- **Unity Catalog** enabled
- A **SQL Warehouse** (Serverless or Pro) — the demo uses warehouse ID `747ac11320499d14` on the target workspace
- Permissions to **create schemas, volumes, and tables** in Unity Catalog
- Permissions to **create and deploy Databricks Apps**
- Permissions to **create Genie spaces** and **Model Serving endpoints** (for the agent layer — see [ASSETS.md](ASSETS.md) for pre-built IDs on the target workspace)
- A **Lakebase (Postgres) project** — the demo uses `stt-demo-lakebase-prj/production`

> **Note:** The agent endpoints (Knowledge Assistant `ka-7b4bb194-endpoint`, MAS supervisor `mas-188bcafe-endpoint`), the Genie space (`01f15fb7655a1699b6e2350fdb5f4f07`), and the consolidated dashboard (`01f15fbda78819d9a3b72b809bd1803f`) are **pre-built assets on the target workspace** (`fevm-state-street-demo`). They are not created by the DAB deploy command. If you are deploying to a **new workspace**, you must recreate these assets manually — see [Section 10](#10-migrating-to-a-new-workspace).

---

## 3. Repository Setup

```bash
git clone https://github.com/MikeHarrington15/dais-pm-workflow.git
cd dais-pm-workflow
```

The repo root contains:

```
app/          # Databricks App (AppKit, React/TypeScript frontend + Express backend)
data/         # Data pipeline (Python scripts + SQL generators)
notebooks/    # MLflow AltSig factor sweep notebooks
plans/        # Architecture and build plans (reference only)
ASSETS.md     # Live asset registry with IDs and links
NEXT_STEPS.md # Handoff notes
```

---

## 4. Data Pipeline Setup

All 48 Delta tables live in a single schema. The default namespace is `state_street_demo_catalog.fi_demo`. Every script is idempotent (`CREATE OR REPLACE` / `IF NOT EXISTS`) and safe to re-run.

### 4.1 Configuration

The single source of truth for the data pipeline is `data/config.py`. It reads the following environment variables (with fallback defaults matching the target workspace):

| Env var | Purpose | Default in config.py |
|---|---|---|
| `FI_CATALOG` | Unity Catalog catalog name | `state_street_demo_catalog` |
| `FI_SCHEMA` | Schema name | `fi_demo` |
| `FI_WAREHOUSE_ID` | SQL Warehouse ID | `747ac11320499d14` |
| `FI_PROFILE` | Databricks CLI profile | `state-street-demo` |
| `FI_DEMO_AS_OF` | "Today" anchor date for the demo | `2026-06-03` |
| `FI_START_DATE` | Historical start date | set in config.py |

To target a different workspace or schema, export overrides before running any script:

```bash
export FI_CATALOG=my_catalog
export FI_SCHEMA=my_schema
export FI_WAREHOUSE_ID=abc123def456
export FI_PROFILE=my-profile
```

SQL files use placeholders (`{{ns}}`, `{{vol}}`, `{{demo_as_of}}`, `{{start_date}}`) that `data/run_sql.py` substitutes from config before execution.

### 4.2 External Data Fetchers

These four scripts fetch real external data and write it to Unity Catalog volumes before the SQL generators can load it. Run them **before** the SQL build steps.

> **Important:** `fetch_edgar.py` takes approximately 30 minutes and uses `curl` with a declared User-Agent to pull real SEC EDGAR filings for 28 issuers.

```bash
# D2 — FRED macro data (credit spreads, Treasury yields)
python3 data/fetch_fred.py

# D2 — FOMC minutes
python3 data/fetch_fomc.py

# D4 — SEC EDGAR filings (8-K, 10-K) — ~30 min
python3 data/fetch_edgar.py

# D4 — Synthetic Boeing forward documents
python3 data/gen_synthetic_ba_docs.py
```

All fetchers write to the `fi_demo.filings` UC volume (`/Volumes/state_street_demo_catalog/fi_demo/filings`) and the `fi_demo.staging` volume. The volume paths are read from `data/config.py`.

### 4.3 SQL Build Order (D1–D10)

Run the SQL generators in strict phase order. Each phase depends on the previous one. Use `data/run_sql.py` to execute a file:

```bash
python3 data/run_sql.py <path/to/file.sql>
```

You can also run an inline expression:

```bash
python3 data/run_sql.py -e "SELECT * FROM {{ns}}.dim_issuer LIMIT 5"
```

**Phase D1 — Dimensions**

```bash
python3 data/run_sql.py data/sql/d1_dim_issuer.sql
python3 data/run_sql.py data/sql/d1_dim_bond.sql
python3 data/run_sql.py data/sql/d1_dim_date.sql
python3 data/run_sql.py data/sql/d1_dim_strategy_benchmark.sql
```

Verify D1:

```bash
python3 data/run_sql.py data/sql/d1_story_checks.sql
```

**Phase D2 — Market & Macro**

```bash
python3 data/run_sql.py data/sql/d2_bronze_macro_daily.sql
python3 data/run_sql.py data/sql/d2_bronze_fomc.sql
```

Verify D2:

```bash
python3 data/run_sql.py data/sql/d2_story_checks.sql
```

**Phase D3 — Pricing, Risk, and Rating Arcs**

```bash
python3 data/run_sql.py data/sql/d3_silver_issuer_spread_daily.sql
python3 data/run_sql.py data/sql/d3_bronze_fundamentals_quarterly.sql
python3 data/run_sql.py data/sql/d3_rating_actions_case_studies.sql
python3 data/run_sql.py data/sql/d3_supporting.sql
```

Verify D3:

```bash
python3 data/run_sql.py data/sql/d3_story_checks.sql
```

**Phase D4 — Documents**

```bash
python3 data/run_sql.py data/sql/d4_bronze_documents.sql
```

Verify D4:

```bash
python3 data/run_sql.py data/sql/d4_story_checks.sql
```

**Phase D5 — NLP Signals**

```bash
python3 data/run_sql.py data/sql/d5_extracted_sentiment.sql
python3 data/run_sql.py data/sql/d5_events_agreement_features.sql
```

Verify D5:

```bash
python3 data/run_sql.py data/sql/d5_story_checks.sql
```

**Phase D6 — Factor Model and Watchlist Backtest**

```bash
python3 data/run_sql.py data/sql/d6_factor_model.sql
python3 data/run_sql.py data/sql/d6_watchlist_backtest.sql
```

Verify D6:

```bash
python3 data/run_sql.py data/sql/d6_story_checks.sql
```

**Phase D7 — MLflow Experiment Tables**

```bash
python3 data/run_sql.py data/sql/d7_experiments.sql
```

Verify D7:

```bash
python3 data/run_sql.py data/sql/d7_story_checks.sql
```

**Phase D8 — Strategy Book and Breach Detection**

```bash
python3 data/run_sql.py data/sql/d8_strategy_book.sql
python3 data/run_sql.py data/sql/d8_metrics_drift.sql
```

Verify D8:

```bash
python3 data/run_sql.py data/sql/d8_story_checks.sql
```

**Phase D9 — Optimizer**

```bash
python3 data/run_sql.py data/sql/d9_inputs.sql
python3 data/run_sql.py data/sql/d9_optimizer.sql
```

Verify D9:

```bash
python3 data/run_sql.py data/sql/d9_story_checks.sql
```

**Phase D10 — Narrative and Alerts**

```bash
python3 data/run_sql.py data/sql/d10_narrative.sql
python3 data/run_sql.py data/sql/d10_alerts_citations.sql
```

Verify D10:

```bash
python3 data/run_sql.py data/sql/d10_story_checks.sql
```

### 4.4 Story-Assertion Gate

After all phases complete, run the full assertion suite. All 105 checks must be green before the app will tell a coherent story:

```bash
bash data/run_all_checks.sh
```