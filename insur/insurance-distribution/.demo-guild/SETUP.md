# FINS Insurance Distribution Demo — Setup Guide

## Overview

This demo showcases a **Databricks App** for insurance distribution optimization, built as a fully declarative **Databricks Asset Bundle (DAB)**. It demonstrates how a fictional insurer ("Haven Insurance" — an illustrative example) can unify captive agent management, non-captive agency distribution, Net Promoter Score (NPS) tracking, and AI-assisted agent workflows on the Databricks Data Intelligence Platform.

**Databricks products used:**
- **Databricks Apps** — hosts the Flask web application
- **AI/BI Dashboards (Lakeview)** — embedded analytics for captive, non-captive, agent, and NPS views
- **Genie Spaces** — natural-language data assistant for NPS and non-captive distribution queries
- **Unity Catalog** — governs all demo tables with fine-grained access control
- **Databricks SQL (Serverless Warehouse)** — powers all dashboard and app queries
- **Model Serving** — LLM endpoint used for AI-drafted agent emails
- **Databricks Workflows (Jobs)** — seed data job that creates and populates tables

**Key use-case themes:**
- Captive insurer: agent performance, request conversion, NPS tracking
- Non-captive insurer: agency distribution, lead prioritization, renewal management
- Agent/broker: request queue management, AI-generated personalized outreach emails, agent-matching approval workflow

---

## Prerequisites

| Requirement | Details |
|---|---|
| **Databricks CLI** | v0.250 or later — verify with `databricks --version` |
| **CLI profile** | One authenticated profile per target workspace: `databricks auth login --host <workspace-url> --profile <profile-name>` |
| **Python 3 + PyYAML** | Required for template rendering — verify with `python3 -c "import yaml"` |
| **Unity Catalog** | An existing catalog where you have `CREATE SCHEMA` privilege (or an existing schema where you have `CREATE TABLE`) |
| **SQL Warehouse** | A running SQL warehouse in the target workspace (defaults to `"Serverless Starter Warehouse"`; override via `warehouse_name` variable) |
| **Model Serving endpoint** | A Databricks-hosted chat model endpoint (defaults to `databricks-gpt-5-4-mini`; override via `model_endpoint` variable) |
| **Git clone** | Clone this repository locally |

---

## Repository Layout

```
├── databricks.yml              # Bundle root — variables, targets, no hardcoded hosts or IDs
├── resources/                  # Bundle resource definitions
│   ├── app.yml                 # Databricks App definition (command, env wiring, resource grants)
│   ├── dashboards.yml          # Four Lakeview dashboard resources + app service principal permissions
│   ├── data_seed_job.yml       # Workflow job that creates schema and loads seed data
│   ├── *.genie_space.yml       # Two Genie Space resource definitions
├── setup/
│   ├── setup.sh                # End-to-end setup script (render → deploy → seed → start app)
│   ├── teardown.sh             # Full teardown script (data → bundle destroy → cleanup)
│   ├── teardown_data.py        # Revokes grants, drops tables and schema
│   ├── bundle_vars.py          # Resolves per-target variable values from databricks.yml
│   ├── render_templates.py     # Splices catalog/schema/suffix into dashboard and Genie JSON templates
│   ├── export_data.py          # Re-exports DDL + CSV seed data from a source workspace
│   └── notebooks/
│       └── load_seed.py        # Seed notebook: CREATE SCHEMA IF NOT EXISTS, CREATE OR REPLACE TABLE, load CSV, grant access
├── src/app/                    # Flask application source
│   ├── app.py                  # Main Flask app — routes for analytics, NPS, Genie, broker-agent, approval, email generation
│   ├── dashboard_embedding.py  # OAuth token acquisition for Lakeview dashboard embedding
│   ├── genie_embedding.py      # Genie Spaces API client (start/continue conversation, poll results)
│   ├── url_helpers.py          # URL normalization helpers
│   ├── queries.yaml            # SQL query templates (parameterized by catalog/schema/suffix)
│   ├── config/queries.py       # Query configuration loader
│   ├── requirements.txt        # Pinned Python dependencies
│   └── templates/              # Jinja2 HTML templates (analytics, genie, broker-agent, approval, layout)
├── dashboards/                 # Lakeview dashboard JSON templates (table refs use {{TABLE_SUFFIX_ANCHOR}})
├── genie/                      # Genie Space JSON templates (table refs use {{TABLE_SUFFIX_ANCHOR}})
├── data/
│   ├── ddl/                    # CREATE TABLE DDL for all 14 tables (parameterized with {catalog}/{schema}/{table}/{suffix})
│   └── seed/                   # CSV seed data for all 14 tables
├── build/                      # Rendered templates output (git-ignored; created by render_templates.py)
├── tests/                      # Unit tests (URL construction, query config, no-hardcoded-values checks)
└── enablement/                 # Links to pitch deck, demo video, and demo script
```

---

## Data Model

All data is **fully synthetic** — names use `@example.net` emails, phone numbers are generated, and "Haven Insurance" is a fictional brand. The demo ships 14 Delta tables in Unity Catalog:

| Table | Description |
|---|---|
| `agent` | Agent profiles: name, expertise, location, supervisor, ratings, request count |
| `agent_activity` | Activity log per request: call, email, message events with timestamps |
| `assignment` | Agent-to-request assignment records with matching scores |
| `customer` | Customer master: name, region, NPS rating |
| `policy` | Active and historical policies: product, agent, premium, coverage, status |
| `product` | Product catalog: type and category |
| `region` | US region reference with lat/lon |
| `request` | Quote/renewal requests: status, amount, conversion flag, request type |
| `supervisor` | Supervisor master |
| `social_event` | Customer life events (used for renewal personalization) |
| `bi_customers` | Business insurance inbound leads with conversion probability |
| `bi_customers_hist` | Historical business insurance policies (renewal tracking) |
| `pi_customers` | Personal insurance inbound leads with conversion probability |
| `pi_customers_hist` | Historical personal insurance policies |

Tables are created as Delta tables in Unity Catalog under `{catalog}.{schema}`, with an optional `{suffix}` appended to each table name for target isolation (e.g., `_dev` when sharing a schema).

---

## Bundle Targets

The bundle defines three targets in `databricks.yml`. The workspace for each target is determined by the CLI profile you pass — no hosts are stored in the bundle.

| | `dev` | `test` | `prod` |
|---|---|---|---|
| **Catalog** | `financial_services` (illustrative) | `insurance_demo_catalog` (illustrative) | `insur_prod` (illustrative) |
| **Schema** | `insurance_distribution` | `insurance_distribution` | `insurance_distribution` |
| **Table suffix** | `_dev` | _(none)_ | _(none)_ |
| **Warehouse (by name)** | `Shared Endpoint` | `Serverless Starter Warehouse` | `Serverless Starter Warehouse` |
| **Teardown drops schema** | No (shared schema) | Yes | Yes |
| **App name** | `fins-ins-distribution-dev` | `fins-ins-distribution-test` | `fins-ins-distribution-prod` |

> **Note:** The catalog and schema names above are illustrative examples from the repo's default configuration. You can override any variable at deploy time — see [Overriding Variables](#overriding-variables).

---

## Step-by-Step Setup from Scratch

### 1. Authenticate the Databricks CLI

```bash
databricks auth login --host <your-workspace-url> --profile <your-profile-name>
databricks auth status --profile <your-profile-name>   # verify
```

### 2. Verify Prerequisites

```bash
databricks --version          # must be v0.250+
python3 -c "import yaml; print('PyYAML OK')"
```

### 3. Configure Your Target (if adding a new workspace)

If you are deploying to a workspace not already covered by `dev`, `test`, or `prod`, add a target block to `databricks.yml`:

```yaml
targets:
  my-target:
    mode: development
    variables:
      catalog_name: "{catalog}"        # must already exist
      schema_name: "{schema}"
      table_suffix: ""
      warehouse_name: "Serverless Starter Warehouse"
```

Any variable can also be overridden at deploy time without editing the file — see [Overriding Variables](#overriding-variables).

### 4. Run Setup

The setup script is the single entry point. It is **idempotent** — safe to re-run at any time.

```bash
./setup/setup.sh <target> <profile>
```

**Example** (using the `test` target with a profile named `my-workspace`):
```bash
./setup/setup.sh test my-workspace
```

**What setup.sh does, in order:**

1. **Renders templates** — calls the template rendering script to splice `{catalog}`, `{schema}`, and `{suffix}` into all dashboard JSON and Genie Space JSON files, writing output to `build/`.

2. **Detects missing tables** — checks whether the seeded tables already exist in Unity Catalog.

3. **First-run bootstrap** (if tables are missing):
   - Renders Genie Space templates with empty table lists (the Genie API requires tables to exist before they can be referenced).
   - Runs `databricks bundle deploy` to create the app, dashboards, Genie Spaces, and seed job.
   - Runs `databricks bundle run seed_data` — the seed workflow job creates the schema if missing, creates all 14 tables via DDL, loads CSV data, and grants `SELECT` on each table to the app's service principal.
   - Re-renders templates with full table references and runs `databricks bundle deploy` again.

4. **Subsequent runs** (tables already exist): renders templates and runs `databricks bundle deploy` only.

5. **Starts the app** — runs `databricks bundle run ins_distribution`, which creates a new app deployment applying the command and environment configuration from `resources/app.yml`, then starts the app.

**To force a seed data reload** (e.g., after updating CSV files):
```bash
./setup/setup.sh <target> <profile> --seed
```

### 5. Get the App URL

```bash
databricks apps get <app-name> --profile <profile>
```

Where `<app-name>` follows the pattern `fins-ins-distribution-<target>` (e.g., `fins-ins-distribution-test`).

---

## How the App Is Wired (No Manual Steps)

All resource IDs, credentials, and access grants are wired automatically by the bundle — nothing is hardcoded in the application source.

| Need | How it is provided |
|---|---|
| Warehouse ID | `sql_warehouse` app resource in `resources/app.yml`; injected as `DATABRICKS_WAREHOUSE_ID` via `value_from: warehouse` |
| Dashboard IDs | Resolved from `${resources.dashboards.*.id}` at bundle deploy time; injected as `DATABRICKS_DASHBOARD_ID_*` env vars |
| Genie Space IDs | `genie_space` app resources; injected as `DATABRICKS_GENIE_SPACE_ID_*` via `value_from` |
| Model endpoint access | `serving_endpoint` app resource; endpoint name injected as `MODEL_ENDPOINT` via `value_from: llm` |
| Catalog and schema names | `CATALOG_NAME` and `SCHEMA_NAME` env vars set from bundle variables |
| Table suffix | `TABLE_SUFFIX` env var (empty string for prod/test, `_dev` for dev target) |
| OAuth for dashboard/Genie embedding | `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` injected automatically by the Databricks Apps runtime |
| Workspace URL | `DATABRICKS_HOST` injected automatically by the Databricks Apps runtime |
| Table read access | Seed job grants `SELECT` on each table to the app's service principal; `USE CATALOG` / `USE SCHEMA` grants attempted (failures are warnings only) |
| Dashboard CAN_RUN | App service principal granted `CAN_RUN` on all four dashboards via `resources/dashboards.yml` |
| Genie CAN_RUN | App service principal granted `CAN_RUN` on both Genie Spaces via `resources/app.yml` |

---

## Overriding Variables

Any bundle variable can be overridden at deploy time using the `BUNDLE_VAR_<NAME>` environment variable convention (matching the Databricks CLI):

```bash
# Override the warehouse by name
BUNDLE_VAR_warehouse_name="My Warehouse" ./setup/setup.sh <target> <profile>

# Override the warehouse by ID directly
BUNDLE_VAR_warehouse_id=<warehouse-id> ./setup/setup.sh <target> <profile>

# Override catalog and schema
BUNDLE_VAR_catalog_name=<catalog> BUNDLE_VAR_schema_name=<schema> ./setup/setup.sh <target> <profile>

# Override the model endpoint
BUNDLE_VAR_model_endpoint=<endpoint-name> ./setup/setup.sh <target> <profile>
```

---

## Deploying Manually (Without setup.sh)

If you prefer to run steps individually:

```bash
# 1. Render dashboard and Genie templates for your target
python3 setup/render_templates.py <target>

# 2. Deploy all bundle resources (app, dashboards, Genie Spaces, seed job)
databricks bundle deploy -t <target> -p <profile>

# 3. Run the seed data job (first time, or to reload data)
databricks bundle run seed_data -t <target> -p <profile>

# 4. Start the app
databricks bundle run ins_distribution -t <target> -p <profile>
```

---

## Data Sourcing and Seed Data

### How the data is structured

All 14 tables are defined by DDL files (one per table) using parameterized placeholders `{catalog}`, `{schema}`, `{table}`, and `{suffix}`. The seed notebook resolves these at runtime from the job parameters passed by the bundle.

### How seed data is loaded

The seed workflow job runs a Databricks notebook on serverless compute. For each table it:
1. Reads the DDL file and formats it with the target catalog, schema, and suffix.
2. Executes `CREATE OR REPLACE TABLE` to (re)create the table.
3. Reads the corresponding CSV file using Spark with the table's DDL schema enforced.
4. Writes the data with `mode("overwrite")`.
5. Grants `SELECT` on the table to the app's service principal.

The notebook also runs `CREATE SCHEMA IF NOT EXISTS` before processing any tables, so a clean workspace requires no manual pre-steps.

### How to regenerate/refresh seed data from a source workspace

If you have a source workspace with updated data and want to re-export DDL and CSV files:

```bash
python3 setup/export_data.py \
  --profile <source-profile> \
  --warehouse-id <source-warehouse-id> \
  --catalog <source-catalog> \
  --schema <source-schema>
```

This script:
- Queries `SHOW CREATE TABLE` for each of the 14 tables and writes parameterized DDL to `data/ddl/`.
- Exports all rows via the SQL Statements API (following pagination chunks) and writes CSV files to `data/seed/`.
- Handles large result sets by following `next_chunk_index` links to ensure no rows are silently dropped.

After re-exporting, commit the updated files and re-run setup with `--seed` to reload.

---

## Verification Checklist

After setup completes, open the app URL and verify each view:

- [ ] `/analytics?app=cap` — Captive insurer dashboard embeds and shows agent distribution data
- [ ] `/analytics?app=ncap` — Non-captive dashboard embeds and shows agency distribution data
- [ ] `/analytics?app=agent` — Agent dashboard embeds and shows per-agent request data
- [ ] `/nps` — NPS dashboard embeds and shows promoter/detractor/NPS score metrics
- [ ] `/genie?app=cap` — Genie conversation returns answers from NPS/captive tables
- [ ] `/genie?app=ncap` — Genie conversation returns answers from non-captive tables
- [ ] `/broker-agent` — Request queue loads for the default agent; clicking a row generates an AI-drafted email
- [ ] `/approval` — Agent matching table and agent availability table load; approve button works
- [ ] Email generation on `/broker-agent` returns text from the model endpoint

---

## Teardown

```bash
./setup/teardown.sh <target> <profile>
```

**What teardown.sh does, in order:**

1. Renders templates (required because the bundle config references `build/`).
2. Runs the data teardown script, which:
   - Revokes `USE CATALOG` and `USE SCHEMA` grants from the app's service principal.
   - Drops all 14 seeded tables (`DROP TABLE IF EXISTS`).
   - Drops the schema with `RESTRICT` (so it never deletes objects setup did not create), unless `teardown_drop_schema` is `"false"` for the target (e.g., `dev` shares a schema).
3. Runs `databricks bundle destroy --auto-approve`, which removes the app and its service principal, all four dashboards, both Genie Spaces, the seed job, and the bundle's workspace files.
4. Waits for the app deletion to complete (the Databricks Apps API deletes asynchronously; the app name cannot be reused until deletion finishes).
5. Removes the local `build/` directory.

> **Note:** The catalog is never created or dropped by setup or teardown — it must already exist before setup and is left untouched after teardown.

The sequence `setup → teardown → setup` is fully supported and ends in a working demo.

---

## Running Tests

```bash
python3 -m pytest -q tests/
```

The test suite covers:
- URL normalization and dashboard embed URL construction (trailing-slash handling)
- Query configuration loading and table suffix substitution
- Genie Space ID resolution from environment variables
- A static analysis check that no workspace hosts, warehouse IDs, resource IDs, or user paths are hardcoded in the application source

---

## Enablement Assets

| Asset | Description |
|---|---|
| **Pitch deck** | Business problem, value proposition, and architecture for insurance distribution |
| **Demo video** | 9-minute end-to-end walkthrough of the app |
| **Demo script** | Talk track and click path, page by page |

See `enablement/README.md` for links. All assets are viewable by anyone with a `databricks.com` account.

**Before presenting:**
1. Deploy the demo: `./setup/setup.sh <target> <profile>`
2. Open the app URL and walk the verification checklist above.
3. Follow the demo script, using the video as a pacing reference.