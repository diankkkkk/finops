# Fund Operations Hub — Deployment Instructions

CFO-facing Fund Operations platform for a fictional multi-strategy alternative asset manager (Summit Harbor Capital, ~$85B AUM, 12 funds). Full-stack Databricks App: FastAPI backend, React frontend, Lakebase (PostgreSQL) with SQL Warehouse fallback, embedded AI (Foundation Model API), and a Genie space.

Covers four demo scenes: real-time NAV traced to source, AI break detection & resolution, performance attribution with lineage, and audit-ready NAV pack generation.

Uses **Databricks Asset Bundles** for infrastructure + `post_deploy.py` for everything else. **4 commands, ~10 minutes, zero manual steps.**

## Prerequisites

- **Databricks workspace** — FEVM serverless recommended (needs Apps, Lakebase, Unity Catalog)
- **Databricks CLI 0.259+** — `brew install databricks` or `curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh`
- **Authenticated profile:** `databricks auth login --host <workspace-url> --profile <name>`
- **Node.js 18+** and npm
- **Python 3.9+** with `pip install "databricks-sdk>=0.36.0" asyncpg`

**Important:** Do NOT add type hints or reformat the Python source. It targets Python 3.9 on the Apps runtime; use `Optional[X]`, not `X | None`.

## Before you start

```bash
databricks catalogs list --profile <profile>          # find your catalog (FEVM: <workspace>_catalog)
databricks api get /api/2.0/sql/warehouses --profile <profile>   # copy the first warehouse "id"
```

## Deployment (4 commands)

All commands run from the repository root. Use the SAME profile and variables across all 4 steps.

### 1. Build frontend
```bash
cd app/frontend && npm install && npm run build && cd ../..
```

### 2. Deploy infrastructure
```bash
databricks bundle deploy -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=fund-ops-<initials>"
```
Creates: UC schema, Lakebase instance, data-generation job, Databricks App.

- **catalog_name**: FEVM uses `<workspace-name-underscored>_catalog`
- **lakebase_instance_name**: must be **unique across the entire Databricks account** (e.g. `fund-ops-rl` or `fund-ops-20260720`)

### 3. Generate data
```bash
databricks bundle run generate_data -t dev --profile <profile> \
  --var="catalog_name=<catalog>" \
  --var="warehouse_id=<warehouse_id>" \
  --var="lakebase_instance_name=fund-ops-<initials>"
```

> **Note:** `bundle run` executes the notebook already uploaded to the workspace. If you edit `scripts/generate_all_data.py`, you MUST re-run `bundle deploy` (step 2) first to upload the new notebook — otherwise `bundle run` silently runs the stale version.
Runs a self-contained PySpark notebook (~2 min). Creates 14 tables + 5 views from scratch.

### 4. Post-deploy
```bash
export CATALOG_NAME="<catalog>"
export WAREHOUSE_ID="<warehouse_id>"
export LAKEBASE_INSTANCE_NAME="fund-ops-<initials>"
export LAKEBASE_DATABASE="fund_ops_app"
export APP_NAME="fund-ops-portal"

python3 scripts/post_deploy.py --profile <profile>
```
Handles everything (6 steps):
1. Creates Lakebase PG database + `fund_ops_app_user`, adds Lakebase resource to app, starts compute
2. Syncs UC tables → Lakebase (14 tables, 5 views)
3. Creates Lakeview dashboard (idempotent)
4. Creates Genie space (idempotent)
5. Grants UC + Lakebase PG permissions to the app SP, enables dashboard embedding
6. Generates `app.yml` with correct IDs, uploads frontend, redeploys

The script prints the app URL when complete.

### One-command setup / teardown

`scripts/setup.py` orchestrates all 4 steps (idempotent, safe to re-run):
```bash
python3 scripts/setup.py --profile <profile> --catalog <catalog> \
  --warehouse-id <id> --lakebase-instance fund-ops-<initials>
```
`scripts/teardown.py` removes everything setup creates — Genie space, Lakeview
dashboard, bundle resources (`databricks bundle destroy`: app, job, schema), and the
Lakebase demo database + `fund_ops_app_user` role (add `--delete-instance` to drop the
Lakebase instance too):
```bash
python3 scripts/teardown.py --profile <profile> --yes
```
`setup → teardown → setup` on a clean workspace ends in a working state with no orphans.

## Verifying

1. Open the app URL — the Fund Operations dashboard shows NAV by fund.
2. Click any fund row → the NAV lineage drawer opens (components traced to source + trend).
3. Break Resolution tab → queue with AI classifications; open a break and Approve.
4. Attribution tab → toggle Fund/Strategy/Portfolio Manager; expand a sector to security-level; generate AI narrative; Ask Genie.
5. NAV Packs tab → open a pack, generate narrative, approve (CFO sign-off).
6. Analytics tab → native charts (NAV by fund, break trend, break-type mix, active return); buttons open the Lakeview dashboard / Genie in Databricks.
7. Fund Operations shows the CFO integrity KPI set (Total NAV+daily Δ, Recon Variance, AUM Reconciled %, Open Breaks + $ at risk, Avg Resolution, Active Return). All cards clickable → detail overlay + embedded assistant. Open-break counts tie out across the KPI, fund grid, custodian breakdown, and break queue (single canonical definition: status in open/escalated over all dates).
8. Feedback widget (bottom-left) → 👍/👎 + comment writes to the Lakebase `feedback` table; read back via `GET /api/feedback`. The table is created idempotently on app startup (and by post_deploy) — it is NOT part of the UC→Lakebase sync, so the sync won't drop it.
9. Queries run on Lakebase (SQL Warehouse remains an automatic backend fallback in `run_query`; there is no user-facing engine toggle). If slow, re-run `python3 scripts/setup_app_permissions.py`.

## Architecture

```
databricks.yml              DABs bundle (schema, lakebase, job, app)
app/
  app.py                    FastAPI entry + SPA serving + query-engine/AI-model middleware
  app.yml.template          post_deploy.py generates the real app.yml
  server/
    config.py               workspace config + auth
    lakebase_client.py      PostgreSQL pool with OAuth refresh
    sql_client.py           SQL Warehouse fallback
    genie_client.py         Genie Conversation API
    routes/
      fund_ops.py           Scene 1 — dashboard, NAV lineage, positions, trend
      breaks.py             Scene 2 — queue, summary, trend, resolve
      attribution.py        Scene 3 — summary (fund/strategy/PM), sector + security detail, history
      nav_pack.py           Scene 4 — pack list/detail, approve
      ai.py                 FM API narratives + floating assistant
      analytics.py          native analytics datasets + scoped Lakeview embed token
      catalog.py            Governance — in-app Unity Catalog browser (tables/views, columns, preview) + curated lineage DAG
      lp.py                 LP Reports — investor capital accounts, streamed AI letter, + /lp/letter/pdf letterhead print view
      # NAV Calculation supports point-in-time: GET /fund-ops/nav-lineage/{id}?as_of_date=YYYY-MM-DD (governed history, 17a-4/FINRA framing)
      feedback.py           POST/GET user feedback (thumbs + comment) -> Lakebase
      config.py / genie.py / admin.py
  frontend/src/components/   FundOpsDashboard, BreakQueue, Attribution, NavPack, Analytics (native charts), CatalogBrowser + DataLineage (in-app Governance views, @xyflow/react DAG), CockpitChatBar
scripts/
  generate_all_data.py      data generation (seeded, idempotent; rolling window anchored to latest business day, override LATEST_DATE=YYYY-MM-DD)
  post_deploy.py            consolidated post-deploy
  sync_to_lakebase.py       UC → Lakebase (PG views mirror the Databricks views); runs headless as the job's `sync` task or locally via CLI
  # generate_data job = gen → sync, with a daily 06:00 America/Toronto schedule (ships PAUSED)
  create_dashboard.py / create_genie_space.py / setup_app_permissions.py
```

Key patterns:
- `app/app.yml` and `frontend/dist/` are **gitignored** — `post_deploy.py` generates/uploads them.
- Lakebase is primary; SQL Warehouse is the automatic fallback (per-request `X-Query-Engine` header).
- All Lakebase SQL uses `::numeric` casts for `ROUND()` (PostgreSQL compatibility).

## Common issues

| Issue | Cause | Fix |
|-------|-------|-----|
| "Instance name is not unique" | Lakebase names are account-level unique | Use a unique `--var="lakebase_instance_name=..."` |
| App shows empty / wrong catalog | stale `app.yml` | Re-run `post_deploy.py` |
| All queries slow (SQL Warehouse) | Lakebase resource / PG grants missing | Re-run `python3 scripts/setup_app_permissions.py`, then redeploy |
| Dashboard embed fails | `databricks-sdk` < 0.36.0 | `pip install "databricks-sdk>=0.36.0"` or enable embedding in Settings |
| `X | None` syntax error | Python < 3.10 | Code uses `Optional[X]` — do not "modernize" it |

## Re-running after changes

> **Important:** `post_deploy.py` uploads only the built `frontend/dist/` and regenerates `app.yml` — it does NOT upload backend Python. Backend code (`app/server/**`, `scripts/**`) reaches the workspace only via `databricks bundle deploy`. So after editing backend routes or the data-gen notebook, run `bundle deploy` FIRST, or the app keeps running the old server code.

```bash
# Frontend-only change:
cd app/frontend && npm run build && cd ../..
python3 scripts/post_deploy.py --profile <profile>

# Backend change (routes/server) — MUST bundle deploy first:
cd app/frontend && npm run build && cd ../..           # if frontend also changed
databricks bundle deploy -t dev --profile <profile> --var=...   # uploads backend
python3 scripts/post_deploy.py --profile <profile>     # redeploys app + dist

# Data-model change (generate_all_data.py): bundle deploy → bundle run generate_data → post_deploy
```
