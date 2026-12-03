# Setup & teardown

Idempotent scripts that build and tear down all the Unity Catalog data the AWM
Advisor app reads. Both are safe to re-run — you can loop `setup → teardown →
setup` and always land in the same clean, working state.

| Script | What it does |
|---|---|
| [`setup.sql`](./setup.sql) | Ensures the shared `demo` catalog exists and creates the configured demo schema (`{{SCHEMA_FQN}}` / your deploy config) (`IF NOT EXISTS`), then rebuilds every app-facing table (`CREATE OR REPLACE`) with synthetic demo data. |
| [`teardown.sql`](./teardown.sql) | Drops only the configured demo schema (`{{SCHEMA_FQN}}` / your deploy config) (`IF EXISTS … CASCADE`). The shared `demo` catalog is left intact. |

Data lands in the configured demo schema (`{{SCHEMA_FQN}}` / your deploy config), which matches the table references in
`config/queries/*.sql`. If you relocate the data, update those queries too.

> Synthetic entities only — issuer/ticker names are public market reference data,
> not customers. No secrets or PII live in these scripts.

## Run it — deploy script (recommended)

The scripts are invoked by `scripts/deploy.sh` (data step) and `scripts/teardown.sh`.
Set your config file and run:

```bash
bash scripts/deploy.sh --config deploy.config.meridian --only data --data-source setup-sql   # build
bash scripts/teardown.sh --config deploy.config.meridian                                       # tear down
```

## Run it — SQL editor / statement runner

Both files are plain multi-statement SQL. Open them in a Databricks SQL editor
against any running warehouse and run all statements, or execute each statement
via the SQL Statement Execution API.

## Prerequisites

- A running SQL warehouse (referenced by the `sql_warehouse_id` bundle variable).
- The `demo` catalog. **`scripts/deploy.sh` creates it for you automatically**
  (its `catalog` step, including a storage-root fallback for Default Storage
  workspaces) — no manual step is needed on the automated path. `setup.sql`
  itself creates only the schema and tables, so if you run the raw SQL directly
  (outside `deploy.sh`) and the catalog does not yet exist, create it once:
  ```bash
  # Accounts WITHOUT Default Storage:
  databricks catalogs create demo --comment "AWM Advisor demo data (synthetic)"

  # Accounts WITH Default Storage enabled (a bare CREATE CATALOG errors) — pass a
  # storage root. Reuse the metastore storage root your other managed catalogs
  # use, e.g. from `databricks catalogs get <existing> -o json` (.storage_root):
  databricks catalogs create demo \
    --storage-root "abfss://<container>@<account>.dfs.core.windows.net/<workspace-id>" \
    --comment "AWM Advisor demo data (synthetic)"
  ```
  You also need `CREATE SCHEMA` on `demo` (granted automatically by `deploy.sh`).

## Not covered here

The Genie space, Knowledge Assistant, Vector Search indexes, Multi-Agent Supervisor,
and the upstream data pipeline are all provisioned automatically by `scripts/deploy.sh`.
`setup.sql` seeds the finished app-facing tables directly so the app renders without
that pipeline.
