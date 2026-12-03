# Middle-Office Trade Reconciliation — Setup Guide

## Overview

This demo deploys a fully live, streaming middle-office trade reconciliation platform for a multi-manager hedge fund. A synthetic book of 30,000 trades is reconciled in real time against eight external feeds (accounting, NYFIX matching, settlement, custodian positions, nostro cash, margin/collateral, valuation/P&L, and regulatory reporting) using a continuous Lakeflow pipeline. The result is a React + FastAPI Databricks App that shows live KPIs, a trade blotter, per-pod break-rate distribution, a 3σ anomaly control chart, settlement readiness, AI-generated next-best-action recommendations, and an embedded Genie space for natural-language queries — all reading from a Lakehouse//RT (Real-Time) warehouse.

Everything is packaged as a Databricks Asset Bundle (DAB). One deploy command creates all infrastructure from scratch.

---

## Architecture Summary

| Layer | Databricks Product | Role |
|---|---|---|
| Ingestion | Serverless Job (producer) | Replays synthetic book + 8 feeds at real ET wall-clock time, 24/7 |
| Processing | Lakeflow (DLT) streaming pipeline | 8 stream-stream joins → `recon_results`; MV → `trade_recon_summary` |
| Storage | Unity Catalog (Delta Lake) | Five schemas: stream, live, history, ref, eod |
| Serving reads | Lakehouse//RT warehouse | Sub-second polling for the app's live data |
| Serving writes | SQL warehouse (Serverless) | Bootstrap, AI functions, Genie, remediation events |
| Application | Databricks Apps (FastAPI + React) | Dashboard UI + REST API |
| AI | Model Serving (Foundation Models) | Streamed next-best-action recommendations per break |
| NL Query | Genie | Natural-language Q&A over the live recon tables |
| Case workflow | Lakebase | Postgres-backed break workflow state (assignment, status); the prod deploy creates the Lakebase project |
| Cleanup | Serverless Job (nightly) | Prunes `recon_results` and `remediations` to the current trading day |

---

## Prerequisites

### 1. Databricks CLI

Install and configure the Databricks CLI with a profile pointing at your target workspace:

```bash
pip install databricks-cli
databricks configure --profile <profile>
```

### 2. Unity Catalog

Every table lives in one Unity Catalog schema, `--var schema` (default `trade_recon`), in the catalog you pass as `--var catalog`. Bootstrap creates the schema if it's missing, so a schema provisioned for you works as-is. The frozen end-of-day snapshot's tables carry an `eod_` prefix so they sit beside the live tables of the same name.

The catalog must have its own managed storage location (not Unity Catalog default storage), because Lakehouse//RT reads managed tables only and does not yet support tables in default storage.

### 3. Lakehouse//RT Preview (Required)

A workspace admin must enable the Lakehouse RT preview before the first deploy:

1. Open the account menu → **Previews**
2. Search for **Lakehouse RT**
3. Enable it

Without this, the deploy fails when it creates the Real-Time warehouse.

> **Note:** `bundle validate` and `bundle deploy` will print `Warning: invalid value "REALTIME" for enum field`. This is expected — the CLI schema predates the Real-Time warehouse type. The API accepts it once the preview is enabled.

### 4. Serverless Compute

Serverless compute must be enabled for both Jobs and Pipelines in the workspace.

### 5. SQL Warehouse (Optional)

The bundle defaults to the workspace's **Serverless Starter Warehouse** for writes, AI functions, bootstrap, and Genie. You can override this with `--var warehouse_id=<id>`.

### 6. Lakebase

Lakebase (managed Postgres) backs the break-workflow case state strip in the app. The `prod` target creates its own Lakebase Autoscaling project, `{resource_prefix}` (1 CU, suspends after five idle minutes), and attaches it to the app as a database resource; the app creates its table on first use. In `dev`, pass `--var lakebase_instance=<instance_name>` to use an existing provisioned instance, and bootstrap creates the database, table, and grants; without one the strip stays hidden.

---

## Data: Synthetic Seed Dataset

All data is fully synthetic — no customer, market, or personal data. Nothing is downloaded at deploy time.

The `seed/` directory contains 21 Parquet files (~15 MB total) representing one complete trading day:

| Content | Rows |
|---|---|
| Booked trades (book seed) | 30,000 |
| Each of 8 external feed snapshots | 30,000 each |
| Field-level break detail | 1,255 |
| Daily settlement failure history | 60 |
| Settlement readiness checks | 95,326 |
| Per-pod daily failure rates | 3,360 |
| Break remediation playbook | 29 |
| FIX execution reports | 1,222 |
| End-of-day snapshot tables | varies |

**How data is loaded:** The bootstrap job copies each Parquet file into a Unity Catalog volume, then creates the corresponding Delta table. File names encode the target schema and table name.

**How live data is generated:** The producer job remaps the 30,000-trade book onto a 24-hour trading day and streams it at 1× real ET wall-clock time. Opening the app at 11:03 ET shows the book filled to 11:03 today, trickling in live. At ET midnight the day rolls over automatically. The eight feeds follow with realistic affirmation lags (45 seconds to 20 minutes depending on feed type).

**To regenerate/reload seed data:** Re-run the bootstrap job with the `reload_seed=true` parameter:

```bash
databricks bundle run bootstrap -t prod -p <profile> \
  --var catalog=<catalog> \
  --notebook-params reload_seed=true
```

---

## Step-by-Step Setup

### Step 1: Clone the Repository

```bash
git clone <repo-url>
cd middleoffice-reconciliation
```

### Step 2: (Admin) Enable Lakehouse//RT Preview

In the Databricks workspace UI: **Account menu → Previews → Lakehouse RT → Enable**.

This is a one-time workspace-level action. Skip if already enabled.

### Step 3: Deploy the Bundle

The single deploy command creates all infrastructure, runs bootstrap, creates the Genie space, and starts the app:

```bash
databricks bundle deploy -t prod -p <profile> --var catalog=<catalog>
```

**What this creates (in order):**

1. **Lakehouse//RT warehouse** — Small, serverless, auto-stops after 5 idle minutes
2. **Databricks App** (`trade-recon`) — FastAPI backend + React frontend; the Apps platform builds the frontend from `package.json` (pnpm is pinned), so no local build step is needed
3. **Lakeflow streaming pipeline** — Continuous, serverless, Photon; 8 stream-stream joins reconciling each feed against the book
4. **Producer job** — Continuous (self-restarting in `prod`); streams the synthetic book and feeds at real ET time
5. **Nightly cleanup job** — Scheduled at 00:15 ET; prunes `recon_results` and `remediations` to the current trading day
6. **Bootstrap job** — Runs once automatically; loads seed data, starts the producer, full-refreshes the pipeline if needed, creates the serving view, grants the app's service principal
7. **Genie space** ("Middle-Office Reconciliation") — Created after bootstrap completes (Genie rejects tables that don't exist yet); the deploy records its ID in `app_config` for the app to discover at runtime

**Expected timeline:** ~15 minutes from a clean clone to live data in the app. The pipeline's stream-stream joins take a few minutes to warm up after the first batch.

### Step 4: Grant Colleagues Access

```bash
databricks apps permissions update <app-name> \
  --json '{"access_control_list": [{"group_name": "<group>", "permission_level": "CAN_USE"}]}'
```

Or grant `CAN_USE` on the app named `trade-recon` (illustrative default) via the workspace UI.

---

## Optional: Second Copy in the Same Workspace

Each copy needs its own names to avoid collisions:

```bash
databricks bundle deploy -t prod -p <profile> \
  --var catalog=<catalog> \
  --var schema=<schema> \
  --var app_name=<unique-app-name> \
  --var resource_prefix=<unique-resource-prefix>
```

To serve the demo from an app and schema someone created for you, pass their names and adopt the app before the first deploy:

```bash
databricks bundle deployment bind mo_recon_react <app-name> -t prod -p <profile> \
  --var catalog=<catalog> --var schema=<schema> --var app_name=<app-name>
```

---

## Run as a Service Principal

In fins-demo, the pipeline, producer and nightly cleanup run as the `middleoffice-reconciliation-runner` service principal (application ID `366aa5b1-a3c7-4889-bdc7-221e3ebc4a2d`), so the live demo keeps running when a contributor's 7-day Opal access lapses. It has `CREATE TABLE`, `CREATE MATERIALIZED VIEW` and `MODIFY` on `wam_altinv.middleoffice_reconciliation`, read access through `account users`, and `CAN READ` on the bundle's workspace folder. Bootstrap and Genie registration run as the deployer, during the deploy.

Before redeploying, create `.databricks/bundle/prod/variable-overrides.json` in the bundle folder (it's gitignored):

```json
{"runner": {"service_principal_name": "366aa5b1-a3c7-4889-bdc7-221e3ebc4a2d"}}
```

Without it, those three switch back to running as the deployer. Deploying with it requires the Service Principal User role on the principal; its managers can grant that role.

---

## Optional: Long-Running Personal Copy

Create a `*.local.yml` file next to `databricks.yml` (it is gitignored and auto-included):

```yaml
targets:
  mydemo:
    mode: production
    workspace:
      root_path: /Workspace/Users/${workspace.current_user.userName}/.bundle/${bundle.name}/${bundle.target}
    variables:
      catalog: <catalog>
```

Deploy with:

```bash
databricks bundle deploy -t mydemo -p <profile>
```

To adopt existing resources rather than recreating them:

```bash
databricks bundle deployment bind <resource-key> <resource-id> -t mydemo -p <profile>
```

---

## Bundle Variables Reference

| Variable | Required | Default | Description |
|---|---|---|---|
| `catalog` | **Yes** | — | Unity Catalog catalog |
| `schema` | No | `trade_recon` | The one schema every table lives in; created if missing |
| `warehouse_id` | No | Serverless Starter Warehouse | SQL warehouse for writes, AI functions, bootstrap, Genie |
| `rt_warehouse_name` | No | `{resource_prefix}-realtime` | Name of the Lakehouse//RT warehouse the bundle creates |
| `rt_warehouse_size` | No | `Small` | Size of the Real-Time warehouse |
| `app_name` | No | `trade-recon` | Databricks App name (must be unique per workspace) |
| `resource_prefix` | No | `trade-recon` | Prefix for pipeline and job names |
| `lakebase_instance` | No | `none` | Existing provisioned instance for the workflow strip in `dev`; `prod` creates its own Lakebase project instead |
| `lakebase_db` | No | `middle_office_recon` | Lakebase database name |
| `live_idle_minutes` | No | `30` | Minutes after the last open tab before the app stops the pipeline and producer |
| `runner` | No | the deployer | Identity the prod pipeline, producer and nightly cleanup run as; a complex variable, set through `variable-overrides.json` (see Run as a Service Principal) |

---

## Dev Target

The `dev` target (the default when `-t` is omitted) creates a personal copy in development mode:

- All resource names get a `[dev <your-username>]` prefix
- The pipeline runs in development mode
- The nightly cleanup schedule is paused
- Bootstrap starts the producer

```bash
databricks bundle deploy -p <profile> --var catalog=<catalog>
```

---

## Running the App

The app starts automatically on deploy (`lifecycle: started: true` in the app resource definition). To open it:

```bash
databricks bundle run mo_recon_react -t prod -p <profile> --var catalog=<catalog>
```

Or find the app URL in the workspace UI under **Apps → trade-recon**.

The app serves two views toggled in the UI:
- **Live** — reads the streaming schema via the Lakehouse//RT warehouse; data trickles in with the ET clock
- **EOD** — reads the frozen end-of-day snapshot; complete, stable, instant

---

## Re-Running Bootstrap

Bootstrap is safe to re-run on a live deployment — it creates what is missing and leaves existing data and a running pipeline alone:

```bash
databricks bundle run bootstrap -t prod -p <profile> --var catalog=<catalog>
```

To force a full pipeline refresh (e.g., after the pipeline has stalled):

```bash
databricks bundle run bootstrap -t prod -p <profile> --var catalog=<catalog> \
  --notebook-params refresh_pipeline=true
```

---

## Operating Notes

### Live Feed Runs While the App Is Open

The pipeline and producer cost money for every minute they run, so the app runs them only while someone has it open. Every open tab, background tabs included, sends a heartbeat; the app starts the pipeline and producer when either is stopped and stops both 30 minutes after the last heartbeat (`live_idle_minutes`). Opening the app after a quiet spell, the header reads "starting live feed…" for a few minutes, sometimes up to ten, while serverless compute starts; End of Day works at once. Open the app ten minutes ahead of a demo. The producer fills in today's trades up to now when it restarts, so nothing is missing once the feed is up.

### App Shows All Zeros or Stale As-Of Time

1. If the header reads "starting live feed…", wait: the pipeline is still starting.
2. Otherwise check that the producer job has an active run; the app restarts it on the next heartbeat.
3. If raw rows are current but `recon_results` has not advanced for ~10 minutes, stop the pipeline and start a full refresh via bootstrap with `refresh_pipeline=true`.

### After a Deploy Restarts the Pipeline

The first batch after a restart can take ~5 minutes to restore the stream-stream join state. The as-of time pauses, then catches up automatically.

### Streaming Source Tables — Do Not Modify

**Never `DELETE`, `UPDATE`, or `TRUNCATE`** the raw stream source tables (the book raw table, the eight feed raw tables, and the remediation events table). They are streaming sources; any non-append change fatally stops the pipeline. Storage cleanup for these tables is handled by Delta VACUUM and retention settings, not row deletion.

### Date Timezone

The producer stamps trades in `America/New_York`. SQL warehouse sessions run in UTC, so in the ET evening `current_date()` is already tomorrow. Always pin the ET date in ad hoc queries using `max(to_date(trade_ts))` from `recon_results` rather than `current_date()`.

---

## Local Development (UI Work Only)

Two local development servers are included for UI iteration without a warehouse connection. Build the frontend first, then run either server:

```bash
# Install dependencies and build
pnpm install
pnpm build

# Canned-data mock server on port 8096
python3 dev/mock_server.py

# Theme preview server on port 8097 (for screenshots in both themes)
python3 dev/theme_preview_server.py
```

These tools are not deployed by the bundle and are not needed for the demo itself.

---

## Tear Down

```bash
databricks bundle destroy -t prod -p <profile> --var catalog=<catalog>
```

This removes the app, pipeline, jobs, Genie space, Real-Time warehouse, and the bundle's workspace folder. To also remove the data:

```bash
# Drop the schema and all its tables
databricks sql execute --warehouse-id <warehouse_id> \
  "DROP SCHEMA IF EXISTS {catalog}.{schema} CASCADE"
```

Replace `{catalog}` and `{schema}` with the values used at deploy time. Skip this for a
schema someone provisioned for you; drop just the demo's tables instead.