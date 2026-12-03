# TECHNICAL_OVERVIEW.md

# Front-Middle-Back Office Collaboration — Technical Overview

## 1. Purpose and Business Context

This demo shows how a life-and-annuity insurer can move a single business problem — an asset/liability duration mismatch — from detection to an approved, reconciled portfolio change without leaving Databricks. Four distinct personas (Actuarial, Portfolio Management, Investment Operations, Finance) each interact with role-scoped views of the same governed data, using Databricks-native experiences rather than emailing spreadsheets between siloed tools.

**Sub-industry:** Insurance (general-account asset management)

**Core pain addressed:** Each team historically works in its own system, creating data copies at every hand-off and inconsistent definitions of terms such as "duration," "exposure," and "break." This demo eliminates those copies by routing every persona through a single Unity Catalog schema with role-scoped access and a shared business ontology.

---

## 2. Databricks Products Used

| Product | Role in the Demo |
|---|---|
| **Unity Catalog** | Single governance layer for all Delta tables; role-scoped access enforced via groups; primary-key/foreign-key constraints; UC-registered model for the portfolio agent |
| **Databricks Apps** (Flask) | Three browser-based UIs — Role Assignment, Portfolio Requests, and Reconciliation — each running as a managed Databricks App with on-behalf-of-user authentication |
| **Lakebase (managed PostgreSQL)** | Operational store for reconciliation breaks; supports low-latency reads/writes from the Reconciliation app while remaining connected to the lakehouse for analytics |
| **Model Serving** | Hosts the portfolio mandate-change agent; deployed via the Mosaic AI Agent Framework (`agents.deploy()`) |
| **Mosaic AI Agent Framework** | Logs, registers, and deploys the portfolio agent as an MLflow `ResponsesAgent`; manages the endpoint lifecycle |
| **MLflow** | Experiment tracking and model registry for the portfolio agent; autologging of LLM calls; `mlflow.pyfunc.log_model` for code-based model packaging |
| **Foundation Model APIs** | Two FMAPI endpoints used: one for the portfolio agent's reasoning (Claude 3.7 Sonnet, illustrative), one for drafting portfolio modification responses (Llama 3.1 405B Instruct, illustrative) |
| **MCP (Model Context Protocol)** | Designed for the portfolio agent to call an external web-search tool via a UC HTTP connection flagged as an MCP connection. **Not used at the moment** because of setup issues: the AI companion calls a Foundation Model endpoint directly (see 5.4) |
| **Genie / AI/BI** | Natural-language data exploration over investment and liability tables; "Ask Genie" buttons embedded in the Reconciliation app; AI/BI dashboards linked from the Role Assignment app |
| **Databricks One (Agent Bricks)** | Actuarial persona uses a chat interface grounded in liability and investment tables to detect the duration mismatch |
| **Lakeflow Designer** | Visual pipeline for liability data aggregation; linked from the Actuarial persona's asset panel |
| **Serverless Compute** | All setup and teardown jobs run on serverless; no cluster management required |
| **Databricks Asset Bundles (DAB)** | Infrastructure-as-code for the three apps (two created by the bundle, Role Assignment bound to an existing app on `fins`), Genie spaces, AI/BI dashboards and setup/teardown jobs; parameterized per deployment target |
| **SQL Warehouse** | The Portfolio Requests app queries Unity Catalog tables on behalf of the logged-in user via a SQL warehouse |

---

## 3. Architecture

### 3.1 High-Level Text Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS WORKSPACE                                 │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    Unity Catalog  {catalog}.{schema}                 │  │
│  │                                                                      │  │
│  │  asset_holdings ──┐                                                  │  │
│  │  portfolios       ├──► positions / transactions                      │  │
│  │  (reference data) │                                                  │  │
│  │                   └──► reconciliation_breaks ──────────────────────┐ │  │
│  │  liability_inforce                                                  │ │  │
│  │  liability_cashflow                                                 │ │  │
│  │                                                                     │ │  │
│  │  {catalog}.{schema}.{agent_model_name}  (UC Registered Model)      │ │  │
│  └─────────────────────────────────────────────────────────────────────┘ │  │
│                                                │                           │  │
│                                                ▼                           │  │
│  ┌─────────────────────────────┐   ┌──────────────────────────────────┐  │  │
│  │   Lakebase (Postgres)       │◄──│  Setup Job (Serverless)          │  │  │
│  │   {pg_schema}.recon_breaks  │   │  1. create_uc_objects            │  │  │
│  └──────────────┬──────────────┘   │  2. generate_reference_data      │  │  │
│                 │                  │  3. positions_and_transactions    │  │  │
│                 │                  │  4. add_keys (PK/FK)             │  │  │
│                 │                  │  5. liability_data               │  │  │
│                 │                  │  6. load_reconciliation_breaks   │  │  │
│                 │                  │  7. deploy_agent (MLflow+agents) │  │  │
│                 │                  └──────────────────────────────────┘  │  │
│                 │                                                          │  │
│  ┌──────────────▼──────────────────────────────────────────────────────┐  │  │
│  │                    DATABRICKS APPS (Flask)                          │  │  │
│  │                                                                     │  │  │
│  │  ┌─────────────────┐  ┌──────────────────┐  ┌──────────────────┐  │  │  │
│  │  │  Role Assignment│  │Portfolio Requests│  │  Reconciliation  │  │  │  │
│  │  │  App            │  │  App             │  │  App             │  │  │  │
│  │  │                 │  │                  │  │                  │  │  │  │
│  │  │ • Persona switch│  │ • Client/mandate │  │ • IBOR/ABOR      │  │  │  │
│  │  │ • Group mgmt    │  │   display        │  │   break table    │  │  │  │
│  │  │ • Data ontology │  │ • Pending reqs   │  │ • Investigate    │  │  │  │
│  │  │ • Asset links   │  │ • AI companion   │  │   (Ops mode)     │  │  │  │
│  │  │   (dashboards,  │  │   (streaming     │  │ • Approve        │  │  │  │
│  │  │    Genie, apps, │  │    SSE)          │  │   (Finance mode) │  │  │  │
│  │  │    pipelines)   │  │                  │  │ • Insights tab   │  │  │  │
│  │  └────────┬────────┘  └────────┬─────────┘  └────────┬─────────┘  │  │  │
│  │           │                    │                       │            │  │  │
│  └───────────┼────────────────────┼───────────────────────┼────────────┘  │  │
│              │                    │                       │               │  │
│              ▼                    ▼                       ▼               │  │
│  ┌───────────────────┐  ┌─────────────────────┐  ┌──────────────────┐   │  │
│  │  Genie Spaces     │  │  Model Serving       │  │  Lakebase        │   │  │
│  │  AI/BI Dashboards │  │  Agent Endpoint      │  │  (read/write     │   │  │
│  │  Databricks One   │  │  (ResponsesAgent)    │  │   via psycopg)   │   │  │
│  │  Lakeflow Designer│  │       │              │  └──────────────────┘   │  │
│  └───────────────────┘  │       ▼              │                         │  │
│                          │  Foundation Model   │                         │  │
│                          │  APIs (LLM)         │                         │  │
│                          │       │              │                         │  │
│                          │       ▼              │                         │  │
│                          │  MCP Proxy ──────────┼──► External Web Search  │  │
│                          │  (UC HTTP Connection)│    (via UC connection)  │  │
│                          └─────────────────────┘                         │  │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Persona-to-Component Mapping

| Persona | Entry Point | Databricks Capability |
|---|---|---|
| **Actuary** | Role Assignment App → Databricks One chat | Genie, Agent Bricks, Lakeflow Designer |
| **Portfolio Manager** | Role Assignment App → Portfolio Requests App | Databricks Apps, Model Serving, MCP, Foundation Model APIs |
| **Operations** | Role Assignment App → Reconciliation App (operations mode) | Databricks Apps, Lakebase, Genie |
| **Finance** | Role Assignment App → Reconciliation App (finance mode) | Databricks Apps, Lakebase, AI/BI |

---

## 4. Data Flow and Medallion Architecture

This demo does not use a strict bronze/silver/gold medallion pattern in the traditional sense. Instead, it uses a **reference + simulation + operational** layering:

### 4.1 Reference Layer (generated by setup job, deterministic)

Generated entirely in code with a fixed random seed — no source files or volumes:

- **Security master** (`asset_holdings`): ~81 instruments (bonds, equities, cash) with sector, rating, duration, and public/private classification
- **Portfolio mandates** (`portfolios`): client names, portfolio IDs, allowed asset classes, expected return targets, sector exposure limits
- **Reconciliation breaks** (`reconciliation_breaks`): ~400 IBOR/ABOR breaks per day across a multi-month date range, with statuses (`Open`, `PendingApproval`, `Investigating`, `Resolved`, `NoMismatch`) and root causes

### 4.2 Simulation Layer (derived from reference data)

- **Positions** (`positions`): beginning-of-day and end-of-day positions per portfolio per asset, simulated from 2025-10-01 through 2026-01-31 with daily price returns and cash tracking
- **Transactions** (`transactions`): buy/sell trades derived from position changes, with trade value and fees
- **Liability inforce** (`liability_inforce`): 11,429 seriatim policies across five product types (term life, whole life, universal life variants) with reserves and premiums
- **Liability cashflows** (`liability_cashflow`): 360-month projected cash flows per product per valuation date

Primary-key and foreign-key constraints are added after simulation to enforce referential integrity across `portfolios`, `asset_holdings`, `positions`, and `transactions`.

### 4.3 Operational Layer (Lakebase)

The `reconciliation_breaks` table is loaded from Unity Catalog into a managed PostgreSQL schema on Lakebase. The Reconciliation app reads and writes directly to Lakebase for low-latency operational workflows (root-cause assignment, status transitions). The same data is available in Unity Catalog for analytics and Genie queries.

### 4.4 Agent / Model Layer

The portfolio mandate-change agent is:
1. Authored as an MLflow `ResponsesAgent` subclass
2. Logged to an MLflow experiment (bundle-managed)
3. Registered as a UC model under `{catalog}.{schema}.{agent_model_name}`
4. Deployed to a Model Serving endpoint via `agents.deploy()`

The agent uses a Foundation Model API endpoint for reasoning and calls an external web-search MCP server (proxied through a UC HTTP connection) for live market context.

---

## 5. Component Details

### 5.1 Role Assignment App

**Technology:** Flask (Databricks Apps), Databricks SDK  
**Function:**
- Persona switcher: assigns the logged-in user to a Unity Catalog group corresponding to their business team (Actuarial, Operations, Portfolio Management, Investment Office) via the SCIM API
- Displays role-scoped data access (which tables, which permissions) and a shared business ontology (terms like "duration," "exposure," "IBOR," "ABOR") that any persona can view and edit
- Renders links to that persona's Genie spaces, AI/BI dashboards, Databricks Apps, Lakeflow Designer pipelines, and Databricks One chat — hiding any link whose ID is not configured for the deployment
- Resolves sibling app URLs dynamically via the Databricks SDK at startup

### 5.2 Portfolio Requests App

**Technology:** Flask (Databricks Apps), Databricks SDK, SQL connector (on-behalf-of-user via SQL warehouse)  
**Function:**
- Loads client portfolio data (mandate parameters, current positions, YTD return) by querying Unity Catalog tables through a SQL warehouse using the logged-in user's credentials
- Displays pending modification requests and allows the portfolio manager to review and submit mandate changes
- Embeds an AI companion chat panel that calls the `databricks-claude-opus-4-8` Foundation Model endpoint (OpenAI Chat Completions) with a portfolio-advisor system prompt; responses are returned to the page via Server-Sent Events (SSE). It doesn't use MCP web search at the moment (see 5.4)

### 5.3 Reconciliation App

**Technology:** Flask (Databricks Apps), Databricks SDK, psycopg3 with connection pooling  
**Function:**
- Connects to Lakebase using short-lived OAuth tokens (refreshed per connection via a custom psycopg connection class)
- **Operations mode:** shows `Open` and `PendingApproval` breaks; allows the analyst to open an investigation dialog, optionally launch Genie for deeper analysis, select a root cause, and submit — transitioning the break to `PendingApproval`
- **Finance mode:** shows `PendingApproval` and `Resolved` breaks; allows one-click approval, transitioning breaks to `Resolved`
- **Insights tab:** stacked bar chart of break status by valuation date; doughnut charts of root-cause distribution by field name; KPI cards for total, open, pending, and resolved counts — all rendered client-side with Chart.js from data passed by the Flask backend

### 5.4 Portfolio Mandate-Change Agent

> **Not deployed at the moment.** The AI companion doesn't use MCP (Tavily web search), because of setup issues with the Tavily MCP connection. It calls the `databricks-claude-opus-4-8` Foundation Model endpoint directly, without live web search. This section describes the original agent design, whose code (`mcp/`) is in git history.

**Technology:** MLflow `ResponsesAgent`, OpenAI Responses API, `databricks-mcp`, `databricks-agents`  
**Function:**
- Implements a tool-calling loop: calls the Foundation Model API (LLM) with a system prompt focused on investment mandate recommendations, executes MCP tool calls (web search) when the LLM requests them, and streams results back
- The external web-search tool is accessed via a UC HTTP connection flagged as an MCP connection; Databricks proxies the external MCP server, so no credentials leave the platform
- Logged with `mlflow.pyfunc.log_model` (code-based), registered to Unity Catalog, and deployed with `agents.deploy()`; the Agent Framework manages endpoint lifecycle and automatic credential passthrough
- MLflow autologging captures all LLM calls as traces in the bundle-managed experiment

### 5.5 Setup and Teardown Jobs

**Technology:** Serverless Databricks jobs, Python notebooks, SQL notebook  
**Setup job tasks (in dependency order):**
1. Create UC schema
2. Generate reference data (security master, mandates, reconciliation breaks) — deterministic, fixed seed
3. Simulate positions and transactions
4. Add PK/FK constraints
5. Simulate liability data (runs in parallel with tasks 3–4)
6. Load reconciliation breaks into Lakebase; grant the Reconciliation app's service principal access
7. Log, register, and deploy the portfolio agent; grant the Portfolio Requests app `CAN_QUERY`

**Teardown job:** deletes the agent deployment, serving endpoint, UC registered model, UC schema (CASCADE), and Postgres schema. `bundle destroy` then removes apps, jobs, and the MLflow experiment.

---

## 6. Unity Catalog Governance

### 6.1 Role-Scoped Access

Four account-level groups (`bu_demo_actuary`, `bu_demo_operations`, `bu_demo_client`, `bu_demo_finance`) correspond to the four business teams. The Role Assignment app adds or removes the logged-in user from these groups via the account SCIM API, acting as its own service principal (which must be Group Manager on each group). The groups are provisioned manually per workspace and their IDs passed as bundle variables. The app displays the following per-team access:

| Team | Tables | Notes |
|---|---|---|
| Actuarial | `asset_holdings` (no private details), `portfolios` (insurance only), `positions` (READ), `liability_*` (READ + WRITE) | |
| Portfolio Management | `portfolios`, `positions`, `asset_holdings` (READ) | |
| Operations | `positions`, `transactions`, `asset_holdings` (no private details) | |
| Investment Office / Finance | `asset_holdings` (no private details), `portfolios`, `positions`, `transactions` | |

A separate private-asset group (`bu_demo_private`) represents access to holdings tagged as `Private` in the security master. Only Portfolio Management users who opt in are added to it.

This access model is shown in the app but not enforced by the setup job: it creates no grants, row filters or column masks for these groups. Enforcing it means adding per-group UC grants and row filters / column masks based on `is_account_group_member()`.

### 6.2 Referential Integrity

After simulation, a SQL notebook adds primary keys to `transactions`, `asset_holdings`, `portfolios`, and `positions`, and foreign keys from `positions` and `transactions` to both `portfolios` and `asset_holdings`. This enforces data quality at the catalog level.

### 6.3 UC Connection for MCP

The external web-search integration is registered as a Unity Catalog HTTP connection flagged as an MCP connection. The API key is stored in a Databricks secret scope and referenced by the connection — it is never embedded in application code. The agent's `resources` declaration includes this UC connection, enabling automatic credential passthrough at serving time.

---

## 7. Deployment Model (Databricks Asset Bundles)

The entire demo is packaged as a Databricks Asset Bundle (`databricks.yml`). Key design decisions:

- **Per-target isolation:** each deployment target gets its own UC schema and Postgres schema (defaulting to `ftb_collab_{target}`), so multiple developers can run the demo in the same workspace without collision
- **Variable injection:** all environment-specific values (catalog, schema, warehouse ID, Lakebase instance, group IDs, pipeline URL) are bundle variables set per target; app environment variables are injected at deploy time via `resources/apps.yml`, and the Genie space and dashboard IDs come straight from the bundle's own resources
- **App resources:** the Portfolio Requests app declares a `sql_warehouse` resource (for on-behalf-of-user queries); the Reconciliation app declares a `database` resource (Lakebase connection with `CAN_CONNECT_AND_CREATE`); the Role Assignment app declares `app` resources pointing to the other two apps so it can resolve their URLs at runtime
- **Foundation models:** the AI companion, response drafting and the Reconciliation *Insights* chat call pay-per-token Foundation Model API endpoints directly (`companion_endpoint`, `llm_endpoint`); nothing is deployed for them
- **Genie spaces and dashboards:** bundle resources (`resources/genie_spaces.yml`, `resources/dashboards.yml`); their tables follow `{catalog}.{schema}` per target
- **Lakeflow Designer:** the exported `.designer.ipynb` is deployed as a workspace file and run as a job `notebook_task` (`resources/designer.yml`). Its source tables are written into the file as `insur.front_middle_back_collab.*`, so they must be edited for any other catalog or schema
- **Optional links:** a link set to `none` is hidden in the Role Assignment app (Databricks Apps rejects empty env values, so `""` fails the deploy)
- **Persona groups:** the five `bu_demo_*` account groups and the app service principal's Group Manager role are provisioned manually; their IDs are per-target bundle variables

---

## 8. Prerequisites

### 8.1 Workspace Features

| Requirement | Notes |
|---|---|
| Unity Catalog | `CREATE SCHEMA` privilege on the target catalog |
| Serverless compute | For jobs and notebooks |
| Databricks Apps | User authorization (on-behalf-of-user, `sql` scope) must be enabled |
| Lakebase | A managed PostgreSQL instance; deploying user needs a Postgres role that can create schemas |
| Model Serving | Required for the portfolio agent endpoint |
| Mosaic AI Agent Framework | Required for `agents.deploy()` and `ResponsesAgent` |
| Foundation Model APIs | Two FMAPI-compatible endpoints (one for agent reasoning, one for response drafting) |
| SQL Warehouse | The deploying user needs `CAN_USE` |
| Genie / AI/BI | Optional; required only for the persona deep-link features |
| UC HTTP connection (MCP) | An HTTP connection flagged as MCP, with the external web-search API key in a secret scope |

### 8.2 Local Tools

| Tool | Notes |
|---|---|
| Databricks CLI | Must support bundle `config` and `user_api_scopes` for apps (v1.18.0 was the validated version) |
| bash | Used by setup and teardown shell scripts |
| Python 3 | Used by setup scripts |

### 8.3 Key Library Versions (pinned in app requirements)

| Library | Version |
|---|---|
| Flask | 3.0.3 |
| `databricks-sdk` | 0.86.0 (reconciliation), 0.33.0 (role assignment), 0.38.0 (portfolio requests) |
| `psycopg[binary,pool]` | 3.3.6 |
| MLflow | 3.8.1 |
| `databricks-mcp` | 0.6.0 |
| `mcp` | 1.26.0 |
| `databricks-openai` | 0.9.0 |
| `openai` | 2.16.0 |
| `openai-agents` | 0.7.0 |

---

## 9. Configuration Reference

All variables are set in `databricks.yml` under `targets.{name}.variables`, or passed at deploy time with `--var name=value` or `BUNDLE_VAR_<name>=value`.

| Variable | Purpose |
|---|---|
| `catalog` | Existing UC catalog; setup creates the schema inside it; never dropped |
| `schema` | Per-target UC schema; created by setup, dropped by teardown |
| `warehouse_id` | SQL warehouse used by the Portfolio Requests app |
| `lakebase_instance` | Lakebase instance name |
| `lakebase_database` | Postgres database on the Lakebase instance |
| `pg_schema` | Per-target Postgres schema; created by setup, dropped by teardown |
| `agent_model_name` | UC model name registered under `{catalog}.{schema}` |
| `agent_endpoint_name` | Model Serving endpoint created by `agents.deploy()` |
| `llm_endpoint` | Foundation Model API endpoint for response drafting |
| `operations_dashboard_id` | AI/BI dashboard ID for the Operations persona (optional) |
| `investment_office_dashboard_id` | AI/BI dashboard ID for the Investment Office persona (optional) |
| `liabilities_genie_space_id` | Genie space ID over liability tables (optional) |
| `investment_genie_space_id` | Genie space ID over investment tables (optional) |
| `liability_pipeline_url` | Lakeflow Designer pipeline URL for the Actuarial persona (optional) |

---

## 10. What Is Not in the Repo

The following components are referenced by the demo but must be created manually (they cannot be deployed by a bundle):

- **Databricks One / Agent Bricks** chat for the Actuarial persona's duration-mismatch question
- **Persona groups** (`bu_demo_*`) and the Role Assignment app service principal's Group Manager role
- **Lakeflow Designer source tables for other schemas**: the file is deployed, but its hard-coded table names must be edited (or parameterized in Designer) for any catalog/schema other than `insur.front_middle_back_collab`

Instructions for creating each are in the manual deployment guide included in the repository.