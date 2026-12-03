# AWM Advisor Intelligence

A Databricks App that gives a wealth advisor a single, governed workspace for
their morning: **structured portfolio data, unstructured filings, AI-generated
alerts, and client IPS targets in one application** — instead of toggling
between five siloed systems.

Built on [Databricks AppKit](https://databricks.github.io/appkit/) with React,
TypeScript, and Tailwind CSS on the front end and Express/Node on the back end.
Branded for the fictional firm **Meridian Wealth Partners** — all client names
are synthetic and issuer/ticker names are public market reference data (no real
customer data or PII).

> **See it in action:** [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) is a
> screen-by-screen walkthrough (voiceover + Databricks callouts).

## What it does

| Screen | Route | What it shows |
|--------|-------|---------------|
| **Portfolio Intelligence** | `/` | AUM / performance / drift / clients-at-risk KPIs, asset-allocation donut, performance-vs-benchmark chart, top holdings, and a live **Active Alerts** feed. |
| **Drift Analysis** | `/drift` | IPS drift at advisor → client → account granularity, with dollar rebalance-to-band / rebalance-to-target detail. |
| **Document Intelligence** | `/documents` | Per-holding KPI deltas from SEC filings, covenant-health gauge, management-tone analysis, and grounded source citations. |
| **Agent Orchestration** | `/agents` | A three-agent cascade (Research → Portfolio Construction → Client Personalization) that drafts client comms for human approval. |
| **Advisor Chat** | `/genie` | Embedded AI/BI Genie for natural-language questions over the governed portfolio dataset. |
| **Tech Stack** | `/tech-stack` | Deep-links into the workspace assets behind the demo (jobs, agents, MLflow traces, Genie, lineage). |

Two always-on surfaces round it out: a **Morning Briefing** bell in the sidebar
and a floating **Portfolio Assistant** chat (streaming Claude via the AI
Gateway).

## Architecture

- **Frontend** — React + TypeScript, Vite, Tailwind CSS, React Router, and
  Radix/shadcn UI via `@databricks/appkit-ui`.
- **Backend** — Express/Node via `@databricks/appkit`; a `/api/portfolio-chat`
  route streams model responses from a Model Serving endpoint.
- **Data** — Unity Catalog schema **`ahtsa.awm`**. Every dashboard reads a
  pre-computed `gold_app_*` table; the SQL lives in
  [`config/queries/*.sql`](./config/queries) and is called from the client via
  the `useAnalyticsQuery(queryKey, params)` hook.
- **AppKit plugins** — Analytics (SQL Warehouse), Genie, Lakebase (Postgres),
  and the Express server. Resource bindings are declared in
  [`app.yaml`](./app.yaml) and [`databricks.yml`](./databricks.yml).

```
client/          React frontend
  src/pages/     one folder per screen (portfolio, drift, documents, agents, genie, tech-stack)
  src/components/ MorningBriefingBell, PortfolioAssistant, chat/
  src/config/    workspace.ts — env-driven Tech Stack deep-links
server/          Express backend (routes/portfolio-chat.ts, routes/lakebase/)
config/queries/  SQL for every dashboard widget
setup/           idempotent setup.sql / teardown.sql for the demo data
resources/       DAB job definitions (setup / teardown)
databricks.yml   bundle configuration (dev + prod targets)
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
The build-time `VITE_*` values populate the Tech Stack page deep-links (leave
them blank to render inert links). See [`.env.example`](./.env.example) for the
full list.

### Seed the demo data

The app reads pre-computed tables in `ahtsa.awm`. Build them from scratch with
the idempotent setup script (safe to re-run) — see [`setup/`](./setup):

```bash
databricks bundle run awm_advisor_setup    -t dev   # build ahtsa.awm
databricks bundle run awm_advisor_teardown -t dev   # remove it
```

Components that can't be deployed by a bundle (Genie space, Agent Bricks
supervisor/knowledge assistant, Vector Search, the upstream pipeline, Lakebase)
are documented in [`MANUAL_DEPLOY.md`](./MANUAL_DEPLOY.md).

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

The bundle defines a `dev` (default) and a `prod` target. The host comes from
`DATABRICKS_HOST` or `-p <profile>`; per-target resource IDs are bundle
variables (`sql_warehouse_id`, `genie_space_id`, `serving_endpoint_name`,
`postgres_*`, …).

```bash
databricks bundle validate -t dev      # validate config
databricks bundle deploy   -t dev      # deploy the app
databricks bundle run app  -t dev      # start it (resource key: app)
```

Set your variables in [`databricks.yml`](./databricks.yml) (or via `--var` /
`DATABRICKS_BUNDLE_VAR_*`) before deploying. Deploy to production with
`-t prod`.

## Reference docs

- [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md) — screen-by-screen demo walkthrough
- [`MANUAL_DEPLOY.md`](./MANUAL_DEPLOY.md) — components provisioned outside the bundle
- [`setup/README.md`](./setup/README.md) — setup / teardown of the demo data
- [`_refs/`](./_refs) — data-model and asset reference notes

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
