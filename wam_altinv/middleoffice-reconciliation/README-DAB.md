# Deploying the Middle-Office Recon demo (Databricks Asset Bundle)

Once a workspace admin has turned on the Lakehouse RT preview, one command takes the
workspace from nothing to the full live demo in about fifteen minutes. Tested end to end from
a clean clone into an isolated set of schemas.

## Prerequisites

| Need | Variable | Notes |
|------|----------|-------|
| A Unity Catalog catalog | `catalog` | Required. |
| A schema in it | `schema` | Optional, default `trade_recon`. Every table lives in it; bootstrap creates it if it's missing. |
| The Lakehouse RT preview | | Required. A workspace admin turns it on; the bundle then creates the Real-Time warehouse. See Lakehouse//RT. |
| A SQL warehouse | `warehouse_id` | Optional. Defaults to the workspace's Serverless Starter Warehouse. Runs writes, AI functions, Genie and bootstrap. |
| An existing Genie space | `genie_space_id` | Optional. By default bootstrap creates one over the deployed tables. |
| Lakebase | `lakebase_instance` | Backs the case-workflow strip. `prod` creates its own Lakebase Autoscaling project and attaches it to the app. In `dev`, name an existing provisioned instance, and bootstrap creates the app's Postgres role, the database, the `break_workflow` table and the grants; without one the strip stays hidden. |
| A foundation model | `ai_model` | Optional, default `claude-sonnet-4-5`. The `system.ai` model service behind the AI next-best action, streamed through Unity Gateway. A workspace can rate-limit a model to 0 on the gateway; pick one it allows. The admin drawer switches models live. |

Serverless compute must be enabled for jobs and pipelines.

## Data

All data is synthetic and ships with the repo: `seed/` holds 21 Parquet files, about
15 MB, listed in `seed/README.md`. The deploy's bootstrap run loads them into Unity
Catalog, and the producer replays the book and the eight feeds onto the current date in
real time, so the live tables regenerate every day. Nothing is downloaded, shared or
called outside Databricks: no Delta Sharing, no external APIs.

## Lakehouse//RT

Every read the app makes goes through a Lakehouse//RT (Real-Time) warehouse, which answers
its polling queries in well under a second. The bundle creates it
(`resources/warehouse.yml`). Lakehouse//RT is read-only and takes only the Statement
Execution API, so writes, AI functions, Genie and bootstrap use the standard warehouse.

Before the first deploy, a workspace admin turns on the preview: open Previews from the
account menu, search for Lakehouse RT, and enable it. Without it, the deploy fails when it
creates the warehouse.

`bundle validate` and `bundle deploy` print `Warning: invalid value "REALTIME" for enum
field`. That's expected: the CLI's schema predates the Real-Time type.

Lakehouse//RT reads managed tables only, and not yet tables in Unity Catalog default
storage. Bootstrap creates managed tables, so pick a catalog with its own managed
storage location. Supported clouds and regions are in the Lakehouse//RT docs.

## Deploy

The workspace comes from your CLI profile.

```bash
databricks bundle deploy -t prod -p <profile> --var catalog=<catalog>
```

That one deploy creates the warehouse, Lakebase project, pipeline, jobs and app, runs the bootstrap job,
creates the Genie space once its tables exist, and builds and starts the app. Live data
appears a few minutes later, while the pipeline's joins warm up. The app is named
`trade-recon`; grant colleagues `CAN_USE` on it.

**Targets.** `prod` is the demo as you'd show it, with its own Lakebase project. `dev`, the
default, is a personal copy in development mode: names get a `[dev <you>]` prefix, the
nightly cleanup schedule is paused, and the case-workflow strip needs a Lakebase instance
you name.

**A second copy in the same workspace** needs its own names:
`--var schema=<schema> --var app_name=<name> --var resource_prefix=<prefix>`. To serve
the demo from an app and schema someone created for you, pass their names and adopt the
app first: `databricks bundle deployment bind mo_recon_react <app name> -t prod ...`.

**Run it as a service principal** so the pipeline and jobs keep running when the deployer's
access changes, in a shared workspace with time-boxed contributor access, say. Create a
service principal and give yourself its Service Principal User role. Grant it `CREATE TABLE`,
`CREATE MATERIALIZED VIEW` and `MODIFY` on the schema, plus `USE CATALOG`, `USE SCHEMA` and
`SELECT` if `account users` doesn't have them, and `CAN READ` on the bundle's workspace folder.
Then, before deploying, create `.databricks/bundle/prod/variable-overrides.json` (gitignored):

```json
{"runner": {"service_principal_name": "<application id>"}}
```

The pipeline, producer and nightly cleanup then run as it. Bootstrap and Genie registration
still run as the deployer, during the deploy.

## Your own long-running copy

Put its target in a `*.local.yml` file next to `databricks.yml`. It's gitignored, and the
bundle includes it automatically:

```yaml
targets:
  mydemo:
    mode: production
    workspace:
      root_path: /Workspace/Users/${workspace.current_user.userName}/.bundle/${bundle.name}/${bundle.target}
    variables:
      catalog: <catalog>
```

Then deploy with `-t mydemo`. Existing resources can be adopted with
`databricks bundle deployment bind <resource key> <id> -t mydemo`.

## What gets built

- **Real-Time warehouse** (`resources/warehouse.yml`): Lakehouse//RT, serverless, Small,
  stops after five idle minutes.
- **Lakebase project** (`prod` only, `databricks.yml`): a Lakebase Autoscaling project named
  `<resource_prefix>`, 1 CU, that suspends after five idle minutes. It's attached to the app
  as a database resource, and the app creates its `mo_recon.break_workflow` table on first use.
- **App** (`resources/app.yml`): FastAPI + React. The Apps platform builds the frontend
  from `package.json` (pnpm is pinned), so no build step is needed before deploying.
- **Pipeline** (`resources/pipeline.yml`): continuous Lakeflow pipeline. Eight
  stream-stream joins reconcile each feed against the book into `recon_results`;
  operator remediations stream into `remediations`.
- **Producer job**: streams the synthetic book and eight feeds at real ET time. The app
  starts it and the pipeline when someone opens it and stops both 30 minutes after the
  last open tab closes (`live_idle_minutes`). On restart it fills in today's trades up
  to now, so the live view picks up where the clock is.
- **Nightly cleanup job**: prunes `recon_results` and `remediations` to the current day.
- **Bootstrap job**: the deploy runs it once (`resources/genie.yml`). It loads any
  missing `seed/` table (the synthetic book, source feeds, history, readiness, playbook,
  FIX messages and the frozen End-of-Day snapshot), makes sure the producer runs,
  full-refreshes the pipeline only if it has produced nothing yet, creates the serving
  view, grants the app's service principal, and sets up Lakebase when configured. Safe to
  re-run on a live deployment: `databricks bundle run bootstrap -t prod ...`.
- **Genie space** "Middle-Office Reconciliation" (`resources/genie.yml`): the live tables,
  with descriptions that carry the rules (ET dates, replayed days, the frozen snapshot).
  The deploy creates it right after the bootstrap run, because Genie rejects tables that
  don't exist yet, then records its id for the app.

## Operating it

- **Opening the app after a quiet spell:** the header reads "starting live feed…" while
  the pipeline starts, which takes a few minutes and sometimes up to ten. End of Day works
  at once. Open it ten minutes ahead of a demo.
- **App shows all zeros or a stale as-of time with the feed up:** check that the producer
  job has an active run; the app restarts it on the next heartbeat. If its raw rows
  are current but `recon_results` doesn't advance for about ten minutes, stop the
  pipeline and start a full refresh. Raw tables are append-only, so a full refresh is safe.
- **After a deploy restarts the pipeline,** its first batch can take about five minutes to
  restore the joins' state. The as-of time pauses, then catches up on its own.
- **Never DELETE, UPDATE or TRUNCATE the `stream_*_raw` or `remediation_events_raw`
  tables.** They are streaming sources; a non-append change fatally stops the pipeline.
- **Dates:** the producer stamps trades in America/New_York. SQL warehouse sessions run
  in UTC, so in the ET evening `current_date()` is already tomorrow. Pin the ET date in
  ad hoc queries.

## Tear down

```bash
databricks bundle destroy -t prod -p <profile> --var catalog=<catalog>
# then drop the schema (CASCADE) if you want the data gone too
```

The destroy removes the app, pipeline, jobs, Genie space, Real-Time warehouse and the
bundle's workspace folder. Tested. In `prod` it also deletes the Lakebase project.

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
