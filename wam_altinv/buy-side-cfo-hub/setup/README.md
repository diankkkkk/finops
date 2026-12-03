# Setup & teardown

One-command, idempotent setup and teardown for the Buy-Side CFO Demo Hub. Both take the target
workspace from your Databricks CLI profile (`--profile`) — no workspace URL or id is hardcoded.

## Prerequisites
- Databricks CLI authenticated to the target workspace: `databricks auth login --host <host> --profile <profile>`
- A SQL warehouse id in that workspace
- Node 18+ / npm for the frontend

## Setup (rebuild from zero, safe to re-run)

```bash
python3 setup/setup.py \
  --profile <profile> \
  --warehouse-id <warehouse_id> \
  --workspace-id <apps-workspace-id> \
  --catalog wam_altinv --schema buy_side_cfo_hub --app-name buy-side-cfo-hub
```

Steps (all idempotent):
1. `CREATE SCHEMA IF NOT EXISTS` + `CREATE OR REPLACE TABLE demo_registry` (the card data)
2. Build the frontend
3. `databricks bundle deploy` + `run` (the app)

`--workspace-id` is the Databricks Apps workspace id used in each demo's app URL
(`https://<app-name>-<workspace-id>.aws.databricksapps.com`). Flags: `--skip-catalog`,
`--skip-app` (registry only).

## Teardown (no orphans)

```bash
python3 setup/teardown.py --profile <profile> --warehouse-id <id> --yes
```

Removes the app + bundle resources (`bundle destroy`), then `DROP SCHEMA … CASCADE`. Add
`--drop-catalog` only if the catalog is dedicated to this demo.

## Idempotency
A clean workspace can run **setup → teardown → setup** and end working: the registry SQL uses
`CREATE OR REPLACE`, and `bundle deploy`/`destroy` are idempotent.
