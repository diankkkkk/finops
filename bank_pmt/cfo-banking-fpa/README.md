# fpa-bank-demo-v2 (staging)

> **v2 staging clone of `fpa-bank-demo`.** Original lives at `../fpa-bank-demo/` and remains live and untouched at `https://fpa-bank-demo-3036928383961086.aws.databricksapps.com`.
> This v2 branch carries the top-5 FP&A consultant fixes (P&L math tied, single as-of date, vocabulary fixes, real Genie + FMAPI wired in, waterfall bridge) and a demo/live toggle. Catalog: `fpa_demo_v2` (isolated). Promote with `swap_strategy_option_A` from the scoping doc when ready.

Databricks App (**FastAPI + React**) for an **FP&A banking demo**: assumption accountability (who submitted what, rationale, lock state and timestamps) and real-time-style performance vs forecast with downstream impact callouts.

Personas: P&amp;L owners, LoB CFOs, FP&amp;A, Marketing / Treasury / Product contributors, technical and non-technical users.

### Unity Catalog (`fpa_demo`) — medallion layout

All curated assets live under catalog **`fpa_demo`**:

| Schema | Role |
|--------|------|
| **bronze** | Synthetic raw extracts (processor spend, GL/P&amp;L bridge, channel acquisition, macro rates). |
| **silver** | Conformed views over bronze (typing / light cleansing). |
| **gold** | Application tables: `assumption_register`, `performance_vs_forecast`, `forecast_output_kpis`, `pnl_actuals_vs_plan`, `key_assumption_bridge`, `channel_funnel`, `channel_alerts`, `app_interaction_log` (audit). |

**Bootstrap (after `databricks auth login` to your workspace):**

The fastest path is the one-command, idempotent **[`setup/`](setup/README.md)** flow, which
builds the UC catalog/tables/seed **and** trains + deploys the 5 forecast models + agent, and
has a matching **teardown** (a clean workspace can run setup → teardown → setup with no manual steps):

```bash
uv run --group training python setup/setup.py --warehouse-id <WAREHOUSE_ID>
# ...or just the UC catalog/tables/seed (no training deps):
uv run python scripts/bootstrap_uc_assets.py <WAREHOUSE_ID>
```

`scripts/bootstrap_uc_assets.py` still runs the SQL files in `infra/fpa_demo/` in numeric order
(`01_` … `11_`) on its own if you only want the medallion assets. To remove everything, see
[`setup/README.md`](setup/README.md) (`setup/teardown.py` + `databricks bundle destroy`).

Grant read/write on `fpa_demo.gold.assumption_register` and `fpa_demo.gold.app_interaction_log` to the app service principal if you want locks/creates and audit persistence from UC.

### Runtime configuration

| Env var | Purpose |
|---------|---------|
| `FPA_BANK_DEMO_USE_UC` | `true` to read/write gold tables via SQL warehouse. |
| `FPA_BANK_DEMO_WAREHOUSE_ID` | Warehouse GUID for Statement Execution API. |
| `FPA_BANK_DEMO_UC_CATALOG` | Defaults to `fpa_demo`. |
| `FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY` | Default `true` — if UC fails, fall back to `demo_store` + offline fixtures. |

When UC is off or unset, the UI still works using **in-memory assumptions** (`demo_store.py`) and **offline fixtures** (`offline_fixtures.py`) aligned with the seeded SQL.

### PRD & wireframe

Product narrative follows **PRD: Modern FP&A for Banking and Payments** (Google Doc). UI modules match **Module 1 — Assumption workspace**, **Module 2 — Performance vs forecast** (Full P&amp;L + vs key assumptions), **Module 3 — Channel performance**. Local wireframe reference: `fpna_mockup_v2.html` (user Desktop copy).

## 🛠️ Tech Stack

This application leverages a powerful, modern tech stack:

- **Backend** 🐍 Python + [FastAPI](https://fastapi.tiangolo.com/)
- **Frontend** ⚛️ React + [shadcn/ui](https://ui.shadcn.com/)
- **API Client** 🔄 Auto-generated TypeScript client from OpenAPI schema

## 🚀 Quick Start

### Development Mode

Start all development servers (backend, frontend, and OpenAPI watcher) in detached mode:

```bash
apx dev start
```

This will start an apx development server, which in it's turn runs backend, frontend and OpenAPI watcher.
All servers run in the background, with logs kept in-memory of the apx dev server.

### 📊 Monitoring & Logs

```bash
# View all logs
apx dev logs

# Stream logs in real-time
apx dev logs -f

# Check server status
apx dev status

# Stop all servers
apx dev stop
```

## ✅ Code Quality

Run type checking and linting for both TypeScript and Python:

```bash
apx dev check
```

## 📦 Build

Create a production-ready build:

```bash
apx build
```

## 🚢 Deployment

Build, sync files to the workspace, **then push code to the running App** (two steps — [bundle deploy alone does not update app compute](https://docs.databricks.com/aws/en/dev-tools/bundles/apps-tutorial)):

```bash
apx build
databricks bundle deploy -p <your-profile>
databricks bundle run fpa-bank-demo-app -p <your-profile>
```

The `bundle run` step deploys the app source to compute. Without it, the public app URL can keep serving an older build even though `.bundle/...` was updated.

After deploy, set **Databricks App** environment variables so reads/writes hit Unity Catalog (not only in-memory fallback):

- `FPA_BANK_DEMO_USE_UC=true`
- `FPA_BANK_DEMO_WAREHOUSE_ID=<serverless SQL warehouse id>` (same ID used for `bootstrap_uc_assets.py`)

Optional: `FPA_BANK_DEMO_UC_FALLBACK_TO_MEMORY=false` in production if you want hard failures when UC is unavailable.

**Audit trail:** assumption **create**, **lock**, and **unlock** append rows to `fpa_demo.gold.app_interaction_log` (JSON `payload` column). List via API: `GET /api/fpa/interaction_log?limit=200`, or query the table in a notebook.

---

<p align="center">Built with ❤️ using <a href="https://github.com/databricks-solutions/apx">apx</a></p>

## Data collection

To measure this demo's adoption, its app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
