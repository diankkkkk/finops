# Investment Research & Demand Intelligence — Databricks App

A Databricks App (React + FastAPI) centered on **market research = governed,
AI-powered demand & flow intelligence**: where client demand is and where it is
going (executed-flow demand by asset class, an `ai_forecast` forward curve, and
flow concentration), cross-sell whitespace as the downstream payoff, and the
equity-coverage/filings experience retained as an external-augmentation layer.
A live, model-routed demand brief and an embedded Genie agent sit over the data.

**Live app:** created by `bundle deploy`; find its URL with `databricks apps get research-workspace` or in **Compute → Apps** (SSO-gated to workspace users).

## Information architecture (Intelligence view — section nav)

The default view leads with **Demand intelligence**, then **Opportunities**,
then **Coverage & filings**. The top bar (identity, Terminal|Intelligence toggle,
model selector) and the Market Pulse band sit above all three.

1. **Demand intelligence (primary centerpiece)** — demand by asset class (traded
   notional + trades + trend, from `FactTrades`); the demand forecast
   (actuals + the forward `ai_forecast` line with lo/hi band, per asset class,
   from `product_demand_forecast`); flow concentration by venue/region
   (`DimExchange`) and client segment (`DimAccount`); and **Generate demand
   brief** — a live, model-routed narrative via Model Serving.
2. **Opportunities (secondary payoff)** — ranked cross-sell whitespace from
   `client_crosssell` (client, segment, recommendation, propensity, est.
   opportunity). Select a client → rationale + peer penetration + **Draft
   outreach** (model-routed).
3. **Coverage & filings (external augmentation)** — the retained equity-research
   experience (priority alert, covered universe with AI signals, company
   deep-dive with cited findings, draft notes) over the demo schema.

The **Terminal** view mirrors this with a `DEMAND` screen (asset-class demand
table + `ai_forecast` series), an `OPP` screen (whitespace list + client
drilldown), and the existing `COV` coverage screens. Commands: `DEMAND`, `OPP`,
`COV`, `<TKR> GO`, `GENIE`, `HELP`.

The Research Agent rail uses the **Market & Demand Intelligence** Genie space
(`${var.genie_space_id}`) over the flow star schema.

### Original equity-research IA (now the Coverage & filings layer)

- **Landing page** — cinematic entry (animated ambient field, Data→AI→Insight flow,
  "Enter workspace"). Top-right authenticated identity (the signed-in SSO user).
  Info buttons throughout explain the Databricks feature behind each area.
- **Market Pulse band** (orient) — live KPI tiles (S&P 500, XLI, 10Y, VIX, Coverage
  Index, client flow Net Flow, RFQ Volume) with sparklines + a scrolling ticker tape;
  client-side synthetic streaming. Info button frames the production pattern
  (Lakeflow Declarative Pipelines + Structured Streaming → Delta in Unity Catalog).
- **Priority alert** (triage) — collapsible; reads the high-severity row from
  `alerts`. HON covenant breach + net-sell streak + client exposure,
  with links to the draft note and the company. (Lakeflow info button.)
- **Coverage** (scan) — partitioned into collapsible groups: a pinned "Needs
  attention" group (flagged names) first, then by sector. Each row carries AI
  tone/sentiment badges from `coverage_scorecard` (AI Functions), flags, and rec.
- **Company deep-dive** (dig) — on-demand slide-over: AI coverage signal, cited
  findings with expandable `doc_title ¶n` excerpts (Vector Search), client flow
  chart, materiality table, client exposure.
- **Research Agent** (ask) — collapsible right rail; AI/BI Genie chat over
  the Genie space (text answer + generated SQL + result preview).
- **One-click draft note** — reveals the pre-generated `draft_notes`
  markdown (inline citations rendered) in a drawer.

## Architecture

```
app/
├── app.yaml                 # Databricks Apps runtime config (uvicorn + resource env)
├── app.py                   # FastAPI entry: mounts /api routes + serves React build
├── requirements.txt         # Python deps (pip — Apps installs from this)
├── server/
│   ├── config.py            # Dual-mode auth (CLI profile locally / SP in Apps)
│   ├── sql.py               # StatementExecutionAPI wrapper (warehouse queries)
│   └── routes/
│       ├── data.py          # /api/alerts, /covered, /company/{id}, /note/{id}
│       └── genie.py         # /api/genie/start, /api/genie/ask (polls to completion)
└── frontend/                # Vite + React + TypeScript (recharts, react-markdown)
    ├── src/
    │   ├── App.tsx          # Page composition + state
    │   ├── api.ts, types.ts
    │   └── components/      # HeroAlert, CoveredGrid, CompanyDetail, FlowChart,
    │                          NoteDrawer, GenieChat
    └── dist/                # Built frontend — IS synced to the workspace (served by FastAPI)
```

Auth is dual-mode (`server/config.py`):
- **Locally**: uses the `DEFAULT` CLI profile.
- **In Databricks Apps**: uses the auto-injected service-principal OAuth token.

The warehouse ID, Genie space ID, catalog, and default analyst all have safe
fallbacks in `config.py`, and `app.yaml` overrides the warehouse from the wired
app resource (`valueFrom: sql-warehouse`).

## Run locally

Prereqs: Python 3.12+, Node 20+, `uv`, and the `DEFAULT` CLI profile.

```bash
cd app

# 1. Backend
uv venv
uv pip install -r requirements.txt
DATABRICKS_PROFILE=DEFAULT .venv/bin/python -m uvicorn app:app --port 8077

# 2. Frontend (separate terminal) — dev server proxies /api to :8077
cd frontend
npm install
npm run dev          # http://localhost:5173

# …or test the production bundle the same way Apps serves it:
npm run build        # outputs frontend/dist
# then open http://localhost:8077  (FastAPI serves dist/)
```

## Redeploy

The frontend must be built before syncing — Apps serves the static `frontend/dist`.

```bash
cd app
PROFILE=DEFAULT
WS=/Workspace/Users/<you@example.com>/research-workspace

# 1. Build the frontend
cd frontend && npm run build && cd ..

# 2. Sync source + built dist to the workspace (NOT node_modules/.venv/src)
databricks sync . "$WS" \
  --exclude node_modules --exclude .venv --exclude __pycache__ --exclude .git \
  --exclude "frontend/src" --exclude "frontend/public" --exclude "frontend/node_modules" \
  --profile="$PROFILE" --full

# 3. Deploy
databricks apps deploy research-workspace --source-code-path "$WS" --profile="$PROFILE"
```

Logs: append `/logz` to the app URL, or `databricks apps get research-workspace -p $PROFILE`.

> Note: `frontend/.gitignore` intentionally does NOT ignore `dist/` so the built
> assets get synced. If you re-scaffold the frontend, re-check that line.

## App resources (wired)

| Resource key   | Type             | Target                                   | Permission |
|----------------|------------------|------------------------------------------|------------|
| `sql-warehouse`| SQL warehouse    | `<warehouse-id>` (serverless warehouse) | CAN_USE    |
| `genie-space`  | Genie space      | `${var.genie_space_id}` (Market & Demand Intelligence) | CAN_RUN    |

## Service-principal grants

The app runs as the Databricks App's auto-created service principal. It needs:

- `USE CATALOG` on the catalog (`${var.catalog}`)
- `USE SCHEMA` + `SELECT` on the demo schema (`${var.schema}`) — everything lives there
- `CAN_USE` on the serverless SQL warehouse
- `CAN_RUN` on the Genie space

These grants are in `build/02_pivot/00_grants.sql` — re-run setup with `APP_SP=<id>`
if the app ever returns empty Demand/Opportunities (symptom of the SP lacking SELECT).

## Data sources (all in the one demo schema `${var.catalog}.${var.schema}`)

- **Demand & flow (primary):** FactTrades, DimAccount, DimInstrument, DimExchange,
  FactRevenue, product_demand_forecast (built via `ai_forecast`), client_crosssell
  (built via `ai_query`)
- **Coverage & filings:** alerts, covered_universe, internal_flow_signal,
  materiality_flags, doc_intelligence, draft_notes, client_portfolio_exposure
- **Foundation:** client_master, client_flow_executions, filing_chunks (+ Vector
  Search index), style_guide_examples

## API surface

`/api/demand/summary`, `/api/demand/forecast?product=`, `/api/demand/flow`,
`/api/opportunities`, `/api/opportunities/{account_id}`, `/api/brief/generate`
(model-routed), `/api/outreach/generate` (model-routed) — all in
`server/routes/demand.py` and `server/routes/models.py`. The original
`/api/alerts`, `/api/covered`, `/api/company/{id}`, `/api/note/...`,
`/api/genie/...`, `/api/models` endpoints are unchanged.
