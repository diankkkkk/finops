# Deploy with the bundle (`databricks.yml`)

## Prerequisites

Only the Databricks CLI (>= 1.26), with a profile for the target workspace (`DATABRICKS_CONFIG_PROFILE`). No Node, npm, psql, Python or bash needed locally. The workspace needs Databricks Apps, Lakebase, serverless jobs/pipelines and a SQL warehouse.

## Setup (from zero, safe to re-run)

```bash
databricks bundle deploy --var warehouse_id=<id> [--var app_name=<name>] [-t prod]
databricks bundle run sdi_setup --var warehouse_id=<id> [--var app_name=<name>] [-t prod]
```

- `bundle deploy` creates the schema + `raw_data` volume, a dedicated Lakebase project (default branch `production`, its default database `databricks_postgres`), the SDP pipeline, the Service Delivery Cockpit app (built in the Apps container by `npm run build`), the setup job and the paused nightly scan job.
- `bundle run sdi_setup` fills them in: generate_data → publish_config → create_narrative_cache → run_pipeline → freeze_narratives → deploy_metric_view → deploy_genie (Delivery + Portfolio) → grant_app_uc → grant_app_lakebase → export_resources (writes `<catalog>.<schema>.app_settings`, restarts the app).

`./setup/setup.sh` is a thin wrapper around these two commands (`WAREHOUSE_ID=<id> [TARGET=..] [APP_NAME=..] [LAKEBASE_PROJECT=..] [CATALOG=..] [SCHEMA=..]`).

## Teardown (no orphans, safe to re-run)

```bash
databricks bundle run sdi_cleanup --var warehouse_id=<id> [--var app_name=<name>] [-t prod]
databricks bundle destroy --auto-approve --var warehouse_id=<id> [--var app_name=<name>] [-t prod]
```

- `sdi_cleanup` removes what the setup job created outside bundle state: the Genie agents whose tables are in the bundle schema, the app's MLflow traces experiment, the app SP's catalog grant.
- `bundle destroy` removes the app, jobs, pipeline (+ tables), volume, schema and the Lakebase project.

`./setup/teardown.sh` wraps both (same variables as setup).

## Notes
- App names and the Lakebase project id are not prefixed in dev mode and must be unique in the workspace: override `app_name` / `lakebase_project_id` if they already exist.
- The `dev` target (default) prefixes the schema with `dev_<user>_` and job/pipeline names with `[dev <user>]`.
- The first app start takes a few extra minutes while the container builds.
- `app/scripts/*.sh` are only for the Solution Builder demo instance; the bundle doesn't use them.
- `Nightly Portfolio Scan_d849bb` is deployed paused. Run on demand: `databricks bundle run sdi_portfolio_scan -t <target> --var …`.
- Not in the bundle: the AI/BI dashboard (not part of the demo) and the parked live mode.
