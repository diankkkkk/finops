# AI-Managed Services: Service Delivery Intelligence — Setup Guide

## Overview

This demo deploys a **Service Delivery Intelligence** cockpit for a managed-services provider (MSP). It shows how Databricks products work together to ingest operational data, surface ranked findings, support natural-language investigation and close the loop with governed, human-approved write-back.

The whole stack ships as one **Declarative Automation Bundle** (`databricks.yml`). Deploying takes **two CLI commands**, and so does tearing it down.

| Product | Role |
|---|---|
| **Lakeflow Connect** (talk track) | Ingests ITSM, contact-centre, staffing and CRM feeds |
| **Lakeflow Spark Declarative Pipelines (SDP)** | Raw → Silver → Gold → Findings → AI insights (serverless, Photon) |
| **AI Functions** (`ai_query`) | Plain-language narration of findings and insights (cached and frozen) |
| **Lakeflow Jobs** | One-time setup, the paused nightly portfolio scan, pre-destroy cleanup |
| **Genie** | Two governed Genie agents: Service Ops (Delivery Manager) and Portfolio Commercial (Delivery VP) |
| **Unity Catalog** | Schema, volume, `mv_service` metric view, grants, lineage (tenant scoping is talk track only) |
| **Model Serving + MLflow** | LLM for the in-app Ask Genie agent; end-to-end tracing and feedback |
| **Lakebase** | Serverless Postgres for the live finding queue and write-back, declared in the bundle |
| **Databricks Apps** | The full-stack AppKit (React + Node) cockpit, built in the Apps container |

---

## Prerequisites

- **Databricks CLI ≥ 1.26**, authenticated against the target workspace. This is the **only** local tool needed to deploy. You do not need Node/npm, Python or psql: the app builds in the Apps container, and Lakebase and its grants are handled by the bundle and the setup job.
- A Unity Catalog workspace with **serverless compute** (jobs + SDP), **Lakebase** and **Databricks Apps** enabled.
- Permission to create schemas, volumes, pipelines, jobs, Genie agents, apps and Lakebase projects in the target catalog.
- A **SQL warehouse** (serverless or pro). Note its ID; you pass it as `warehouse_id`.
- A **Foundation Model API endpoint that supports the Responses API**. The default is `databricks-gpt-5-4`; models without the Responses API return 400. `ai_query` access is also needed for pipeline narration.
- **One free app slot** in the workspace's app quota.

Node.js 22+ is needed only for [local development](#running-the-app-locally-development).

---

## Repository Structure (Functional Summary)

```
databricks.yml              # The bundle: variables, schema, volume, pipeline, Lakebase
                            #   project, app (+ runtime config), 3 jobs
setup/setup.sh              # Thin wrapper: bundle deploy + bundle run sdi_setup
setup/teardown.sh           # Thin wrapper: bundle run sdi_cleanup + bundle destroy
setup/_vars.sh              # Shared variables for the two wrappers
data_generation/            # Synthetic data generator, Genie payload builders, validator
config/                     # Detection rules, focus segment, remediation playbook CSVs
pipeline/transformations/   # SDP SQL (00_rules → 04_gold_insights)
pipeline/freeze_narratives.sql  # Freezes AI narration into narrative_cache
pipeline/sync_lakebase.py   # Nightly job: mirrors gold findings into Lakebase
metric_view/mv_service.sql  # Governed KPI metric view
src/deploy/                 # Setup / cleanup job task notebooks
app/                        # AppKit Databricks App (React client + Node/Express server)
app/drizzle/                # Committed Lakebase migrations (applied at app boot)
```

---

## Step-by-Step Setup

### Step 1 — Choose your variables

All values are bundle variables (`databricks.yml`). Only `warehouse_id` is required.

| Variable | Default | Notes |
|---|---|---|
| `warehouse_id` | — (required) | SQL warehouse for app charts, Genie and the metric view |
| `app_name` | `dbgen-sdi-d849bb` | Must be unique in the workspace. Change it when deploying a second copy |
| `lakebase_project_id` | `sdi-d849bb` | Lakebase project the bundle creates (lowercase, digits, `-`) |
| `catalog` | `solution_builder` | Must already exist |
| `schema` | `demo_managed_services_incident_cockpit_d849bb` | Created by the bundle |

> **`dev` vs `prod` target:** `dev` is the default and uses `mode: development`. It prefixes the schema with `dev_<user>_` and job/pipeline names with `[dev <user>]`. App names are never prefixed. Use `-t prod` for a shared, persistent deployment.

You don't create a Lakebase database or set `DB_NAME` yourself. The bundle creates the project with its default `production` branch, its primary endpoint and the `databricks_postgres` database.

### Step 2 — Deploy and run setup

```bash
databricks bundle deploy        --var warehouse_id=<id> [--var app_name=<name>] [-t dev|prod]
databricks bundle run sdi_setup --var warehouse_id=<id> [--var app_name=<name>] [-t dev|prod]
```

Or use the wrapper, which runs the same two commands:

```bash
WAREHOUSE_ID=<id> [APP_NAME=<name>] [TARGET=prod] [CATALOG=..] [SCHEMA=..] ./setup/setup.sh
```

Both commands are idempotent and safe to re-run.

**1. `bundle deploy`** creates:
- the Unity Catalog schema and the `raw_data` volume;
- the SDP pipeline;
- the Lakebase project `sdi_lakebase` (PG 17, purged on destroy);
- the app, with its runtime `command`/`env`, user API scopes and its SQL warehouse + `postgres` bindings, all declared in `databricks.yml`;
- three jobs: `sdi_setup`, `sdi_portfolio_scan` (paused) and `sdi_cleanup`.

The Apps container then runs `npm install` → `npm run build` and starts the server. On first start the Drizzle migrations in `app/drizzle/` create the `app` schema in Lakebase. Until the setup job finishes, the app runs in a degraded state (no data, no Genie IDs).

**2. `bundle run sdi_setup`** runs these tasks in order:

| Task | What it does |
|---|---|
| `generate_data` | Writes synthetic source parquet to the `raw_data` volume |
| `publish_config` | Publishes the `config/` CSVs (detection rules, focus segment, remediation playbook) |
| `create_narrative_cache` | Creates the `narrative_cache` Delta table (outside the pipeline) |
| `run_pipeline` | Full SDP update: rules → silver → gold → findings → insights |
| `freeze_narratives` | Records the AI narration in `narrative_cache` so re-runs are deterministic |
| `deploy_metric_view` | Creates `mv_service` |
| `deploy_genie` | Creates or updates both Genie agents (only reuses a same-titled agent if all its tables are in this schema) |
| `grant_app_uc` | Grants the app's service principal `USE CATALOG` and read access on the schema |
| `grant_app_lakebase` | Grants the app's service principal Postgres privileges on the Lakebase database |
| `export_resources` | Writes the Genie IDs to `{catalog}.{schema}.app_settings` and restarts the app |

The app reads the Genie space IDs from `app_settings` at runtime. You don't need a finalize step, a rendered `app.yaml` or a redeploy.

### Step 3 — Verify the deployment

Use the bundle summary to list and open every resource:

```bash
databricks bundle summary --var warehouse_id=<id> [-t ...]
```

Check that:
- **Unity Catalog** — `{catalog}.{schema}` holds the `raw_data` volume, the `silver_*` / `gold_*` tables, `mv_service`, `narrative_cache` and `app_settings`.
- **Pipeline** — under **Jobs & Pipelines**, the latest update of *Service Delivery Intelligence Pipeline* succeeded.
- **Jobs** — *sdi_setup* shows a successful run, and *Nightly Portfolio Scan* has its schedule **paused**.
- **Genie** — *Service Ops (Delivery Manager)* and *Portfolio Commercial (Delivery VP)* exist and answer a sample question.
- **App** — under **Compute → Apps**, the app is **Running** and the Findings page shows three ranked findings.
- **Lakebase** — the project exists and the `app` schema contains the `findings`, `client_scorecard` and `remediation_paths` mirrors.

---

## Data: How It Is Sourced and Generated

### Synthetic data generation

All source data is **synthetic**; there are no external data dependencies. `data_generation/generate_data.py` (the `generate_data` task) generates:

- **31 clients** across **4 practices**: Financial Services, Healthcare & Life Sciences, Manufacturing, and Retail & Consumer.
- **Incident data** with a deliberate mis-triage wave after the ISO 20022 payments migration, affecting three Financial Services clients (Meridian Trust, Halstead Capital and Northwind Federal CU).
- **Staffing, contract (MSA/SOW), engagement and CRM data** consistent with the story.
- A **benchmark client**, Sterling Mutual, whose two-stage intake runs at lower handoffs per incident.

The generator **biases** behaviour, for example the mis-triage spike and scope creep on fixed-fee work. It never seeds gold values: every KPI is **computed by SQL** from the raw data.

### Data validation (optional, manual)

`data_generation/validate.sql` checks that the key story metrics fall inside their "story bands". Examples: a FND-01 handoffs-per-incident gap of 1.0–2.5 over the cohort, FND-01 credits exposed of $400K–$900K, and metric-view-vs-silver reconciliation. It is **not** a setup-job task. Run it locally (Python 3 + `databricks-sdk`):

```bash
python data_generation/run_validate.py --warehouse-id <id> \
    [--catalog <catalog>] [--schema <schema incl. any dev_<user>_ prefix>]
```

The runner substitutes your catalog.schema for the demo qualifier in the SQL file, the same way `run_sql_file.py` does in the setup job. It exits 0 if every check passes, 1 if any fails.

### Regenerating data

Re-running the whole setup job regenerates the data, re-runs the pipeline, re-freezes the narratives and refreshes Genie/grants/app settings:

```bash
databricks bundle run sdi_setup --var warehouse_id=<id>
```

To run one task with its downstream tasks, use `--only`, adding `+` after the key:

```bash
databricks bundle run sdi_setup --only generate_data+ --var warehouse_id=<id>
```

After a regeneration, click **Admin → Reset** in the app so the Lakebase mirror re-syncs from the new gold tables.

### Configuration data

| File | Purpose |
|---|---|
| `config/detection_rules.csv` | Rules that drive the portfolio-scan findings |
| `config/focus_segment.csv` | The client segment in focus for the Delivery Manager view |
| `config/remediation_playbook.csv` | Remediation options that are ranked and checked against MSA/SOW constraints |

The `publish_config` task publishes them and `00_rules.sql` / `01_silver.sql` read them.

---

## Pipeline Architecture

One serverless, Photon SDP pipeline. Every dataset is a materialized view.

```
00_rules.sql          → detection-rules registry + focus segment (from config)
01_silver.sql         → cleaned, typed silver tables (incidents + routing, interactions,
                        analysts, contracts, engagements, playbook, …)
02_gold.sql           → gold KPIs (incident daily, handoff weekly, SLA breach window,
                        client scorecard, cohort benchmark, practice/VP rollups, SLA exposure)
03_gold_findings.sql  → detection signals → ranked findings (ai_query narration),
                        root causes, remediation paths, VP findings
04_gold_insights.sql  → AI-narrated briefing insights
```

`ai_query` is called only when the `narrative_cache` table has no entry for the current evidence hash. `freeze_narratives.sql` runs after each update, so the same evidence always produces the same text.

The **metric view** `mv_service` is deployed after the pipeline.
- **Dimensions:** date, week, month, client, practice, domain, category, region, priority, is_affected.
- **KPIs:** incident count, handoffs per incident, FCR, MTTR, open backlog, SLA breaches/attainment, credits, mistriage rate, KB usage, auto-resolve and reopen rate.

---

## Nightly Portfolio Scan Job

`sdi_portfolio_scan` ("Nightly Portfolio Scan") is deployed with its schedule **PAUSED** (daily 04:12 UTC when enabled), because the demo runs against a pinned single scan day. To trigger it manually:

```bash
databricks bundle run sdi_portfolio_scan --var warehouse_id=<id> [-t dev|prod]
```

It runs three tasks:
1. `portfolio_scan` — refreshes the SDP pipeline.
2. `freeze_narratives` — re-freezes AI narration.
3. `sync_lakebase_mirror` — mirrors gold findings, scorecards and remediation paths into Lakebase, using the bundle's Lakebase project endpoint.

---

## Running the App Locally (Development)

This step needs Node.js 22+ and npm.

```bash
cd app
cp .env.template .env
databricks auth login --host https://<your-workspace>
./start.sh            # npm install + typegen + migrations + dev server
```

Fill in `.env` with the values from your deployment. `.env.template` describes each field.

| Variable | Value |
|---|---|
| `DATABRICKS_HOST` | Workspace URL |
| `DATABRICKS_WAREHOUSE_ID`, `WAREHOUSE_ID` | Your warehouse ID |
| `DEMO_CATALOG`, `DEMO_SCHEMA` | The deployed catalog/schema, including any `dev_<user>_` prefix |
| `PIPELINE_ID` | From `bundle summary` |
| `LAKEBASE_ENDPOINT` | `projects/<lakebase_project_id>/branches/production/endpoints/primary` |
| `PGHOST` | The endpoint's host |
| `PGDATABASE` | `databricks_postgres` |
| `PGPORT`, `PGSSLMODE` | `5432` and `require` |
| `GENIE_SPACE_ID` (optional) | Overrides the Delivery agent ID; otherwise it is read from `app_settings` |
| `GENIE_SPACE_VP_ID` (optional) | Overrides the Portfolio agent ID; otherwise it is read from `app_settings` |

Don't set `PGPASSWORD`. The app fetches short-lived Lakebase OAuth credentials itself, and `start.sh` rejects it. Your user needs Postgres access to the project.

Open `http://localhost:8765`. On first boot the server runs Drizzle migrations and syncs the gold mirror into Lakebase, which takes about 10–30 s. `start.sh` validates `.env` and prints errors you can act on, for example for a wrong URL format, unreplaced placeholders or `PGPASSWORD` being set.

**Schema changes:** after editing `app/server/db/schema.ts`, run `npm run db:generate` and commit the new numbered migration in `app/drizzle/`. Never delete and regenerate the folder: a fresh `0000` migration fails on a deployed database with `relation … already exists`.

---

## Deploying App Changes

The app is a standard Node app built in the Apps container from source. Nothing is pre-built locally.

```bash
databricks bundle deploy --var warehouse_id=<id> [-t prod]
```

The app's runtime config (start command, env vars, scopes and resource bindings) lives in `databricks.yml` under `resources.apps.sdi_app`. `app/app.yaml` and `app/app.yaml.template` are excluded from the bundle and used only by the Solution Builder demo deployment. So are `app/scripts/build-app.sh`, `deploy.sh`, `finalize_app.sh` and `lakebase_*.sh`; the bundle flow doesn't need any of them.

---

## Resetting the Demo

The **Admin** page (`/admin`) has a **Reset the demo** button. It wipes the app-owned Lakebase tables, which hold:
- finding status and decision log;
- tasks, escalations and briefings;
- drafts, chats, feedback and reports.

It then re-syncs the mirror from the gold Delta tables. The gold tables are untouched. It does **not** use Lakebase branching. The Admin page also shows a zero-state check that confirms the clean slate (`GET /api/admin/state`).

Use the button rather than calling `POST /api/admin/reset` directly. App endpoints sit behind Databricks Apps OAuth, so a plain `curl` with a PAT is not the supported path.

---

## Teardown

```bash
databricks bundle run sdi_cleanup --var warehouse_id=<id> [-t ...]
databricks bundle destroy         --var warehouse_id=<id> [-t ...]
# or: WAREHOUSE_ID=<id> [APP_NAME=..] [TARGET=..] ./setup/teardown.sh
```

1. **`sdi_cleanup`** removes what the setup job created outside the bundle's state:
   - Genie agents whose tables all sit in the bundle schema;
   - the app's MLflow traces experiment (`/Shared/solution_builder/<app_name>-agent-traces`);
   - the app SP's `USE CATALOG` grant.
2. **`bundle destroy`** removes everything else:
   - the app, the three jobs, and the pipeline with its tables;
   - the volume and the schema;
   - the Lakebase project, including its database and roles (`purge_on_delete: true`).

> **Safety:**
> - `bundle destroy` only deletes resources recorded in this bundle's deployment state.
> - Cleanup only trashes Genie agents whose tables are **all** in this catalog.schema.
> - Same-named resources owned by someone else are never touched.

---

## Key Configuration Files

| File | Purpose |
|---|---|
| `databricks.yml` | The bundle: variables, sync rules, schema/volume, pipeline, Lakebase project, app (`config`, `user_api_scopes`, resources) and the 3 job task chains |
| `app/config/app.json` | Runtime app config (JSONC, `${ENV}` placeholders): Genie IDs, agent model (`databricks-gpt-5-4`), MLflow experiment path, branding, data table names |
| `app/server/db/schema.ts` + `app/drizzle/` | Lakebase `app` schema (Drizzle ORM) and its committed migrations |
| `app/server/agent/serviceops.ts` | The Ask Genie agent: `query_data` (Delivery/Portfolio Genie), finding tools, `draft_remediation_plan` → approval → atomic `commit_remediation` |
| `data_generation/build_genie.py`, `build_genie_vp.py` | Genie agent payloads: tables, instructions, sample questions, example SQL |
| `src/deploy/*.py` | Setup and cleanup job tasks |

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `bundle deploy` rejects `postgres_projects` | CLI older than 1.26 | Upgrade the Databricks CLI |
| App deploy fails with an app-limit / quota error | The workspace is at its app quota | Delete an unused app, or deploy to another workspace |
| App crashes on boot with `relation "…" already exists` | Migrations were regenerated from scratch, so a new `0000` no longer matches the DB's history | Restore the committed `app/drizzle/` folder and redeploy. Add schema changes as new incremental migrations |
| App is up but shows no findings / Genie tabs say "not configured" | `sdi_setup` hasn't finished, or `export_resources` failed | Run `databricks bundle run sdi_setup`. The app picks up `app_settings` within about a minute |
| App logs show Postgres permission errors | `grant_app_lakebase` didn't run, or ran before the app's service principal existed | Re-run `databricks bundle run sdi_setup --only grant_app_lakebase` |
| Agent returns 403 "required scopes: model-serving" | User API scopes are missing on the deployed app | Check `user_api_scopes` under `resources.apps.sdi_app` in `databricks.yml` and redeploy. Users may need to re-consent |
| Agent errors with 400 BAD_REQUEST on every turn | The configured model doesn't support the Responses API | Use a Responses-API model (default `databricks-gpt-5-4`) in `app/config/app.json` → `agentModel` |
| Genie returns no data | The pipeline or metric view isn't deployed, or the user lacks SELECT on the schema | Re-run `sdi_setup`. Grant users SELECT on `{catalog}.{schema}`, because Genie runs as the user |
| `deploy_genie` fails | The job environment lacks a recent `databricks-sdk` | The `sdk_latest` environment pins `databricks-sdk>=0.114.0`; check the task's environment logs |
| `sync_lakebase_mirror` fails | The Lakebase project or endpoint is missing, or the job runner lacks Postgres access | Confirm the bundle's Lakebase project exists (`bundle summary`). The endpoint and database come from the bundle; no slug or branch variables are left to set |
| `start.sh` exits with validation errors | Placeholders in `.env`, or `PGPASSWORD` is set | Follow the printed messages and see `.env.template` |
