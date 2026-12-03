# NextGen Life — Financial Close Management Platform: Setup Guide

## Overview

This demo showcases a full-stack life insurance financial close acceleration platform built on Databricks. It models a fictitious $50B life carrier compressing its financial close cycle from 15 days to 7 days using Delta Live Tables (DLT) pipelines, a Mosaic AI exception agent, AI/BI dashboards, a Genie room, and a Databricks App serving five distinct user personas.

**Key capabilities demonstrated:**
- Automated multi-source reconciliation (reinsurance, GL/actuarial, investment accruals) via DLT
- AI-powered exception diagnosis reducing analyst investigation from hours to seconds
- LDTI/ASC 944 CSM roll-forward across 96 cohorts in parallel
- Persona-specific views (CFO, Controller, Reinsurance Analyst, Chief Actuary, Finance Engineering) served through a Streamlit-based Databricks App
- Natural-language close queries via a Genie room backed by Gold-layer Delta tables

---

## Architecture

```
Source Systems (synthetic)     Bronze (DLT)                  Silver (DLT)                    Gold (DLT)
──────────────────────────     ────────────                  ────────────                    ──────────
Policy Admin (FAST/CSC) ──► bronze_policy_transactions ──► silver_reinsurance_recon ──► gold_close_summary
GL (SAP-S4HANA) ────────► bronze_gl_entries           ──► silver_investment_recon  ──► gold_workstream_health
Actuarial (AXIS) ───────► bronze_actuarial_reserves   ──► silver_gl_actuarial_recon──► gold_csm_waterfall
Ceded Ledger ───────────► bronze_reinsurance_ceded    ──► silver_recon_breaks      ──► gold_reinsurance_variance_by_treaty
Reinsurer Bordereaux ───► bronze_reinsurer_bordereaux ──► silver_ldti_cohorts      ──► gold_recon_breaks_by_type
Bloomberg/Custodian ────► bronze_investment_accruals
```

The Databricks App reads from Gold-layer Delta tables. The Mosaic AI exception agent queries Silver/Bronze tables directly via the Databricks SQL Statement Execution API.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| Databricks workspace with Unity Catalog enabled | Required for schema, grants, and Delta table governance |
| SQL Warehouse (serverless recommended) | Used by the app, setup job, and dashboard |
| Databricks CLI v0.200+ configured | `databricks configure` with your workspace host and token |
| Databricks Asset Bundles (DAB) support | Included in CLI v0.200+ |
| Python 3.10+ (local) | For running the dashboard creation script locally if needed |
| `users` group or equivalent | The bundle grants `CAN_VIEW`/`CAN_USE` to the `users` group on all resources |

---

## Repository Structure

```
.
├── databricks.yml                        # DAB bundle definition — variables, targets
├── resources/
│   ├── schema.yml                        # Declarative Unity Catalog schema + grants
│   ├── pipeline.yml                      # DLT pipeline (Bronze → Silver → Gold)
│   ├── jobs.yml                          # Close Orchestrator + Synthetic Data jobs
│   ├── setup_job.yml                     # Environment setup + teardown jobs
│   └── app.yml                           # Databricks App resource definition
├── 00_generate_synthetic_data.py         # Synthetic data generation notebook
├── 01_dlt_bronze_ingestion.py            # DLT Bronze layer — raw ingestion
├── 02_dlt_silver_reconciliation.py       # DLT Silver layer — recon & break detection
├── 03_dlt_gold_close_metrics.py          # DLT Gold layer — close KPIs & aggregations
├── 04_exception_agent.py                 # Mosaic AI exception agent (tool-calling)
├── 05_ldti_csm_rollforward.py            # LDTI ASC 944 CSM roll-forward calculation
├── 06_close_orchestrator.py              # Close workstream orchestrator notebook
├── create_dashboard.py                   # AI/BI Lakeview dashboard creation script
├── app/
│   ├── app.py                            # Streamlit app — 5 personas
│   ├── app.yaml                          # Databricks App runtime config + env vars
│   └── requirements.txt                  # Python dependencies for the app
├── src/setup/
│   ├── 00_init_catalog.py                # Idempotent setup: catalog, schema, SP grants, env sync
│   └── 01_teardown.py                    # Idempotent teardown: drop tables, revoke grants
├── dashboard/
│   └── close_dashboard.sql               # SQL queries backing the AI/BI dashboard tiles
├── genie/
│   ├── genie_context_instructions        # Instructions to paste into the Genie space description
│   └── genie_room_setup                  # Step-by-step Genie room configuration guide
└── DEMO_SCRIPT.md                        # Full 15-minute demo narrative
```

---

## Step-by-Step Setup

### Step 1 — Configure the Databricks CLI

```bash
databricks configure
# Enter your workspace host (e.g. https://<instance>.cloud.databricks.com)
# Enter your personal access token
```

Verify connectivity:

```bash
databricks workspace list /
```

---

### Step 2 — Set Bundle Variables

The bundle uses the following variables (defined in `databricks.yml`). Override them per target or pass on the command line:

| Variable | Description | Default (dev target) |
|---|---|---|
| `catalog` | Unity Catalog catalog to deploy into | *(set per target)* |
| `schema` | Schema name for close demo data | `close_demo` |
| `warehouse_id` | SQL Warehouse ID for the app and setup job | *(set per target)* |
| `source_catalog` | Source catalog for raw tables (same as `catalog` for standalone) | *(set per target)* |
| `app_name` | Deployed app name (must be unique per workspace) | *(set per target)* |
| `workspace_host` | Databricks workspace URL (no trailing slash) | *(required)* |

For a standalone deployment (no shared source catalog), set `source_catalog` equal to `catalog`.

To override variables at deploy time:

```bash
databricks bundle deploy \
  --var="catalog={your_catalog}" \
  --var="warehouse_id={your_warehouse_id}" \
  --var="workspace_host=https://{your_instance}.cloud.databricks.com"
```

---

### Step 3 — Deploy the Bundle

Deploy all resources (schema, DLT pipeline, jobs, app) to the `dev` target (default):

```bash
databricks bundle deploy
```

To deploy to the `prod` target:

```bash
databricks bundle deploy --target prod
```

This creates:
- The Unity Catalog schema (`{catalog}.{schema}`) with `USE_SCHEMA` and `SELECT` grants for workspace users
- The DLT pipeline (`close_pipeline`) containing all three pipeline notebooks (Bronze, Silver, Gold)
- The Close Orchestrator job and Synthetic Data Generator job
- The Environment Setup and Teardown jobs
- The Databricks App resource

> **Note:** The `USE CATALOG` grant on the parent catalog cannot be declared in `schema.yml` (the catalog is externally managed). The setup job handles this at runtime — see Step 4.

---

### Step 4 — Run the Environment Setup Job

The environment setup job performs four idempotent steps:
1. Creates the catalog and schema if they do not exist
2. Optionally creates mirror views from a source catalog
3. Grants the app's service principal `USE CATALOG`, `USE SCHEMA`, `SELECT`, and `CAN_USE` on the SQL warehouse
4. Grants the app SP `CAN_VIEW`/`CAN_READ` on the pipeline, jobs, dashboard, and Genie space, then pushes all resource IDs as environment variables to the running app

Run it via the bundle:

```bash
databricks bundle run environment_setup
```

Or trigger it from the Databricks Jobs UI: look for the job named `[dev] NextGen Life — Environment Setup`.

---

### Step 5 — Generate Synthetic Data

The synthetic data generation notebook creates all Delta tables needed for the demo, including intentionally seeded reconciliation breaks that drive the narrative:

| Table | Approximate Rows | Intentional Breaks |
|---|---|---|
| Policy transactions | 5,000 | — |
| GL entries | ~2,400 | 1 reserve mismatch |
| Actuarial reserves | 96 cohorts | 1 GL mismatch |
| Reinsurance ceded claims | ~803 | 3 breaks seeded |
| Reinsurer bordereaux | ~803 | 3 mismatches (~$2.3M total) |
| Investment accruals | ~601 | 1 custodian gap |
| Recon breaks | 5 | Pre-seeded summary |
| Close status | 8 workstreams | 2 at-risk |
| CSM roll-forward | 96 cohorts | — |

The notebook accepts `catalog` and `schema` as parameters (passed automatically by the bundle job). To run it as a standalone job:

```bash
databricks bundle run synthetic_data
```

Or trigger the job named `[dev] NextGen Life — Generate Synthetic Data` from the Jobs UI.

To regenerate data (e.g. to reset the demo state), re-run the same job — all writes use `mode("overwrite")`.

**How the data is generated:** The notebook uses PySpark to create DataFrames with deterministic random seeds (`random.seed(42)`), covering realistic insurance domain objects: policy transactions across six product types, GL postings simulating SAP output, actuarial reserve cohorts simulating AXIS output, reinsurance ceded claims and reinsurer bordereaux with deliberate treaty mapping errors and timing differences, investment accruals with a custodian reporting gap, and a pre-seeded recon breaks summary table. All tables are written as Delta tables to `{catalog}.{schema}`.

---

### Step 6 — Run the DLT Pipeline

The DLT pipeline processes data through three layers (Bronze → Silver → Gold) using the three pipeline notebooks. It is configured as a serverless, non-continuous pipeline with Photon enabled.

Run via the bundle:

```bash
databricks bundle run close_pipeline
```

Or trigger it from the Pipelines UI: look for `[dev] NextGen Life — Close Pipeline`.

The pipeline reads source tables from `{source_catalog}.{schema}` (configured via pipeline parameters `source_catalog` and `source_schema`) and writes DLT-managed tables to `{catalog}.{schema}`.

**Pipeline DAG summary:**

```
Bronze (raw ingestion with quality checks)
  └─► Silver (reconciliation logic, break detection, LDTI cohort classification)
        └─► Gold (close KPIs, workstream health, CSM waterfall, reinsurance variance)
```

To run the full close sequence (pipeline → exception agent → LDTI roll-forward → orchestrator) in one job:

```bash
databricks bundle run close_orchestrator
```

---

### Step 7 — Create the AI/BI Dashboard

The dashboard creation script uses the Databricks SDK to programmatically create and publish a five-page Lakeview dashboard backed by Gold-layer Delta tables.

Set the required environment variables, then run the script:

```bash
export DATABRICKS_HOST=https://{your_instance}.cloud.databricks.com
export DATABRICKS_WAREHOUSE_ID={your_warehouse_id}
export DATABRICKS_CATALOG={your_catalog}
export DATABRICKS_SCHEMA={your_schema}

python create_dashboard.py
```

The script outputs the dashboard ID and URL. Copy the dashboard ID — you will need it for the Genie room setup and to pass back into the environment setup job (Step 4) if you want the app to embed the dashboard.

To update the app with the dashboard ID after creation, re-run the environment setup job with the `dashboard_id` parameter populated, or update the app environment variable `DATABRICKS_DASHBOARD_ID` directly in the App configuration UI.

---

### Step 8 — Set Up the Genie Room

1. In the Databricks UI, navigate to **AI/BI → Genie** and create a new Genie space.
2. Add the Gold-layer tables from `{catalog}.{schema}` as trusted data sources (at minimum: `gold_close_summary`, `gold_workstream_health`, `gold_recon_breaks_by_type`, `gold_reinsurance_variance_by_treaty`, `gold_csm_waterfall`, and `close_status`).
3. Set the SQL warehouse to the same warehouse used by the app.
4. Paste the context instructions from the Genie context instructions file into the Genie space description field.
5. Follow the detailed configuration steps in the Genie room setup guide.
6. Copy the Genie space ID and pass it to the environment setup job (or set `DATABRICKS_GENIE_SPACE_ID` in the app environment) so the CFO Genie tab in the app can embed it.

---

### Step 9 — Deploy and Start the Databricks App

The app is defined in `resources/app.yml` and its source code lives in the `app/` directory. The bundle deploys the app resource; you then start it from the Apps UI or CLI.

Deploy (included in `databricks bundle deploy` from Step 3):

```bash
databricks bundle deploy
```

Start the app from the Databricks UI (**Compute → Apps → [app name] → Start**), or via the CLI:

```bash
databricks apps start {your_app_name}
```

The app reads all configuration from environment variables (set by the environment setup job in Step 4). Required variables:

| Variable | Description |
|---|---|
| `DATABRICKS_HOST` | Workspace URL |
| `DATABRICKS_WAREHOUSE_ID` | SQL Warehouse ID |
| `DATABRICKS_CATALOG` | Unity Catalog catalog |
| `DATABRICKS_SCHEMA` | Schema name |

Optional variables (features degrade gracefully if absent):

| Variable | Description |
|---|---|
| `DATABRICKS_DASHBOARD_ID` | AI/BI dashboard ID for embedded view |
| `DATABRICKS_GENIE_SPACE_ID` | Genie space ID for CFO Genie tab |
| `DATABRICKS_PIPELINE_ID` | DLT pipeline ID for pipeline controls tab |
| `DATABRICKS_JOB_ORCHESTRATOR` | Close Orchestrator job ID |
| `DATABRICKS_JOB_SYNTH_DATA` | Synthetic Data job ID |
| `DATABRICKS_JOB_EXCEPTION` | Exception Agent job ID (if run separately) |
| `DATABRICKS_JOB_LDTI` | LDTI job ID (if run separately) |
| `DATABRICKS_MODEL` | Model Serving endpoint name (default: `databricks-claude-sonnet-4-6`) |

The app runs Streamlit via the command defined in `app/app.yaml`:

```yaml
command:
  - streamlit
  - run
  - app.py
```

App dependencies are declared in `app/requirements.txt`:

```
streamlit>=1.35.0
plotly>=5.22.0
pandas>=2.0.0
openai>=1.30.0
databricks-sdk>=0.28.0
```

---

## Teardown

To reset the demo (drop all tables, revoke SP grants, optionally drop the schema):

```bash
databricks bundle run environment_teardown
```

The teardown job accepts a `drop_schema` parameter (`true`/`false`, default `false`). To drop the schema entirely:

Trigger the job from the UI and set `drop_schema=true` in the job parameters, or edit `resources/setup_job.yml` to change the default before running.

---

## Running the Demo

### Pre-flight Checklist

Before presenting, verify:

- [ ] Synthetic data generated (all 9 tables present in `{catalog}.{schema}`)
- [ ] DLT pipeline has completed at least one successful run (Gold tables populated)
- [ ] AI/BI dashboard created and published
- [ ] Genie room configured with context instructions and Gold tables added
- [ ] App is running and healthy (green status in Apps UI)
- [ ] All app environment variables populated (check via App config UI)
- [ ] SQL warehouse is running (warm it up by running a query)

### Demo Flow (15 minutes)

The app presents a persona selector landing page. Navigate through personas in this order for the standard demo:

| Persona | Key Screen | Core Talking Point |
|---|---|---|
| **CFO** | Close Dashboard → AI/BI Dashboard | Day 6 of 7-day close; 8 days saved vs. 15-day legacy baseline |
| **CFO** | CFO Genie tab | Plain-English queries against live Delta tables; no SQL required |
| **Controller** | Exception Agent | BRK-0047 ($2.1M treaty mapping error) diagnosed in ~60 seconds vs. half a day |
| **Chief Actuary** | LDTI / CSM tab | 96-cohort CSM roll-forward in 4 hours vs. 72-hour legacy sequential run |
| **Finance Engineering** | Pipeline Controls | Architecture diagram; trigger pipeline/job runs from the app |

Full talking points, objection handling, and navigation cues are in `DEMO_SCRIPT.md`.

### Re-running / Refreshing Data

To reset the demo state to Day 6 with all breaks open:

```bash
databricks bundle run synthetic_data   # regenerates all source tables
databricks bundle run close_pipeline   # re-runs DLT Bronze → Silver → Gold
```

The close orchestrator job can also be triggered from the Finance Engineering persona's Pipeline Controls tab within the app itself.

---

## Key Demo Metrics (Illustrative — based on synthetic data)

| Metric | Legacy | With Databricks |
|---|---|---|
| Close cycle | 15 business days | 7 business days |
| Reinsurance reconciliation | 3 days | Hours (automated DLT) |
| LDTI CSM calculation | 72 hours | ~4 hours (parallel Spark) |
| Exception diagnosis | 4 hours (analyst) | ~60 seconds (AI agent) |
| Auto-resolution rate | 0% | ~40% of breaks |

These figures are illustrative, derived from the synthetic demo scenario. Actual results will vary by carrier.

---

## Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| App shows "Missing required env var" | Environment setup job not run, or app not restarted after env sync | Run `databricks bundle run environment_setup`; restart the app |
| DLT pipeline fails with "source_catalog not found" | `source_catalog` variable not set or catalog does not exist | Verify `--var="source_catalog={catalog}"` matches an existing catalog |
| Gold tables empty after pipeline run | Synthetic data not generated before pipeline run | Run `synthetic_data` job first, then re-trigger the pipeline |
| Genie tab shows blank / error | `DATABRICKS_GENIE_SPACE_ID` not set, or SP lacks `CAN_VIEW` on the space | Re-run environment setup after setting `genie_space_id`; verify Genie space permissions |
| Exception agent returns no results | Model Serving endpoint name incorrect or not accessible | Verify `DATABRICKS_MODEL` env var matches an available endpoint in your workspace |
| `USE CATALOG` grant fails in setup job | Catalog is externally managed and your token lacks `MANAGE` on it | Grant `USE CATALOG` manually: `GRANT USE CATALOG ON CATALOG \`{catalog}\` TO \`{sp_client_id}\`` |