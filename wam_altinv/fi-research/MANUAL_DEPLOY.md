# Manual deploy — components not covered by Asset Bundles

Most of the fi-research demo is DAB-deployable and lives in the bundles:

- **Root bundle** (`databricks.yml`) — UC schema + volumes + registered model, the
  data-build job, the MLflow train/eval job, and the AltSig model-serving endpoint.
- **App bundle** (`app/databricks.yml`) — the `fi-research-intel` Databricks App.

The components below **cannot** be created by `databricks bundle deploy` and must be
provisioned once per workspace, then referenced by ID in the bundle variables / app
config. IDs for the current workspace are recorded in [`ASSETS.md`](ASSETS.md).

## 1. Genie space — "FI Credit Signal Explorer (fi_demo)"
Natural-language SQL over the demo tables. Create in the workspace (Genie ▸ New space)
scoped to the `fi_demo` schema, then set:
- root bundle / app var `genie_space_id`
- `DATABRICKS_GENIE_SPACE_ID` (app, via the `genie-space` app resource)

## 2. Knowledge Assistant — `fi-demo-credit-filings`
AgentBricks Knowledge Assistant over the EDGAR/FOMC filings in the `filings` volume.
Build via AgentBricks; record the endpoint name (`ka-…-endpoint`) and wire it into the
app's chat config.

## 3. MAS supervisor agent
Multi-Agent Supervisor that runs the breach cascade (detect → constraint → root-cause →
evidence → recommend). Build via AgentBricks; record the endpoint name
(`mas-…-endpoint`) — consumed by the app's `server/routes/mas-chat.ts` SSE proxy.

## 4. Lakeview dashboard — "FI · Credit Intelligence Platform"
Consolidated 4-screen dashboard. Author in the workspace (or import the definition) and
record the dashboard ID for the app's deep links.

## 5. Lakebase (Postgres) — app OLTP state
Create a Lakebase project/branch/database for the app's saved-experiments, audit-log, and
escalation maker-checker state. Set the app vars `postgres_branch` / `postgres_database`
(see `app/databricks.yml`).

## Caveat — external-data fetchers
`data/fetch_fred.py`, `fetch_fomc.py`, and `fetch_edgar.py` pull from public sources
(FRED, the Federal Reserve, SEC EDGAR) and use the Databricks CLI + a profile. The
verified rebuild path is **local** via [`setup.sh`](setup.sh). The `fi_research_data_build`
job mirrors these steps for in-workspace orchestration; in a locked-down workspace without
egress, run `setup.sh` locally (or copy the `filings` volume) before the SQL build.
