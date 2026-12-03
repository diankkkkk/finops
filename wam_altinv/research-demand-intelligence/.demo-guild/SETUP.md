# Investment Research & Demand Intelligence — SETUP.md

> **Demo:** Research & Demand Intelligence | **Sub-industry:** Wealth & Asset Management / Alternative Investments | **Maintainer:** ray.rosalez@databricks.com

---

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture](#2-architecture)
3. [Prerequisites](#3-prerequisites)
4. [Data: Sources, Schema, and Synthetic Generation](#4-data-sources-schema-and-synthetic-generation)
5. [Step-by-Step Setup](#5-step-by-step-setup)
6. [Databricks Asset Bundle Deploy](#6-databricks-asset-bundle-deploy)
7. [Running the Application](#7-running-the-application)
8. [Running Locally (Development)](#8-running-locally-development)
9. [Scheduled Jobs](#9-scheduled-jobs)
10. [Redeploying After Code Changes](#10-redeploying-after-code-changes)
11. [Teardown](#11-teardown)
12. [Governance Notes](#12-governance-notes)
13. [Troubleshooting](#13-troubleshooting)

---

## 1. Overview

This demo is a governed, model-agnostic AI workspace for investment research and coverage desks. It turns a firm's **own executed trading flow** and **public SEC filings** into:

| Capability | What it demonstrates |
|---|---|
| **Demand Intelligence** | Rolling 90-day executed-flow window → per-asset-class traded notional + trend + a forward `ai_forecast` curve with confidence bands |
| **Opportunities (cross-sell)** | Every client scored against peers: whitespace products, propensity score, peer penetration %, estimated annual opportunity, and a model-drafted outreach note |
| **Coverage & Filings** | Real SEC 10-K/10-Q text → AI coverage scorecard (tone, guidance, risk, thesis, sentiment) + citation-grounded findings + one-click first-draft research note |
| **Research Agent (Genie)** | Natural-language queries over the flow star schema → answer + generated SQL + result preview |
| **Brief Studio** | Generate a demand brief live → persisted as a governed artifact in a Unity Catalog Volume + `brief_library` table |
| **Governance** | Side-by-side entitled vs. business-side views of the same account table: row-filtered and PII-masked by real Unity Catalog column-mask + row-filter functions |
| **Model-agnostic** | Every generative surface routes through any Model Serving endpoint via AI Gateway; the selector lists only endpoints that are live and `READY` in the workspace |

**Databricks products demonstrated:** Unity Catalog · Delta Lake (medallion) · AI Functions (`ai_query`, `ai_analyze_sentiment`, `ai_forecast`) · Vector Search · Foundation Model APIs / Model Serving · AI Gateway · AI/BI Genie · Lakeflow Jobs (serverless) · Databricks Apps

---

## 2. Architecture

```
Databricks Asset Bundle (databricks.yml)
│
├── Unity Catalog  (one catalog, six schemas)
│     {catalog}.research_raw      Volumes: filings / transcripts / credit_agreements / style_guides
│     {catalog}.research_bronze   Parsed filing chunks + Vector Search index
│     {catalog}.research_silver   Client-flow executions (synthetic FIX-derived), client master
│     {catalog}.research_gold     Covered universe, doc-intelligence, coverage_scorecard,
│                                  alerts, draft_notes, materiality_flags, client_portfolio_exposure
│     {catalog}.research_udp      Flow star schema (FactTrades + dims), product_demand_forecast,
│                                  client_crosssell, brief_library, briefs Volume
│     {catalog}.research_agent    Model/agent configs
│
├── Vector Search        Delta-sync index over filing chunks (gte-large-en embeddings)
├── AI Functions         ai_query · ai_analyze_sentiment · ai_forecast  (batch, in SQL)
├── Model Serving / AI Gateway   Allowlisted chat endpoints, live-probed for READY state
├── AI/BI Genie          Natural-language space over {catalog}.research_udp
├── Databricks App       React (Vite) + FastAPI — dual Terminal | Intelligence views
└── Lakeflow Jobs        Daily refresh + on-demand full reset (serverless)
```

All environment-specific values are **bundle variables** (`${var.*}`). Moving to a new workspace is a config change, not a code change.

---

## 3. Prerequisites

| Requirement | Notes |
|---|---|
| **Databricks CLI ≥ 0.298** | Older CLIs hit an expired Terraform GPG key. Verify with `databricks --version`. |
| **CLI profile** with sufficient rights | Must be able to create schemas/tables/volumes, run SQL, create Vector Search endpoints + indexes, create Genie spaces, and deploy Apps. |
| **Existing Unity Catalog** | Setup creates the `research_*` schemas but does **not** create the catalog itself. Point `APP_CATALOG` at a catalog you can write to. |
| **Serverless SQL warehouse** | Its ID is required as `APP_WAREHOUSE_ID`. No default — setup will exit with an error if omitted. |
| **Foundation Model endpoints in-region** | The following must be available in the target workspace: a Claude Sonnet endpoint, a Claude Opus endpoint, `databricks-gte-large-en` (for Vector Search embeddings), and `ai_query` / `ai_forecast` (AI Functions). |
| **Outbound internet on the build machine** | The SEC ingestion script downloads real 10-K/10-Q filings from EDGAR. Set `RUN_SEC=0` to skip if internet is unavailable. |
| **Python 3.12+** | For running setup scripts locally. |
| **Node 20+** | For building the React frontend. |
| **`uv`** | Python package manager used for the local dev workflow. |
| **Genie builder module (optional)** | The Genie build steps import `genie_space_builder` (a field-engineering plugin). Set `GENIE_BUILDER_PATH` to its location, or skip with `RUN_GENIE=0`. |

---

## 4. Data: Sources, Schema, and Synthetic Generation

### 4.1 Real Data — SEC Filings (EDGAR)

The SEC ingestion script downloads real public 10-K and 10-Q filings from EDGAR for a set of covered industrial companies. These are stored as raw files in a Unity Catalog Volume under `{catalog}.research_raw`, then:

1. **Parsed and chunked** into paragraph-level records stored in `{catalog}.research_bronze`
2. **Embedded** using `databricks-gte-large-en` and indexed in a **Vector Search** delta-sync index
3. **Scored** with `ai_query` and `ai_analyze_sentiment` (AI Functions) to produce the `coverage_scorecard` table in `{catalog}.research_gold`

To re-ingest filings (e.g. after a teardown/reset):

```bash
# Re-run the full setup — the SEC ingestion step is idempotent
APP_PROFILE=<profile> APP_CATALOG={catalog} APP_WAREHOUSE_ID=<warehouse_id> \
  RUN_SEC=1 ./setup/setup.sh
```

To skip SEC ingestion (e.g. in an air-gapped environment):

```bash
RUN_SEC=0 APP_PROFILE=<profile> APP_CATALOG={catalog} APP_WAREHOUSE_ID=<warehouse_id> \
  ./setup/setup.sh
```

### 4.2 Synthetic Data — Flow Star Schema (UDP)

All client flow data is **fully synthetic** — no real client data is used. The synthetic data is generated by setup scripts using `dbldatagen`-style SQL on serverless compute and populates:

| Table | Description |
|---|---|
| `{catalog}.research_silver.client_master` | ~150 synthetic clients with segment, coverage rep, relationship date |
| `{catalog}.research_silver.client_flow_executions` | FIX-derived synthetic execution records: exec_id, client_id, ticker/product, side, qty, notional_mm, exec_ts, venue, rfq_id |
| `{catalog}.research_udp.FactTrades` | Executed trade facts (multi-asset, ~180 days) |
| `{catalog}.research_udp.DimAccount` | Client dimension (160 accounts, full entitled view) |
| `{catalog}.research_udp.DimInstrument` | Instrument dimension |
| `{catalog}.research_udp.DimExchange` | Exchange/venue dimension with region and venue_type |
| `{catalog}.research_udp.FactRevenue` | Revenue facts by account and product |
| `{catalog}.research_udp.product_demand_forecast` | Actuals + forward `ai_forecast` series with lo/hi bands, per asset class |
| `{catalog}.research_udp.client_crosssell` | AI-scored cross-sell whitespace: propensity, peer penetration, whitespace products, rationale |
| `{catalog}.research_gold.covered_universe` | ~10 covered companies with analyst assignments |
| `{catalog}.research_gold.materiality_flags` | Pre-seeded KPI deltas with materiality thresholds |
| `{catalog}.research_gold.alerts` | Pre-computed hero alert (covenant breach + net-sell streak) |
| `{catalog}.research_gold.draft_notes` | Pre-generated research note markdown |

**Hero demo logic:** A specific covered name has its covenant headroom compressed (e.g. 0.8x → 0.5x) and three consecutive net-sell sessions pinned to the most recent weekdays. This ensures the priority alert is always "ready before you log in." The daily refresh job re-pins these hero records so they stay current.

### 4.3 Regenerating Synthetic Data

To do a full re-seed of all synthetic data (e.g. before a dry run):

```bash
# Via the bundle job (recommended — runs on serverless)
databricks bundle run research_demo_reset -t <target> -p <profile>
```

Or directly via the CLI:

```bash
databricks jobs run-now --job-id <reset_job_id> \
  --notebook-params '{"catalog": "{catalog}", "mode": "reset"}' \
  -p <profile>
```

The reset job regenerates the silver foundation (client master + flow executions), all dimension tables, materiality flags, and the hero alert. It is idempotent and safe to run between demo sessions.

### 4.4 House Style Guides

A small set of published research-note style examples is stored in `{catalog}.research_bronze.style_guide_examples`. These are used to steer the tone of model-generated research notes. They are seeded during setup and do not require regeneration.

### 4.5 Governed Account Views (Governance Demo)

Two views of the same account table are created:

- `{catalog}.research_udp.DimAccount` — full entitled view (all regions, real client names), ~160 rows
- `{catalog}.research_udp.dim_account_business` — governed business-side view with a Unity Catalog **column-mask function** (`mask_client_name`) on `client_name` and a **row-filter function** (`region_entitlement`) restricting to a single region, ~41 rows

These are created by the governance setup script and enforced by Unity Catalog, not by application code.

---

## 5. Step-by-Step Setup

### Step 1 — Clone the repository

```bash
git clone <repo-url>
cd research-demand-intelligence
```

### Step 2 — Install the Databricks CLI and authenticate

```bash
# Install (if not already present)
pip install databricks-cli   # or use the standalone binary

# Authenticate to your target workspace
databricks configure --profile <profile>
# Verify
databricks auth describe -p <profile>
```

### Step 3 — Build the React frontend

The Databricks App serves the pre-built static assets from `app/frontend/dist`. This directory must exist before deploying.

```bash
cd app/frontend
npm install
npm run build   # outputs app/frontend/dist
cd ../..
```

### Step 4 — Configure the bundle for your target workspace

Open `databricks.yml` and fill in the `prod` target (or add a new target for your workspace):

```yaml
targets:
  prod:
    mode: production
    workspace:
      host: https://<YOUR_WORKSPACE_HOST>
    variables:
      catalog: <YOUR_CATALOG>               # existing UC catalog you can write to
      warehouse_id: <YOUR_WAREHOUSE_ID>     # serverless SQL warehouse ID
      genie_space_id: <YOUR_GENIE_SPACE_ID> # filled in after setup.sh creates the space
      notification_email: <YOUR_EMAIL>
      brand_name: <YOUR_BRAND>              # white-label name shown in the UI
```

> **Note:** `genie_space_id` is created by the setup script. Leave it as a placeholder for the first deploy; update it after setup completes and redeploy.

### Step 5 — Run the foundation setup script

This script is **idempotent** (safe to re-run). It builds all Unity Catalog objects, seeds synthetic data, ingests SEC filings, creates the Vector Search index, and optionally builds the Genie spaces.

```bash
APP_PROFILE=<profile> \
APP_CATALOG=<your_catalog> \
APP_WAREHOUSE_ID=<your_warehouse_id> \
  ./setup/setup.sh
```

**Optional environment variables:**

| Variable | Default | Purpose |
|---|---|---|
| `APP_VS_ENDPOINT` | `research-vs-endpoint` | Name for the Vector Search endpoint |
| `RUN_GENIE` | `1` | Set to `0` to skip Genie space creation |
| `RUN_SEC` | `1` | Set to `0` to skip live SEC EDGAR download |
| `APP_SP` | _(empty)_ | App service principal ID — set this **after** bundle deploy to apply governance grants |

The script will print the Genie space IDs it creates. Copy these into `databricks.yml` under `genie_space_id`.

---

## 6. Databricks Asset Bundle Deploy

### Deploy the bundle (jobs + app)

```bash
# Development target (uses your CLI profile's workspace)
databricks bundle deploy -t dev -p <profile>

# Production target
databricks bundle deploy -t prod -p <profile>
```

This deploys:
- Two Lakeflow jobs: `research_demo_refresh` (daily) and `research_demo_reset` (manual)
- The Databricks App `research-workspace` with wired resources (SQL warehouse + Genie space)

### Start / roll the app onto new code

`bundle deploy` syncs source code but does **not** restart a running app. You must explicitly run the app resource to roll it:

```bash
databricks bundle run research_workspace -t <target> -p <profile>
```

### Apply governance grants (after first deploy)

The app's service principal only exists after the first deploy. Re-run setup with `APP_SP` set to apply Unity Catalog grants:

```bash
# Find the app service principal ID
databricks apps get research-workspace -p <profile>
# Look for the service_principal_id field in the output

APP_PROFILE=<profile> \
APP_CATALOG=<your_catalog> \
APP_WAREHOUSE_ID=<your_warehouse_id> \
APP_SP=<app_service_principal_id> \
  ./setup/setup.sh
```

The data steps are idempotent — only the grant steps will do new work.

### Full lifecycle from zero

```bash
# 1. Build frontend
cd app/frontend && npm install && npm run build && cd ../..

# 2. Build data foundation
APP_PROFILE=<profile> APP_CATALOG={catalog} APP_WAREHOUSE_ID=<warehouse_id> \
  ./setup/setup.sh

# 3. Update databricks.yml with genie_space_id from setup output, then deploy
databricks bundle deploy -t <target> -p <profile>

# 4. Roll the app
databricks bundle run research_workspace -t <target> -p <profile>

# 5. Apply governance grants
APP_PROFILE=<profile> APP_CATALOG={catalog} APP_WAREHOUSE_ID=<warehouse_id> \
  APP_SP=<app_service_principal_id> ./setup/setup.sh
```

---

## 7. Running the Application

### Find the live app URL

The app URL is assigned at deploy time and is not fixed in the repository.

```bash
# List all apps in the workspace
databricks apps list -p <profile>

# Get the URL for this specific app
databricks apps get research-workspace -p <profile>
# Look for the "url" field
```

Alternatively, navigate to **Compute → Apps** in the workspace UI.

The app is SSO-gated to workspace users — no additional authentication configuration is needed.

### View app logs

```bash
# Append /logz to the app URL in a browser
# Or via CLI:
databricks apps get research-workspace -p <profile>
```

---

## 8. Running Locally (Development)

Prerequisites: Python 3.12+, Node 20+, `uv`, and a configured `DEFAULT` CLI profile pointing at a workspace with the data already set up.

```bash
cd app

# 1. Backend
uv venv
uv pip install -r requirements.txt
DATABRICKS_PROFILE=DEFAULT .venv/bin/python -m uvicorn app:app --port 8077

# 2. Frontend dev server (separate terminal) — proxies /api to :8077
cd frontend
npm install
npm run dev   # http://localhost:5173
```

To test the production bundle locally (same as how Apps serves it):

```bash
cd app/frontend
npm run build   # outputs frontend/dist
cd ..
DATABRICKS_PROFILE=DEFAULT .venv/bin/python -m uvicorn app:app --port 8077
# Open http://localhost:8077
```

**Environment variables for local runs** (export before starting uvicorn):

| Variable | Purpose |
|---|---|
| `DATABRICKS_PROFILE` | CLI profile to use for auth (default: `DEFAULT`) |
| `DATABRICKS_WAREHOUSE_ID` | Serverless SQL warehouse ID |
| `GENIE_SPACE_ID` | Genie space ID for the Research Agent |
| `APP_CATALOG` | Unity Catalog name holding the `research_*` schemas |
| `BRAND_NAME` | White-label brand name shown in the UI |

---

## 9. Scheduled Jobs

Two Lakeflow jobs are deployed by the bundle:

| Job | Trigger | What it does |
|---|---|---|
| `research_demo_refresh` | Daily 06:00 ET | Recomputes client-flow signal for all covered names; re-pins the hero net-sell streak to the most recent weekdays; re-seeds materiality flags; recomputes the proactive alert. Ensures the demo is "ready before you log in." |
| `research_demo_reset` | Manual only | Full re-seed of the synthetic silver foundation + dimension tables, then a refresh. Use to reset between dry runs or after a teardown. |

Both jobs run on **serverless compute** (no cluster spec required).

### Run jobs manually

```bash
# Daily refresh (re-pin hero records, recompute alert)
databricks bundle run research_demo_refresh -t <target> -p <profile>

# Full reset (regenerate all synthetic data)
databricks bundle run research_demo_reset -t <target> -p <profile>
```

---

## 10. Redeploying After Code Changes

The frontend must be rebuilt before syncing — the app serves the static `app/frontend/dist` directory.

```bash
# 1. Rebuild the frontend
cd app/frontend && npm run build && cd ../..

# 2. Deploy the bundle (syncs source + built dist, updates job/app config)
databricks bundle deploy -t <target> -p <profile>

# 3. Roll the app onto the new code
databricks bundle run research_workspace -t <target> -p <profile>
```

> **Important:** `bundle deploy` alone does not restart a running app. The `bundle run` step is required to roll the app onto new code.

---

## 11. Teardown

The teardown is **destructive and irreversible**. It removes everything setup and the bundle created, with no orphans. It requires explicit confirmation.

```bash
APP_PROFILE=<profile> \
TARGET=<target> \
APP_CATALOG=<your_catalog> \
GENIE_SPACE_IDS=<space_id_1,space_id_2> \
  ./setup/teardown.sh --yes
```

**What gets removed:**

1. **Bundle-managed resources** (via `databricks bundle destroy`): the two Lakeflow jobs + the Databricks App
2. **Vector Search** index and endpoint
3. **Genie spaces** (pass their IDs in `GENIE_SPACE_IDS`)
4. **All six `research_*` Unity Catalog schemas** (cascade — tables, views, volumes, functions, models inside them all go)

**Dry run** (prints the plan without changing anything):

```bash
APP_PROFILE=<profile> TARGET=<target> APP_CATALOG=<your_catalog> \
  ./setup/teardown.sh
# No --yes = dry run only
```

**Full lifecycle verification** (setup → deploy → teardown → setup should end working):

```bash
./setup/setup.sh && \
  databricks bundle deploy -t <target> -p <profile> && \
  databricks bundle run research_workspace -t <target> -p <profile>

# Later:
./setup/teardown.sh --yes
```

---

## 12. Governance Notes

### Unity Catalog schema layout

All data lives in a single catalog under six schemas:

```
{catalog}.research_raw      Raw volumes (filings, transcripts, style guides)
{catalog}.research_bronze   Parsed chunks, Vector Search index, style guide examples
{catalog}.research_silver   Synthetic client master + flow executions
{catalog}.research_gold     Coverage, doc-intelligence, alerts, notes, materiality
{catalog}.research_udp      Flow star schema, forecasts, cross-sell, briefs
{catalog}.research_agent    Model/agent configs
```

### App service principal grants

After deploying the app, the app's service principal needs the following grants (applied by re-running `setup.sh` with `APP_SP` set):

- `USE CATALOG` on `{catalog}`
- `USE SCHEMA` + `SELECT` on `research_udp`, `research_gold`, `research_silver`, `research_bronze`
- `CAN_USE` on the serverless SQL warehouse
- `CAN_RUN` on the Genie space

### Column masking and row-level security

The governance demo section shows the same account table read two ways:

- **Entitled view** (`DimAccount`): full access, all regions, real client names
- **Governed view** (`dim_account_business`): PII masked via a Unity Catalog column-mask function on `client_name`; rows restricted to a single region via a row-filter function on `region`

These controls are enforced by Unity Catalog at query time — the application issues a single query and the governance layer applies the masking and row reduction transparently.

If the Governance section of the app returns empty or identical results for both views, re-run setup with `APP_SP` set to ensure the governance scripts have been applied.

---

## 13. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `APP_WAREHOUSE_ID is required` error during setup | `APP_WAREHOUSE_ID` not exported | Export the variable before running `setup.sh` |
| Demand / Opportunities sections return empty | App service principal lacks `SELECT` on `research_udp` | Re-run `setup.sh` with `APP_SP=<sp_id>` |
| Governance section shows identical rows for both views | Governance scripts not yet applied | Re-run `setup.sh` with `APP_SP=<sp_id>` |
| Model selector shows no models | No allowlisted endpoints are `READY` in the workspace | Verify Foundation Model API endpoints are provisioned in-region; the selector falls back to the full allowlist if listing fails |
| Genie returns errors | Genie space ID not set or app SP lacks `CAN_RUN` | Check `genie_space_id` in `databricks.yml`; re-run grants step |
| App shows stale hero alert | Daily refresh job has not run | Run `databricks bundle run research_demo_refresh` manually |
| `bundle deploy` succeeds but app shows old code | Deploy syncs but does not restart the app | Run `databricks bundle run research_workspace` after every deploy |
| Vector Search index not found | `RUN_SEC=0` was used or setup did not complete | Re-run `setup.sh` with `RUN_SEC=1` |
| CLI deploy fails with GPG key error | Databricks CLI version < 0.298 | Upgrade: `pip install --upgrade databricks-cli` or use the standalone binary |
| Frontend shows blank page | `app/frontend/dist` not built or not synced | Run `npm run build` in `app/frontend`, then redeploy |