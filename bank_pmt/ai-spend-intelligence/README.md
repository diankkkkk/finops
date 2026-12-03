# AI Spend Intelligence

**AI spend visibility and control for bank CFOs.**

A Databricks App that turns raw AI/LLM consumption into a governed, CFO-grade
cockpit: see AI as a real opex line, control spend against budgets, charge cost
centres back to lines of business, and tie spend to value and provider risk —
all backed by governed Unity Catalog tables and an embedded Genie space for
natural-language questions.

Live (FEVM serverless): `https://ai-spend-intelligence-3036928383961086.aws.databricksapps.com`

## Stack

- **Backend:** Flask + `databricks-sdk` (Statement Execution API against a SQL
  warehouse) with a Genie Conversation API service for the chat UI. A single
  `/api/dashboard` returns all sections; a synthetic mock backend serves the
  identical payload when Unity Catalog is unreachable.
- **Frontend:** React 18 + Vite + TypeScript + Tailwind + Recharts + lucide-react,
  built into Flask's `static/` + `templates/`.
- **Data:** `finance_hub.ai_tokenomics` (Unity Catalog medallion), overlaid with
  live provider/surface mix + telemetry from the `system.ai_gateway` /
  `system.serving` tables.
- **Genie:** "AI Spend Intelligence" space, queried as the app service principal.

## Layout

```
databricks.yml        Asset Bundle (bundle name, variables, dev target)
resources/            Bundle resource definitions
  app.yml             The Databricks App
  schema.yml          The UC schema (declarative)
  jobs.yml            setup + teardown jobs
app/                  Databricks App (deployable)
  app.py              Flask entrypoint + API routes
  backend_real.py     Unity Catalog / live-overlay backend
  backend_mock.py     Synthetic backend (identical payload)
  payload_model.py    Canonical data model + derived math
  genie_service.py    Genie Conversation API + SSE streaming
  llm.py              Claude-generated action emails
  config.py           Env-driven config (warehouse, catalog, Genie space)
  app.yaml            App runtime + env
  requirements.txt
  build_frontend.sh   npm build -> static/ + templates/
  frontend/           React source (Vite)
  setup/              Setup + teardown (idempotent)
    seed_data.py      Create + populate finance_hub.ai_tokenomics
    teardown.py       Drop everything setup created (no orphans)
    genie_space.py    Provision the Genie space
    common.py         Shared config + SQL/REST helpers
BUILD_SPEC.md         Build specification
DATA_MODEL.md         Data model reference
INTERACTION_SPEC.md   Interaction / UX spec
MANUAL_DEPLOY.md      Components not covered by the bundle (Genie, warehouse)
finance-hub-base.html Wireframe (visual source of truth)
```

## Deploy — Databricks Asset Bundle

Every deployable component ships from the bundle (`databricks.yml` +
`resources/*.yml`): the **app**, the **UC schema**, and the **setup / teardown
jobs**. Components that can't be DAB-deployed (the Genie space, the shared SQL
warehouse) are in [`MANUAL_DEPLOY.md`](MANUAL_DEPLOY.md).

```bash
cd app && bash build_frontend.sh && cd ..   # build React into app/static + app/templates
databricks bundle validate -t dev
databricks bundle deploy   -t dev            # app + schema + jobs
databricks bundle run setup -t dev           # seed synthetic + live data
python app/setup/genie_space.py              # Genie space (see MANUAL_DEPLOY.md)
```

Bundle variables (override per target / on the CLI with `--var`): `app_name`,
`warehouse_id`, `catalog`, `schema`. The dev target's `workspace.host` is a
literal (DABs disallows variables on auth fields); override at runtime with the
`DATABRICKS_HOST` env var. A `prod` target is added at promotion.

### Setup / teardown (idempotent)

Both are safe to re-run and rebuild the demo from zero. Run via the bundle jobs
(`databricks bundle run setup|teardown -t dev`) or directly:

```bash
# setup: create schema objects + seed data
python app/setup/seed_data.py --warehouse-id=<id> --catalog=finance_hub --schema=ai_tokenomics

# teardown: drop everything setup created (add --drop-schema to remove the schema too,
# --genie-space-id=<id> to delete the Genie space)
python app/setup/teardown.py  --warehouse-id=<id> --catalog=finance_hub --schema=ai_tokenomics --drop-schema
```

Full teardown of a bundle-managed target: `python app/setup/teardown.py --genie-space-id=<id>`
then `databricks bundle destroy -t dev`.

App runtime config (see `app/config.py` / `app/app.yaml`):
`DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_CATALOG`, `DATABRICKS_SCHEMA`,
`GENIE_SPACE_ID`, `USE_MOCK_BACKEND`.

## Local dev

```bash
cd app
python -m venv venv && source venv/bin/activate && pip install -r requirements.txt
cd frontend && npm install && npm run dev   # Vite dev server
# or run the Flask app against the built assets:
cd app && USE_MOCK_BACKEND=true python app.py
```

## Data collection

To measure this demo's adoption, its app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
