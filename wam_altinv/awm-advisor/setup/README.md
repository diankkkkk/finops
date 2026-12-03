# Setup & teardown

Idempotent scripts that build and tear down all the Unity Catalog data the AWM
Advisor app reads. Both are safe to re-run — you can loop `setup → teardown →
setup` and always land in the same clean, working state.

| Script | What it does |
|---|---|
| [`setup.sql`](./setup.sql) | Creates `ahtsa` catalog + `awm` schema (`IF NOT EXISTS`) and rebuilds every app-facing table (`CREATE OR REPLACE`) with synthetic demo data. |
| [`teardown.sql`](./teardown.sql) | Drops the `awm` schema and the `ahtsa` catalog (`IF EXISTS … CASCADE`) — no orphans. |

Data lands in **`ahtsa.awm`**, which matches the table references in
`config/queries/*.sql`. If you relocate the data, update those queries too.

> Synthetic entities only — issuer/ticker names are public market reference data,
> not customers. No secrets or PII live in these scripts.

## Run it — bundle jobs (recommended)

The scripts are wired into the Asset Bundle as jobs
(`resources/setup_teardown.yml`). Set `sql_warehouse_id` for your target and:

```bash
databricks bundle deploy -t dev
databricks bundle run awm_advisor_setup    -t dev   # build
databricks bundle run awm_advisor_teardown -t dev   # tear down
```

## Run it — SQL editor / statement runner

Both files are plain multi-statement SQL. Open them in a Databricks SQL editor
against any running warehouse and run all statements, or execute each statement
via the SQL Statement Execution API.

## Prerequisites

- A running SQL warehouse (referenced by the `sql_warehouse_id` bundle variable).
- Privilege to `CREATE CATALOG` on the metastore (or pre-create the `ahtsa`
  catalog and grant `CREATE SCHEMA`). On metastores using **Default Storage**,
  `CREATE CATALOG ahtsa` works as-is; otherwise create the catalog once with a
  `MANAGED LOCATION` and re-run.

## Not covered here

The Genie space, Agent Bricks agents (MAS/KA), Vector Search indexes, and the
upstream data pipeline are provisioned separately — see
[`../MANUAL_DEPLOY.md`](../MANUAL_DEPLOY.md). `setup.sql` seeds the finished
app-facing tables directly so the app renders without that pipeline.
