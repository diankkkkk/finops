# 00_setup — Build the Global Risk Cockpit demo from scratch

One entrypoint that stands the whole demo up on a clean workspace, **idempotently**
(safe to re-run) and with **no manual pre-steps**. Teardown lives separately in
[`../09_teardown/`](../09_teardown/README.md).

```bash
./setup_all.sh            # dry run — prints every step, changes nothing
./setup_all.sh --confirm  # actually build the environment
```

## What it does (in order)
1. `databricks bundle deploy` — App, ETF pipeline, ETF daily job, data-generation job
2. `databricks bundle run data_generation_job` — seeds the schema + all Delta tables
   (`seed_delta` runs `CREATE SCHEMA IF NOT EXISTS`, so no manual schema step)
3. `setup_liquidity_pipeline.py` — UC volumes + liquidity Lakeflow pipeline
4. `setup_op_risk_ai.py` — Vector Search endpoint (`grc-vs-endpoint`) + index
5. Register ML models — CCAR, Monte Carlo, Risk Engine → UC Model Registry + serving endpoints
6. `setup_genie_space.py` — Genie spaces (create-or-PATCH)
7. `upload_notebooks.py` — workspace notebooks

## Idempotency
Every step is safe to re-run: `seed_delta` uses `CREATE SCHEMA IF NOT EXISTS` +
`overwrite`; other seeds `DELETE`+`INSERT` or `CREATE OR REPLACE`; provisioning
scripts are upsert-style / `IF NOT EXISTS` / `--overwrite`.

## Config (env-overridable defaults — no hardcoded IDs)
| Var | Default |
|---|---|
| `TARGET` | `dev` |
| `DATABRICKS_PROFILE` | `fevm-serverless` |
| `CATALOG` | `serverless_stable_suresh_catalog` |
| `SCHEMA` | `global_risk_cockpit` |
| `DATABRICKS_WAREHOUSE_ID` | `cf2f0bfeff1b2c61` |
| `WORKSPACE_USER` | `suresh.sethuramaswamy@databricks.com` |

## Full lifecycle
```bash
./00_setup/setup_all.sh --confirm        # build
./09_teardown/teardown_all.sh --confirm  # tear down (removes everything, no orphans)
./00_setup/setup_all.sh --confirm        # rebuild — ends in a clean, working state
```
