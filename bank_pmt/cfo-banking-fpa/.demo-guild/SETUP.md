# CFO Banking FP&A Demo — Setup Guide

## Overview

This demo is a **Databricks App** (FastAPI + React) that showcases a modern FP&A operating model for banking and payments. It demonstrates:

- **Assumption Workspace** — a governed, multi-team ledger of the 40–60 forecast assumptions that drive a credit-card P&L, with lock/unlock workflow, audit trail, and AI-recommended actions
- **Performance vs Forecast** — real-time-style P&L actuals vs plan, a click-to-drill driver bridge, and a six-month sparkline per assumption
- **Channel Performance** — acquisition funnel by channel with rule-engine alerts and AI-generated recommended actions

### Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Databricks Apps** | Hosts the FastAPI + React application |
| **Unity Catalog** | Medallion data store (bronze/silver/gold/metrics/models schemas); governs all tables, views, and registered ML models |
| **Lakeflow Declarative Pipelines (DLT)** | Seven pipelines: one medallion pipeline (bronze→silver→gold), one channel-alert rule engine, and five per-model forecast-refresh pipelines |
| **MLflow** | Experiment tracking, model registration, and versioning for five specialty forecast models and one supervisor agent |
| **Model Serving** | Six endpoints (one per model + supervisor agent); also used for Foundation Model API (FMAPI) calls |
| **Databricks Genie** | Natural-language Q&A over the gold schema; wired into the in-app chat docks in Live UC mode |
| **Serverless SQL Warehouse** | Statement Execution API for all gold-table reads/writes from the app backend |
| **Delta Lake** | Storage format for all bronze, silver, and gold tables |

---

## Prerequisites

### Local tooling

- Python ≥ 3.11
- [`uv`](https://github.com/astral-sh/uv) (Python package/project manager)
- Node.js ≥ 18 (for the React frontend build)
- [`apx`](https://github.com/databricks-solutions/apx) CLI (Databricks App development tool)
- Databricks CLI v0.200+ (`databricks`)

### Workspace requirements

- A Databricks workspace with Unity Catalog enabled
- Permission to **create a catalog** (or an existing catalog you can write to)
- A **Serverless SQL Warehouse** (note its warehouse ID — you will need it throughout)
- Permission to create **Model Serving endpoints** and **Lakeflow pipelines**
- A Databricks App service principal (created automatically by `databricks bundle deploy`)

### Authentication

```bash
databricks auth login \
  --host https://<your-workspace>.cloud.databricks.com \
  --profile <your-databricks-profile>

export DATABRICKS_CONFIG_PROFILE=<your-databricks-profile>
```

---

## Repository Structure (Functional Summary)

```
databricks.yml          # Bundle definition: app, 7 Lakeflow pipelines, setup/teardown scripts
app.yml                 # Databricks App runtime config (env vars, SQL warehouse binding)
pyproject.toml          # Python project (FastAPI backend + optional training deps)
package.json            # React frontend dependencies

infra/fpa_demo/         # Numbered SQL scripts (01–11): catalog → schemas → tables → seed
infra/lakeflow/         # DLT pipeline definitions (medallion + 5 forecast-refresh + alerts)

scripts/
  bootstrap_uc_assets.py   # Runs infra/fpa_demo/*.sql in order against a SQL warehouse
  train_*.py               # Per-model training scripts (NCO, NIM, Acquisition, Spend, Rewards)
  deploy_supervisor_agent.py  # Builds and deploys the multi-agent supervisor
  _panel.py                # Shared synthetic credit-card panel generator (36-month)
  _train_helper.py         # Shared train + register + deploy helper

setup/
  setup.py                 # One-command idempotent full build (UC + models)
  teardown.py              # One-command idempotent full teardown
  _assets.py               # Single inventory of every asset (shared by setup + teardown)

src/fpa_bank_demo/
  backend/                 # FastAPI app, routes, UC backend, FMAPI client, Genie client
  ui/                      # React + TanStack Router frontend
```

---

## Data: How It Is Sourced and Generated

All data in this demo is **fully synthetic** — generated programmatically to represent a realistic credit-card P&L scenario for a large US bank issuer.

### Medallion layout

| Schema | Content |
|---|---|
| **bronze** | Synthetic raw extracts: processor card spend (daily), GL/P&L lines (daily), channel acquisition funnel (weekly), macro rates (daily) |
| **silver** | Conformed views over bronze: typed, trimmed, DQ-validated |
| **gold** | Application-facing curated tables: assumption register, performance vs forecast, forecast KPIs, P&L actuals vs plan, key assumption bridge, channel funnel, channel alerts, waterfall bridge contributions, as-of period anchor, audit log, AI recommendation log |
| **metrics** | Single-source-of-truth metric views: Net Income, Net Revenue, Operating Expenses (derived from gold P&L line items) |
| **models** | UC-registered MLflow models (five forecast models + supervisor agent) |

### Seed data approach

The SQL seed script (the fifth numbered SQL file in `infra/fpa_demo/`) uses `current_date()` and `current_timestamp()` with relative `INTERVAL` offsets so the demo always feels current regardless of when it is run. Period labels (e.g., "May MTD", "FY2026") are fixed scenario labels, not real-time fields.

The seed covers:
- Bronze raw extracts (card spend, GL P&L, channel funnel, macro rates)
- Gold assumption register (14 assumptions across Macro, Treasury, Portfolio, Marketing, Loss categories)
- Gold performance vs forecast (4 tracked metrics)
- Gold forecast output KPIs (10 KPI rows)
- Gold P&L actuals vs plan (11 line items)
- Gold key assumption bridge (4 driver rows)
- Gold channel funnel (5 channels)
- Gold channel alerts (3 seeded alerts)
- Gold waterfall bridge contributions (7 steps: Plan → driver buckets → Actual)
- Gold as-of period anchor (single row)

### ML training data

The five forecast models are trained on a **36-month synthetic credit-card panel** generated by a shared panel generator script. The panel produces a coherent monthly time series across all model features and targets so the models are mutually consistent (e.g., the purchase volume that the spend model predicts matches the input the rewards model expects). Training uses scikit-learn `GradientBoostingRegressor` wrapped in `MultiOutputRegressor`.

Models and their targets:

| Model | Features | Targets |
|---|---|---|
| NCO forecast | Unemployment, GDP, COF, roll rate, balances, active accounts | NCO $, Provision $, Net Income $ |
| NIM forecast | Balances, Fed Funds, COF, asset yield, FTP pool, deposit beta | Interest income $, COF $, NIM % |
| Acquisition forecast | Marketing spend, blended CPA, conversion rate, attrition, unemployment | Active accounts, Balances $ |
| Spend forecast | Active accounts, GDP, DPI, interchange bps, fee yield bps, balances | Purchase volume $, Interchange $, Other fee income $ |
| Rewards forecast | Purchase volume, points accrual cpp, partner true-up rate | Rewards expense $ |

The supervisor agent is a `mlflow.pyfunc.PythonModel` that wraps two sub-agents (VarianceExplainer, RecommendedAction) and routes user intent via a system prompt to `databricks-claude-sonnet-4-5` through FMAPI.

---

## Step-by-Step Setup from Scratch

### Step 1 — Clone and install dependencies

```bash
git clone <repo-url>
cd <repo-directory>

# Install Python dependencies (runtime only — no training deps)
uv sync

# Install Python dependencies including training deps
uv sync --group training

# Install Node dependencies for the frontend
npm install
```

### Step 2 — Authenticate to your workspace

```bash
databricks auth login \
  --host https://<your-workspace>.cloud.databricks.com \
  --profile <your-databricks-profile>

export DATABRICKS_CONFIG_PROFILE=<your-databricks-profile>
```

### Step 3 — Deploy the bundle (App + Lakeflow pipelines)

This creates the Databricks App resource and all seven Lakeflow pipeline resources in your workspace. It does **not** yet push code to the running app compute.

```bash
apx build
databricks bundle deploy -p "$DATABRICKS_CONFIG_PROFILE"
```

> **Note:** `databricks bundle deploy` alone does not update the running app. You must also run `databricks bundle run` (Step 6) to push code to app compute.

### Step 4 — Build the Unity Catalog assets and train models

The one-command idempotent setup script runs the numbered SQL files in order against your SQL warehouse, then trains and deploys all five forecast models and the supervisor agent.

```bash
uv run --group training python setup/setup.py \
  --warehouse-id <your-sql-warehouse-id>
```

**Flags:**

| Flag | Effect |
|---|---|
| `--warehouse-id <id>` | SQL warehouse for DDL. Falls back to `FPA_BANK_DEMO_WAREHOUSE_ID` env var, then first available warehouse. |
| `--skip-models` | UC catalog/tables/seed only — no training dependencies required |
| `--skip-uc` | Models only — assumes the catalog already exists |

Alternatively, to run only the UC bootstrap (no model training):

```bash
uv run python scripts/bootstrap_uc_assets.py <your-sql-warehouse-id>
```

This runs the SQL files in `infra/fpa_demo/` in numeric order (`01_` through `11_`).

### Step 5 — Grant permissions

Edit and run the grants SQL file (the sixth numbered SQL file in `infra/fpa_demo/`) to grant the app service principal write access to the assumption register and audit log tables:

```sql
-- Example — substitute your app service principal identity
GRANT USE CATALOG ON CATALOG {catalog} TO `account users`;
GRANT USE SCHEMA ON SCHEMA {catalog}.gold TO `account users`;
GRANT SELECT ON SCHEMA {catalog}.gold TO `account users`;
GRANT MODIFY ON TABLE {catalog}.gold.assumption_register TO `<app_service_principal>`;
GRANT MODIFY ON TABLE {catalog}.gold.app_interaction_log TO `<app_service_principal>`;
```

### Step 6 — Push the app to compute

```bash
databricks bundle run fpa-bank-demo-app -p "$DATABRICKS_CONFIG_PROFILE"
```

This deploys the built app source to the running Databricks App compute. Without this step, the public app URL may serve an older build.

### Step 7 — Configure app environment variables

In the Databricks App settings UI (or via the bundle), set the following environment variables:

| Variable | Value |
|---|---|
| `FPA_BANK_DEMO_USE_UC` | `true` |
| `FPA_BANK_DEMO_WAREHOUSE_ID` | `<your-sql-warehouse-id>` |
| `FPA_BANK_DEMO_UC_CATALOG` | `{catalog}` (defaults to the demo catalog name) |
| `FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY` | `true` (recommended for demos; set `false` for hard failures) |

These are already set in `app.yml` with the warehouse ID resolved from the bundle variable. Override them in the App settings UI if you need to point to a different warehouse or catalog.

---

## Running the App Locally (Development Mode)

```bash
# Start backend, frontend, and OpenAPI watcher in detached mode
apx dev start

# View logs
apx dev logs

# Stream logs in real-time
apx dev logs -f

# Check server status
apx dev status

# Stop all servers
apx dev stop
```

The app runs with in-memory fixtures by default in development (no UC connection required). To test Live UC mode locally, set the environment variables in a `.env` file at the project root:

```bash
FPA_BANK_DEMO_USE_UC=true
FPA_BANK_DEMO_WAREHOUSE_ID=<your-sql-warehouse-id>
FPA_BANK_DEMO_UC_CATALOG={catalog}
```

---

## Demo/Live Toggle

The app has a **Demo / Live UC** toggle in the top navigation bar. This sends an `X-FPA-Mode` header on every API call:

- **Demo** — backend serves in-memory fixtures and canned AI responses (fast, deterministic, no UC dependency)
- **Live UC** — backend reads from Unity Catalog gold tables via the SQL warehouse, calls FMAPI (`databricks-claude-sonnet-4-5`) for AI insights, and routes Genie chat through the configured Genie space

The toggle state is persisted to `localStorage`.

---

## Regenerating Synthetic Data

The seed data is idempotent — every seed script uses `TRUNCATE TABLE` followed by `INSERT`, so re-running the bootstrap replaces all rows cleanly.

To reseed only the data (without recreating tables):

```bash
uv run python scripts/bootstrap_uc_assets.py <your-sql-warehouse-id>
```

To retrain models (bumps MLflow version, updates endpoint in place):

```bash
# All models + supervisor agent
uv run --group training python setup/setup.py \
  --warehouse-id <your-sql-warehouse-id> \
  --skip-uc

# Individual model (illustrative example: NIM model)
DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> \
  uv run --group training python scripts/train_nim_model.py
```

---

## Running Lakeflow Pipelines

The seven pipelines are deployed by `databricks bundle deploy` and can be triggered manually from the Databricks Pipelines UI or via the CLI:

```bash
# Trigger a pipeline run (illustrative — substitute the pipeline name)
databricks pipelines start --pipeline-name "fpa-bank-medallion-pipeline" \
  -p "$DATABRICKS_CONFIG_PROFILE"
```

Pipeline names (as defined in `databricks.yml`):

| Pipeline | Purpose |
|---|---|
| `fpa-bank-medallion-pipeline` | Bronze → Silver → Gold conformance (streaming DLT) |
| `fpa-bank-channel-alerts-pipeline` | Rule-engine alert detection over channel funnel |
| `fpa-bank-nco-forecast-refresh` | Re-scores NCO/Provision/Net Income model against latest features |
| `fpa-bank-nim-forecast-refresh` | Re-scores NIM/Interest Income/COF model |
| `fpa-bank-acquisition-forecast-refresh` | Re-scores Active Accounts/Balances model |
| `fpa-bank-spend-forecast-refresh` | Re-scores Purchase Volume/Interchange/Fee Income model |
| `fpa-bank-rewards-forecast-refresh` | Re-scores Rewards Expense model |

---

## Teardown

To remove all demo assets cleanly (no orphans):

```bash
# Step 1: Remove UC catalog (cascade), ML models, endpoints, experiments, pipelines
uv run --group training python setup/teardown.py \
  --warehouse-id <your-sql-warehouse-id>

# Step 2: Remove bundle-managed assets (App + pipelines)
databricks bundle destroy -p "$DATABRICKS_CONFIG_PROFILE"
```

Both steps are independently idempotent. Assets already removed are skipped. Use `--keep-pipelines` on `teardown.py` if `bundle destroy` already removed the pipelines.

---

## Bundle Scripts (Alternative Entry Points)

The `databricks.yml` exposes setup and teardown as bundle scripts, resolvable via `databricks bundle run`:

```bash
# Full setup (warehouse resolves from FPA_BANK_DEMO_WAREHOUSE_ID or first available)
databricks bundle run setup -p "$DATABRICKS_CONFIG_PROFILE"

# Override warehouse
databricks bundle run setup -p "$DATABRICKS_CONFIG_PROFILE" -- --warehouse-id <id>

# Full teardown
databricks bundle run teardown -p "$DATABRICKS_CONFIG_PROFILE"
```

---

## Key Runtime Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `FPA_BANK_DEMO_USE_UC` | `false` | Enable Unity Catalog reads/writes |
| `FPA_BANK_DEMO_WAREHOUSE_ID` | _(none)_ | Serverless SQL warehouse ID |
| `FPA_BANK_DEMO_UC_CATALOG` | _(demo catalog name)_ | Target catalog |
| `FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY` | `true` | Fall back to in-memory fixtures if UC fails |
| `FPA_BANK_DEMO_GENIE_SPACE_ID` | _(configured space ID)_ | Genie space for live chat docks |

---

## Audit Trail

Every assumption **create**, **lock**, and **unlock** action appends a row to the audit log table in `{catalog}.gold.app_interaction_log` (JSON `payload` column). Query via the API:

```
GET /api/fpa/interaction_log?limit=200
```

Or query directly in a notebook:

```sql
SELECT * FROM {catalog}.gold.app_interaction_log
ORDER BY occurred_at DESC
LIMIT 100;
```