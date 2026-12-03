# Acme Mutual P&C — Genie Ontology demo

An interactive, Acme Mutual-branded demo that proves the **Databricks Genie Ontology** — the governed
semantic layer in Unity Catalog — is what turns "ask your data in plain English" from a party trick
into something a regulated insurer can actually trust.

The whole demo turns on **one question**:

> **"What was our loss ratio for Commercial General Liability, accident year 2025?"**

That question has **at least six defensible answers** — 10.8%, 28.5%, 30.4%, 31.8%, 33.9%, **52.1%** —
depending on choices an actuary makes without thinking but an AI has no way to know (paid vs incurred
vs ultimate losses, gross vs net of reinsurance, accident-year vs calendar-year, …). Ask a raw AI
agent and it picks one, confidently, without telling you which. On a long-tail line like General
Liability the honest answer is **52.1% (ultimate basis)** and the naive one is **~10.6%** — a 5×
difference between "write more of this" and "this book is bleeding."

The fix is not a smarter model. It is writing the definitions down — in a place both people *and* the
AI can read — and governing them. That is the Genie Ontology, and this app walks through every layer of
it on live, synthetic P&C data.

> **Illustrative synthetic data.** No real Acme Mutual data, no PII, and nothing here is actuarial work
> product. Reserve figures are illustrative chain-ladder, not a reserve opinion.

---

## The app (not yet deployed for Acme Mutual)

- **URL:** shown by `databricks apps get <app-name>` after the first deploy (the app runs as the signed-in viewer)
- **Schema:** one provisioned schema, passed as the bundle variables `catalog` and `schema`. It holds the
  governed tables and the metric views, plus the deliberately ungoverned twin as `raw_`-prefixed tables
  (`raw_prefix` variable). The demo never creates or drops the schema.
- **Exec dashboard:** Loss Ratio & Reserve Health, deployed by `resources/dashboard.yml`; notebook 09 finds it by name at run time and the app links to it

### The ten tabs (left-to-right = the demo narrative)

| # | Tab | What it shows |
|---|-----|---------------|
| 1 | **Why Ontology** | The idea in plain terms + the convergence diagram (components → one semantic layer → every AI/BI consumer) |
| 2 | **The Problem** | One question, six defensible answers from the same rows — the ambiguity, before any AI |
| 3 | **The Fix** | The Maturity Ladder: nine rungs, the answer climbing 10.6% → 52.1% as ontology is layered on |
| 4 | **Proof: Ask Genie** | The same question to a governed agent vs an ungoverned one — both answers, both SQL queries |
| 5 | Metric Views | The governed KPI layer; YAML with 110 synonyms, certification status |
| 6 | Domains | The live domain tree + per-domain asset drill-down |
| 7 | Pages | 27 governed term definitions Genie One cites |
| 8 | Trust & Access | Certified vs deprecated on the same question; ABAC masks / row filters |
| 9 | Ontology Health | Coverage across all 20 ontology components + the data-validation gate |
| 10 | Background | Insurance glossary, platform glossary, and the full ER / architecture diagram |

The first four tabs are a self-contained 5–10 minute drive; the rest is depth for questions.

---

## The honest-demo principle

The demo's subject is trustworthiness, so the demo refuses to cheat:

- **No hard-coded numbers.** Every figure is a live query. Change the data and the demo changes.
- **The Maturity Ladder doesn't fake a smooth climb.** Only four of nine rungs actually move the number;
  the rest make it *reachable, scoped, trustworthy, or provable*, and the app shows the flat rungs as
  flat and says why.
- **The "before" case is real.** The ungoverned agent queries a genuinely ungoverned copy of the same
  data — you can read its SQL and watch it guess.
- **Failing checks are shown, not hidden.** The health scorecard publishes the data-validation results,
  including any check that doesn't pass.

---

## Architecture

```
 synthetic data (deterministic, seeded)
   nb 01 → 02 → 03(gate) ─────────────────────────────────────────┐
    bronze   silver/gold   validation                              │
                 │                                                 │
     ┌───────────┼──────────────┬───────────────┐                 │
     ▼           ▼              ▼               ▼                  │
  04 metric   05 domains/     07 Genie        08 raw               │
  views       tags/ABAC       Agents (5)      twin schema          │
     │           │              │               │                  │
     │       06 Pages (glossary → ontology_pages + bulk-import)     │
     └─────┬─────┴──────┬───────┴───────────────┘                  │
           ▼            ▼                                          ▼
   FastAPI backend  ◄── reads every layer live, as the viewer ──► AI/BI dashboard
   (app/server/*.py)
           │
           ▼
   React SPA (10 tabs)
```

- **Backend:** Python + FastAPI (`app/server/`). `ontology.py` is the query layer — every number is a
  live query, zero result literals. Calls Databricks **as the signed-in viewer** (forwarded OAuth
  token), with a service-principal fallback so data always renders. The canonical Ask-Genie A/B is
  persisted to Delta so it loads instantly even on a cold app start.
- **Frontend:** React + TypeScript + Vite (`app/frontend/`), hand-drawn inline SVG (no chart lib),
  Acme Mutual brand tokens, dark theme. Dependency-free YAML/SQL/Markdown highlighters.
- **Data:** ~120K synthetic policy terms across Personal Auto, Homeowners, Farm & Ag, and Commercial
  Lines, 2022–2026. Losses are generated from frequency × severity × development first principles —
  never back-solved to a target — so the loss ratios are an emergent property an actuary can't easily
  poke holes in. Includes planted stories (e.g. the fictional hailstorm *Storm Corwin*).

### The 20 ontology components

Every component of a complete Genie Ontology is exercised and mapped to a *falsification test* — remove
it and a specific answer degrades. Current live coverage: comments, PK/FK, 5 metric views (110 synonyms), certification/deprecation,
1 shared parent domain + 4 subdomains, governed tags, 27 Pages, 5 Genie Agents, a 30-question eval
benchmark, ABAC masks/row-filters, lineage, and the AI/BI dashboard — **33/33** data-validation checks
passing.

---

## Repository layout

```
notebooks/        01→10 : synthetic data → silver/gold → validation gate → metric views →
                          domains/tags/ABAC → Pages (staged; load/publish is a placeholder) →
                          Genie Agents → ungoverned twin → asset registry
app/              FastAPI backend (app/server) + React/Vite frontend (app/frontend)
dashboards/       AI/BI dashboard (lakeview JSON)
resources/        DAB resources (build job, dashboard)
scripts/          check_assumptions.py, ab_test.py, domain_quota_report.py, teardown.sh
databricks.yml    DAB bundle (`dev` target; pass --profile <profile>)
MANUAL_DEPLOY.md  what the bundle does not deploy, and the manual steps
```

---

## Build it from scratch

Prerequisites: Databricks CLI authenticated (pass `--profile <profile>`), a provisioned schema you can
create tables, views, functions and a volume in, and these account/workspace previews ON (admin, no API):
*Domains and Discover Page*, *Discover Page*, *Pages (Beta)*.

```bash
# 1. Local pre-flight on the actuarial assumptions (sub-second, no cluster)
python3 scripts/check_assumptions.py

# 2. Build the data + ontology (DAB job runs notebooks 01→10 in dependency order)
# The `dev` target carries the `insur` workspace's catalog, schema and app name. For another workspace add a
# target to databricks.yml, or pass --var catalog=... --var schema=... --var app_name=...
export BUNDLE_VAR_warehouse_id=$(scripts/resolve_warehouse.sh --profile <profile>)   # found at run time

# Once: adopt the blank app provisioned for this workspace, so the bundle manages it (and `destroy` removes it).
# (The CLI help only shows jobs/pipelines for `bind`; if it rejects an app, use
#  `databricks bundle generate app --existing-app-name <app-name> --key genie_ontology_app` instead.)
databricks bundle deployment bind genie_ontology_app <app-name> -t dev --profile <profile>

databricks bundle deploy -t dev --profile <profile>
databricks bundle run build_pc_genie_ontology -t dev --profile <profile>
```

Two steps are UI-only (no API exists) and are detailed in the runbook: the **Genie Code "Bulk import
pages"** flow (the glossary is staged by notebook 06), and the **preview-feature toggles**.

## Run the app

```bash
cd app
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
DATABRICKS_CONFIG_PROFILE=<profile> DATABRICKS_HOST=https://<workspace-host> \
  DEMO_CATALOG=<catalog> DEMO_SCHEMA=<schema> WAREHOUSE_ID=<warehouse-id> \
  .venv/bin/python -m uvicorn app:app --port 8777
# → http://127.0.0.1:8777   (drives live workspace data via your profile)
```

Deploy to Databricks Apps:

The app is a bundle resource (`resources/app.yml`). Bundle variables are not resolved inside app env, so
`app/app.yaml` carries `DEMO_CATALOG` / `DEMO_SCHEMA` for the `insur` workspace (edit them for another one).
The dashboard, Genie Agent and Genie One links are found at run time, so no ID is configured. Build the
frontend, then deploy:

```bash
(cd app/frontend && npm install && npm run build)
databricks bundle deploy -t dev --profile <profile>
databricks bundle run genie_ontology_app -t dev --profile <profile>
```

> Note: the bundle's `sync.include` ships `app/frontend/dist/**` even though it is gitignored.

## Teardown

```bash
export DEMO_CATALOG=<catalog> DEMO_SCHEMA=<schema>
scripts/teardown.sh            # dry run — prints what would be deleted
scripts/teardown.sh --apply    # remove only our artifacts (never the shared parent domain or the schema)
databricks bundle destroy -t dev --profile <profile>   # the job, the dashboard and the app
```

---

## Status

Built end to end and deployed. All 13 planned units of work complete. 18–20 of 20 ontology components
have a live artifact (Genie One and lineage aren't countable from system tables); synthetic data passes
33/33 actuarial-plausibility checks.


## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
