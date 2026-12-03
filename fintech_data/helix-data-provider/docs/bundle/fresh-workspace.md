# Helix → fresh workspace runbook

From an empty workspace to a working demo with four commands. Everything is driven by one config
file; nothing workspace-specific lives in the repo.

## 0. Prerequisites

- Databricks CLI logged in to the target workspace: `databricks auth login --host https://<workspace> --profile <name>`
- `uv` (`brew install uv`): runs every Python step with pinned dependencies
- Node 20 + `pnpm` (the app build)
- In the workspace: Unity Catalog, a serverless SQL warehouse, Databricks Apps, Vector Search, a
  Claude serving endpoint (`databricks serving-endpoints list`), Lakebase (optional)
- A catalog you can create a schema in (FINS demo workspace: `fintech_data`)

## 1. Config

```bash
cp helix.config.example.env helix.config.env
```

Fill in `HELIX_PROFILE`, `HELIX_WAREHOUSE_ID`, `HELIX_CATALOG`, `HELIX_SCHEMA`, `HELIX_APP_NAME`
(and `HELIX_FM_ENDPOINT` / `HELIX_LAKEBASE_INSTANCE` if the defaults don't fit). The file is
gitignored. For several installs, keep one file each and prefix commands with
`HELIX_CONFIG=helix.config.<name>.env`.

## 2. Setup (~10 min the first time; up to ~40 min if it has to create the Vector Search endpoint)

```bash
scripts/setup.sh
```

| Step | What happens |
|---|---|
| 1 | Checks the catalog exists |
| 2 | `databricks bundle deploy`: schema + `seed` volume. If the schema already exists (the FINS gateway creates it) it's bound to the bundle first |
| 3 | Creates the Databricks App if missing; attaches the SQL warehouse (CAN_USE) |
| 4 | UC grants for the app service principal: USE CATALOG, USE SCHEMA, SELECT |
| 5 | Loads the 17 tables from the committed parquet in `bundle/seed/data/` |
| 6 | Creates the 6 metric views (`docs/bundle/metric-views.sql`) |
| 7 | Creates or updates the 4 Genie spaces with full curation; grants the app SP |
| 8-9 | Vector Search endpoint (a new one can take 15-30 min to come online), research-notes index, unified search corpus + index; waits until both indexes finish their first sync |
| 10 | Creates or updates + publishes the 4 dashboards |
| 11 | Lakebase instance (CU_1) + `helix_chat` tables, attaches it to the app, grants the SP; approves the app domain for dashboard embedding |
| 12 | `scripts/refresh-data.sh`: real market data up to yesterday |

Genie space and dashboard IDs are written to the bottom of `helix.config.env`. Re-running setup
updates those same objects instead of creating new ones.

## 3. Deploy (~1 min)

```bash
scripts/deploy.sh
```

Builds the Next.js app with this workspace's values baked in (`NEXT_PUBLIC_*` must be set at build
time), renders `app.yaml` from `app.yaml.template`, uploads a 3-file bundle and deploys. Prints the
app URL. For env-only changes without a rebuild: `scripts/deploy-config.sh`.

## 4. Verify (~30 s)

```bash
scripts/smoke.sh
```

19 checks against the deployed app, using your CLI login: running config, fresh data, the Beat 1
metric-view query, search, Vector Search, each Genie space, the AI model, Lakebase, dashboards
published and embeddable. Then open the URL and click through `DEMO_SCRIPT.md`'s pre-flight.

## Before every demo

```bash
scripts/refresh-data.sh
```

## Tear down

```bash
scripts/teardown.sh          # asks you to type the app name; --yes skips the prompt
```

Deletes the app, Genie spaces, dashboards, search indexes (the endpoint only if nothing else uses
it), the Lakebase instance, every table and view in the schema, the app's embedding domain, then
`databricks bundle destroy` (schema + volume). Clears the recorded IDs.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Dashboard tab says "Embedding dashboards is not available" | A workspace admin must allow approved-domain embedding and add the app's domain (setup prints the exact domain if it couldn't) |
| `deploy lock acquired by …` on `bundle deploy` | A previous run was interrupted. `databricks bundle deploy --force-lock -t dev -p <profile> --var …` once, then re-run setup |
| Setup stops at "Postgres role for app SP never appeared" | Lakebase was slow to create the app's role. Re-run `scripts/setup.sh` |
| `bundle.tar.gz is … over the 10 MB Apps per-file limit` | The build grew. Trim `public/` assets or dependencies, then redeploy |
| Smoke "AI model answers" FAIL with `x-helix-source=local` | `HELIX_FM_ENDPOINT` doesn't exist in this workspace or the app SP can't query it |
| Smoke "data fresh" FAIL | Run `scripts/refresh-data.sh`; if Yahoo/FRED were unreachable it says so and leaves the real data as it was |
| Page agents show old numbers after a refresh | Saved AI tiles are dropped automatically once the latest price date changes; reload the page. To pre-generate them again: gear menu > Refresh All |

## What setup does not do

- Create the catalog, the SQL warehouse or the Claude endpoint.
- Change any workspace setting other than adding the app's domain to dashboard embedding.
