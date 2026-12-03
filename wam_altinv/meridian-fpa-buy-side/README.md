# Meridian FP&A Command Center

A live, deployable **Databricks App** demoing a next-generation FP&A workflow for a buy-side
asset manager's CFO — **Expense Management & Unit Economics**. Fictional customer "Meridian
Capital" ($180B AUM); persona Dana Ruiz, VP of FP&A. Sibling to the FundOps portal.

The story: the board meets in 48 hours, the expense ratio ticked up, and Dana must explain
*why*, defend it by fund/strategy, and commit to a credible reforecast — then hand the next
cycle to an autonomous (but human-supervised) FP&A agent.

See `PROJECT.md` for the full brief, `PLAN.md` for the phased plan.

## Enablement (run this demo)

- **Pitch deck:** [`enablement/PITCH_DECK.md`](enablement/PITCH_DECK.md)
- **Demo script (talk track):** [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md)
- **Demo video:** see [`enablement/README.md`](enablement/README.md) (recording URL)
- **Setup / teardown:** [`setup/README.md`](setup/README.md)

## Architecture

- **Data:** synthetic `meridian_fpa.core` schema in Unity Catalog (Delta). Everything ties
  out to the cent — see `DATA_MODEL.md`. Generator: `src/generate_data.py`.
- **Semantic layer:** KPI views + UC functions (`sql/01_semantic_layer.sql`), `ai_forecast()`
  reforecast (`sql/02_reforecast.sql`), AI variance narratives (`sql/03_ai_narratives.sql`).
- **App:** React + Vite + Tailwind SPA (`app/frontend`) served by FastAPI (`app/backend`),
  querying the serverless SQL warehouse. Design tokens extracted from FundOps → `DESIGN_SYSTEM.md`.
- **Intelligence:** AI/BI Genie space ("Ask Meridian", `GENIE_CONTEXT.md`) + a Mosaic AI FP&A
  agent (Autonomous Finance view).

## Prerequisites

- Databricks CLI authenticated to the target workspace:
  `databricks auth login --host <your-workspace-host> --profile <your-profile>`
- A **CREATE CATALOG** grant (this workspace gates catalog creation). Request via FEVM:
  `external_data_source` use case. Or have an admin create catalog `meridian_fpa` and grant you `ALL PRIVILEGES`.
- Python venv: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`
- Node 18+ / npm for the frontend.

## Build & deploy (one command)

```bash
python3 setup/setup.py --profile <your-profile> --warehouse-id <your-warehouse-id> \
  --catalog wam_altinv --schema meridian_fpa_buy_side --app-name meridian-fpa-buy-side
```

This: generates data → loads UC tables → builds the semantic layer + reforecast + narratives
→ builds the frontend → deploys the Databricks App. It is **idempotent** — safe to re-run.

To tear everything down (no orphans): `python3 setup/teardown.py --profile <profile> --warehouse-id <id> --yes`.
See [`setup/README.md`](setup/README.md) for details. (`build.sh` remains as a thin bash equivalent.)

## Local dev

```bash
# backend (terminal 1)
.venv/bin/uvicorn app.backend.app:app --reload --port 8000
# frontend (terminal 2)
cd app/frontend && npm run dev        # proxies /api to :8000
```

## Run the demo

Follow `DEMO_SCRIPT.md` — a 5-question board-prep sign-off walkthrough with talk track.

## Repo layout

```
PROJECT.md PLAN.md DESIGN_SYSTEM.md DATA_MODEL.md GENIE_CONTEXT.md DEMO_SCRIPT.md
databricks.yml build.sh
src/    generate_data.py  load_to_uc.py  run_sql.py
sql/    01_semantic_layer.sql  02_reforecast.sql  03_ai_narratives.sql
app/    app.yaml requirements.txt  backend/  frontend/
data/   output/   (generated parquet + reconciliation report)
```

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
