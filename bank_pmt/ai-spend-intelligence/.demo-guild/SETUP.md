# AI Spend Intelligence — Setup (Databricks Demo Guild)

AI Spend Intelligence is a **Databricks App** (Flask backend + React frontend) that provides a CFO-grade cockpit for **AI/LLM spend visibility and control** in a banking/payments narrative. It is backed by **governed Unity Catalog tables** seeded with **synthetic-but-plausible finance data**, and it optionally overlays **live telemetry and mix** from **Databricks system tables**. It also integrates with **Genie** via the **Genie Conversation API** for natural-language Q&A over the governed dataset.

This document describes how to set up the demo **from scratch** using the repo’s **Databricks Asset Bundle (DAB)** plus a small amount of **manual provisioning** (Genie space and SQL warehouse), which are explicitly not DAB-managed in this repo.

---

## 1) What gets deployed (Databricks products & use cases)

### Databricks products used
- **Databricks Apps**: Hosts the interactive UI (React) and API (Flask).
- **Databricks Asset Bundles (DAB)**: Deploys the app resource, a UC schema, and setup/teardown jobs.
- **Unity Catalog**: Stores governed demo tables and views (synthetic “medallion-style” tables + live-overlay views).
- **Databricks SQL Warehouse**: Queried by the app backend via the **Statement Execution API**.
- **Genie**: A Genie space is provisioned over the UC tables; the app calls the **Genie Conversation API** (including SSE streaming).
- **System tables** (optional live overlay):
  - `system.ai_gateway.external_model_spend` (provider/model mix)
  - `system.billing.usage` (surface mix via DBUs)
  - `system.serving.endpoint_usage` (telemetry)

### Primary demo use case
**AI spend governance for banking/payments**:
- Treat AI consumption as a real opex line item
- Track **actual vs budget** by LOB and cost center
- Attribute and **charge back** shared cost centers to LOBs
- Understand **provider concentration risk**
- Show **workforce leverage** (headcount vs AI spend) at CFO altitude
- Ask questions in natural language via **Genie**

---

## 2) Prerequisites

### 2.1 Accounts, permissions, and workspace capabilities
You need a Databricks workspace with:
- **Databricks Apps enabled**
- **Unity Catalog enabled**
- Permission to:
  - Deploy Apps (create/update an app resource)
  - Create and drop schemas/tables/views in a target UC catalog
  - Run Jobs
  - Query **system tables** (for live overlay). If you don’t have access, the app still works using synthetic data.

### 2.2 Local tooling
Install:
- **Databricks CLI** with Asset Bundle support
- **Python 3.x**
- **Node.js 18+** (frontend build uses Vite/TypeScript)

Authenticate the CLI using a profile or environment variables. Typical patterns:
- `databricks auth login --profile <profile>`
- Or set `DATABRICKS_HOST` and an auth method supported by your environment.

> Note: This repo’s bundle target does not hardcode a workspace host; it expects the host to come from your CLI profile or `DATABRICKS_HOST`.

---

## 3) Configuration model (variables & environment)

### 3.1 Bundle variables (DAB)
The bundle is parameterized by:
- `app_name` (Databricks App name)
- `warehouse_id` (SQL warehouse used by the app + seed job + Genie space)
- `catalog` (pre-existing UC catalog; **not created** by the bundle)
- `schema` (UC schema **owned by the bundle**)

When running commands, override variables as needed using `--var`:
- `--var="catalog={catalog}"`
- `--var="schema={schema}"`
- `--var="warehouse_id={warehouse_id}"`
- `--var="app_name={app_name}"`

### 3.2 App runtime environment variables
The app reads configuration from environment variables (set in the app runtime spec):
- `USE_MOCK_BACKEND` (`true`/`false`)
- `DATABRICKS_WAREHOUSE_ID`
- `DATABRICKS_CATALOG`
- `DATABRICKS_SCHEMA`
- `GENIE_SPACE_ID`
- `GENIE_USE_APP_IDENTITY` (`true`/`false`)

---

## 4) Step-by-step setup from scratch

### Step 0 — Choose your target UC location and SQL warehouse
Decide:
- `{catalog}`: must already exist
- `{schema}`: will be created/managed by the bundle
- `{warehouse_id}`: must already exist (serverless or classic SQL warehouse)

This repo **does not** create the SQL warehouse.

---

### Step 1 — Build the frontend assets (required before deploy)
The Databricks App serves a pre-built React bundle from Flask static/templates. Build it locally:

```bash
cd app
bash build_frontend.sh
cd ..
```

What this does (repo-grounded behavior):
- Runs `npm install` and `npm run build`
- Copies built assets into the Flask app’s `static/` and `templates/`
- Rewrites asset paths so Flask serves them under `/static/...`

---

### Step 2 — Validate and deploy the Databricks Asset Bundle
From the repo root:

```bash
databricks bundle validate -t dev
databricks bundle deploy   -t dev
```

If you need to override variables:

```bash
databricks bundle deploy -t dev \
  --var="app_name={app_name}" \
  --var="warehouse_id={warehouse_id}" \
  --var="catalog={catalog}" \
  --var="schema={schema}"
```

This deploys (per bundle resources):
- A **Databricks App** resource pointing at the app source
- A **Unity Catalog schema** (in your chosen catalog)
- Two **Jobs**:
  - `setup` job (seeds data)
  - `teardown` job (drops objects created by setup)

---

### Step 3 — Seed the governed demo data (synthetic + live-overlay views)
Run the bundle job:

```bash
databricks bundle run setup -t dev
```

Or run the seeding script directly (illustrative example):

```bash
python app/setup/seed_data.py \
  --warehouse-id={warehouse_id} \
  --catalog={catalog} \
  --schema={schema}
```

#### What data gets created (how it’s sourced/generated)
The seed process is **idempotent** and creates:

**Synthetic typed tables** (generated from an in-repo canonical Python model derived from the wireframe):
- AI spend by entity (LOB + cost center), including budget, MoM growth, frontier share, attribution method
- Group opex by category and month (AI Platform highlighted)
- Group revenue by month
- AI spend trend by month
- Provider mix (frontier vs open-weight tiers)
- Platform surface mix
- Provider concentration risk by initiative
- Cost center allocation shares (chargeback drivers)
- LOB financials (revenue/opex/run-share)
- Headcount by entity (budget/forecast/actual + fully-loaded cost per FTE + derived people cost)

**Live-overlay views** over system tables (used by the real backend to reshape mix + add telemetry):
- Provider mix view (from AI Gateway spend system table)
- Model roster view (models/providers by call volume)
- Surface mix view (from billing usage system table, mapped to surfaces)
- Telemetry view (from serving endpoint usage system table)

**A governed JSON payload table**:
- A “dashboard sections” table with one JSON payload per section, used by the app backend for fast reads.

#### Regenerating synthetic data
To regenerate synthetic data, re-run the setup job or the seed script. The seed script drops and recreates the synthetic tables it manages and rewrites the dashboard payload table.

---

### Step 4 — Provision the Genie space (manual; not DAB-managed)
This repo provisions Genie via a script because DAB does not define a Genie resource type.

Set environment variables (illustrative example):

```bash
export DATABRICKS_CONFIG_PROFILE=<profile>   # optional if you rely on default auth
export DATABRICKS_WAREHOUSE_ID={warehouse_id}
export DATABRICKS_CATALOG={catalog}
export DATABRICKS_SCHEMA={schema}
```

Run the Genie provisioning script:

```bash
python app/setup/genie_space.py
```

This script:
- Finds an existing Genie space by exact title and updates it, or creates it if missing
- Binds the space to the seeded UC tables
- Adds instructions and example question→SQL pairs
- Prints `GENIE_SPACE_ID=<id>`

#### Make the app use the new Genie space
Update the app runtime configuration to use the printed `GENIE_SPACE_ID`.

How you do this depends on your deployment workflow:
- If you manage app env vars via the app runtime spec, set `GENIE_SPACE_ID` accordingly and redeploy the bundle/app.
- If you are iterating locally, set `GENIE_SPACE_ID` in your environment before running Flask.

> The repo includes a default `GENIE_SPACE_ID` value, but you should treat it as environment-specific.

---

## 5) Run the app

### 5.1 Run as a deployed Databricks App
After `bundle deploy`, open the Databricks App in the workspace UI.

The app will:
- Serve the React UI
- Call `GET /api/dashboard` to fetch the full dashboard payload
- Use the **real backend** by default (Unity Catalog + optional live overlay)
- Fall back to a **synthetic mock backend** if UC/system access fails (or if `USE_MOCK_BACKEND=true`)

### 5.2 Local development run (optional)
You can run the Flask app locally.

1) Create a virtual environment and install Python deps:
```bash
cd app
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2) Option A: run Flask using the mock backend (no Databricks auth required):
```bash
USE_MOCK_BACKEND=true python app.py
```

3) Option B: run Flask against Databricks (requires auth + warehouse + UC objects):
Set:
- `DATABRICKS_HOST`
- `DATABRICKS_WAREHOUSE_ID`
- `DATABRICKS_CATALOG`
- `DATABRICKS_SCHEMA`
- `GENIE_SPACE_ID`

Then:
```bash
USE_MOCK_BACKEND=false python app.py
```

4) Frontend dev server (optional):
```bash
cd frontend
npm install
npm run dev
```
The Vite dev server proxies `/api` to the local Flask server.

---

## 6) Verification checklist

### Data & backend
- `GET /api/health` returns `status: ok` and indicates whether the backend is using governed UC or synthetic fallback.
- `GET /api/dashboard` returns a full payload (KPIs, sections, filters, personas).

### Live overlay (optional)
If system table access is available:
- Provider mix and surface mix show as “live” in the payload (the backend marks whether live overlay succeeded).
- Telemetry panel shows recent request counts.

If system table access is not available:
- The app still renders using synthetic mix and synthetic payload.

### Genie
- The in-app assistant drawer streams responses via SSE (`/api/genie/stream`).
- If using user-token execution for Genie, the app may require additional **user authorization scopes** (the backend returns a user-facing message if scopes are missing).

---

## 7) Teardown / reset

### 7.1 Drop demo objects (tables/views/payload) and optionally the schema
Run the bundle teardown job:

```bash
databricks bundle run teardown -t dev
```

Or run the teardown script directly (illustrative example):

```bash
python app/setup/teardown.py \
  --warehouse-id={warehouse_id} \
  --catalog={catalog} \
  --schema={schema} \
  --drop-schema
```

### 7.2 Delete the Genie space (only if you explicitly pass an ID)
The teardown script deletes a Genie space **only** when an explicit ID is provided (safety feature).

```bash
python app/setup/teardown.py --genie-space-id={genie_space_id}
```

### 7.3 Destroy bundle-managed resources (app, jobs, schema)
```bash
databricks bundle destroy -t dev
```

Recommended full teardown order (repo-grounded):
1) Delete Genie space (optional, explicit ID)
2) `databricks bundle destroy`

---

## 8) Notes on what is *not* in this repo
- There is **no DAB resource** for creating a Genie space (handled by script).
- There is **no DAB resource** for creating a SQL warehouse (must exist already).
- This repo does not define additional external data ingestion; synthetic data is generated from the in-repo canonical model and written to UC tables.