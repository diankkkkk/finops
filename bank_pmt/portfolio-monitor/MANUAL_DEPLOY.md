# Manual Deployment Steps

Everything DAB-deployable lives in `databricks.yml` (pipelines, jobs, alerts, model
serving endpoints, and the Databricks App). The Genie space is not a DAB resource
type but **is fully scripted** — `setup/genie_space.py` creates/updates/deletes it
via the Genie REST API, and it is wired into `setup/setup.sh` and
`setup/teardown.sh`. No component of this demo requires manual UI deployment for
setup or teardown.

| Component | Status | How it deploys |
|-----------|--------|----------------|
| Genie space — "Ironshore Portfolio Analytics" | **Scripted** (not DAB-deployable, but automated) | `python3 setup/genie_space.py create --warehouse-id <id>` — idempotent create-or-update by title from the checked-in definition `setup/genie_space.json`. Deleted by `setup/teardown.sh` via `genie_space.py delete`. The supervisor agent reads `GENIE_SPACE_ID` from the environment (printed by `create`/`get`). |
| Lakebase legacy DW + UC federation connection | **Scripted** | `./rebuild_federation.sh` (env-overridable: `DATABRICKS_PROFILE`, `WAREHOUSE_ID`, `DATABRICKS_HOST`, `CATALOG`). Removed by `setup/teardown.sh`. |
| AgentBricks / Knowledge Assistant | **Historical — not part of the demo** | The standalone KA was deleted (see `asset_registry.json → knowledge_assistant`); document Q&A capability was folded into the supervisor agent, whose serving endpoint *is* in the bundle. The agent's `KA_ENDPOINT` env var defaults to empty (document search disabled). Nothing to deploy. |
| Vector Search index | **Not used** | No Vector Search endpoint or index exists in this demo (verified live: `databricks vector-search-endpoints list-endpoints` is empty). `asset_registry.json` references it only as a description of the former KA's internals. Nothing to deploy. |

## Order of operations (full rebuild)

1. `setup/setup.sh` — catalog objects, data, bundle deploy, model registration, column masking, Genie space.
2. `databricks bundle run ironshore_portfolio_monitor` — starts the app.

Teardown is the mirror image: `setup/teardown.sh` removes bundle resources, the
Genie space, Lakebase, and the catalog. See `setup/README.md`.
