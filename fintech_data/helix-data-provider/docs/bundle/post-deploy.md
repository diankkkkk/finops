# Helix — day-to-day operations

For first-time install see [`fresh-workspace.md`](./fresh-workspace.md). Every command below reads
`helix.config.env` (or `HELIX_CONFIG=<path>`).

## Before every demo (~5 min)

```bash
scripts/refresh-data.sh   # real market data up to yesterday; search re-sync; dashboards refreshed
scripts/smoke.sh          # 19 checks against the deployed app
```

Then in the app: gear menu > **Refresh All** (page agents regenerate on the fresh data, ~5 min),
start a new dock conversation, ask one Genie question as a warm-up. Pre-flight details:
`DEMO_SCRIPT.md`.

`refresh-data.sh` runs on your laptop (Databricks serverless can't reach Yahoo Finance or FRED). If
either is unreachable it leaves the real tables as they are and says so; synthetic dates still move.
Re-running it is always safe.

## After changing code

```bash
scripts/deploy.sh          # rebuild + deploy (~1 min)
scripts/deploy-config.sh   # app.yaml / env-only change, no rebuild (~90 s)
```

## After changing Genie curation, dashboards, metric views or seed data

Edit the templates (`bundle/seed/genie/*.json`, `bundle/seed/dashboards/*.json`,
`docs/bundle/metric-views.sql`, `bundle/seed/data/*.parquet`), then re-run `scripts/setup.sh`. It
updates the existing Genie spaces and dashboards in place (same IDs, so no redeploy needed) and
reloads the data, then refreshes it.

## Health checks

```bash
databricks apps get <app> -p <profile>                                    # app + deployment state
databricks vector-search-indexes get-index <catalog>.<schema>.analyst_reports_idx -p <profile>
databricks database get-database-instance <lakebase-instance> -p <profile>
```

In a browser: `<app-url>/debug` shows the build SHA and which auth path, warehouse and Lakebase
settings the running app sees.

## Keeping the install alive

FEVM workspaces expire; extend them in FEVM before they do. Genie spaces and dashboards have no
cleanup exemption on shared FE workspaces, so if they disappear, re-run `scripts/setup.sh`: it
recreates whatever is missing and records the new IDs, then `scripts/deploy.sh` bakes them in.
