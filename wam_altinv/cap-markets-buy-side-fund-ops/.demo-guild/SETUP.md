# Fund Operations Hub — Capital Markets Buy-Side (WAM / Alt Inv)

> **Demo:** `cap-markets-buy-side-fund-ops`
> **Submitter:** ralph.laite@databricks.com
> **Fictional firm:** Summit Harbor Capital (~$85B AUM, 12 funds — illustrative example)

---

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture & Databricks Products](#2-architecture--databricks-products)
3. [Prerequisites](#3-prerequisites)
4. [Data Model & Synthetic Data Generation](#4-data-model--synthetic-data-generation)
5. [Step-by-Step Setup](#5-step-by-step-setup)
6. [Running the Application](#6-running-the-application)
7. [Scheduled Data Refresh (Optional)](#7-scheduled-data-refresh-optional)
8. [Teardown](#8-teardown)
9. [Re-deploying After Changes](#9-re-deploying-after-changes)
10. [Demo Scenes & Talk Track](#10-demo-scenes--talk-track)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. Overview

The **Fund Operations Hub** is a full-stack **Databricks App** that demonstrates how a buy-side alternative asset manager can replace a fragmented reconciliation function — custodian feeds, middle-office systems, and Excel — with a governed, real-time integrity layer on the Databricks Data Intelligence Platform.

### Four Demo Scenes

| Scene | Tab | What it shows |
|-------|-----|---------------|
| **1 — Fund Operations Dashboard** | Morning View | Real-time NAV by fund, daily change, break counts, reconciliation status; click any fund row to trace every NAV component to its source system and compare against the custodian's independent NAV |
| **2 — AI Break Detection & Resolution** | Break Queue | Auto-classified break queue with AI-proposed resolutions, one-click approval, straight-through auto-resolution, and a full audit trail |
| **3 — Performance Attribution** | Performance | Allocation / selection / interaction decomposition vs benchmark, sector and security-level drill-down, AI narrative, and Genie launch — all on the same governed dataset as NAV |
| **4 — Audit-Ready NAV Pack** | Audit Pack | Month-end packs with data-lineage summary, break-resolution log, four-eyes approval, and governed distribution to the fund administrator, auditor data room, and board |

Additional capabilities include: **NAV Calculation** (point-in-time reconstruction), **LP Reports** (AI quarterly investor letter, editable in-app, downloadable as PDF), **Analytics** (native AI/BI charts with Genie and Lakeview link-outs), **Unity Catalog browser**, and **Data Lineage** (interactive source → Delta → view → NAV DAG).

---

## 2. Architecture & Databricks Products

```
┌─────────────────────────────────────────────────────────────────┐
│                    Databricks Workspace                         │
│                                                                 │
│  ┌──────────────┐   ┌──────────────┐   ┌────────────────────┐  │
│  │  Delta Lake  │   │   Lakebase   │   │  Foundation Model  │  │
│  │  (Unity Cat) │──▶│ (PostgreSQL) │   │       API          │  │
│  └──────────────┘   └──────────────┘   └────────────────────┘  │
│         ▲                  ▲                    ▲               │
│         │                  │                    │               │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Databricks App (FastAPI + React)            │   │
│  │  Backend: fund_ops / breaks / attribution / nav_pack /   │   │
│  │           analytics / catalog / lp / ai / genie routes   │   │
│  │  Frontend: React 18 + TypeScript + Tailwind + Recharts   │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                 │
│  ┌──────────────┐   ┌──────────────┐   ┌────────────────────┐  │
│  │  Lakeflow    │   │  AI/BI       │   │   Genie Space      │  │
│  │  (ingest)    │   │  Dashboard   │   │  (NL analytics)    │  │
│  └──────────────┘   └──────────────┘   └────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

| Layer | Databricks Product / Technology |
|-------|--------------------------------|
| **Data storage** | Delta Lake tables in Unity Catalog |
| **Data governance** | Unity Catalog (lineage, access control, catalog browser) |
| **Primary query engine** | Lakebase (PostgreSQL-compatible managed database) |
| **Fallback query engine** | SQL Warehouse (Statement Execution API) |
| **AI / LLM** | Databricks Foundation Model API — Claude, GPT, Gemini, Llama, Qwen (selectable per request) |
| **Natural-language analytics** | Genie Space (Conversation API) |
| **BI dashboard** | Lakeview (AI/BI Dashboard, embedded + link-out) |
| **App hosting** | Databricks Apps |
| **Infrastructure-as-code** | Databricks Asset Bundles (DABs) |
| **Data ingestion framing** | Lakeflow (referenced in UI; ingest pipeline framing) |
| **Frontend** | React 18 + TypeScript + Tailwind CSS + Recharts + `@xyflow/react` |
| **Backend** | FastAPI (Python 3.9), asyncpg, aiohttp, databricks-sdk |

---

## 3. Prerequisites

### Databricks Workspace

- **FEVM (serverless) workspace** strongly recommended — requires Apps, Lakebase, and Unity Catalog
- The workspace service principal must have permission to create schemas, Lakebase instances, Databricks Apps, and Jobs

### Local Tooling

| Tool | Version | Install |
|------|---------|---------|
| Databricks CLI | **0.259+** | `brew install databricks` or the official install script |
| Python | 3.9+ | System or `pyenv` |
| Node.js | 18+ | `brew install node` or `nvm` |
| npm | bundled with Node | — |

### Python Dependencies (local)

```bash
pip install "databricks-sdk>=0.36.0" asyncpg
```

> **Note:** `databricks-sdk>=0.36.0` is required for the dashboard embedding flow. Earlier versions will cause the embed-token step to fail.

### Authenticate the CLI

```bash
databricks auth login --host <workspace-url> --profile <profile-name>
```

Verify:

```bash
databricks auth env --profile <profile-name>
```

### Gather Required Values

```bash
# List available catalogs (FEVM workspaces typically use <workspace-name-underscored>_catalog)
databricks catalogs list --profile <profile-name>

# Find a SQL Warehouse ID
databricks api get /api/2.0/sql/warehouses --profile <profile-name>
# Copy the "id" field from the first (or preferred) warehouse entry
```

---

## 4. Data Model & Synthetic Data Generation

### How Data Is Generated

All demo data is **fully synthetic**, generated by a self-contained PySpark notebook (the data-generation script). The generator is:

- **Seeded and idempotent** — re-running produces the same logical dataset
- **Rolling-window anchored** — defaults to the last completed business day; set the `LATEST_DATE` environment variable (`YYYY-MM-DD`) for a fixed/reproducible window
- **Bottom-up** — reference tables are created first, then facts that reference them

### Tables Created (14 tables + 5 views)

**Reference / dimension tables**

| Table | Description |
|-------|-------------|
| `funds` | Fund master — strategy, custodian, accounting system, portfolio manager, AUM |
| `custodians` | Global custodians (e.g., State Street, BNY Mellon, Northern Trust, Citco — illustrative) |
| `accounting_systems` | Fund accounting systems (e.g., Geneva, SimCorp, Charles River — illustrative) |
| `pricing_sources` | Market-data and evaluated pricing sources (e.g., Bloomberg, ICE, Markit — illustrative) |
| `benchmarks` | Performance benchmarks (e.g., MSCI World, S&P 500, HFRI — illustrative) |
| `securities` | Security master — ticker, asset class, sector, pricing source |

**NAV & positions (Scene 1)**

| Table | Description |
|-------|-------------|
| `nav_daily` | Daily NAV per fund — internal vs custodian, diff bps, recon status |
| `nav_components` | NAV decomposed into governed inputs, each tagged to its source system |
| `positions` | Holdings snapshot — internal vs custodian valuation per security |

**Reconciliation (Scene 2)**

| Table | Description |
|-------|-------------|
| `recon_breaks` | Reconciliation exceptions — type, severity, AI classification (`predicted_type`, `confidence`), status, audit trail |

**Attribution (Scene 3)**

| Table | Description |
|-------|-------------|
| `performance_attribution` | Monthly return decomposition by fund & sector (allocation / selection / interaction effects) |
| `security_attribution` | Security-level selection effect within each sector |
| `fund_returns` | Monthly portfolio vs benchmark returns and active return |

**Audit pack (Scene 4)**

| Table | Description |
|-------|-------------|
| `nav_pack` | Month-end NAV packs — final NAV, approval status, distribution targets |
| `nav_pack_approvals` | Four-eyes approval records per NAV pack |

**LP Reports**

| Table | Description |
|-------|-------------|
| `lp_investors` | Investor master |
| `lp_commitments` | Per-fund × LP capital accounts |

**Governed views (created alongside tables)**

| View | Description |
|------|-------------|
| `vw_fund_ops_summary` | Latest NAV by fund + open/resolved break counts + recon status |
| `vw_break_queue` | Reconciliation breaks enriched with fund & custodian names |
| `vw_nav_lineage` | NAV components joined to their resolved source-system names |
| `vw_attribution_summary` | Attribution aggregated by fund / strategy / PM / period |
| `vw_nav_trend` | Daily internal vs custodian NAV series per fund |
| `vw_lp_positions` | LP capital accounts joined to fund and investor master |

### Regenerating Data

To regenerate data (e.g., after changing the data model):

```bash
# Re-deploy the bundle first (uploads the latest notebook version)
databricks bundle deploy -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name={lakebase-instance-name}"

# Then run the generation job
databricks bundle run generate_data -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name={lakebase-instance-name}"
```

To anchor to a specific date (for reproducibility):

```bash
# Set LATEST_DATE in the job's environment before running, or pass as a notebook parameter
# The generator reads LATEST_DATE=YYYY-MM-DD if set; otherwise uses the last business day
```

---

## 5. Step-by-Step Setup

### Option A — One-Command Setup (Recommended)

The orchestration script runs all four steps below in sequence. It is idempotent and safe to re-run.

```bash
python3 scripts/setup.py \
  --profile <profile-name> \
  --catalog {catalog} \
  --warehouse-id {warehouse_id} \
  --lakebase-instance fund-ops-<your-initials>
```

> **Lakebase instance name must be unique across the entire Databricks account.** Use a suffix like your initials or a date (e.g., `fund-ops-rl` or `fund-ops-20260720` — illustrative examples).

---

### Option B — Manual Four-Step Setup

All commands run from the **repository root**.

#### Step 1 — Build the Frontend

```bash
cd app/frontend && npm install && npm run build && cd ../..
```

This compiles the React/TypeScript application into `app/frontend/dist/`. The `dist/` directory is gitignored and must be built before deployment.

#### Step 2 — Deploy Infrastructure (DABs)

```bash
databricks bundle deploy -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name=fund-ops-<your-initials>"
```

**What this creates:**

- Unity Catalog schema (`{catalog}.{schema}`) with a comment describing the demo
- Lakebase instance (named by `lakebase_instance_name`) — account-level unique
- Data-generation job (`Fund Ops Data Generation`) — two-task pipeline (gen → sync), ships **PAUSED**
- Databricks App (`fund-ops-portal` by default, or the value of `app_name`)

**Bundle variables:**

| Variable | Description | Default |
|----------|-------------|---------|
| `catalog_name` | Unity Catalog catalog | `fund_ops_demo_catalog` |
| `schema_name` | Schema for demo data | `fund_ops_demo` |
| `warehouse_id` | SQL Warehouse ID | *(required)* |
| `app_name` | Databricks App name | `fund-ops-portal` |
| `lakebase_instance_name` | Lakebase instance name (account-unique) | *(required)* |
| `lakebase_database` | PostgreSQL database name inside the instance | `fund_ops_app` |

> **Important:** The Lakebase instance is intentionally **not** declared as a DABs resource. The post-deploy script creates or reuses the instance and provisions a dedicated database inside it. This allows the demo to work in workspaces that have already reached the Lakebase instance quota.

#### Step 3 — Generate Synthetic Data

```bash
databricks bundle run generate_data -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name=fund-ops-<your-initials>"
```

This runs the two-task pipeline on the workspace:

1. **gen** — executes the data-generation notebook; creates 14 Delta tables + 5 views from scratch (~2 minutes)
2. **sync** — syncs Unity Catalog tables to Lakebase (the app's primary query engine)

> **Important:** `bundle run` executes the notebook already uploaded to the workspace. If you edit the data-generation script locally, you **must** re-run `bundle deploy` (Step 2) first to upload the updated notebook — otherwise `bundle run` silently runs the stale version.

#### Step 4 — Post-Deploy

```bash
export CATALOG_NAME="{catalog}"
export WAREHOUSE_ID="{warehouse_id}"
export LAKEBASE_INSTANCE_NAME="fund-ops-<your-initials>"
export LAKEBASE_DATABASE="fund_ops_app"
export APP_NAME="fund-ops-portal"

python3 scripts/post_deploy.py --profile <profile-name>
```

**What this does (6 steps):**

1. Creates the Lakebase PostgreSQL database + `fund_ops_app_user` role; adds the Lakebase database resource to the app; starts app compute
2. Syncs Unity Catalog tables → Lakebase (14 tables, 5 views mirrored as PostgreSQL views)
3. Creates the Lakeview AI/BI dashboard (idempotent)
4. Creates the Genie space (idempotent)
5. Grants Unity Catalog + Lakebase PostgreSQL permissions to the app service principal; enables dashboard embedding
6. Generates `app/app.yml` with correct IDs, uploads the built frontend (`frontend/dist/`), and redeploys the app

The script prints the app URL when complete.

---

## 6. Running the Application

After setup completes, open the app URL printed by the post-deploy script (or find it in the Databricks Apps UI).

### Verifying the Deployment

1. **Morning View tab** — Fund Operations dashboard shows NAV by fund with daily change, break counts, and reconciliation status
2. **Click any fund row** — NAV lineage drawer opens; components are traced to source + trend chart
3. **Break Queue tab** — queue with AI classifications; open a break and click "Approve resolution"
4. **Performance tab** — toggle Fund / Strategy / Portfolio Manager; expand a sector to security-level; generate AI narrative; click "Ask Genie"
5. **Audit Pack tab** — open a pack, generate narrative, approve (CFO sign-off)
6. **Analytics tab** — native charts (NAV by fund, break trend, break-type mix, active return); buttons open the Lakeview dashboard / Genie in Databricks
7. **KPI cards** — all six cards are clickable → detail overlay + embedded assistant
8. **Morning Brief button** — opens a tight overlay with streamed AI summary
9. **Feedback widget** — thumbs up/down + comment writes to the Lakebase `feedback` table
10. **"Take a tour" button** — launches the in-app guided walkthrough (spotlight coach-marks, tab-by-tab)
11. **AI model selector** (top bar) — switch between Claude, GPT, Gemini, and open-source Foundation Model API endpoints

### Local Development

To run the backend locally (requires a valid Databricks profile and environment variables):

```bash
# Set required environment variables
export DATABRICKS_HOST="https://<workspace-url>"
export CATALOG_NAME="{catalog}"
export SCHEMA_NAME="{schema}"
export DATABRICKS_WAREHOUSE_ID="{warehouse_id}"
# Lakebase connection (if testing locally)
export PGHOST="{lakebase-host}"
export PGDATABASE="fund_ops_app"
export PGUSER="{service-principal-client-id}"

# Install backend dependencies
pip install -r app/requirements.txt

# Run the FastAPI server
cd app && python app.py
```

For the frontend dev server (proxies `/api` to the local backend):

```bash
cd app/frontend && npm run dev
# Opens at http://localhost:3000
```

---

## 7. Scheduled Data Refresh (Optional)

The `generate_data` job ships with a **daily 06:00 America/Toronto schedule, PAUSED**. Each run:

1. Regenerates the trailing window anchored to the latest business day
2. Re-syncs Lakebase so the app reflects the new data

To activate the rolling refresh:

- **Jobs UI:** Find the `Fund Ops Data Generation` job → Edit schedule → Unpause
- **`databricks.yml`:** Change `pause_status: PAUSED` to `pause_status: UNPAUSED` and re-run `bundle deploy`

To use a fixed date window (for reproducibility or demos on a specific date):

- Set the `LATEST_DATE` environment variable (`YYYY-MM-DD`) on the job's `gen` task before running

---

## 8. Teardown

The teardown script removes all resources created by setup:

```bash
python3 scripts/teardown.py --profile <profile-name> --yes
```

**What is removed:**

- Genie space
- Lakeview dashboard
- Bundle resources via `databricks bundle destroy`: Databricks App, data-generation job, Unity Catalog schema (and all tables/views within it)
- Lakebase demo database (`fund_ops_app`) and `fund_ops_app_user` role

**To also drop the Lakebase instance itself** (only if no other demos share it):

```bash
python3 scripts/teardown.py --profile <profile-name> --yes --delete-instance
```

> The setup → teardown → setup cycle on a clean workspace ends in a working state with no orphaned resources.

---

## 9. Re-deploying After Changes

> **Key rule:** `post_deploy.py` uploads only the built `frontend/dist/` and regenerates `app/app.yml`. Backend Python code (`app/server/**`, `scripts/**`) reaches the workspace **only via `databricks bundle deploy`**. Always run `bundle deploy` before `post_deploy.py` when backend code has changed.

### Frontend-Only Change

```bash
cd app/frontend && npm run build && cd ../..
python3 scripts/post_deploy.py --profile <profile-name>
```

### Backend Change (routes, server code)

```bash
# Optionally rebuild frontend if it also changed
cd app/frontend && npm run build && cd ../..

# Upload backend code to workspace
databricks bundle deploy -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name=fund-ops-<your-initials>"

# Redeploy app with updated dist
python3 scripts/post_deploy.py --profile <profile-name>
```

### Data Model Change (data-generation script)

```bash
# 1. Deploy (uploads updated notebook)
databricks bundle deploy -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name=fund-ops-<your-initials>"

# 2. Regenerate data
databricks bundle run generate_data -t dev --profile <profile-name> \
  --var="catalog_name={catalog}" \
  --var="warehouse_id={warehouse_id}" \
  --var="lakebase_instance_name=fund-ops-<your-initials>"

# 3. Post-deploy (re-sync Lakebase, redeploy app)
python3 scripts/post_deploy.py --profile <profile-name>
```

---

## 10. Demo Scenes & Talk Track

The full talk track is embedded in the app (click the **?** icon in the top bar). A summary:

**Audience:** CFO / Head of Fund Operations at an alternatives manager

**Thesis:** Fund ops stops being a reconciliation function held together by custodian feeds and Excel, and becomes a governed, real-time integrity layer. One platform, one governance layer, no manual assembly.

| Scene | Key Actions | Key USPs |
|-------|-------------|----------|
| **Scene 1 — Dashboard** | Point to NAV-by-fund, AUM reconciled vs pending, open breaks by custodian. Click any fund row → lineage drawer | Lakeflow ingestion · Delta governed NAV store · Unity Catalog lineage |
| **Scene 2 — Break Detection** | Show the Top Break card, open a break → AI classification, data-lineage trail, one-click Approve. Note auto-resolved (STP) rows | Mosaic AI classification · MLflow versioning · Unity Catalog audit trail · AI/BI trend analytics |
| **Scene 3 — Attribution** | Toggle Fund / Strategy / Portfolio Manager. Open a fund, expand a sector → security-level + lineage panel. Click AI narrative; Ask Genie | Delta unified trade/pricing/benchmark · Genie NL queries · Mosaic AI narrative · Unity Catalog lineage |
| **Scene 4 — NAV Pack** | Open a pack → lineage (sources, versions, timestamps), break-resolution log, performance summary. Generate narrative. Approve → distributed | Unity Catalog chain-of-custody · Databricks Apps approval UI · Delta Sharing distribution · Mosaic AI narrative |

**Reference proof point:** State Street on Databricks reached a 97% machine-driven resolution rate, compressing reconciliation from 2–3 days to under 4 hours.

**Close:** NAV is governed, reconciliation is automated, attribution is traceable, and the audit pack writes itself — governance is continuous, not periodic.

---

## 11. Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `"Instance name is not unique"` during bundle deploy | Lakebase instance names are account-level unique | Choose a different `lakebase_instance_name` (e.g., add your initials or a date) |
| App shows empty data / wrong catalog | Stale `app/app.yml` | Re-run `python3 scripts/post_deploy.py --profile <profile-name>` |
| All queries are slow (falling back to SQL Warehouse) | Lakebase resource or PostgreSQL grants missing | Re-run `python3 scripts/setup_app_permissions.py`, then redeploy |
| Dashboard embed fails | `databricks-sdk` version too old | `pip install "databricks-sdk>=0.36.0"` |
| `X \| None` syntax error in Python | Python < 3.10 on the Apps runtime | The codebase uses `Optional[X]` throughout — do not "modernize" type hints to `X \| None` syntax |
| `bundle run` runs stale data-generation logic | Notebook not re-uploaded after local edit | Run `bundle deploy` before `bundle run` whenever the data-generation script changes |
| App starts but Lakebase pool unavailable | OAuth token not injected / PGHOST not set | Verify the Lakebase database resource is attached to the app (post-deploy step 1); check app logs |
| Genie "Ask" button does nothing | `GENIE_SPACE_ID` not set in `app.yml` | Re-run `post_deploy.py`; verify the Genie space was created successfully |