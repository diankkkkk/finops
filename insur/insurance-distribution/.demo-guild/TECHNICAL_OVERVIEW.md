# Technical Overview: Insurance Distribution Optimization Demo

## Table of Contents

1. [Business Context](#business-context)
2. [Databricks Products Used](#databricks-products-used)
3. [Data Model](#data-model)
4. [Architecture](#architecture)
5. [Data Flow](#data-flow)
6. [Application Structure](#application-structure)
7. [Bundle & Deployment Model](#bundle--deployment-model)
8. [Security & Governance](#security--governance)
9. [Prerequisites](#prerequisites)
10. [Deployment Targets](#deployment-targets)
11. [What Is Not Present](#what-is-not-present)

---

## Business Context

This demo illustrates how a fictional insurance carrier ("Haven Insurance" — a synthetic brand) can unify its distribution operations across three distinct user personas on a single Databricks platform:

| Persona | View | Key Concern |
|---|---|---|
| **Insurer — Captive** | Agent performance, NPS, agent-matching approval | How are my captive agents converting and satisfying customers? |
| **Insurer — Non-Captive** | Agency/broker pipeline, renewal risk | Which independent agencies are growing or declining? |
| **Agent / Broker** | Personal request queue, AI-drafted outreach emails | What leads are assigned to me and what should I do next? |

All data in the demo is **fully synthetic**. No real customer, agent, or policy data is used.

---

## Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Unity Catalog** | Single governance layer for all 14 Delta tables; catalog/schema/table-level `SELECT`, `USE CATALOG`, and `USE SCHEMA` grants are managed programmatically by the seed job and revoked by teardown |
| **Delta Lake** | Storage format for all seed tables (all DDL uses `USING delta`) |
| **Databricks SQL / Serverless SQL Warehouse** | Executes all dashboard queries, Genie queries, and the app's direct SQL calls via the SQL Statements API; resolved by name from `databricks.yml` |
| **AI/BI Dashboards (Lakeview)** | Four embedded dashboards — Captive Agent Analytics, Non-Captive Agency Analytics, Agent Analytics, and Net Promoter Score — declared as bundle resources and embedded in the app via OAuth |
| **Genie (AI/BI Genie Spaces)** | Two conversational data-assistant spaces — one scoped to NPS/captive data, one to non-captive agency data — declared as bundle resources and embedded in the app via the Genie REST API |
| **Databricks Apps** | Hosts the Flask web application; the app's service principal is provisioned automatically by the bundle and receives all necessary grants |
| **Model Serving** | A Databricks-hosted chat model endpoint (configurable; defaults to a GPT-family model) is called by the app to generate personalized agent outreach emails |
| **Databricks Asset Bundles (DAB)** | Declarative IaC layer that provisions and wires together the app, dashboards, Genie spaces, seed job, warehouse reference, and all permissions — no manual workspace steps required |
| **Databricks Workflows (Jobs)** | A single-task notebook job seeds the 14 Delta tables from CSV files and grants the app service principal read access |
| **Databricks SDK for Python** | Used inside the Flask app to look up the workspace ID at runtime and to execute SQL queries against the warehouse |

> **MLflow, Vector Search, and Lakeflow/DLT pipelines are not used in this demo.** The data layer is static seed data loaded from CSV; there is no streaming ingestion, feature engineering pipeline, or model training workflow.

---

## Data Model

The demo uses **14 Delta tables** in a single schema (`{catalog}.{schema}`), all loaded from static CSV seed files. Table names optionally carry a suffix (e.g., `_dev`) for target isolation.

### Captive / Agent Domain

| Table | Description |
|---|---|
| `agent` | Agent profiles: name, expertise, supervisor, location, ratings, request count |
| `agent_activity` | Timestamped activity log per request (call, email, message, etc.) |
| `assignment` | Agent-to-request assignment records with matching scores and reassignment history |
| `customer` | Customer master: name, region, NPS rating |
| `product` | Insurance product catalog: type and category |
| `region` | Geographic region reference with lat/lon |
| `request` | Central fact table: quote/renewal requests with status, amount, conversion flag, agent, product, region |
| `policy` | Issued policies: premium, coverage, renewal date, channel |
| `supervisor` | Supervisor master |
| `social_event` | Customer life events (used for email personalization) |

### Non-Captive / Agency Domain

| Table | Description |
|---|---|
| `bi_customers` | Business insurance leads with conversion probability scores |
| `bi_customers_hist` | Historical business insurance policies (renewal risk window) |
| `pi_customers` | Personal insurance leads with conversion probability scores |
| `pi_customers_hist` | Historical personal insurance policies |

### Key Relationships

```
supervisor ──< agent ──< request >── product
                  |           |
              assignment   customer
                  |
           agent_activity

bi_customers / bi_customers_hist  (non-captive domain, standalone)
pi_customers / pi_customers_hist  (non-captive domain, standalone)
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        Databricks Workspace                                 │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    Unity Catalog  ({catalog}.{schema})               │  │
│  │                                                                      │  │
│  │   14 Delta Tables (agent, request, policy, customer, product, …)    │  │
│  │   Grants: app service principal → SELECT / USE CATALOG / USE SCHEMA │  │
│  └──────────────────────────────┬───────────────────────────────────────┘  │
│                                 │ SQL                                       │
│  ┌──────────────────────────────▼───────────────────────────────────────┐  │
│  │              Serverless SQL Warehouse (resolved by name)             │  │
│  └──────┬──────────────────────────────────────────────┬───────────────┘  │
│         │ queries                                       │ queries           │
│  ┌──────▼──────────────┐                    ┌──────────▼──────────────┐   │
│  │  AI/BI Dashboards   │                    │   Genie Spaces (×2)     │   │
│  │  (Lakeview, ×4)     │                    │   NPS / Captive         │   │
│  │  Captive            │                    │   Non-Captive Agency    │   │
│  │  Non-Captive        │                    │                         │   │
│  │  Agent              │                    │  Join specs + example   │   │
│  │  NPS                │                    │  SQL seeded in bundle   │   │
│  └──────┬──────────────┘                    └──────────┬──────────────┘   │
│         │ embed (OAuth M2M)                             │ REST API (OAuth)  │
│  ┌──────▼──────────────────────────────────────────────▼──────────────┐   │
│  │                    Databricks App (Flask)                           │   │
│  │                                                                     │   │
│  │  Routes:                                                            │   │
│  │  /analytics?app=cap|ncap|agent  → embedded Lakeview dashboard      │   │
│  │  /nps                           → embedded NPS dashboard           │   │
│  │  /genie?app=cap|ncap|agent      → Genie conversational UI          │   │
│  │  /broker-agent                  → request queue + email generation │   │
│  │  /approval                      → agent matching approval workflow │   │
│  │                                                                     │   │
│  │  App Resources (bundle-wired, no hardcoded IDs):                   │   │
│  │    sql_warehouse  → DATABRICKS_WAREHOUSE_ID                        │   │
│  │    serving_endpoint → MODEL_ENDPOINT (for email generation)        │   │
│  │    genie_space (×2) → DATABRICKS_GENIE_SPACE_ID_*                  │   │
│  │    dashboards (×4)  → DATABRICKS_DASHBOARD_ID_*                    │   │
│  │    DATABRICKS_CLIENT_ID / SECRET → injected by Apps runtime        │   │
│  └──────────────────────────────────────────────┬──────────────────────┘  │
│                                                  │ chat completions         │
│  ┌───────────────────────────────────────────────▼──────────────────────┐  │
│  │              Model Serving Endpoint (chat model)                     │  │
│  │              Used for: personalized agent outreach email generation  │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │  Databricks Workflow (seed job)                                      │  │
│  │  Notebook task: CREATE SCHEMA IF NOT EXISTS                          │  │
│  │                 CREATE OR REPLACE TABLE (from DDL)                   │  │
│  │                 Load CSV → Delta (overwrite)                         │  │
│  │                 GRANT SELECT to app service principal                │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘

External browser
     │
     │  HTTPS
     ▼
Databricks App URL  (served by Databricks Apps runtime)
```

---

## Data Flow

### Setup / Seed Flow

```
databricks.yml (variables)
        │
        ▼
render_templates.py
  Splices {catalog}.{schema}.{table}{suffix} into
  dashboard JSON and Genie space JSON templates
        │
        ▼
bundle deploy
  Creates: App, Dashboards (×4), Genie Spaces (×2), Seed Job
        │
        ▼
bundle run seed_data (Workflow job)
  Notebook reads DDL files → CREATE OR REPLACE TABLE in Unity Catalog
  Notebook reads CSV seed files → INSERT OVERWRITE into Delta tables
  GRANT SELECT on each table to app service principal
        │
        ▼
bundle run ins_distribution (App deployment)
  Applies command + env vars from resources/app.yml
  Injects: warehouse ID, dashboard IDs, Genie space IDs,
           model endpoint name, catalog/schema names,
           DATABRICKS_CLIENT_ID / SECRET (by Apps runtime)
```

### Runtime Request Flow (Dashboard Embedding)

```
Browser → Flask /analytics?app=cap
  Flask calls Model Serving OAuth endpoint (M2M client_credentials)
    → scoped access token with dashboard embedding scopes
  Flask builds embed URL: {host}/embed/dashboardsv3/{dashboard_id}?o={workspace_id}
  HTML iframe renders Lakeview dashboard
    Dashboard queries execute against SQL Warehouse
    SQL Warehouse reads Delta tables from Unity Catalog
```

### Runtime Request Flow (Genie Conversation)

```
Browser → Flask /genie?app=ncap
  User submits question
  Flask POST /api/genie/start_conversation
    Flask calls OAuth endpoint → bearer token (all-apis scope)
    Flask POST Genie REST API: /api/2.0/genie/spaces/{space_id}/start-conversation
    Flask polls GET .../messages/{message_id} until COMPLETED
    If response contains query attachment:
      Flask GET .../query-result/{attachment_id}
      Returns JSON rows → rendered as HTML table in browser
    If response contains text attachment:
      Returns text → rendered in chat bubble
  Subsequent turns use /api/genie/continue_conversation
    → POST .../conversations/{conversation_id}/messages
```

### Runtime Request Flow (Email Generation)

```
Browser → Flask /broker-agent
  User selects a request row
  Flask GET /api/request_queue_data
    Databricks SDK executes SQL against warehouse
    Returns assigned requests for the default agent
  User row click → Flask POST /api/generate_email
    Flask calls Model Serving chat endpoint (via OpenAI-compatible SDK)
    Prompt includes: customer name, product type, request type,
                     location, amount, life events (from social_event table)
    LLM returns personalized email subject + body
  User clicks Send → client-side only (no backend persistence in this demo)
```

---

## Application Structure

The Flask application (`src/app/`) is organized as follows:

| Component | Function |
|---|---|
| Main application module | Flask route definitions, Databricks SDK initialization, SQL execution, LLM call orchestration, usage tracking |
| Dashboard embedding module | OAuth M2M token acquisition scoped for Lakeview dashboard embedding |
| Genie embedding module | OAuth token acquisition and full Genie REST API conversation lifecycle (start, poll, retrieve query results, continue) |
| URL helpers module | Workspace host normalization (handles trailing slashes, bare hostnames) and dashboard embed URL construction |
| Query configuration module | Loads SQL templates from a YAML file, substitutes `{catalog}`, `{schema}`, `{suffix}` at runtime from environment variables |
| SQL query definitions (YAML) | Named SQL templates for: agent data, request queue, agent-customer matching, customer life events |
| HTML templates | Jinja2 templates for: shared layout with sidebar navigation, analytics (dashboard embed), Genie chat, broker/agent request queue, agent matching approval |
| Static assets | CSS styles and JavaScript for Genie chat UI (conversation state management, table rendering, sample question injection) |

### Application Routes

| Route | Persona | Content |
|---|---|---|
| `/analytics?app=cap` | Insurer Captive | Embedded Captive Agent Analytics dashboard |
| `/analytics?app=ncap` | Insurer Non-Captive | Embedded Non-Captive Agency Analytics dashboard |
| `/analytics?app=agent` | Agent | Embedded Agent Analytics dashboard |
| `/nps` | Insurer Captive | Embedded NPS dashboard |
| `/genie?app=cap\|ncap\|agent` | All | Genie conversational data assistant |
| `/broker-agent` | Agent | Request queue + AI-drafted outreach email |
| `/approval` | Insurer Captive | Agent-matching approval workflow with agent availability table |
| `/api/agent_data` | Internal | JSON: agent profiles from Unity Catalog |
| `/api/matching_data` | Internal | JSON: open requests with matching scores |
| `/api/request_queue_data` | Internal | JSON: assigned requests for the active agent |
| `/api/genie/start_conversation` | Internal | Proxy: start Genie conversation |
| `/api/genie/continue_conversation` | Internal | Proxy: continue Genie conversation |
| `/api/generate_email` | Internal | LLM-generated personalized email |
| `/api/approve_assignment` | Internal | In-memory approval log update |

> **Note:** The approval log (`/api/approve_assignment`) is stored in-memory in the Flask process. It does not persist to Unity Catalog or any database. This is a demo-only simplification.

---

## Bundle & Deployment Model

The demo is packaged as a **Databricks Asset Bundle** (`databricks.yml`). All resource IDs, workspace hosts, and credentials are resolved at deploy time — nothing is hardcoded in application source.

### Bundle Variables

| Variable | Purpose | Default |
|---|---|---|
| `catalog_name` | Unity Catalog catalog (must pre-exist) | *(required per target)* |
| `schema_name` | Schema within the catalog | `insurance_distribution` |
| `table_suffix` | Appended to every table name for isolation | `""` |
| `warehouse_name` | SQL warehouse looked up by name | `Serverless Starter Warehouse` |
| `warehouse_id` | Resolved from `warehouse_name` via lookup | *(auto-resolved)* |
| `model_endpoint` | Chat model serving endpoint name | *(configurable; illustrative example: `databricks-gpt-5-4-mini`)* |
| `app_name` | Databricks App name | `fins-ins-distribution-{target}` |
| `teardown_drop_schema` | Whether teardown drops the schema | `true` |

All variables can be overridden at deploy time via `BUNDLE_VAR_<NAME>` environment variables.

### Resource Wiring (No Manual Steps)

The bundle automatically wires:

- **Warehouse ID** → `DATABRICKS_WAREHOUSE_ID` env var in the app (via `value_from: warehouse`)
- **Model endpoint name** → `MODEL_ENDPOINT` env var (via `value_from: llm`)
- **Genie space IDs** → `DATABRICKS_GENIE_SPACE_ID_*` env vars (via `value_from: genie-nps / genie-ncap`)
- **Dashboard IDs** → `DATABRICKS_DASHBOARD_ID_*` env vars (via `${resources.dashboards.*.id}`)
- **OAuth credentials** → `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` injected by the Apps runtime
- **Catalog/schema names** → `CATALOG_NAME` / `SCHEMA_NAME` env vars (from bundle variables)
- **Table suffix** → `TABLE_SUFFIX` env var (from bundle variables)

### Template Rendering

Dashboard JSON and Genie space JSON files contain a placeholder anchor (`{{TABLE_SUFFIX_ANCHOR}}`) in all table references. A Python rendering script substitutes the correct `{catalog}.{schema}.{table}{suffix}` paths before `bundle deploy` is called. Rendered files are written to a `build/` directory (git-ignored) and referenced by the bundle resources.

### Idempotent Setup / Teardown

The setup script detects whether seed tables exist and bootstraps accordingly:

1. **First run (no tables):** Deploy with empty Genie spaces → run seed job → redeploy with full Genie config
2. **Re-run (tables exist):** Render templates → deploy → optionally re-seed with `--seed`
3. **Teardown:** Revoke grants → drop tables → drop schema (if configured) → `bundle destroy` → wait for app deletion

---

## Security & Governance

| Concern | Mechanism |
|---|---|
| **Table access** | App service principal receives `SELECT` on each table, `USE CATALOG`, and `USE SCHEMA` — granted by the seed job notebook, revoked by teardown |
| **Dashboard embedding** | M2M OAuth with scoped token (`dashboards.query-execution dashboards.lakeview-embedded:read …`); custom claim encodes dashboard ID and viewer identity |
| **Genie API access** | M2M OAuth with `all-apis` scope; app service principal has `CAN_RUN` on both Genie spaces |
| **Model endpoint access** | App service principal has `CAN_QUERY` on the serving endpoint resource |
| **No hardcoded secrets** | Tests assert that no workspace hostnames, warehouse IDs, dashboard/Genie IDs, or user paths appear in application source files |
| **Catalog isolation** | The catalog must pre-exist and is never created or dropped by the bundle; schema creation/deletion is controlled by `teardown_drop_schema` |
| **Target isolation** | `table_suffix` (e.g., `_dev`) allows multiple targets to share a schema without table name collisions |

---

## Prerequisites

| Requirement | Details |
|---|---|
| **Databricks CLI** | v0.250 or later (`databricks --version`) |
| **CLI profile** | One authenticated profile per target workspace (`databricks auth login --host {workspace_url} --profile {profile_name}`) |
| **Python 3 + PyYAML** | Required for template rendering scripts (`python3 -c "import yaml"`) |
| **Unity Catalog** | An existing catalog where the deploying user can `CREATE SCHEMA` (or an existing schema where they can `CREATE TABLE`) |
| **SQL Warehouse** | A SQL warehouse accessible by name in the target workspace (serverless recommended) |
| **Model Serving Endpoint** | A Databricks-hosted chat model endpoint must exist in the workspace; the endpoint name is configurable via `model_endpoint` bundle variable |
| **Workspace permissions** | Ability to create Apps, Dashboards, Genie Spaces, and Jobs in the target workspace |

---

## Deployment Targets

| Target | Catalog | Schema | Table Suffix | Warehouse | Schema Dropped on Teardown |
|---|---|---|---|---|---|
| `dev` | `financial_services` *(illustrative)* | `insurance_distribution` | `_dev` | `Shared Endpoint` | No (shared schema) |
| `test` | `insurance_demo_catalog` *(illustrative)* | `insurance_distribution` | *(none)* | `Serverless Starter Warehouse` | Yes |
| `prod` | `insur_prod` *(illustrative)* | `insurance_distribution` | *(none)* | `Serverless Starter Warehouse` | Yes |

> Catalog and schema names shown above are illustrative examples from `databricks.yml`. Any target can be added by specifying `catalog_name`, `schema_name`, `table_suffix`, and `warehouse_name` in a new `targets` block.

---

## What Is Not Present

The following Databricks products and patterns are **not used** in this demo and should not be implied:

- **MLflow / Model Registry** — no model training, experiment tracking, or registered models
- **Vector Search** — no embedding generation or semantic search
- **Lakeflow / Delta Live Tables** — no streaming or declarative pipeline; data is static seed CSV
- **Feature Engineering / Feature Store** — no feature tables
- **Medallion architecture (Bronze/Silver/Gold)** — the data layer is a single flat set of seed tables; there is no multi-hop transformation pipeline
- **Structured Streaming** — no real-time data ingestion
- **Databricks Connect** — not used; the app uses the Databricks SDK and SQL Statements REST API
- **Unity Catalog lineage / data quality** — not configured in this demo
- **Persistent approval workflow storage** — the in-app approval log is in-memory only and does not write back to Unity Catalog