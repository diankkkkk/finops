# Buy-Side CFO Demo Hub — Setup Guide

## Overview

The **Buy-Side CFO Demo Hub** is a **Databricks App** that serves as a unified launcher for three interconnected buy-side Office-of-the-CFO demos targeting the wealth and alternative investments sub-industry (`wam_altinv`). Rather than presenting a single point solution, the hub frames the full CFO narrative — Fund Operations, LP/Investor Reporting, and FP&A — as one governed platform story.

The hub is architecturally thin: a React 18 + Vite + Tailwind frontend, a FastAPI backend, and a single **Unity Catalog** table (`demo_registry`) that drives all three module cards. Adding or retiring a demo is a row change in that table, not a code change.

**Databricks products demonstrated:**
- Unity Catalog (governed registry table; deep-link inspection)
- Delta Lake (underlying storage for the registry)
- Databricks Apps (deployment and serving)
- Databricks Asset Bundles (infrastructure-as-code deployment)
- Serverless SQL Warehouse (query path for the registry)
- AI/BI, Genie, Lakeflow, Delta Sharing, Model Serving (showcased via the linked member demos)

---

## Architecture Summary

```
Browser
  └─► Databricks App (FastAPI + React SPA)
        ├─ GET /api/demos        ──► Unity Catalog demo_registry table
        ├─ GET /api/workspace-links  ──► deep-links into UC schema + SQL editor
        └─ GET /api/me           ──► signed-in user (from Apps identity headers)

Each module card ──► opens the member demo's live Databricks App in a new tab
```

The three member demos (Fund Operations, LP/Investor Reporting, FP&A) are **independent apps** — the hub links to them; it does not embed or merge them.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| **Databricks CLI** (v0.200+) | Authenticated to the target workspace |
| **Python 3.10+** | For setup/teardown scripts and SQL runner |
| **Node 18+ / npm** | For the React frontend build |
| **Serverless SQL Warehouse** | Must exist in the target workspace; you will need its ID |
| **Unity Catalog enabled** | Target catalog must exist (or you must have `CREATE CATALOG` privilege) |
| **Databricks Apps enabled** | The target workspace must have Databricks Apps available |
| **`CREATE SCHEMA` privilege** | On the target catalog |

### Authenticate the Databricks CLI

```bash
databricks auth login --host https://<your-workspace-host> --profile <profile>
databricks auth status --profile <profile>   # verify
```

---

## Step 1 — Clone the Repository

```bash
git clone <repo-url>
cd buy-side-cfo-hub
```

---

## Step 2 — Install Python Dependencies (for setup scripts)

The setup and teardown scripts use the Databricks SDK and SQL connector directly. Install them into a local virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install databricks-sdk databricks-sql-connector
```

> The app's own runtime dependencies (`app/requirements.txt`) are installed automatically by the Databricks Apps platform at deploy time — you do not need to install them locally unless running the backend locally.

---

## Step 3 — Gather Required Values

Before running setup, collect:

| Value | How to find it |
|---|---|
| `<profile>` | The Databricks CLI profile name you authenticated in Step 0 |
| `<warehouse_id>` | From your workspace: **SQL** → **SQL Warehouses** → select a serverless warehouse → copy the ID from the URL or connection details |
| `<workspace_id>` | The numeric Databricks Apps workspace ID — appears in the deployed app URL pattern `https://<app-name>-<workspace_id>.aws.databricksapps.com`; find it in **Settings → Workspace** or from an existing app URL in the workspace |
| `<catalog>` | The Unity Catalog catalog to use (illustrative default: `wam_altinv`) |
| `<schema>` | The schema to create within that catalog (illustrative default: `buy_side_cfo_hub`) |
| `<app_name>` | The Databricks App name to register (illustrative default: `buy-side-cfo-hub`) |

---

## Step 4 — One-Command Setup (Recommended)

The setup script is **idempotent** — safe to re-run. It performs all three steps below in sequence:

```bash
python3 setup/setup.py \
  --profile <profile> \
  --warehouse-id <warehouse_id> \
  --workspace-id <workspace_id> \
  --catalog {catalog} \
  --schema {schema} \
  --app-name <app_name>
```

**What it does (in order):**

1. **Creates the Unity Catalog schema** (`CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}`)
2. **Creates and populates the `demo_registry` table** (`CREATE OR REPLACE TABLE` + `INSERT`) — this is the governed data source that drives the hub's module cards
3. **Builds the React frontend** (`npm install && npm run build` — output goes to `app/frontend/static/`)
4. **Deploys the Databricks App** via Asset Bundle (`databricks bundle deploy`)
5. **Starts the app** (`databricks bundle run hub_app`)

### Optional flags

| Flag | Effect |
|---|---|
| `--skip-catalog` | Skip schema creation (use if the schema already exists) |
| `--skip-app` | Only (re)create the registry table; skip frontend build and bundle deploy |

---

## Step 5 — Manual Setup (Alternative / Step-by-Step)

If you prefer to run each phase individually:

### 5a — Create the Unity Catalog schema

```bash
python3 src/run_sql.py sql/00_schema.sql \
  --profile <profile> \
  --warehouse <warehouse_id> \
  --catalog {catalog} \
  --schema {schema}
```

### 5b — Create and populate the demo registry table

```bash
python3 src/run_sql.py sql/01_demo_registry.sql \
  --profile <profile> \
  --warehouse <warehouse_id> \
  --catalog {catalog} \
  --schema {schema} \
  --workspace-id <workspace_id>
```

The SQL runner substitutes `{{CATALOG}}`, `{{SCHEMA}}`, and `{{WORKSPACE_ID}}` placeholders in the SQL files before execution. The registry table stores: card order, demo slug, title, persona, tagline, description, live app URL, status (`live` / `coming_soon`), and a comma-separated list of Databricks products each demo showcases.

### 5c — Build the frontend

```bash
cd app/frontend
npm install
npm run build    # outputs to app/frontend/static/
cd ../..
```

> **Important:** The build output directory is `static/` (not the Vite default `dist/`). This is intentional — the Databricks Apps SDK upload mechanism excludes `dist/` directories. Do not change the output directory.

### 5d — Deploy via Databricks Asset Bundle

```bash
databricks bundle deploy -t dev -p <profile> \
  --var="catalog={catalog}" \
  --var="schema={schema}" \
  --var="warehouse_id=<warehouse_id>" \
  --var="app_name=<app_name>"
```

### 5e — Start the app

```bash
databricks bundle run hub_app -t dev -p <profile> \
  --var="catalog={catalog}" \
  --var="schema={schema}" \
  --var="warehouse_id=<warehouse_id>" \
  --var="app_name=<app_name>"
```

---

## Step 6 — Verify Deployment

```bash
databricks apps list --profile <profile>
```

The app URL follows the pattern:
```
https://<app_name>-<workspace_id>.aws.databricksapps.com
```

You can also verify the health endpoint once the app is running:
```
GET /api/health
```
Returns the catalog, schema, and whether the app is running in deployed mode.

---

## Data: The Demo Registry Table

### What it is

The hub's only data asset is a single Unity Catalog table (`demo_registry`) in `{catalog}.{schema}`. It is the **source of truth** for all module cards — no card content is hardcoded in the application layer.

### Schema

| Column | Type | Purpose |
|---|---|---|
| `card_no` | INT | Display order |
| `slug` | STRING | Demo identifier (matches the member demo's app name) |
| `title` | STRING | Card heading |
| `persona` | STRING | Primary audience / role |
| `tagline` | STRING | One-line hook |
| `description` | STRING | Card body copy |
| `app_url` | STRING | Live Databricks App URL for the member demo |
| `status` | STRING | `live` or `coming_soon` |
| `powered_by` | STRING | Comma-separated Databricks products |

### Seeded content

The SQL script seeds three rows (one per CFO module):

1. **Fund Operations** — NAV calculation, reconciliation, performance attribution; powered by Unity Catalog, Delta Lake, Lakeflow, AI/BI
2. **LP / Investor Reporting** — governed multi-agent LP investor letters; powered by Delta Sharing, Unity Catalog, Agent Bricks, Genie
3. **FP&A & Forecasting** — expense management, unit economics, forecasting; powered by AI/BI, Genie, Delta Lake, Model Serving

### Regenerating / updating the registry

To update card content or add/retire a demo, edit `sql/01_demo_registry.sql` and re-run:

```bash
python3 src/run_sql.py sql/01_demo_registry.sql \
  --profile <profile> \
  --warehouse <warehouse_id> \
  --catalog {catalog} \
  --schema {schema} \
  --workspace-id <workspace_id>
```

Because the SQL uses `CREATE OR REPLACE TABLE` followed by `INSERT`, this is fully idempotent — re-running replaces the table and re-seeds it cleanly.

To update a single row without replacing the table, connect to the SQL warehouse directly (e.g., via the Databricks SQL editor) and issue a standard `UPDATE` or `INSERT` against `{catalog}.{schema}.demo_registry`.

### Fallback behavior

The backend includes a hardcoded fallback registry. If the Unity Catalog table is unreachable (e.g., warehouse cold start, first boot before setup completes), the app renders cards from the fallback rather than showing a blank page. The `/api/demos` response includes a `source` field (`"registry"` or `"fallback"`) indicating which path was used. The table is always the authoritative source of truth.

---

## Running the App Locally (Development)

### Backend

```bash
# From the repo root, with the virtual environment active:
pip install -r app/requirements.txt

export DATABRICKS_CONFIG_PROFILE=<profile>
export HUB_CATALOG={catalog}
export HUB_SCHEMA={schema}
export HUB_WAREHOUSE_ID=<warehouse_id>

uvicorn app.backend.app:app --reload --port 8000
```

### Frontend (separate terminal)

```bash
cd app/frontend
npm install
npm run dev    # Vite dev server on :5173, proxies /api → :8000
```

Open `http://localhost:5173`. The Vite dev server proxies all `/api` requests to the local FastAPI backend, so the full stack runs locally against your real Unity Catalog data.

---

## Bundle Variables Reference

All configurable values are passed as bundle variables — nothing is hardcoded in `databricks.yml`:

| Variable | Description | Default |
|---|---|---|
| `catalog` | Unity Catalog catalog name | *(illustrative example)* |
| `schema` | Schema within the catalog | *(illustrative example)* |
| `warehouse_id` | Serverless SQL Warehouse ID | *(required, no default)* |
| `app_name` | Databricks App registration name | *(illustrative example)* |

The workspace host is **never** baked into the bundle — it is always taken from the CLI profile (`-p <profile>`), making the bundle portable across workspaces.

---

## Teardown

To remove all resources with no orphans:

```bash
python3 setup/teardown.py \
  --profile <profile> \
  --warehouse-id <warehouse_id> \
  --catalog {catalog} \
  --schema {schema} \
  --app-name <app_name> \
  --yes
```

**What it removes:**
1. The Databricks App and all bundle resources (`databricks bundle destroy`)
2. The Unity Catalog schema and all objects within it (`DROP SCHEMA … CASCADE`)

**Optional flag:**
- `--drop-catalog` — also drops the catalog itself. Use only if the catalog is dedicated to this demo and contains nothing else.

The teardown is idempotent. A full `setup → teardown → setup` cycle leaves the workspace in a clean, working state.

---

## Enablement Assets

| Asset | Location | Description |
|---|---|---|
| Pitch deck | `enablement/PITCH_DECK.md` | Slide-by-slide narrative for a customer presentation |
| Demo script | `enablement/DEMO_SCRIPT.md` | ~2-minute talk track for the hub; hands off to member demo scripts |
| Demo video | `enablement/README.md` | Paste the recording URL here once available |

### Demo flow (summary)

1. Land on the hub — three module cards with "POWERED BY" product chips
2. Walk the through-line: Fund Operations produces the numbers → LP Reporting delivers them → FP&A plans on them — same governed data, no reconciliation gap
3. Click **Launch demo →** on the relevant card → member demo opens in a new tab
4. Optional (technical audience): footer → "Built on Databricks — inspect the assets" → opens the governed registry schema in Unity Catalog Explorer

---

## Troubleshooting

| Symptom | Likely cause | Resolution |
|---|---|---|
| Cards show fallback content | Warehouse not started or registry table not yet created | Run the registry SQL step; check warehouse is running |
| `npm run build` output not found by backend | Build ran but output went to `dist/` | Ensure `vite.config.js` `outDir` is `static`; re-run `npm run build` |
| Bundle deploy fails with "no warehouse" | `warehouse_id` variable not set | Pass `--var="warehouse_id=<id>"` explicitly |
| App URL not resolving | App not yet started | Run `databricks bundle run hub_app …` or check app status with `databricks apps list` |
| `DATABRICKS_HOST` not set locally | Running backend outside of a deployed app | Set `DATABRICKS_CONFIG_PROFILE` env var or ensure CLI profile is configured |