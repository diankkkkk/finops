# Setup & Teardown

One-command, **idempotent** build and teardown for the FP&A banking demo. A clean
workspace can run **setup → teardown → setup** and end in the same working state,
with no manual pre-steps.

Everything is driven off one shared inventory — [`_assets.py`](./_assets.py) — so
teardown always removes exactly what setup builds (catalog, schemas, tables, views,
seed data, 6 models, 6 serving endpoints, 7 Lakeflow pipelines, 6 MLflow experiments).

## What the demo is made of

| Layer | Assets | Created by | Removed by |
|---|---|---|---|
| Unity Catalog | `fpa_demo_v2` catalog · `bronze`/`silver`/`gold`/`metrics` schemas · tables + views + seed | `setup.py` (runs `infra/fpa_demo/*.sql`) | `teardown.py` (`DROP CATALOG … CASCADE`) |
| ML | 5 forecast models + supervisor agent (UC-registered) · 6 serving endpoints · 6 MLflow experiments | `setup.py` (runs `scripts/train_*.py` + `deploy_supervisor_agent.py`) | `teardown.py` |
| Lakeflow | 7 declarative pipelines | `databricks bundle deploy` | `databricks bundle destroy` (or `teardown.py` by name) |
| App | `fpa-bank-demo-v2` Databricks App | `databricks bundle deploy` | `databricks bundle destroy` |

## Prerequisites

```bash
databricks auth login --host https://<your-workspace>.cloud.databricks.com \
  --profile <your-databricks-profile>
export DATABRICKS_CONFIG_PROFILE=<your-databricks-profile>
```

`setup.py`/`teardown.py` resolve the SQL warehouse from `--warehouse-id`, else
`FPA_BANK_DEMO_WAREHOUSE_ID`, else the first warehouse in the workspace. Target a
non-default catalog with `FPA_BANK_DEMO_UC_CATALOG=<catalog>`.

## Full build (from zero)

```bash
# 1. Bundle assets: the app + 7 Lakeflow pipelines
databricks bundle deploy -p "$DATABRICKS_CONFIG_PROFILE"

# 2. UC catalog/tables/seed + models/endpoints (idempotent)
uv run --group training python setup/setup.py --warehouse-id <sql_warehouse_id>

# 3. Push the app to compute (see root README)
databricks bundle run fpa-bank-demo-app -p "$DATABRICKS_CONFIG_PROFILE"
```

`setup.py` flags: `--skip-models` (UC only, no training deps) · `--skip-uc`
(models only). All SQL is `CREATE … IF NOT EXISTS` / `OR REPLACE` and
`TRUNCATE`+`INSERT`, and model training bumps the MLflow version + updates the
endpoint in place — so re-running never duplicates or errors.

## Full teardown (no orphans)

```bash
# 1. Catalog + models + endpoints + experiments (+ pipelines by name)
uv run --group training python setup/teardown.py --warehouse-id <sql_warehouse_id>

# 2. Bundle-managed assets (app + pipelines)
databricks bundle destroy -p "$DATABRICKS_CONFIG_PROFILE"
```

`teardown.py` is idempotent: assets already gone are skipped, so it is safe to
re-run and safe to run against a partially-built workspace. Use `--keep-pipelines`
if `bundle destroy` already removed the pipelines.

> Order matters only for a *complete* teardown: run `teardown.py` (which drops the
> catalog the pipelines write to) and `bundle destroy` in either order — each is
> independently idempotent — but doing both leaves zero orphans.

## Bundle wiring

`databricks.yml` exposes setup/teardown as bundle **scripts** so they can be run
by path via `databricks bundle run` (warehouse resolves from
`FPA_BANK_DEMO_WAREHOUSE_ID` or the first available warehouse; append
`-- --warehouse-id <id>` to override):

```bash
databricks bundle run setup    -p "$DATABRICKS_CONFIG_PROFILE"
databricks bundle run teardown -p "$DATABRICKS_CONFIG_PROFILE"
```

## How it was verified

`setup → teardown → setup`, ending in a clean, working state:

1. **setup** — catalog + 5 schemas present; 13 gold objects; 6 endpoints; 6 models; app loads in Live UC mode.
2. **teardown** — all of the above removed; `databricks catalogs get fpa_demo_v2` → *does not exist*; `serving-endpoints list` shows no `fpa-bank-*`.
3. **setup again** — rebuilds identically from zero with no manual steps; re-running setup a second time (without teardown) makes no duplicate rows/versions (idempotent).
