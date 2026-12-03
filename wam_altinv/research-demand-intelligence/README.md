# Investment Research & Demand Intelligence

A governed, model-agnostic AI workspace that turns an investment firm's **own
executed trading flow** and **public SEC filings** into forward demand signals,
ranked cross-sell opportunities, and citation-grounded research notes — with a
natural-language research agent and Unity Catalog governance throughout.

> **One-line pitch:** the research and coverage desk's cockpit — see where client
> demand is and where it's going, find the next cross-sell, and get a first-draft
> research note in one click, all on data the firm already has.

**Maintainer / contact:** Ray Rosalez (`ray.rosalez@databricks.com`), Databricks Field Engineering.

## Quick start (install + deploy)

Prerequisites: Databricks CLI ≥ 0.298 with a profile; a Unity Catalog you can create a
schema in; a serverless SQL warehouse id. (Full list under [Prerequisites](#prerequisites-for-a-fresh-environment).)

```bash
# 1. GENERATE ALL DATA + build the foundation from scratch (idempotent).
#    setup.sh runs the build/ scripts that create & populate every table — all data
#    is synthetic and generated in-workspace (see build/README.md). No committed data.
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_SCHEMA=<schema> \
  APP_WAREHOUSE_ID=<warehouse_id> ./setup/setup.sh

# 2. Deploy the jobs + app, then roll the app onto the new code.
databricks bundle deploy -t prod -p <profile>
databricks bundle run research_workspace -t prod -p <profile>
```

Full step-by-step (incl. governance grants, finding the app URL, and teardown) is in
[Setup, deploy, and teardown](#setup-deploy-and-teardown). Enablement assets (demo
script, deck, video) are in [enablement/](enablement/).

---

## The problem this solves

Research, coverage, and asset-management teams sit on a goldmine — their firm's
**own executed client flow** (what clients actually trade, where, and how much) —
but rarely turn it into forward signal. In practice:

- **Demand shifts go unnoticed.** Nobody is watching the firm's flow by asset
  class in near-real time, so rotations (e.g. into Rates, out of Equities) are
  spotted late.
- **Cross-sell whitespace is invisible.** No one systematically compares a client
  to its peers to see which products it *should* be trading but isn't.
- **Research notes take hours.** Turning a 10-K/10-Q into a house-style,
  citation-grounded first draft is manual, slow, and inconsistent.
- **The data is sensitive.** Client identities and desk entitlements make it risky
  to expose the underlying tables broadly, so most people get nothing.

## What the demo does (and the concrete outcome)

| Capability | Concrete, measurable outcome in the demo |
|------------|------------------------------------------|
| **Demand Intelligence** | A rolling **90-day** flow window becomes per-asset-class traded notional + trend vs the prior window, plus a **forward `ai_forecast` curve with lo/hi confidence bands** — "where demand is and where it's going." |
| **Opportunities (cross-sell)** | Every client is scored against its peers: **whitespace products, a propensity score, peer penetration %, and an estimated annual $ opportunity**, ranked — then a **model-drafted outreach note** for the top pick. |
| **Coverage & Filings** | Real SEC 10-K/10-Q text becomes an **AI coverage scorecard** (management tone, guidance direction, top risk, thesis, leverage concern, filing sentiment) and **citation-grounded findings**; a full **first-draft research note drops in one click — seconds, not hours** — grounded on those cited findings + the house style guide. |
| **Research Agent (Genie)** | Ask the flow star schema anything in natural language; get the answer, the generated SQL, and a result preview. |
| **Brief Studio** | Generate a demand brief live and **persist it as a governed artifact** (markdown in a Unity Catalog Volume + a `brief_library` row). |
| **Governance** | Side-by-side entitled vs. business-side views: a **160-row** account table is **row-filtered to 41 rows and PII-masked** for un-entitled users — enforced by real UC column-mask + row-filter functions, not app code. |
| **Model-agnostic** | Every generative surface (notes, briefs, outreach) routes through **any Model Serving endpoint** (Claude Opus/Sonnet/Haiku, GPT-5, Llama 4, GPT-OSS) via AI Gateway; the selector lists only endpoints that are live in the workspace. |

## The data it uses (named)

- **Real SEC filings** — 10-K/10-Q downloaded live from EDGAR, parsed and chunked,
  indexed in **Vector Search** (`databricks-gte-large-en` embeddings) for
  citation-grounded retrieval.
- **A synthetic UDP-style flow star schema** — `FactTrades`, `FactPositions`,
  `FactRevenue` with `DimAccount` / `DimInstrument` / `DimExchange` (multi-asset
  executed client flow). Fully synthetic; no real client data.
- **Derived AI assets** — `product_demand_forecast` (`ai_forecast`),
  `client_crosssell` (peer-penetration propensity), and `coverage_scorecard`
  (`ai_query` + `ai_analyze_sentiment` over filing text).
- **House style-guide examples** — used to steer research-note tone.

## Architecture

```
Databricks Asset Bundle (databricks.yml)  ── reproducible deploy of everything below
│
├── Unity Catalog (one catalog, ONE schema: ${catalog}.${schema})
│     volumes         filings / transcripts / credit_agreements / style_guides
│     filing layer    parsed filing chunks + Vector Search index
│     foundation      client-flow executions, client master
│     coverage        covered universe, doc-intelligence, coverage_scorecard, alerts, notes
│     flow star       FactTrades + dims, demand forecast, cross-sell, brief_library
│     (all objects share the single schema — names are unique, no sub-schemas)
│
├── Vector Search        delta-sync index over filing chunks (gte-large-en)
├── AI Functions         ai_query · ai_analyze_sentiment · ai_forecast (batch, in SQL)
├── Model Serving / AI Gateway   allowlisted chat endpoints, live-probed for READY
├── Genie                natural-language space over the flow star schema
├── Databricks App       React (Vite) + FastAPI — dual Terminal | Intelligence views
└── Jobs (serverless)    daily refresh + on-demand full reset
```

Everything environment-specific is a **bundle variable** (`${var.*}`); moving
workspaces is a config change, not a code change. The app reads the warehouse +
Genie ids from wired app resources and the catalog from `${var.catalog}`; the
React build reads its labels from `/api/config` (so rebranding needs no rebuild).

## Prerequisites (for a fresh environment)

| Prereq | Notes |
|--------|-------|
| Databricks CLI ≥ 0.298 + a profile | Rights to create schemas/tables/volumes, run SQL, create Vector Search + Genie, deploy Apps. Older CLIs hit an expired Terraform GPG key. |
| A Unity Catalog | Setup creates the `research_*` schemas but does **not** create the catalog — point `APP_CATALOG` at an existing one you can write to. |
| Serverless SQL warehouse | Its id → `APP_WAREHOUSE_ID` (**required** by setup). |
| Foundation Model endpoints in-region | `databricks-claude-sonnet-4-6`, `databricks-claude-opus-4-8`, `databricks-gte-large-en`, and `ai_query`. |
| Outbound internet on the build machine | `build/00_foundation/05_ingest_sec.py` downloads real SEC filings from EDGAR. |
| Genie builder module (optional) | The Genie steps import `genie_space_builder` (fe-vibe plugin). Set `GENIE_BUILDER_PATH`, or skip with `RUN_GENIE=0`. |

## Setup, deploy, and teardown

Setup and teardown live together in **`setup/`** and are **idempotent** (safe to
re-run): every `.sql` uses `CREATE ... IF NOT EXISTS` / `OR REPLACE`, and the
Python steps create-if-missing. `APP_WAREHOUSE_ID` is required; `APP_CATALOG`
(default `ray_serverless_catalog`) and `APP_VS_ENDPOINT` (default
`research-vs-endpoint`) are overridable.

```bash
# 1. Build the data foundation (idempotent). Governance/grants auto-skip until the
#    app service principal exists (i.e. until after the first bundle deploy).
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_WAREHOUSE_ID=<warehouse_id> \
  ./setup/setup.sh

# 2. Deploy jobs + app (fill the prod target in databricks.yml first), then ROLL
#    the app onto the new code (deploy alone does not restart the running app).
databricks bundle deploy -t prod -p <profile>
databricks bundle run research_workspace -t prod -p <profile>

# 3. Apply governance + grants now that the app service principal exists (re-run
#    setup with APP_SP — data steps are idempotent, so this is safe).
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_WAREHOUSE_ID=<warehouse_id> \
  APP_SP=<app-service-principal-id> ./setup/setup.sh
```

**Finding the live app URL** — the app is created by the deploy above; it does not
have a fixed URL baked into the repo. Get yours with:

```bash
databricks apps list -p <profile>                 # find "research-workspace"
databricks apps get research-workspace -p <profile>   # its url field
```

or open **Compute → Apps** in the workspace UI. The app is SSO-gated to workspace
users.

### Tear it down (pairs with setup; safe to re-run)

Removes **everything setup + the bundle created, with no orphans**: `bundle
destroy` (the two jobs + the app), then the Vector Search index+endpoint, the
Genie spaces (via `GENIE_SPACE_IDS`), and the demo schema (cascade).
Destructive, so it requires `--yes` (otherwise it prints a dry-run plan):

```bash
APP_PROFILE=<profile> TARGET=prod APP_CATALOG=<catalog> APP_SCHEMA=<schema> \
  GENIE_SPACE_IDS=<space_id[,space_id]> ./setup/teardown.sh --yes
```

A clean workspace can run **setup → deploy → teardown → setup** and end working,
with no manual steps.

## Data & reproducibility

Every table the demo queries is **generated from scratch** by `build/` and run in
order by `setup/setup.sh` — nothing ships as a committed data file, so a fresh
workspace rebuilds the whole dataset by running setup. All data is **synthetic and
generated in-workspace** (SQL on the serverless warehouse): the flow star schema,
cross-sell scores, demand forecast, coverage, alerts, and governed views.
See [build/README.md](build/README.md) for the full script-by-script map.

The **only** external source is **public SEC EDGAR** (10-K/10-Q filings — no auth, no
vendor licensing), used only for the "Coverage & filings" layer and downloaded once
into a UC Volume. It is **optional**: run setup with `RUN_SEC=0` and the synthetic
core rebuilds with zero external calls. Because the source is public, reproducing it
needs no Delta Sharing — a deployer with outbound internet regenerates it directly.

## Jobs (the durability layer)

| Job | Trigger | What it does |
|-----|---------|--------------|
| `research_demo_refresh` | Daily 06:00 ET | Recomputes the client-flow signal, re-pins the hero net-sell streak to the most recent weekdays (so the "ready before you log in" alert is always fresh), re-seeds materiality flags, and recomputes the proactive alert. |
| `research_demo_reset` | Manual | Full re-seed of the synthetic foundation + dimensions, then a refresh. Use to reset between dry runs. |

Both run on **serverless** via `jobs/refresh_demo1.py` (`mode` = `refresh` | `reset`).

## Repository layout

```
databricks.yml   Asset Bundle: variables, targets, jobs + app
resources/       bundle resources (jobs.yml, app.yml)
setup/           setup.sh · teardown.sh · teardown.py (idempotent lifecycle)
build/           data-generation scripts (SQL + Python) + build/README.md (what generates what)
jobs/            serverless job notebook (refresh / reset)
app/             React (Vite) + FastAPI Databricks App — see app/README.md
enablement/      demo script + pitch-deck / demo-video links for other SAs
BUILD_PLAN.md    design notes and build sequencing
```

## Enablement assets

For another SA to pick this up and run it, see **[enablement/](enablement/)**:

- **[Demo script](enablement/DEMO_SCRIPT.md)** — a ~7-minute, click-by-click talk track.
- **Pitch deck** and **demo video** — linked from [enablement/README.md](enablement/README.md).

## Ownership / contact

Maintained by **Ray Rosalez** (`ray.rosalez@databricks.com`), Databricks Field
Engineering. Issues and improvements welcome via pull request on
`databricks-field-eng/market-intelligence`.

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
