# AWM Advisor Intelligence — Setup Guide

> **Audience:** FINS Demo Guild — general reusable reference for deploying and running the AWM Advisor Intelligence demo in any Databricks workspace.
>
> **Fictional firm:** Meridian Wealth Partners. All client names are synthetic; issuer/ticker names are public market reference data. No real customer data or PII is used anywhere in this demo.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture & Databricks Products](#2-architecture--databricks-products)
3. [Prerequisites](#3-prerequisites)
4. [Repository Structure](#4-repository-structure)
5. [Environment Configuration](#5-environment-configuration)
6. [Data Setup — Seeding Demo Tables](#6-data-setup--seeding-demo-tables)
7. [Manual Provisioning (Out-of-Bundle Components)](#7-manual-provisioning-out-of-bundle-components)
8. [Bundle Variables Reference](#8-bundle-variables-reference)
9. [Deploy with Databricks Asset Bundles](#9-deploy-with-databricks-asset-bundles)
10. [Running the App Locally](#10-running-the-app-locally)
11. [Running the App on Databricks](#11-running-the-app-on-databricks)
12. [Teardown](#12-teardown)
13. [Code Quality & Testing](#13-code-quality--testing)
14. [Demo Walkthrough Reference](#14-demo-walkthrough-reference)

---

## 1. Overview

AWM Advisor Intelligence is a full-stack **Databricks App** that gives a wealth advisor a single governed workspace for their morning: structured portfolio data, unstructured SEC filings, AI-generated alerts, and client IPS targets — all in one application instead of five siloed systems.

**Key screens:**

| Screen | What it shows |
|---|---|
| Portfolio Intelligence | AUM / performance / drift KPIs, asset-allocation donut, performance-vs-benchmark chart, top holdings, active alerts feed |
| Drift Analysis | IPS drift at advisor → client → account granularity with dollar rebalance detail |
| Document Intelligence | Per-holding KPI deltas from SEC filings, covenant-health gauge, management-tone analysis, grounded source citations |
| Agent Orchestration | Three-agent cascade (Research → Portfolio Construction → Client Personalization) that drafts client communications for human approval |
| Advisor Chat | Embedded AI/BI Genie for natural-language questions over the governed portfolio dataset |
| Tech Stack | Deep-links into the workspace assets behind the demo (jobs, agents, MLflow traces, Genie, lineage) |

Two always-on surfaces round it out: a **Morning Briefing** bell (sidebar) and a floating **Portfolio Assistant** chat (streaming via the AI Gateway / Model Serving endpoint).

---

## 2. Architecture & Databricks Products

### Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Databricks Apps** | Hosts the full-stack React + Express application |
| **Unity Catalog** | Governs all demo tables (`{catalog}.{schema}`); provides lineage, access control, and the Volume used for file storage |
| **Serverless SQL Warehouse** | Executes all dashboard SQL queries via the AppKit Analytics plugin |
| **AI/BI Genie** | Natural-language SQL interface embedded in the Advisor Chat screen |
| **Agent Bricks — Supervisor Agent** | Multi-agent supervisor that routes questions to sub-agents; powers the floating Portfolio Assistant chat and the Agent Orchestration screen |
| **Agent Bricks — Knowledge Assistant** | Document-grounded RAG sub-agent reading Vector Search indexes over SEC filings, earnings transcripts, and signals |
| **Vector Search** | Three indexes backing the Knowledge Assistant (signals, SEC filings, earnings transcripts) |
| **Model Serving** | Hosts the Supervisor Agent endpoint; queried by the Express backend via `/api/portfolio-chat` |
| **MLflow** | Traces every agent invocation, tool call, and LLM hop; surfaced on the Tech Stack page |
| **Lakebase (PostgreSQL)** | Persistent CRUD store for the Lakebase demo page (todo list); also used for the server-side answer cache audit table |
| **Lakeflow Jobs** | Scheduled orchestration for the nightly research, portfolio, and personalization cascade; surfaced on the Tech Stack page |
| **Databricks Asset Bundles (DABs)** | Deploys the app and the setup/teardown jobs |

### Application Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Radix/shadcn UI via `@databricks/appkit-ui`
- **Backend:** Express/Node via `@databricks/appkit`; a `/api/portfolio-chat` route streams model responses from the Model Serving endpoint as Server-Sent Events
- **Data layer:** Pre-computed gold tables in `{catalog}.{schema}`; SQL lives in `config/queries/*.sql` and is called from the client via the `useAnalyticsQuery` hook
- **AppKit plugins:** Analytics (SQL Warehouse), Files (UC Volume), Genie, Lakebase (PostgreSQL), and the Express server

---

## 3. Prerequisites

### Local tooling

| Tool | Version | Notes |
|---|---|---|
| Node.js | v22+ | Required for the frontend and backend build |
| npm | bundled with Node | |
| Databricks CLI | latest | Required for bundle deploy and auth |
| Git | any | |

### Databricks workspace requirements

- A workspace with **Unity Catalog** enabled
- Privilege to `CREATE CATALOG` on the metastore (or a pre-created catalog with `CREATE SCHEMA` granted to you)
- At least one running **Serverless SQL Warehouse**
- Access to **Agent Bricks** (Supervisor Agent + Knowledge Assistant) — required for the chat features
- Access to **AI/BI Genie** — required for the Advisor Chat screen
- Access to **Lakebase** — required for the Lakebase demo page
- A **Unity Catalog Volume** for file storage

### Databricks CLI authentication

The workspace host is **not** hardcoded in the bundle. Provide it at runtime via the `DATABRICKS_HOST` environment variable or a CLI profile:

```bash
# Interactive OAuth login (recommended)
databricks auth login --host https://{your-workspace-host}

# Or set in .env for local development
DATABRICKS_HOST=https://{your-workspace-host}
```

For production deployments using a service principal:

```ini
# ~/.databrickscfg
[production]
host         = https://{prod-workspace-host}
client_id    = {service-principal-client-id}
client_secret = {service-principal-client-secret}
```

Deploy with a specific profile via `-p production`.

---

## 4. Repository Structure

```
client/          React frontend
  src/pages/     One folder per screen (portfolio, drift, documents, agents, genie, tech-stack)
  src/components/ MorningBriefingBell, PortfolioAssistant, chat/
  src/config/    Workspace.ts — env-driven Tech Stack deep-links
server/          Express backend
  routes/        portfolio-chat (Model Serving SSE proxy), lakebase (CRUD routes)
  cache/         Server-side answer cache (in-memory + Delta write-through)
config/queries/  SQL for every dashboard widget (one file per query key)
setup/           Idempotent setup.sql / teardown.sql for demo data
resources/       DAB job definitions (setup / teardown)
databricks.yml   Bundle configuration (dev + prod targets)
app.yaml         Databricks App runtime + resource bindings
appkit.plugins.json  AppKit plugin declarations
```

---

## 5. Environment Configuration

### Install dependencies

```bash
npm install
```

`postinstall` automatically runs `appkit generate-types` to produce the typed query registry.

### Copy and fill the environment template

```bash
cp .env.example .env
```

Open `.env` and fill in the values. The file contains two categories of variables:

#### Runtime variables (required for local dev)

| Variable | Description |
|---|---|
| `DATABRICKS_HOST` | Your workspace URL, e.g. `https://{workspace-host}` |
| `DATABRICKS_WAREHOUSE_ID` | SQL Warehouse ID (also set as a bundle variable) |
| `DATABRICKS_VOLUME_FILES` | Volume path for file storage, e.g. `/Volumes/{catalog}/{schema}/{volume}` |
| `DATABRICKS_GENIE_SPACE_ID` | Genie Space ID (from the Genie space URL) |
| `MAS_ENDPOINT_NAME` | Model Serving endpoint name for the Supervisor Agent |
| `LAKEBASE_ENDPOINT` | Lakebase endpoint resource path (auto-injected at deploy time; needed locally) |
| `PGHOST` | Lakebase PostgreSQL host (local dev only) |
| `PGDATABASE` | Lakebase database name (local dev only) |
| `PGPORT` | `5432` (local dev only) |
| `PGSSLMODE` | `require` (local dev only) |

#### Build-time variables (optional — populate Tech Stack deep-links)

| Variable | Description |
|---|---|
| `VITE_DATABRICKS_WORKSPACE_URL` | Workspace URL for deep-link construction |
| `VITE_DATABRICKS_ORG_ID` | Workspace org ID (appended as `?o=` to deep-links) |
| `VITE_TECHSTACK_JOB_ID` | Lakeflow Job ID |
| `VITE_TECHSTACK_MAS_AGENT_ID` | Supervisor Agent ID |
| `VITE_TECHSTACK_KA_AGENT_ID` | Knowledge Assistant ID |
| `VITE_TECHSTACK_EXPERIMENT_ID` | MLflow Experiment ID |
| `VITE_TECHSTACK_GENIE_SPACE_ID` | Genie Space ID |
| `VITE_TECHSTACK_LINEAGE_CATALOG` | Catalog name for Unity Catalog lineage link |
| `VITE_TECHSTACK_LINEAGE_SCHEMA` | Schema name for Unity Catalog lineage link |
| `VITE_TECHSTACK_LINEAGE_TABLE` | Table name for Unity Catalog lineage link |

Leave `VITE_*` variables blank to render inert (`#`) links on the Tech Stack page — the app still functions fully without them.

---

## 6. Data Setup — Seeding Demo Tables

### What the setup script does

The idempotent SQL setup script creates a catalog and schema (`IF NOT EXISTS`) and rebuilds every app-facing gold table (`CREATE OR REPLACE`) with **synthetic demo data**. It is safe to re-run — a second run simply rebuilds from scratch.

Tables created include:

- Advisor and client reference tables
- Portfolio summary, asset allocation, performance timeseries, top holdings
- Account-level IPS drift table (backs Drift Analysis and the concentration heatmap)
- Unified signals and app alerts (backs the Active Alerts feed)
- Client communications (backs Agent Orchestration)
- Company fundamentals and BDC quarterly fundamentals (backs Document Intelligence)
- Document list and management tone tables
- Morning briefings table (backs the Morning Briefing Bell)
- Answer cache table (server-side, auto-created at startup)

> **Note:** The setup script seeds the finished app-facing tables directly so the app renders without the upstream bronze/silver pipeline. The pipeline itself (SEC filing ingestion, daily price refresh, signal generation) lives in a separate data-engineering project and is documented in `MANUAL_DEPLOY.md`.

### Run via bundle jobs (recommended)

First ensure `sql_warehouse_id` is set for your target (see [Section 8](#8-bundle-variables-reference)), then:

```bash
# Deploy the bundle (registers the jobs)
databricks bundle deploy -t dev

# Seed the demo data
databricks bundle run awm_advisor_setup -t dev

# To tear down and re-seed
databricks bundle run awm_advisor_teardown -t dev
databricks bundle run awm_advisor_setup    -t dev
```

### Run via SQL editor (alternative)

Both `setup/setup.sql` and `setup/teardown.sql` are plain multi-statement SQL files. Open either file in a Databricks SQL editor against any running warehouse and execute all statements, or submit them via the SQL Statement Execution API.

### Catalog and schema location

The setup script targets a specific catalog and schema. The SQL queries in `config/queries/*.sql` reference this same location. If you relocate the data to a different catalog or schema, update the table references in those query files accordingly.

> **Illustrative example:** The reference implementation uses `{catalog}.{schema}` — substitute your own catalog and schema names when deploying to a new workspace.

---

## 7. Manual Provisioning (Out-of-Bundle Components)

The following components are **not** deployed by the Asset Bundle. They must be provisioned manually before running `databricks bundle deploy`. Once provisioned, record their IDs/names and set the corresponding bundle variables.

### 7.1 AI/BI Genie Space

**Bundle variables:** `genie_space_id`, `genie_space_name`

Genie spaces are not a DAB resource type. Create one in the Databricks UI:

1. Navigate to **Genie** → **New space**
2. Point it at the demo schema (`{catalog}.{schema}`)
3. Copy the space ID from the URL (the alphanumeric segment after `/genie/rooms/`)
4. Set `genie_space_id` and `genie_space_name` in your bundle variables

### 7.2 Supervisor Agent (Model Serving endpoint)

**Bundle variable:** `serving_endpoint_name`

The Supervisor Agent and its serving endpoint are created through **Agent Bricks**, not DABs:

1. In the Databricks UI, navigate to **Agent Bricks** → create a new **Supervisor Agent**
2. Attach the Knowledge Assistant sub-agent (see 7.3) and the Genie Space sub-agent
3. Deploy the serving endpoint
4. Set `serving_endpoint_name` to the endpoint name
5. Also set `MAS_ENDPOINT_NAME` in `.env` for local development

The Express backend's chat route reads `MAS_ENDPOINT_NAME` from the environment and proxies streaming SSE requests to this endpoint.

### 7.3 Knowledge Assistant + Vector Search

The Knowledge Assistant is a sub-agent of the Supervisor Agent. It reads three Vector Search indexes:

| Index | Source | Content |
|---|---|---|
| Signals index | Unified signals gold table | AI-generated signals from news, filings, transcripts, BDC XBRL |
| SEC filings index | SEC filing chunks table | 10-K, 10-Q, 8-K chunks, section-labeled |
| Earnings transcripts index | Transcript chunks table | Earnings call transcript chunks |

Steps:
1. Create a **Vector Search endpoint** in the Databricks UI
2. Create the three **Vector Search indexes** (delta sync, embedding on the text column)
3. Create a **Knowledge Assistant** agent in Agent Bricks, attaching the three indexes as sources
4. Attach the Knowledge Assistant as a sub-agent of the Supervisor Agent

No direct bundle variable is needed — the Knowledge Assistant is reached transitively via the Supervisor Agent endpoint.

### 7.4 Lakebase (PostgreSQL) Instance

**Bundle variables:** `postgres_branch`, `postgres_database`

Provision a Lakebase project/branch/database separately, then obtain the full resource names:

```bash
# List branches for a project
databricks postgres list-branches projects/{project-id}
# → copy the .name value of the desired branch

# List databases for a branch
databricks postgres list-databases {branch-name}
# → copy the .name value of the desired database
```

Set `postgres_branch` and `postgres_database` to the full resource name strings (e.g. `projects/{project-id}/branches/{branch-id}`).

For local development, also set `PGHOST`, `PGDATABASE`, `PGPORT`, and `PGSSLMODE` in `.env`. The Lakebase endpoint path (`LAKEBASE_ENDPOINT`) is auto-injected at deploy time via `app.yaml`; for local dev, obtain it with:

```bash
databricks postgres list-endpoints {branch-name}
# → copy the .name value
```

### 7.5 Unity Catalog Volume (file storage)

**Bundle variables:** `files_id`, `files_path`

Create a UC Volume in your catalog/schema, then:

- Set `files_id` to the fully-qualified volume name (e.g. `{catalog}.{schema}.{volume_name}`)
- Set `files_path` to the volume path (e.g. `/Volumes/{catalog}/{schema}/{volume_name}`)

### 7.6 Lakeview (AI/BI) Dashboard (optional)

A Lakeview dashboard is referenced by the demo but is not required for the app to function. If you want to include it, export the dashboard JSON and add a `dashboards` resource to the bundle, or maintain it manually in the workspace.

---

## 8. Bundle Variables Reference

All variables are declared in `databricks.yml`. Set them either by editing the `variables` section for your target, or pass them at deploy time via `--var` flags or `DATABRICKS_BUNDLE_VAR_*` environment variables.

| Variable | Description | How to obtain |
|---|---|---|
| `sql_warehouse_id` | SQL Warehouse ID | Databricks UI → SQL Warehouses → copy the ID |
| `files_path` | Volume path for file storage | `/Volumes/{catalog}/{schema}/{volume_name}` |
| `files_id` | Fully-qualified volume name for permission binding | `{catalog}.{schema}.{volume_name}` |
| `genie_space_id` | Genie Space ID | From the Genie space URL |
| `genie_space_name` | Genie Space display name | As entered when creating the space |
| `serving_endpoint_name` | Model Serving endpoint name for the Supervisor Agent | From Agent Bricks after deploying the endpoint |
| `postgres_branch` | Full Lakebase branch resource name | `databricks postgres list-branches projects/{project-id}` → `.name` |
| `postgres_database` | Full Lakebase database resource name | `databricks postgres list-databases {branch-name}` → `.name` |

**Example: setting variables via `--var` at deploy time**

```bash
databricks bundle deploy -t dev \
  --var sql_warehouse_id={warehouse-id} \
  --var files_path=/Volumes/{catalog}/{schema}/{volume} \
  --var files_id={catalog}.{schema}.{volume} \
  --var genie_space_id={genie-space-id} \
  --var genie_space_name="{Genie Space Display Name}" \
  --var serving_endpoint_name={endpoint-name} \
  --var postgres_branch=projects/{project-id}/branches/{branch-id} \
  --var postgres_database=projects/{project-id}/branches/{branch-id}/databases/{database-id}
```

**Example: setting variables via environment variables**

```bash
export DATABRICKS_BUNDLE_VAR_sql_warehouse_id={warehouse-id}
export DATABRICKS_BUNDLE_VAR_serving_endpoint_name={endpoint-name}
# ... etc.
databricks bundle deploy -t dev
```

---

## 9. Deploy with Databricks Asset Bundles

### Deploy order

Follow this order to avoid dependency errors:

1. Provision all [manual components](#7-manual-provisioning-out-of-bundle-components) (Genie, Agent Bricks, Vector Search, Lakebase, Volume)
2. Set bundle variables for your target
3. Set `DATABRICKS_HOST` (or use `-p {profile}`)
4. Validate the bundle
5. Deploy the bundle
6. Seed the demo data
7. Start the app

### Commands

```bash
# 1. Validate configuration
databricks bundle validate -t dev

# 2. Deploy the app and jobs
databricks bundle deploy -t dev

# 3. Seed demo data (runs the setup SQL job)
databricks bundle run awm_advisor_setup -t dev

# 4. Start the app
databricks bundle run app -t dev
```

### Production deployment

```bash
databricks bundle validate -t prod
databricks bundle deploy   -t prod
databricks bundle run awm_advisor_setup -t prod
databricks bundle run app  -t prod
```

The `prod` target sets `mode: production` and uses `root_path` scoped to the current user. Provide the production workspace host via `DATABRICKS_HOST` or `-p {prod-profile}`.

---

## 10. Running the App Locally

Local development uses hot-reload for both the frontend (Vite) and backend (tsx watch).

```bash
# Install dependencies (also runs typegen)
npm install

# Start the dev server (frontend + backend, hot reload)
npm run dev
```

The app is available at `http://localhost:8000` (or the port set by `DATABRICKS_APP_PORT` / `PORT`).

**What `npm run dev` does:**
- Runs `appkit plugin sync` and `appkit generate-types` (pre-dev hooks)
- Starts the Express backend with `tsx watch` (TypeScript, hot reload)
- Vite serves the React frontend in middleware mode through the Express server
- Loads `.env` automatically via `--env-file-if-exists`

### Build for production

```bash
npm run build   # builds client (Vite) + server (tsdown) → dist/
npm start       # runs the production build
```

---

## 11. Running the App on Databricks

After `databricks bundle deploy -t dev`, the app is registered in your workspace. Start it with:

```bash
databricks bundle run app -t dev
```

The app runtime reads resource bindings from `app.yaml` and injects them as environment variables:

| Env var injected | Source resource |
|---|---|
| `DATABRICKS_WAREHOUSE_ID` | `sql-warehouse` resource |
| `DATABRICKS_VOLUME_FILES` | `files` resource |
| `DATABRICKS_GENIE_SPACE_ID` | `genie-space` resource |
| `LAKEBASE_ENDPOINT` | `postgres` resource |
| `MAS_ENDPOINT_NAME` | `serving-endpoint` resource |

The app starts with `npm run start` (as declared in `app.yaml`), which runs the production build from `dist/server.js`.

On startup, the server:
1. Initializes all AppKit plugins (Analytics, Files, Genie, Lakebase, Server)
2. Registers the Lakebase CRUD routes (creates `app.todos` table if absent)
3. Registers the `/api/portfolio-chat` SSE proxy route
4. Starts the HTTP server
5. Hydrates the server-side answer cache from the Delta cache table
6. Warms the cache by pre-fetching responses for the chip prompts (fire-and-forget)

---

## 12. Teardown

```bash
# Remove demo data (drops the schema and catalog)
databricks bundle run awm_advisor_teardown -t dev

# Undeploy the bundle (removes the app and jobs from the workspace)
databricks bundle destroy -t dev
```

> **Warning:** The teardown SQL drops the entire demo catalog (`CASCADE`). If your workspace shares this catalog with other schemas, edit the teardown script to drop only the demo schema and omit the catalog drop.

---

## 13. Code Quality & Testing

```bash
# TypeScript type checking (client + server)
npm run typecheck

# ESLint
npm run lint
npm run lint:fix      # auto-fix

# Prettier
npm run format
npm run format:fix    # write changes

# Unit tests (vitest)
npm run test

# Smoke tests (Playwright, requires running dev server)
npm run test:smoke

# End-to-end tests (Playwright UI)
npm run test:e2e:ui
```

The smoke tests start the dev server automatically (via `webServer` in `playwright.config.ts`) and verify that the app loads and key pages render without errors.

---

## 14. Demo Walkthrough Reference

The full screen-by-screen demo script with voiceover, Databricks callouts, and timing is in `DEMO_SCRIPT.md`. Key narrative beats:

| Beat | Screen | Databricks callout |
|---|---|---|
| 0–4 | Portfolio Intelligence | Unity Catalog lineage on every KPI; structured + unstructured data in one governed platform |
| 5–9 | Document Intelligence | AI reads 200-page SEC filings, extracts KPI deltas, cites exact passages; management tone from earnings transcripts |
| 10–11 | Agent Orchestration | Three-agent cascade (Research → Portfolio Construction → Client Personalization) running autonomously before the advisor opens their laptop |
| 12 | Advisor Chat | Genie natural-language SQL over governed data; model never leaves the environment; model-agnostic architecture |
| 13 | Closing | One platform, one data layer, one governance framework |

**Total runtime:** ~8–9 minutes across 5 screens and 14 beats.

---

## Appendix: Deploy Order Checklist

```
[ ] 1. Provision Genie Space → record space ID and name
[ ] 2. Create Vector Search endpoint + 3 indexes (signals, filings, transcripts)
[ ] 3. Create Knowledge Assistant → attach 3 indexes
[ ] 4. Create Supervisor Agent → attach KA + Genie sub-agents → deploy endpoint → record endpoint name
[ ] 5. Provision Lakebase project/branch/database → record branch and database resource names
[ ] 6. Create UC Volume → record volume path and fully-qualified name
[ ] 7. Copy .env.example → .env → fill in all runtime variables
[ ] 8. Set bundle variables in databricks.yml (or via --var / env vars)
[ ] 9. npm install
[ ] 10. databricks bundle validate -t dev
[ ] 11. databricks bundle deploy -t dev
[ ] 12. databricks bundle run awm_advisor_setup -t dev
[ ] 13. databricks bundle run app -t dev
[ ] 14. Verify app loads and all screens render data
```