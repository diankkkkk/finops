---
gdoc_id: 1N4vcDpv7jgKQZFjPU7FWXh_-LX6gqO6uXMcTWJZnp30
gdoc_url: https://docs.google.com/document/d/1N4vcDpv7jgKQZFjPU7FWXh_-LX6gqO6uXMcTWJZnp30/edit
---
# Deploying the Finance Intelligence Hub (portable DAB)

This is a **self-contained** Databricks Asset Bundle. The star-schema seed data
ships inside it (`setup/seed_data/*.parquet`), so it deploys into **any**
workspace with no connection back to a source workspace or any pre-existing
catalog. Nothing workspace-specific is hardcoded — the target host and auth come
from the CLI profile you pass at deploy time.

## What's in the bundle

| Resource | What it does |
|----------|--------------|
| **App** `finance-hub` | The Dash app (Databricks App). |
| **Job** `seed_job` | One-shot: create catalog/schema/volume → upload the bundled parquet → load the star schema → derive all app tables → build + publish the Lakeview dashboard. |
| **Jobs** (5 agent jobs) | Scheduled agent workflows. **Paused on deploy** so a fresh workspace doesn't fire them before the data exists — unpause in the Jobs UI when ready. |

## Prerequisites in the target workspace

- Unity Catalog enabled (the catalog is created with **default** managed storage).
- A **serverless SQL warehouse** — you'll pass its id.
- A Claude serving endpoint (default `databricks-claude-sonnet-4-6`); override via `--var llm_endpoint=...` / `app.yaml` if named differently.
- A CLI profile authenticated to the workspace: `databricks auth login --profile <profile>`.

## Deploy in 4 steps

```bash
cd real-estate-finance-hub

# 1. Deploy the bundle (host + auth come from the profile — no host in databricks.yml)
databricks bundle deploy -t dev -p <profile> \
  --var catalog=<catalog> \
  --var schema=<schema> \
  --var warehouse_id=<warehouse-id>

# 2. Seed the data + build the dashboard (creates everything, idempotent)
databricks bundle run seed_job -t dev -p <profile>

# 2b. Grant the APP's service principal read access to the seeded data.
#     A Databricks App runs as its own SP — NOT as you — so without this the app
#     connects but every query returns empty. Run after the app resource exists.
cd setup
export DATABRICKS_CONFIG_PROFILE=<profile> RFH_WAREHOUSE_ID=<warehouse-id>
python 03_grant_access.py --catalog <catalog> --schema <schema> \
    --warehouse-id <warehouse-id> --app-name real-estate-finance-hub
cd ..

# 3. Note the DASHBOARD_ID printed at the end of the seed_job run, then set the
#    app's workspace-specific env in app.yaml (or the app resource env):
#      RFH_WAREHOUSE_ID   = <warehouse-id>     (required)
#      RFH_WORKSPACE_HOST = https://<workspace>.azuredatabricks.net
#      RFH_WORKSPACE_ID   = <workspace org id / the ?o= value>
#      RFH_DASHBOARD_ID   = <printed by seed_job>
#      RFH_GENIE_SPACE_ID = <genie space id>   (optional)

# 4. Redeploy so the app picks up the env, then start it
databricks bundle deploy -t dev -p <profile> --var warehouse_id=<warehouse-id>
databricks bundle run finance_hub -t dev -p <profile>
```

Defaults if you omit `--var`: catalog `real_estate_finance_hub`, schema `finance`,
llm_endpoint `databricks-claude-sonnet-4-6`. `warehouse_id` has **no default** —
you must supply it.

## Run the data build locally instead (optional)

The seed step also runs from your laptop against the target warehouse:

```bash
cd real-estate-finance-hub/setup
export DATABRICKS_CONFIG_PROFILE=<profile>
export RFH_WAREHOUSE_ID=<warehouse-id>
export RFH_CATALOG=<catalog> RFH_SCHEMA=<schema>
python 01_build_data.py --catalog $RFH_CATALOG --schema $RFH_SCHEMA --warehouse-id $RFH_WAREHOUSE_ID
python 02_build_dashboard.py --catalog $RFH_CATALOG --schema $RFH_SCHEMA --warehouse-id $RFH_WAREHOUSE_ID
```

## How the data travels (no source-workspace dependency)

1. `setup/seed_data/` holds the 4 star-schema parquet files (the source of truth).
2. `01_build_data.py` creates the catalog/schema, creates a `seed` Volume,
   uploads the parquet into it (Files API), and loads it into Delta.
3. All ~19 app tables (`monthly_financials`, `expense_transactions`,
   `property_master`, `acquisition_pipeline`, …) are **derived by SQL** from
   that star schema, plus a handful of seeded demo rows.

To point at a different catalog everywhere, change the three values in `app.yaml`
(`RFH_CATALOG`/`RFH_SCHEMA`) and the matching `--var` on deploy/seed.

## Rebranding for a customer

All customer-specific copy (company name, persona in the top-right, tagline, LLM
prompt framing, notification channels) reads from a single `BRAND` dict in
`config.py`, and every field is env-overridable. To re-skin the app for a new
customer, set the `BRAND_*` env vars in `app.yaml` and redeploy — no code edits:

| Env var | Drives |
|---------|--------|
| `BRAND_COMPANY_NAME` / `BRAND_COMPANY_UPPER` | Company name in header/footer + report letterhead |
| `BRAND_APP_NAME` / `BRAND_APP_SHORT` | Browser title, header title, sidebar logo, chat assistant name |
| `BRAND_TAGLINE` / `BRAND_LOGO_SUB` | Header tagline, sidebar subtitle |
| `BRAND_PERSONA_NAME` / `_INITIALS` / `_ROLE` | Top-right persona, sidebar user, report author |
| `BRAND_INDUSTRY` / `BRAND_PORTFOLIO_DESC` | Framing in all LLM system prompts |
| `BRAND_CFO_EMAIL` / `_IR_EMAIL` / `BRAND_SLACK_ALERTS` / `_BOARD` | Agent notification targets |

Omit any var to fall back to the generic default in `config.py`.

## Tear down

Teardown is two commands — the data objects (which setup created outside the
bundle) and the bundle resources (app + jobs). Both are idempotent and safe to
re-run:

```bash
# 1. Data: trash the dashboard, DROP SCHEMA … CASCADE (all tables + the staging
#    volume), and drop the catalog if it's now empty. Mirrors the seed job.
databricks bundle run teardown_job -t dev -p <profile> \
  --var catalog=<catalog> --var schema=<schema> --var warehouse_id=<warehouse-id>

# 2. Bundle resources: the app + the scheduled agent jobs.
databricks bundle destroy -t dev -p <profile>
```

Add `--keep-catalog` (via a local run of `setup/teardown.py`) to drop only the
schema and leave a shared catalog in place. Running teardown against an
already-clean workspace is a no-op.

**Full rebuild check:** `seed_job → teardown_job → seed_job` returns to a clean,
working state with no manual steps — the seed step is idempotent (`CREATE OR
REPLACE` / `CREATE … IF NOT EXISTS`, and the dashboard build trashes any prior
copy before publishing), and teardown removes everything it created.
