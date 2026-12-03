# Setup & Teardown

The demo rebuilds from zero with the Databricks Asset Bundle. Both setup and teardown are **idempotent
and safe to re-run** — no manual pre-steps.

## Setup (from scratch)

```bash
databricks bundle deploy --profile <your-workspace-profile>
databricks bundle run beacon_data_setup   --profile <your-workspace-profile>   # data + ML + serving
databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>   # deploy the app
```

`beacon_data_setup` runs notebooks `00`–`08`: it creates the four UC schemas
(`CREATE SCHEMA IF NOT EXISTS`), generates synthetic + connector-shaped bronze data, conforms it, runs
the DLT pipeline, trains + registers the 3 UC models, creates the Genie metric views, and sets up +
syncs Lakebase. Every table write is `overwrite` / `CREATE OR REPLACE`, so re-running is safe.

**Manual prerequisites** (see `../MANUAL_DEPLOY.md`): a Lakebase instance and the 3 Genie spaces.

## Teardown

Two parts — data plane and control plane:

```bash
# 1. Data-plane objects the setup job created (UC schemas CASCADE + Lakebase beacon_cfo schema)
databricks bundle run beacon_teardown --profile <your-workspace-profile>

# 2. DAB-managed resources (the job, DLT pipeline, and app)
databricks bundle destroy --profile <your-workspace-profile>
```

`setup/teardown.py` drops the four `beacon_*` schemas `CASCADE` (removing all tables, views, the
`cost_feeds` volume, and the 3 registered UC models under them) and the `beacon_cfo` schema inside the
Lakebase instance. It does **not** drop the shared catalog or the Lakebase instance itself (a manual
prerequisite), nor the Genie spaces (delete in the UI if desired).

## Verifying idempotency (setup → teardown → setup)

```bash
databricks bundle deploy --profile <p>
databricks bundle run beacon_data_setup --profile <p>     # setup
databricks bundle run beacon_teardown   --profile <p>     # teardown (schemas gone)
databricks bundle run beacon_data_setup --profile <p>     # setup again → clean rebuild
```

The second `beacon_data_setup` recreates everything from zero; teardown is re-runnable (all drops are
`IF EXISTS`).
