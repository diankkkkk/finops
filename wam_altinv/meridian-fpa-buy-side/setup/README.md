# Setup & teardown

One-command, idempotent setup and teardown for the Meridian FP&A (buy-side) demo. Both scripts
take the target workspace from your Databricks CLI profile (`--profile`) — no workspace URL,
warehouse id, or user path is hardcoded.

## Prerequisites

- Databricks CLI authenticated to the target workspace: `databricks auth login --host <host> --profile <profile>`
- A SQL warehouse id in that workspace
- Python venv with `requirements-dev.txt` installed; Node 18+ / npm for the frontend

## Setup (rebuild from zero, safe to re-run)

```bash
python3 setup/setup.py \
  --profile <profile> \
  --warehouse-id <warehouse_id> \
  --catalog wam_altinv \
  --schema meridian_fpa_buy_side \
  --app-name meridian-fpa-buy-side
```

What it does (all steps idempotent):
1. Generate deterministic synthetic data (`src/generate_data.py`)
2. Load into Unity Catalog — `CREATE CATALOG/SCHEMA IF NOT EXISTS` + `CREATE OR REPLACE TABLE` (`src/load_to_uc.py`)
3. Build the semantic layer, reforecast, and AI narratives — 13 SQL files, all `CREATE OR REPLACE`
4. Build the frontend (`app/frontend`)
5. Deploy the Databricks App via Asset Bundles (`databricks bundle deploy` + `run`)

Flags: `--skip-catalog` (catalog already exists / no CREATE CATALOG grant), `--skip-app`
(data + tables only).

## Teardown (remove everything, no orphans)

```bash
python3 setup/teardown.py \
  --profile <profile> \
  --warehouse-id <warehouse_id> \
  --catalog wam_altinv \
  --schema meridian_fpa_buy_side \
  --app-name meridian-fpa-buy-side \
  --yes
```

Removes the Databricks App + bundle resources (`databricks bundle destroy`), then drops the
schema and everything in it (`DROP SCHEMA … CASCADE` — tables, views, UC functions). Add
`--drop-catalog` to also drop the catalog (only if it is dedicated to this demo).

## Verifying idempotency

A clean workspace can run **setup → teardown → setup** and end in a working state with no
manual steps. Re-running setup is safe because data generation is deterministic, table loads
use `CREATE OR REPLACE`, and every SQL file uses `CREATE OR REPLACE`; `bundle deploy`/`destroy`
are idempotent.
