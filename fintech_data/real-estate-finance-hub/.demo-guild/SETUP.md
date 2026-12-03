# Real Estate Finance Intelligence Hub — Setup

## Overview

This is a **self-contained Databricks Asset Bundle**. The star-schema seed data ships in-repo (`setup/seed_data/*.parquet`), so it deploys into **any** Unity Catalog workspace with no dependency on a source workspace or pre-existing catalog. The target host and auth come from the CLI profile you pass at deploy time — nothing workspace-specific is hardcoded in `databricks.yml`.

---

## Prerequisites

Before deploying, confirm the following in the **target workspace**:

| Requirement | Notes |
|---|---|
| **Unity Catalog enabled** | The catalog is created using the metastore's default managed storage — no cloud path required |
| **Serverless SQL warehouse** | You will pass its ID at deploy time; it has no default |
| **Claude Foundation Model endpoint** | Default: `databricks-claude-sonnet-4-6`; override with `--var llm_endpoint=<name>` if named differently in your workspace |
| **Databricks CLI authenticated** | Run `databricks auth login --profile <profile>` against the target workspace |
| **`CREATE CATALOG` privilege** (or an existing catalog) | The data-build script attempts `CREATE CATALOG IF NOT EXISTS`; if the catalog already exists this step is skipped gracefully |

**Python dependencies** (for local runs and the grant script):

```bash
pip install databricks-sql-connector==4.2.5 databricks-sdk==0.90.0
```

The full app dependency list is in `requirements.txt`.

---

## How the Data Is Sourced

All data is **synthetic** — no real customer data is included. The source of truth is a prod-modeled property general-ledger **star schema** committed as Parquet files in `setup/seed_data/`:

| File | Rows | Role |
|---|---|---|
| GL fact table | ~65,000 | Posted GL transactions (2022–2026) |
| Property dimension | 90 | Property attributes, market assignment |
| Geography dimension | 8 | Market / region mapping |
| Account hierarchy | 14 | Chart of accounts (revenue/expense mapping) |

These files are committed intentionally so the bundle is fully self-contained. The data-build script (`setup/01_build_data.py`) then:

1. Creates `{catalog}.{schema}` and a staging Unity Catalog Volume
2. Uploads the Parquet files into the Volume via the Files API
3. Loads the star schema into Delta tables
4. **Derives ~19 application tables** by SQL from the star schema — monthly financials, revenue/expense transactions, property master, acquisition pipeline, agent run history, saved scenarios, audit trail, and more
5. Seeds agent/scenario output tables with realistic demo rows

The data-build step is **idempotent** (`CREATE OR REPLACE` / `CREATE … IF NOT EXISTS`) — safe to re-run.

---

## Deploy in 4 Steps

```bash
cd real-estate-finance-hub

# ── Step 1: Deploy the bundle ──────────────────────────────────────────────
# Host + auth come from the CLI profile. Pass your target catalog, schema,
# and serverless SQL warehouse ID. warehouse_id has no default — it is required.
databricks bundle deploy -t dev -p <profile> \
  --var catalog={catalog} \
  --var schema={schema} \
  --var warehouse_id={warehouse-id}

# ── Step 2: Seed the data + build the embedded dashboard ──────────────────
# Creates the catalog/schema/volume, uploads the bundled Parquet, loads the
# star schema, derives all ~19 app tables, and publishes the AI/BI dashboard.
# Prints DASHBOARD_ID at the end — note it for Step 3.
databricks bundle run seed_job -t dev -p <profile>

# ── Step 2b: Grant the app's service principal access to the seeded data ──
# A Databricks App runs as its own service principal (NOT as you). Without
# this grant the app connects but every query returns empty and agent
# write-backs silently no-op.
cd setup
export DATABRICKS_CONFIG_PROFILE=<profile>
export RFH_WAREHOUSE_ID={warehouse-id}
python 03_grant_access.py \
  --catalog {catalog} \
  --schema {schema} \
  --warehouse-id {warehouse-id} \
  --app-name real-estate-finance-hub
cd ..

# ── Step 3: Set workspace-specific env vars in app.yaml ───────────────────
# Edit app.yaml and fill in the values below, then save:
#
#   RFH_WAREHOUSE_ID   = {warehouse-id}                        (required)
#   RFH_WORKSPACE_HOST = https://{workspace}.cloud.databricks.com
#   RFH_WORKSPACE_ID   = {workspace-org-id}   # the ?o= value in the URL
#   RFH_DASHBOARD_ID   = {id printed by seed_job}
#   RFH_GENIE_SPACE_ID = {genie-space-id}     # optional; app degrades gracefully without it
#
# The BRAND_* vars in app.yaml control all customer-facing copy — see
# "Re-skinning for a customer" below.

# ── Step 4: Redeploy (picks up the updated env) and start the app ─────────
databricks bundle deploy -t dev -p <profile> --var warehouse_id={warehouse-id}
databricks bundle run finance_hub -t dev -p <profile>
```

**Variable defaults** (if `--var` is omitted):

| Variable | Default |
|---|---|
| `catalog` | `real_estate_finance_hub` *(illustrative example)* |
| `schema` | `finance` |
| `llm_endpoint` | `databricks-claude-sonnet-4-6` |
| `warehouse_id` | *(none — must be supplied)* |

The five scheduled agent jobs deploy **paused** so a fresh workspace does not fire them before the data exists. Unpause them individually in the Databricks Jobs UI when ready.

---

## Run the Data Build Locally (Optional)

The seed step can also run from your laptop against the target warehouse — useful for iterating on the schema without a full bundle deploy:

```bash
cd setup
export DATABRICKS_CONFIG_PROFILE=<profile>
export RFH_WAREHOUSE_ID={warehouse-id}
export RFH_CATALOG={catalog}
export RFH_SCHEMA={schema}

python 01_build_data.py \
  --catalog {catalog} \
  --schema {schema} \
  --warehouse-id {warehouse-id}

python 02_build_dashboard.py \
  --catalog {catalog} \
  --schema {schema} \
  --warehouse-id {warehouse-id}
# → prints DASHBOARD_ID; set RFH_DASHBOARD_ID in app.yaml
```

---

## Run the App Locally (Optional)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in your CLI profile + warehouse ID
python app.py               # → http://localhost:8050
```

The app starts a background thread on boot that warms the serverless SQL warehouse so the first page load is fast.

---

## Databricks Products Used

| Product | Role in this demo |
|---|---|
| **Databricks Apps** | Hosts the Plotly Dash application; runs as its own service principal |
| **Databricks SQL (Serverless Warehouse)** | All runtime queries from the app via `{catalog}.{schema}` |
| **Unity Catalog** | Catalog/schema/volume governance; least-privilege SP grants |
| **Lakeflow Jobs** | Five scheduled agent jobs (property sync, budget watchdog, acquisition screener, report narrator, investor reporting) |
| **Model Serving (Foundation Model APIs)** | Claude endpoint for chat, NL scenario parsing, and agent narratives — OpenAI-compatible, SP auth, no external key |
| **AI/BI Genie** | Governed NL-to-SQL in three places: Overview executive briefing, Insights "Explain this insight", Scenario Copilot `ask_genie` tool |
| **AI/BI Dashboards (Lakeview)** | Embedded governed BI view built and published by the dashboard-build script |
| **Databricks Asset Bundles** | Full deploy lifecycle: app, seed job, teardown job, five agent jobs |

---

## Re-skinning for a Customer

All customer-specific copy (company name, persona, tagline, industry framing, notification targets) reads from a single `BRAND` dict in `config.py`. Every field is env-overridable via `BRAND_*` vars in `app.yaml`. To re-skin for a new customer, set the vars and redeploy — **no code edits required**:

| Env var | What it drives |
|---|---|
| `BRAND_COMPANY_NAME` / `BRAND_COMPANY_UPPER` | Company name in header, footer, report letterhead |
| `BRAND_APP_NAME` / `BRAND_APP_SHORT` | Browser title, header, sidebar logo, AI assistant name |
| `BRAND_TAGLINE` | Header tagline, sidebar subtitle |
| `BRAND_PERSONA_NAME` / `BRAND_PERSONA_INITIALS` / `BRAND_PERSONA_ROLE` | Top-right persona badge, report author, audit trail |
| `BRAND_INDUSTRY` / `BRAND_PORTFOLIO_DESC` | Framing in all LLM system prompts |
| `BRAND_CFO_EMAIL` / `BRAND_IR_EMAIL` / `BRAND_SLACK_ALERTS` / `BRAND_SLACK_BOARD` | Agent notification targets |

Omit any var to fall back to the generic default in `config.py`.

The app also includes an **in-app Demo Settings panel** (click the persona badge in the top-right) that lets a presenter rename the persona, app, and company and recolor the UI live — no redeploy needed. Changes persist in the browser session.

---

## Regenerating Synthetic Data

The seed data is static Parquet committed in `setup/seed_data/`. To regenerate or extend it:

1. Modify the derivation SQL in the data-build script (`setup/01_build_data.py`) — all ~19 application tables are derived from the four star-schema Parquet files by SQL, so schema changes only require editing that script.
2. Re-run the data-build step (idempotent):
   ```bash
   databricks bundle run seed_job -t dev -p <profile>
   # or locally:
   python setup/01_build_data.py --catalog {catalog} --schema {schema} --warehouse-id {warehouse-id}
   ```
3. If you change the dashboard dataset queries, re-run the dashboard-build step as well.

The seed data models a ~90-property representative sample of a single-family rental portfolio. A scale factor in `config.py` (`PORTFOLIO_SCALE`, default `80`) multiplies all dollar figures so dashboards read at full-portfolio scale while preserving the real data's shape and seasonality.

---

## Tear Down

Teardown is two commands — data objects (created by setup, outside the bundle) and bundle resources (app + jobs):

```bash
# 1. Drop the dashboard, all tables, the staging volume, and the schema.
#    Drops the catalog too if it is now empty (soft — never nukes a shared catalog).
databricks bundle run teardown_job -t dev -p <profile> \
  --var catalog={catalog} \
  --var schema={schema} \
  --var warehouse_id={warehouse-id}

# 2. Remove the app and all scheduled agent jobs.
databricks bundle destroy -t dev -p <profile>
```

Both steps are idempotent — running them against an already-clean workspace is a no-op. To drop only the schema and leave a shared catalog in place, run the teardown script directly with `--keep-catalog`:

```bash
cd setup
python teardown.py \
  --catalog {catalog} --schema {schema} \
  --warehouse-id {warehouse-id} \
  --keep-catalog
```

**Full rebuild check:** `seed_job → teardown_job → seed_job` returns to a clean, working state with no manual steps.

---

## Known Notes and Caveats

- **`warehouse_id` has no default** — it must be supplied via `--var` or `RFH_WAREHOUSE_ID` at every `bundle deploy` and `bundle run` invocation.
- **Genie space is optional** — the app degrades gracefully without `RFH_GENIE_SPACE_ID`. The Overview briefing and Insights "Explain" fall back to Claude-only answers; the Scenario Copilot's `ask_genie` tool returns a timeout message and Claude answers from SQL instead.
- **Embedded dashboard is optional** — without `RFH_DASHBOARD_ID` / `RFH_WORKSPACE_HOST`, the Overview "Open in Databricks" link and the embedded iframe are hidden; all other pages are unaffected.
- **First briefing load is slow (~8 s)** — this is the Genie round-trip on a cold warehouse; it is wrapped in a loading spinner and does not block the rest of the page.
- **Scheduled agent jobs deploy paused** — unpause them in the Jobs UI only after the seed job has completed successfully.
- **`CREATE CATALOG` privilege** — if you do not have `CREATE CATALOG` on the metastore, point `--var catalog=` at an existing catalog you own; the soft-fail on catalog creation is handled gracefully and the script continues to the schema/volume steps.
- **Databricks CLI TF workaround** — in some environments the bundle deploy requires `DATABRICKS_TF_EXEC_PATH` / `TF_VERSION` env vars to work around an expired GPG key in the bundled Terraform provider. Consult the Databricks CLI release notes for your version if you encounter this.