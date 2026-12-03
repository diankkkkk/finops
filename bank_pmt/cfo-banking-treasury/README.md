# CFO Treasury Command Center

A "day in the life of a Treasurer" demo for **Databank**, a ~$70B US super-regional bank: a Flask + **React** Databricks App over governed Unity Catalog tables (`treasury_catalog.treasury_cc`), with live **Genie One** chat embedded on every tab, an AI alert rail, real-time FedNow / Fedwire settlement telemetry, nine-quarter CCAR views, and an agentic ALCO pre-read generator. The repo is a **Databricks Asset Bundle** (`databricks.yml`) — see *Deploy with Databricks Asset Bundles* below.

## See the React UI (sidebar, light theme)

The app serves the **React** dashboard when the frontend is built. If you still see the old dark dashboard (top tabs, navy theme), do this:

1. **Build the frontend** (from project root):
   ```bash
   cd frontend && npm ci && npm run build && cd ..
   ```
2. **Start the app from the project root**:
   ```bash
   cd /path/to/cfo-play-app
   python app.py
   ```
3. In the console you should see: **"Serving React UI from frontend/dist"** and **"Treasury Data Hub running on ... (React UI)"**. If you see "legacy dashboard" instead, `frontend/dist` was not found (wrong working directory or build not run).
4. Open **http://localhost:8080** and do a **hard refresh** (Cmd+Shift+R or Ctrl+Shift+R) or use a new incognito window so the browser doesn’t use a cached version of the old UI.

For deployment (e.g. Databricks), the bundle must include `frontend/dist`; see **DEPLOY.md**.

## Data mapping (from Excel)

- **Gold** (`treasury_gold`): `exec_fed_position_kpis`, `exec_cash_position_kpis`, `exec_reg_headroom_kpis`, `exec_deposit_stability_kpis`, `alerts_events`
- **Silver** (`treasury_silver`): `fact_account_balance`, `fact_deposit_balance`, `fact_securities_position`, `fact_funding_position`

Catalog is set via `DATABRICKS_CATALOG` (default `treasury_catalog`).

## Run locally

```bash
# Mock data (no Databricks)
export USE_MOCK_BACKEND=true
python app.py
# or: flask --app app.py run
```

Open http://localhost:8080 (or the port shown in the console).

## Run with real data (Databricks)

1. Set environment:
   - `USE_MOCK_BACKEND=false`
   - `DATABRICKS_WAREHOUSE_ID` = your SQL warehouse ID
   - `DATABRICKS_CATALOG` (optional, default `treasury_catalog`)
2. Use [Databricks SDK config](https://docs.databricks.com/en/dev-tools/auth.html) (e.g. `databricks auth login` or env `DATABRICKS_HOST` + `DATABRICKS_TOKEN`).
3. Run: `python app.py`

## Deploy with Databricks Asset Bundles

The repo is a bundle (`databricks.yml`) with two resources: the `cfo-treasury` **app** (source = this repo) and a serverless `frontend_build` **job** (`scripts/fe_build_notebook.py`).

```bash
databricks bundle validate -t prod -p <profile>
databricks bundle deploy   -t prod -p <profile>            # upload source + create/update resources
databricks bundle run cfo_treasury -t prod -p <profile>    # deploy & start the app
databricks bundle run frontend_build -t prod -p <profile>  # rebuild the React bundle on serverless
databricks bundle run demo_setup -t prod -p <profile>      # seed all governed demo data (idempotent)
```

Nothing in the bundle is pinned to one workspace: the target host comes from your CLI profile (`-p`) or `DATABRICKS_HOST`, and catalog/schema/warehouse are bundle **variables** (`--var="catalog=…"` or `BUNDLE_VAR_*` env vars).

- The React build is **checked in** (`static/assets` + `templates/dashboard.html`), so `deploy` + `run cfo_treasury` is enough to stand the demo up.
- Frontend changes: `./scripts/build_frontend_remote.sh [profile]` builds on serverless via the `treasury_catalog.treasury_cc.build_artifacts` volume and re-stages the artifacts (works from machines without npm egress); commit the result.
- The original app in the `fe-vm-naeem` workspace predates the bundle — adopt it once instead of creating a duplicate: `databricks bundle deployment bind cfo_treasury cfo-treasury -t prod`.
- Data: `scripts/seed_dashboard_sections.py` seeds the governed section table from the checked-in `dashboard_sections_snapshot.json`; `scripts/seed_typed_tables.py` recreates the Genie typed tables (chains to `seed_story_tables.py` for the date-floating history/events views); `genie_space_export.json` is the full Genie space definition.
- A fresh app's **service principal** still needs grants: `USE CATALOG` / `USE SCHEMA` + `SELECT` on `treasury_catalog.treasury_cc.*`, `CAN USE` on the SQL warehouse, and `CAN RUN` on the Genie space (IDs in `app.yaml`).
- The `dev` target (`mode: development`) deploys a prefixed copy (`dev-<user>-cfo-treasury`) for iteration.

## Setup & teardown (rebuild from zero)

`setup/` holds the idempotent lifecycle scripts (details in `setup/README.md`):

```bash
python3 setup/setup.py --profile <profile>                  # UC containers + all governed data + Genie space (safe to re-run)
python3 setup/setup.py --profile <profile> --deploy prod    # …and deploy + start the app via the bundle
python3 setup/teardown.py --profile <profile> --yes         # remove everything setup created (dry-run without --yes)
```

Both honor `TREASURY_CATALOG` / `TREASURY_SCHEMA` / `DATABRICKS_WAREHOUSE_ID`, so a scratch schema like `TREASURY_SCHEMA=treasury_cc_ci` gives a full sandbox copy — that pattern is how the setup → teardown → setup cycle is verified without touching the live demo. The bundle's `demo_setup` job runs the same seeding on serverless inside the workspace.

## Deploy as Databricks App

1. In `app.yaml`, set `USE_MOCK_BACKEND` to `false`.
2. **Add a SQL warehouse as an app resource** (recommended): In **Configure** → **App resources** → **+ Add resource** → **SQL warehouse**, attach the warehouse used for dashboard and Genie. The default resource key is `sql-warehouse`; `app.yaml` sets `DATABRICKS_WAREHOUSE_ID` via `valueFrom: sql-warehouse`. If you don't add the resource, set `DATABRICKS_WAREHOUSE_ID` to a literal `value` in `app.yaml` instead of `valueFrom`.
3. **Add the Genie space as an app resource** (required for the Treasury Assistant chat):
   - In the [Databricks App](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/genie) **Configure** step, go to **App resources** → **+ Add resource**.
   - Select **Genie space** as the resource type.
   - Choose the Genie space that uses your treasury catalog/tables.
   - Set permission to **Can run** (so the app can submit queries and get responses).
   - (Optional) Use the default resource key `genie-space`, or set a custom key and use that same key in `app.yaml` under `GENIE_SPACE_ID.valueFrom`.
   - Databricks will grant the app's service principal the chosen permission on that Genie space and inject its ID into `GENIE_SPACE_ID` at runtime.
4. Ensure the app's **service principal** can access the data the Genie space uses: **USE CATALOG**, **USE SCHEMA**, and **SELECT** on the relevant Unity Catalog tables (same as for the dashboard).
5. Create and deploy the app (CLI or Asset Bundles). Example with CLI:

   ```bash
   databricks apps create treasury-dashboard --profile <profile>
   databricks workspace import-dir . /Workspace/Users/<user>/apps/treasury-dashboard --profile <profile>
   databricks apps deploy treasury-dashboard --source-code-path /Workspace/Users/<user>/apps/treasury-dashboard --profile <profile>
   ```

### If the app crashes on deploy ("app crashed unexpectedly")

- **Include all Python sources in the deploy:** Ensure `backend_real.py`, `backend_mock.py`, `alert_rules.py`, `config.py`, `genie_service.py`, and `app.py` are in the path you deploy (e.g. the workspace folder used in `--source-code-path`). If `backend_real` is missing, the app will fall back to `backend_mock` and run with sample data.
- **valueFrom resources:** If you use `valueFrom: sql-warehouse` or `valueFrom: genie-space` in `app.yaml`, add the corresponding **SQL warehouse** and **Genie space** resources in the app’s **Configure** → **App resources**. If a referenced resource is missing, the env var may be empty and the app can fail.
- **Check app logs** in the Databricks app run page for the exact Python traceback.

## AI Dev Kit (skills)

To use Databricks skills and MCP from the [ai-dev-kit](https://github.com/databricks-solutions/ai-dev-kit):

```bash
curl -sL https://raw.githubusercontent.com/databricks-solutions/ai-dev-kit/main/install.sh | bash
```

Choose Cursor (and optionally other tools) and follow the prompts. Skills are installed under `.claude/skills` or `.cursor/skills` depending on your selection.

## Treasury Assistant (Genie space)

The app includes a **Treasury Assistant** chat (in-window panel) for natural-language questions over your treasury data.

- **In the UI:** Click **Treasury Assistant** in the dashboard header to open the panel.
- **Deployed as a Databricks App:** Add a [Genie space resource](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/genie) in Configure → App resources so the app gets **Can run** on the space and `GENIE_SPACE_ID` is set via `valueFrom: genie-space`. The app's service principal must also have access to the data sources used by the Genie space (USE CATALOG, USE SCHEMA, SELECT).
- **Local / non-App runs:** Set `GENIE_SPACE_ID` in `.env` or leave the default in `config.py` and ensure your credentials have **Can run** on the Genie space and its SQL warehouse.

### Claude Code MCP (query Genie from the agent)

`.mcp.json` registers a **treasury-genie** MCP server so Claude Code can query the Treasury Data Hub Genie space directly. It runs `scripts/genie_mcp_proxy.py`, a stdlib-only bridge to the workspace's [managed MCP endpoint](https://docs.databricks.com/aws/en/generative-ai/mcp/managed-mcp) (`/api/2.0/mcp/genie/<space_id>`) that fetches short-lived OAuth tokens from the Databricks CLI cache on each request — no tokens in config, and hourly expiry is handled automatically.

- **Prereq:** `databricks auth login --profile fe-vm-naeem` (or your own profile — override with `DATABRICKS_CONFIG_PROFILE`; `DATABRICKS_HOST` and `GENIE_SPACE_ID` are also overridable).
- **Enable:** restart Claude Code in this repo and approve the project MCP server when prompted (`/mcp` shows status).

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Project layout

- `app.py` – Flask app; `/` dashboard, `/genie` Genie chat, `/api/dashboard` and `/api/genie/ask` APIs.
- `genie_service.py` – Genie Conversation API (start conversation, follow-ups, query results).
- `backend_mock.py` – Sample payload matching the UI (exec metrics, balance sheet, loans, funding).
- `backend_real.py` – Reads from `catalog.treasury_gold.*` and `catalog.treasury_silver.*`.
- `config.py` – `USE_MOCK_BACKEND`, catalog, schema names, `GENIE_SPACE_ID`.
- `frontend/` – React app (Vite + TypeScript). Build with `cd frontend && npm run build`; output in `frontend/dist`. Flask serves it at `/` when `frontend/dist` exists.
- `templates/dashboard.html` – Legacy dashboard (fallback when React build is missing); data from `/api/dashboard`.
- `templates/genie_chat.html` – Genie chat UI; calls `/api/genie/ask`.
