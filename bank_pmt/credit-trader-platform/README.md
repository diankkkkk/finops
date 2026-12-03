# Credit Trader

A Databricks App demo for **credit trading desks** — an RFQ (request-for-quote)
intelligence agent that pairs a live trading blotter with an AI assistant grounded in
the desk's own data. Built on **Lakebase** (managed Postgres) for low-latency
operational reads and the **Foundation Model API** (Claude Sonnet 4.5) for briefings and
Q&A, served end-to-end as a **Databricks App**.

## Enablement

- **Demo video:** [Credit Trader — Capital Markets trading demo](https://drive.google.com/file/d/1m2Pl7yLg4KrAku-IuIYakeT0kNYwFLD5/view?usp=sharing)

---

## Why this demo (business context)

**The pain.** On an investment-grade / high-yield corporate-bond and CDS desk, RFQs
arrive in bursts across multiple electronic venues (Tradeweb, MarketAxess, Bloomberg) and
over voice. A trader has **seconds** to price each one, and the context that makes a good
quote — where similar bonds last traded, how a given counterparty behaves, the desk's
current axe/inventory, and recent hit ratio at each spread level — is scattered across
screens and memory. The cost of thin context is concrete: quotes that miss the market by
a basis point or two lose the trade to a competitor, and quotes that are too aggressive
win business at spreads that erode P&L. Meanwhile the desk head has no single, live view
of hit ratio, spread capture, and P&L by trader, sector, and venue.

**Who it's for.** Three personas, each with a scoped view:

| Persona | What they need |
|---------|----------------|
| **Head of Credit** | Desk-wide hit ratio, spread capture, P&L, and concentration/position risk across sectors and venues. |
| **Credit Trader** | Fast, contextual pricing on incoming RFQs for their own book — comparable trades, dealer behavior, current axes. |
| **Credit Sales** | Client-facing view of flow and win/loss, and where the desk is competitive. |

**The outcome the demo tells.** Put the desk's context and an AI analyst one click away
so pricing decisions take **seconds, not minutes**. The app surfaces the metrics that
move the number — **Hit Ratio, Win Rate, Avg Spread, Total P&L, Total Volume, Active
RFQs** — and lets any persona ask the desk a plain-language question ("where are we losing
IG Financials, and by how many bps?") and get an answer grounded in the live blotter, with
citations back to the underlying RFQs and trades.

## The data (synthetic)

All data is **synthetic** — generated locally, no customer data. The seed loads roughly:

- **~4,000 RFQs** and **~2,000 executed trades** across **IG / HY corporate bonds and
  single-name CDS**, spanning multiple sectors (Financials, Energy, Industrials, …) and
  rating buckets.
- **Venues:** Tradeweb, MarketAxess, Bloomberg, and voice.
- **Reference entities:** dealers, clients/asset managers, and securities — realistic
  market participants used as reference data only.
- Per-persona **AI briefings** and **citations** that ground the assistant's answers.

Tables (Postgres, in database `credit_trader`):

| Table | Contents |
|-------|----------|
| `rfqs` | Requests-for-quote: side, notional, quoted spread (bps), status (won/lost/pending), venue, sector, rating, trader, client, dealer. |
| `trades` | Executed trades with P&L (bps and dollars), linked back to their RFQ. |
| `securities`, `clients`, `dealers` | Reference dimensions. |
| `briefings` | Per-persona daily briefing text used to seed the AI panel. |
| `citations` | Source snippets the assistant cites when answering. |

## What the app shows

- **KPI tiles** — six desk metrics with week-over-week deltas and 14-day sparklines,
  clickable into a per-KPI drilldown by sector / venue / rating.
- **Charts** — hit-ratio and time-to-close trends, top dealers by P&L, net position by
  axe, spread-vs-execution scatter, and axe recommendations.
- **Active RFQ blotter** — sortable table; click a row for full trade detail and the
  agent's reasoning trace.
- **AI Insights panel** — a persona-specific daily briefing plus a grounded **chat**
  assistant. The chat can be backed by a **Genie Space**, **Claude** (Foundation Model
  API), or **OpenAI**, selectable in the UI.
- **Open in Databricks** — header menu that deep-links to the underlying assets (the
  model-serving endpoint and the Lakebase database instance) so you can show the substance
  behind the UI during a demo.

## Architecture

```
┌──────────────┐   /api/*   ┌──────────────┐   psycopg    ┌────────────────────┐
│ React (Vite) │ ─────────▶ │ FastAPI      │ ───────────▶ │ Lakebase (Postgres)│
│  blotter/UI  │            │  app.py      │              │  db: credit_trader │
└──────────────┘            │  server/*    │              └────────────────────┘
                            │              │   REST
                            │              │ ───────────▶ Foundation Model API
                            └──────────────┘              (Claude Sonnet 4.5)
        served together as a single Databricks App
```

- **Frontend:** Vite + React + Tailwind (custom HTML table, no AG Grid). Built to
  `frontend/dist` and served by FastAPI.
- **Backend:** FastAPI (`app.py` + `server/routes/*`), a psycopg connection pool against
  Lakebase (`server/db.py`), and a Foundation Model client (`server/llm.py`).
- **Data:** Lakebase managed Postgres (database `credit_trader`).
- **AI:** Foundation Model API serving endpoint `databricks-claude-sonnet-4-5`
  (referenced, not created). Model calls route through the workspace AI Gateway.
- **Auth:** dual-mode (`server/config.py`) — a Databricks CLI profile in local dev, and
  auto-injected service-principal credentials in the Databricks Apps runtime.

## Repository layout

```
credit-trader/
├── app.yaml                     # Databricks App config (command + env + lakebase resource)
├── databricks.yml               # Asset Bundle: app + seed job + variables
├── app.py                       # FastAPI entry (mounts /api/* + built SPA)
├── requirements.txt             # psycopg, openai, fastapi, databricks-sdk
├── Makefile                     # make setup / make teardown
├── server/
│   ├── config.py                # Dual-mode auth + workspace host resolution
│   ├── db.py                    # psycopg pool against Lakebase
│   ├── llm.py                   # Foundation Model client (chat + briefing)
│   └── routes/                  # rfqs, trades, metrics, briefing, citations,
│                                #   trace, chat, charts, drilldown, alerts, links
├── frontend/
│   ├── src/                     # React app (components, api client)
│   └── dist/                    # Built SPA (committed; served in production)
├── scripts/
│   ├── setup.py / teardown.py   # Idempotent provision / destroy
│   ├── post_deploy.py           # Attach Lakebase resource binding
│   └── seed_lakebase_job.py     # Seed job entry (run on the workspace)
└── data/
    ├── builders.py              # Synthetic data generators
    ├── schema_pg.sql            # Postgres DDL
    └── seed_lakebase.py         # One-time local seed via psycopg
```

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Prerequisites

- **Databricks CLI** (`databricks -v` ≥ 0.220) authenticated to a workspace via a
  profile — set `export DATABRICKS_PROFILE=<your-profile>` (used throughout below).
- **Serverless-enabled workspace** that can host a **Lakebase** instance and a
  **Databricks App**, with access to the **`databricks-claude-sonnet-4-5`** serving
  endpoint (Foundation Model API).
- **Python 3.10+** and [`uv`](https://github.com/astral-sh/uv) for local dev.
- **Node 18+** and npm to build the frontend.

> The target workspace is determined entirely by your CLI profile / `DATABRICKS_PROFILE`;
> nothing in this repo hardcodes a workspace URL or host.

## Quickstart (recommended)

The demo provisions and tears down from zero with two idempotent commands:

```bash
export DATABRICKS_PROFILE=<your-profile>

make setup     PROFILE=$DATABRICKS_PROFILE   # create Lakebase → deploy app + job → post-deploy → seed
make teardown  PROFILE=$DATABRICKS_PROFILE   # destroy app + job, purge the Lakebase project
```

Under the hood (`scripts/setup.py`, `scripts/teardown.py`):

- **setup** — get-or-create the Lakebase `projects/credit-trader/branches/production/endpoints/primary`,
  `databricks bundle deploy`, run `scripts/post_deploy.py` (attaches the Lakebase resource
  binding, starts the app, and grants the app's service principal DB access), then
  `databricks bundle run seed_data`. Every step is get-or-create /
  `--replace-existing` / `CREATE … IF NOT EXISTS`, and the seed `TRUNCATE`s before insert —
  so `setup → teardown → setup` always lands in a clean, working state.
- **teardown** — `databricks bundle destroy` (app + job + synced files) and
  `databricks postgres delete-project projects/credit-trader --purge` (cascades the branch,
  endpoint, and `credit_trader` database). Missing resources are treated as already-gone,
  so it is safe to re-run.

> The Foundation Model serving endpoint (`databricks-claude-sonnet-4-5`) is a shared,
> pre-existing workspace resource — it is *referenced*, not created, so teardown leaves it
> in place.

When `make setup` finishes it prints the deployed app URL. Open it and switch personas
from the header.

## Manual deploy (step by step)

If you'd rather run the steps yourself instead of `make setup`:

```bash
export DATABRICKS_PROFILE=<your-profile>

# 1. Build the frontend
cd frontend && npm install && npm run build && cd ..

# 2. Deploy the bundle (creates the app + seed job)
databricks bundle deploy -p "$DATABRICKS_PROFILE"

# 3. Attach the Lakebase binding, start the app, grant the service principal DB access
python3 scripts/post_deploy.py --profile "$DATABRICKS_PROFILE"

# 4. Seed the database (loads schema + ~4,000 synthetic RFQs and trades)
databricks bundle run seed_data -p "$DATABRICKS_PROFILE"
```

## Local development

```bash
export DATABRICKS_PROFILE=<your-profile>

# Backend
uv venv && uv pip install -r requirements.txt
uvicorn app:app --reload --port 8000

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
# Vite proxies /api → http://localhost:8000
```

The backend resolves the Lakebase host and an OAuth token via the CLI profile on the first
query; tokens auto-refresh at ~50 min (TTL is 1h). To seed a local run directly:

```bash
python data/seed_lakebase.py --profile "$DATABRICKS_PROFILE"
```

## Managing the Lakebase resource

```bash
databricks postgres list-endpoints \
  projects/credit-trader/branches/production -p "$DATABRICKS_PROFILE"

# Adjust autoscaling (example: 0.5–4.0 CU)
databricks postgres update-endpoint \
  projects/credit-trader/branches/production/endpoints/primary \
  spec.autoscaling_limit_min_cu,spec.autoscaling_limit_max_cu \
  --json '{"spec":{"autoscaling_limit_min_cu":0.5,"autoscaling_limit_max_cu":4.0}}' \
  -p "$DATABRICKS_PROFILE"
```

## Troubleshooting

- **App loads but panels are empty / 500s** — the Lakebase resource binding isn't attached
  or the DB isn't seeded. Re-run `python3 scripts/post_deploy.py --profile <profile>` then
  `databricks bundle run seed_data -p <profile>`.
- **`frontend/dist not found`** in the app logs — run `npm run build` in `frontend/` and
  redeploy; the built bundle is served by FastAPI in production.
- **Chat returns an error** — confirm the app's service principal has `CAN_QUERY` on the
  `databricks-claude-sonnet-4-5` serving endpoint (declared in `databricks.yml`).

## Ownership & contact

- **Owner / maintainer:** Nasir Dakri — `nasir.dakri@databricks.com`
- **Team:** Field Engineering — Financial Services (FINS), sub-industry Banking & Payments
- **Repository:** [`databricks-field-eng/fins-fe`](https://github.com/databricks-field-eng/fins-fe) → `demos/bank_pmt/credit-trader`
- **Issues / requests:** open a GitHub issue on `fins-fe` and tag the owner.
