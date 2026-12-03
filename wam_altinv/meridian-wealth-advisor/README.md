# Wealth Advisor Intelligence

A Databricks App that gives an ultra-high-net-worth wealth advisor a single,
governed workspace for their day: **360° household data, AI-surfaced
relationship insights, trust & estate complexity, clause-level document
intelligence, and a leadership view — all in one application** instead of
toggling between siloed systems.

Built on [Databricks AppKit](https://databricks.github.io/appkit/) with React,
TypeScript, and Tailwind CSS on the front end and Express/Node on the back end.
Branded for **Meridian Partners** as an art-of-the-possible wealth demo — all
households (Whitfield, Nakamura, Miller, and others), beneficiaries, trusts,
documents, and figures are **synthetic and fabricated for illustration**. No
real client data or PII appears anywhere in this app.

> **See it in action:** [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) is a
> screen-by-screen walkthrough (voiceover + Databricks callouts) built around
> one advisor peeling the onion on the Whitfield family, then a leadership view.

## What it does

The app is scoped to a **lead advisor's book of households**. The left nav is
role-aware — an advisor, a trust officer, and a leader each see a different set
of screens (see [Roles & personas](#roles--personas)).

| Screen | Route | What it shows |
|--------|-------|---------------|
| **Home — Advisor Cockpit** | `/` | Per-household 360° view: KPI row (managed assets, held-away estimate, wallet share, trust entities, attrition risk), three AI **Top Insight** cards with the evidence behind them, propensity scores, liabilities/net worth, and a bento of relationship cards. |
| **Insights** | `/insights` | Book-wide relationship-intelligence feed (attrition, wallet-share expansion, Review-Needed trusts) derived per advisor. |
| **Opportunity Detail** | `/opportunities` | How the agents built a specific opportunity — estimated value, conversion probability, wallet share, recommended next steps, and grounded **Source Evidence** (advisor notes + financial data). |
| **Trust & Estate Services** | `/trust-estate` | Trust inventory with Review-Needed flags, a **Family & Beneficiary Map** (react-flow DAG), complex-asset allocation, guardianship/estate-workflow status, and a document inventory (open the real PDFs inline). |
| **Clause Intelligence** | `/documents` | Clause-level review of a household's legal documents — detected clauses source-cited to article/page/line, plain-English interpretation, next steps, and an AI risk/suitability indicator. |
| **Activities** | `/activities` | Relationship/action timeline (grouped by advisor for the leader persona). |
| **Agent Orchestration** | `/agents` | The multi-step agent cascade (account analysis → CRM activity → trust-clause agent → recommendation) that drafts a client outreach email for human approval. |
| **Reports** | `/reports` | Saved book-wide report gallery; each card opens a detail view. |
| **Leadership Dashboard** | `/leadership` | Aggregated view across all advisors — six KPI cards, each with an AI insight and drill-in evidence; growth, risk, regional, and forecast panels. |
| **Advisor Chat (Genie)** | `/genie` | Embedded AI/BI Genie for natural-language questions over the governed household dataset. |

Two always-on surfaces round it out: a **Morning Briefing** bell in the sidebar
and a floating **Wealth Advisor** chat (streaming Claude via the AI Gateway).

### The AI story

Insights, opportunities, and clause findings are framed as the output of a
**multi-supervisor agent** that combines **Genie** over the structured household
data and a **Knowledge Assistant** over the unstructured trust/estate documents,
governed by Unity Catalog. The **outreach email** on Agent Orchestration is
genuinely LLM-generated (Foundation Model API, `databricks-claude-sonnet-4-5`)
and cached at most once per household per day in Lakebase, with a deterministic
fallback so it always renders.

## Roles & personas

`demo.awm.advisors` carries a `role` column driving a role-filtered left nav and
route guards (`client/src/roles.ts`, single source of truth):

- **advisor** — the primary persona (Home → Opportunity → Trust & Estate →
  Clause Intelligence → Reports).
- **trust_officer** — Trust & Estate, Clause Intelligence, Activities.
- **leader** — Leadership Dashboard (pinned first) + six drill-in report tabs,
  and can see across all advisors.

Personas switch via the top-right "Viewing as" picker. This is a **demo
affordance, not a security boundary** — persona is in-app React state, so
governance/RBAC is described verbally in the demo rather than enforced at the
row level.

## Architecture

- **Frontend** — React + TypeScript, Vite, Tailwind CSS, React Router v7, and
  Radix/shadcn UI via `@databricks/appkit-ui`. The Family & Beneficiary Map uses
  react-flow (`@xyflow/react`, vendored).
- **Backend** — Express/Node via `@databricks/appkit`. A `/api/outreach-draft`
  route drafts outreach emails from a Model Serving endpoint; Lakebase CRUD
  routes persist document and beneficiary edits.
- **Data** — Unity Catalog schema **`demo.awm`**. Every dashboard reads a
  pre-computed `gold_app_*` table; the SQL lives in
  [`config/queries/*.sql`](./config/queries) and is called from the client via
  the `useAnalyticsQuery(queryKey, params)` hook.
- **AppKit plugins** — Analytics (SQL Warehouse), Genie, Lakebase (Postgres),
  Files (UC Volume, serves trust PDFs inline), and a Model Serving endpoint (the
  multi-agent supervisor + the outreach model). Resource bindings are declared
  in [`app.yaml`](./app.yaml) and [`databricks.yml`](./databricks.yml).

```
client/          React frontend
  src/pages/     one folder per screen (home, insights, opportunities, trust-estate,
                 documents, activities, agents, reports, leadership, genie, settings)
  src/components/ MorningBriefingBell, PortfolioAssistant, relationship/ (Family Map,
                 primitives), DocumentViewerModal, chat/
  src/roles.ts   role → nav + route-guard rules (unit-tested)
  src/nav.ts     nav model + ⌘K palette / entity search
server/          Express backend (routes/lakebase/ — outreach, document, beneficiary CRUD)
config/queries/  SQL for every dashboard widget
setup/           idempotent setup.sql / teardown.sql for the demo data
scripts/         portable cross-cloud export / deploy / teardown tooling + data generators
resources/       DAB job definitions + demo_snapshot/ (committed live-data snapshot)
databricks.yml   bundle configuration (dev / prod / aws / gcp targets)
app.yaml         Databricks App runtime + resource bindings
```

## Prerequisites

- Node.js v22+ and npm
- Databricks CLI (for deployment)
- Access to a Databricks workspace with a SQL Warehouse

## Getting started

```bash
npm install          # install dependencies (runs typegen)
npm run dev          # dev server with hot reload
```

Configure your environment by copying the template and filling in the values:

```bash
cp .env.example .env
```

`.env` is env-overridable — the host and resource IDs come from your workspace.
The build-time `VITE_*` values populate the Tech Stack deep-links (leave them
blank to render inert links). See [`.env.example`](./.env.example) for the full
list.

### Seed the demo data

The app reads pre-computed tables in `demo.awm`. Build them from scratch with
the idempotent setup script (safe to re-run) — see [`setup/`](./setup):

```bash
bash scripts/deploy.sh --config deploy.config.meridian --only data --data-source setup-sql   # build
bash scripts/teardown.sh --config deploy.config.meridian                                       # remove
```

Genie, Vector Search, the Knowledge Assistant, and the Multi-Agent Supervisor
are all provisioned automatically by `scripts/deploy.sh` (no manual UI steps).
A full teardown that leaves no orphans is `scripts/teardown.sh --config <cfg> --all`.
See [`DEPLOYMENT.md`](./DEPLOYMENT.md).

## Databricks authentication

The workspace host is **not** hardcoded — provide it at runtime.

### Local development

Set `DATABRICKS_HOST` in `.env` (or use a CLI profile). For CLI auth:

```bash
databricks auth login --host https://<your-workspace-host>
```

### Configuration profiles

```ini
[DEFAULT]
host = https://<dev-workspace-host>

[production]
host = https://<prod-workspace-host>
client_id = prod-client-id
client_secret = prod-client-secret
```

Deploy with a specific profile via `-p <profile>`. OAuth is strongly recommended
over legacy personal access tokens.

## Build & run

```bash
npm run build        # build client + server (dist/server.js, client/dist/)
npm start            # run the production build
```

## Code quality

```bash
npm run typecheck    # tsc for client + server
npm run lint         # eslint  (lint:fix to autofix)
npm run format       # prettier --check  (format:fix to write)
npm run test         # vitest + smoke tests
```

## Deployment (Databricks Asset Bundles)

The bundle defines `dev` (default), `prod`, `aws`, and `gcp` targets. The host
comes from `DATABRICKS_HOST` or `-p <profile>`; per-target resource IDs are
bundle variables (`sql_warehouse_id`, `genie_space_id`, `serving_endpoint_name`,
`outreach_model_endpoint_name`, `postgres_*`, …).

```bash
databricks bundle validate -t dev      # validate config
databricks bundle deploy   -t dev      # deploy the app
databricks bundle run app  -t dev      # start it (resource key: app)
```

Set your variables in [`databricks.yml`](./databricks.yml) (or via `--var` /
`DATABRICKS_BUNDLE_VAR_*`) before deploying. Deploy to production with `-t prod`.

### Portable cross-cloud deploy

`scripts/` contains config-driven tooling to replicate the **entire** demo
(structured data, generated PDFs, Lakebase rows, app, and AI layer) from a live
workspace to any Databricks cloud with identical family names and documents:

```bash
bash scripts/export_demo.sh --config deploy.config.azure   # capture a live snapshot
bash scripts/deploy.sh      --config deploy.config.aws      # deploy to a target cloud
bash scripts/teardown.sh    --config deploy.config.aws      # tear it back down
```

See [`DEPLOYMENT.md`](./DEPLOYMENT.md) for the full runbook and browser
acceptance gate.

## Enablement assets

Everything an SA needs to run the demo lives in [`enablement/`](./enablement):

- [`enablement/PITCH_DECK.md`](./enablement/PITCH_DECK.md) — field pitch deck
  (Marp-compatible slides: problem → solution → AI story → architecture → value)
- [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) — screen-by-screen demo talk track

## Reference docs

- [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) — screen-by-screen demo walkthrough
- [`DEPLOYMENT.md`](./DEPLOYMENT.md) — cloud-neutral end-to-end deployment runbook
- [`setup/README.md`](./setup/README.md) — setup / teardown of the demo data
- [`_refs/`](./_refs) — data-model and asset reference notes

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
