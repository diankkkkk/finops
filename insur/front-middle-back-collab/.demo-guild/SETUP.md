# SETUP.md — Front-Middle-Back Office Collaboration (Insurance)

## Overview

This demo shows a single asset/liability duration mismatch flowing through four personas — Actuary, Portfolio Manager, Operations, and Finance — on one governed Databricks platform. Every persona reads the same Unity Catalog tables, scoped by role, with no data copies between teams.

| Step | Persona | Databricks Capability |
|---|---|---|
| 1 | Actuary | Databricks One chat (Agent Bricks), Genie, Lakeflow Designer |
| 2 | Portfolio Manager | Databricks Apps, Foundation Model API (Claude Opus) |
| 3 | Operations | Databricks Apps on Lakebase (Postgres), Genie |
| 4 | Finance | Databricks Apps on Lakebase, AI/BI Dashboards |

---

## Prerequisites

### Workspace Features

The demo was built and validated on an AWS e2 demo workspace. Confirm the following are available before deploying:

| Feature | Notes |
|---|---|
| Unity Catalog | Your user needs `CREATE SCHEMA` on the target catalog |
| Serverless compute | Used by all setup/teardown jobs and notebooks |
| Databricks Apps | On-behalf-of-user authorization (`sql` scope) must be enabled |
| Lakebase | A Lakebase database instance; your user needs a Postgres role that can create schemas |
| Foundation Model APIs | `databricks-claude-opus-4-8` (AI companion) and `databricks-claude-sonnet-4-6` (response drafting, Reconciliation *Insights* chat) must be queryable by the Portfolio Requests and Reconciliation apps' service principals. The AI companion doesn't use MCP (Tavily web search) at the moment, because of setup issues; see [MANUAL_DEPLOY.md](../MANUAL_DEPLOY.md#components-that-cant-be-dab-deployed) |
| SQL Warehouse | Your user needs `CAN_USE` on at least one warehouse |
| Genie | Required — the bundle creates two Genie spaces for the persona links and *Ask Genie* buttons |
| AI/BI Dashboards | Required — the bundle creates the Operations and Investment Office dashboards |
| Lakeflow Designer | For the *Aggregate Liability Data* visual data prep (its source tables are hard-coded; see step 2) |
| Account-level groups | Required — five `bu_demo_*` groups for the Role Assignment app (see *Persona Groups* below) |

### Local Tools

| Tool | Version |
|---|---|
| Databricks CLI | v1.18.0 (the version the bundle was validated with; must support app `config` and `user_api_scopes`) |
| bash | Any recent version |
| Python 3 | Any recent version |

### Shared Prerequisites (created once per workspace, not owned by the bundle)

These objects must exist before you deploy. Create them manually and record their IDs/names for the bundle variables described below.

| Object | How to Create |
|---|---|
| **UC catalog** | Must already exist. The setup job creates the per-target schema inside it; the catalog is never dropped. |
| **SQL warehouse** | Any warehouse your user can `CAN_USE`. Note its 16-character hex ID. |
| **Lakebase instance + database** | Create or identify a shared Lakebase instance. Note the instance name and database name. |

### Persona Groups (created manually, IDs wired into bundle variables)

The Role Assignment app adds and removes the signed-in user from these groups. Bundles can't create them.

| Group | Team | Bundle Variable |
|---|---|---|
| `bu_demo_actuary` | Actuarial | `actuary_group_id` |
| `bu_demo_operations` | Operations | `operations_group_id` |
| `bu_demo_client` | Portfolio Management | `client_group_id` |
| `bu_demo_finance` | Investment Office | `finance_group_id` |
| `bu_demo_private` | Private-asset access (Portfolio Management only, when the user opts in) | `private_group_id` |

- Create them as **account-level** groups and assign them to the workspace. The app uses the account SCIM API, so workspace-local groups don't work.
- After the first `bundle deploy`, make the Role Assignment app's service principal (`databricks apps get <app-name>` → `service_principal_client_id`) a **Group Manager** on each group.
- Look up the IDs with `databricks groups list --filter 'displayName sw "bu_demo"' -p <profile>` and set them on the target.
- The groups drive membership only; the per-team table access shown in the app isn't enforced by grants, row filters or masks. See [MANUAL_DEPLOY.md](../MANUAL_DEPLOY.md#persona-groups-role-assignment-app).

### Persona Assets

The Role Assignment app links each persona to these assets. The bundle deploys all of them except the Databricks One chat agent.

| Asset | How it's deployed |
|---|---|
| Genie space *Liabilities Data* (`liability_inforce`, `liability_cashflow`) | Bundle resource (`resources/genie_spaces.yml`); tables follow `{catalog}.{schema}` |
| Genie space *Investment Data* (`positions`, `transcations`, `asset_holdings`, `portfolios`) | Bundle resource (`resources/genie_spaces.yml`) |
| AI/BI dashboards *Middle Office Operations* and *Investment Office Data Hub* | Bundle resources (`dashboards/*.lvdash.json`, `resources/dashboards.yml`) |
| Lakeflow Designer *Aggregate Liability Data* | Workspace file + job resource (`resources/designer.yml`). Its source tables are hard-coded in the file, so edit them for your catalog/schema (see step 2) |
| Agent Bricks agent in Databricks One chat | Manual: create in Agent Bricks over the liability/investment data. The link is the workspace One chat URL (`{host}/one/chat`) |

The Genie and dashboard links use the bundle's resource IDs, so they need no variables. `liability_pipeline_url` defaults to the deployed Designer file; set it to `none` to hide the link. Don't use `""`: Databricks Apps rejects empty environment variable values.

---

## Configuration

All variables are set in `databricks.yml` under `targets.<name>.variables`, or overridden at deploy time with `--var name=value` or the environment variable `BUNDLE_VAR_<name>`.

| Variable | Purpose | Required |
|---|---|---|
| `catalog` | Existing UC catalog; setup creates the schema inside it | Yes |
| `schema` | Per-target UC schema (default: `ftb_collab_<target>`); created by setup, dropped by teardown | Yes |
| `warehouse_id` | SQL warehouse the Portfolio Requests app queries on behalf of the user | Yes |
| `lakebase_instance` | Lakebase instance name backing the Reconciliation app | Yes |
| `lakebase_database` | Postgres database on the Lakebase instance | Yes |
| `pg_schema` | Per-target Postgres schema (default: `ftb_collab_<target>`); created by setup, dropped by teardown | Yes |
| `llm_endpoint` | Foundation model endpoint used to draft portfolio modification responses | Yes |
| `companion_endpoint` | Foundation model chat endpoint behind the AI companion (default `databricks-claude-opus-4-8`) | Yes |
| `liability_pipeline_url` | Link to the Lakeflow Designer pipeline (defaults to the deployed Designer file; `none` hides it) | Optional |
| `actuary_group_id`, `operations_group_id`, `client_group_id`, `finance_group_id`, `private_group_id` | Account group IDs of the `bu_demo_*` persona groups | Yes |

---

## Step-by-Step Setup

### 1. Clone the Repository and Authenticate

```bash
git clone <repo-url>
cd front-middle-back-collab
databricks auth login -p <profile>   # authenticate to the target workspace
```

### 2. Create Shared Prerequisites

Before deploying the bundle, ensure the following exist in your workspace (see the [Prerequisites](#prerequisites) section above):

- The target UC catalog
- A SQL warehouse (note its ID)
- A Lakebase instance and database (note their names)
- The five `bu_demo_*` account groups (note their IDs)

> **⚠️ Change the schema name in the Designer pipeline.** The Lakeflow Designer file
> `designer/aggregate_liability_data.designer.ipynb` doesn't use the bundle's `catalog` / `schema` variables: its two
> source tables are written into the file as `insur.front_middle_back_collab.liability_cashflow` and
> `insur.front_middle_back_collab.liability_inforce`. Every target deploys it, so if your target uses any other catalog or
> schema, replace the four references (two per source: the operator's YAML header and its generated `config`) before you
> deploy:
>
> ```bash
> sed -i '' 's/insur\.front_middle_back_collab\./<catalog>.<schema>./g' designer/aggregate_liability_data.designer.ipynb
> grep -c '<catalog>.<schema>.' designer/aggregate_liability_data.designer.ipynb   # expect 4
> ```
>
> Otherwise the job and the Designer canvas read the wrong schema, or fail if it doesn't exist. Nothing warns you:
> `bundle validate` and `bundle deploy` succeed either way. Changing `catalog` / `schema` later means editing the file
> again. See [MANUAL_DEPLOY.md](../MANUAL_DEPLOY.md#lakeflow-designer-pipeline).

### 3. Set Bundle Variables

Edit `databricks.yml` and populate `targets.<your-target>.variables` with at minimum:

```yaml
targets:
  dev:
    variables:
      warehouse_id: <16-hex-warehouse-id>
      # Persona groups (account group IDs, quoted)
      actuary_group_id: "<id>"
      operations_group_id: "<id>"
      client_group_id: "<id>"
      finance_group_id: "<id>"
      private_group_id: "<id>"
```

All other variables have defaults derived from `bundle.target` (e.g., `schema` defaults to `ftb_collab_dev`).

Alternatively, pass variables at deploy time:

```bash
databricks bundle deploy -t dev -p <profile> \
  --var warehouse_id=<id>
```

Or via environment variables:

```bash
export BUNDLE_VAR_warehouse_id=<id>
```

### 4. Validate the Bundle

```bash
databricks bundle validate -t dev -p <profile>
```

Fix any reported errors before proceeding.

### 5. Deploy and Run Setup (Build from Zero)

The setup shell script deploys the bundle, runs the setup job, and starts all three apps. The bundle creates Portfolio Requests and Reconciliation. On the `fins` target, Role Assignment is the existing `front-middle-back-collab` app, bound to the bundle; other targets create it as `ftb-role-assignment-<target>` (see [MANUAL_DEPLOY.md](../MANUAL_DEPLOY.md#apps)). It is safe to re-run.

```bash
setup/setup.sh dev -p <profile>
```

This script runs the following commands in sequence:

```bash
databricks bundle deploy -t dev -p <profile>
databricks bundle run -t dev -p <profile> setup
databricks bundle run -t dev -p <profile> reconciliation
databricks bundle run -t dev -p <profile> portfolio_requests
databricks bundle run -t dev -p <profile> role_assignment
```

#### What the Setup Job Does

The setup job runs as a serverless Databricks job with the following tasks (in dependency order):

| Task | What It Does |
|---|---|
| **Create UC objects** | Creates `{catalog}.{schema}` if it does not exist |
| **Generate reference data** | Writes synthetic security master (`asset_holdings`), portfolio mandates (`portfolios`), and one reconciliation-breaks table per industry (`reconciliation_breaks`, `_life`, `_pc`, `_reinsurance`) to Delta tables using fixed random seeds — fully deterministic, no source files |
| **Simulate positions and transactions** | Derives daily EOD/BOD positions and transactions from 2025-10-01 through 2026-01-31 using the security master and portfolio tables |
| **Add keys** | Adds primary keys and foreign key constraints across `asset_holdings`, `portfolios`, `positions`, and `transcations` |
| **Simulate liability data** | Generates 11,429 seriatim insurance policies (`liability_inforce`) and 360-month cash-flow projections (`liability_cashflow`) |
| **Load reconciliation breaks to Lakebase** | Reads the four break tables from UC and loads them into a per-target Postgres schema on the Lakebase instance; grants the Reconciliation app's service principal `SELECT` and `UPDATE` |

### 6. Verify the Deployment

```bash
databricks bundle summary -t dev -p <profile>
```

This prints the URLs for the apps, Genie spaces and dashboards. Then:

1. Open the **Role Assignment** app → select **Actuarial** → confirm role-scoped tables and asset links appear.
2. Open the **Reconciliation** app → set Valuation Date to the latest date (2025-09-01, illustrative example) → confirm open breaks appear → use **Switch Industry** and open **Financial Close**.
3. Open the **Portfolio Requests** app → load a client → send a message to the AI companion.

4. Open the two Genie spaces and two dashboards and confirm they return data.

### 7. Optional: Designer Pipeline and Databricks One Chat Agent

Run the Designer pipeline once with `databricks bundle run -t <target> liability_data_aggregation` (after editing its table names for your schema, see step 2). Create the Agent Bricks agent for Databricks One chat by hand.

---

## Data: How It Is Sourced and Generated

All data is **fully synthetic**. No external files, volumes, or real customer data are used. Client names (e.g., *Alpha Pension Fund*) are fictitious.

### Reference Data (fixed seed, deterministic)

Generated by the reference data generation notebook during the setup job:

| Table | Description | Row Count |
|---|---|---|
| `asset_holdings` | Security master: 40 bonds, 40 equities, 1 cash entry | 81 rows |
| `portfolios` | Client portfolio mandates with expected return, sector exposure limits, benchmark | 15 rows |
| `reconciliation_breaks` | Asset management: daily IBOR vs ABOR breaks from 2025-05-01 to 2025-09-01, 400 breaks/day across 13 portfolios and 81 securities | ~99,200 rows |
| `reconciliation_breaks_life`, `_pc`, `_reinsurance` | Life, P&C and reinsurance: daily source-system vs book breaks over the same dates, by line of business or treaty line, with each industry's own reconciliation types and root causes | ~24,800 rows each |

Each break table uses its own fixed NumPy random seed (`42`–`45`) so every regeneration produces identical data. The life, P&C and reinsurance tables are synthetic stand-ins: the original demo's tables weren't checked in. The latest valuation date (2025-09-01, illustrative example) has 350 in-flight breaks: 294 `Open`, 37 `PendingApproval`, 19 `Investigating`.

### Simulated Time-Series Data

Generated by the positions/transactions simulation notebook:

| Table | Description |
|---|---|
| `positions` | Daily BOD and EOD positions per portfolio/asset from 2025-10-01 to 2026-01-31 |
| `transcations` | Buy/sell transactions with fees, cash balance tracking |

### Liability Data

Generated by the liability simulation notebook:

| Table | Description |
|---|---|
| `liability_inforce` | 11,429 seriatim insurance policies across 5 products (Term Life 10Y/20Y, Whole Life, Universal Life Variable/Fixed) for two valuation dates |
| `liability_cashflow` | 360-month projected cash flows per product per valuation date |

### Regenerating Synthetic Data

Re-run the setup job to regenerate all data from scratch:

```bash
databricks bundle run -t dev -p <profile> setup
```

This is idempotent: all tables are fully overwritten and Lakebase is reloaded. Use this to reset the demo between runs (approvals and root causes from the previous run are wiped).

---

## Running the Demo

The full click path and talk track is in `enablement/DEMO_SCRIPT.md` (also available as a Google Doc — see the README for the link).

**Before presenting:**

1. Deploy with `setup/setup.sh <target> -p <profile>` and open all three app URLs once to warm them.
2. Pre-run the Databricks One chat duration question and keep the answer ready as a fallback (agent responses can be slow).
3. Have the pitch deck open at the reference architecture slide.

**Demo flow (≈12 minutes):**

| Step | Persona | App / Tool |
|---|---|---|
| 1 | Actuary | Role Assignment app → Databricks One chat → (optional) Lakeflow Designer |
| 2 | Portfolio Manager | Role Assignment app → Portfolio Requests app → AI companion |
| 3 | Operations | Role Assignment app → Reconciliation app (operations mode) → Genie |
| 4 | Finance | Reconciliation app (finance mode) → Reconciliation Insights |

**Resetting between runs:**

```bash
databricks bundle run -t dev -p <profile> setup
```

---

## Teardown

To remove everything created for a target (UC schema, Postgres schema, apps, Genie spaces, dashboards, jobs):

```bash
setup/teardown.sh dev -p <profile>
```

This script:
1. Runs the teardown job (removes the UC schema and Postgres schema).
2. Runs `databricks bundle destroy` to remove the apps, Genie spaces, dashboards and jobs. On `fins` this includes the bound `front-middle-back-collab` app; run `databricks bundle deployment unbind role_assignment -t fins -p <profile>` first to keep it.

The teardown job refuses to drop the shared catalog or the `public` Postgres schema — only per-target objects are removed.

To run teardown steps individually:

```bash
# Step 1: run the teardown job
databricks bundle run -t dev -p <profile> teardown

# Step 2: destroy bundle resources
databricks bundle destroy -t dev -p <profile> --auto-approve
```

---

## Bundle Structure Reference

| Resource | Bundle Key | Description |
|---|---|---|
| Portfolio Requests app | `resources.apps.portfolio_requests` | Flask app; queries UC via SQL warehouse on behalf of the user; AI companion calls a Foundation Model API chat endpoint |
| Reconciliation app | `resources.apps.reconciliation` | Flask app; reads/writes Lakebase (Postgres) via connection pool with Lakebase credentials; four industries, Financial Close with PDF export, Insights chat |
| Role Assignment app | `resources.apps.role_assignment` (bound to `front-middle-back-collab` on `fins`) | Flask app; persona switcher, role-scoped data access display, business ontology, links to sibling apps/dashboards/Genie |
| Setup job | `resources.jobs.setup` | Serverless job; 6 tasks covering schema creation, data generation and Lakebase load |
| Teardown job | `resources.jobs.teardown` | Serverless job; removes all per-target objects |
| Genie spaces | `resources.genie_spaces.liabilities_data`, `resources.genie_spaces.investment_data` | Persona Genie spaces with instructions and example SQL |
| Dashboards | `resources.dashboards.middle_office_operations`, `resources.dashboards.investment_office_data_hub` | AI/BI dashboards over `{catalog}.{schema}` |
| Designer job | `resources.jobs.liability_data_aggregation` (`resources/designer.yml`) | Runs the *Aggregate Liability Data* visual data prep (source tables hard-coded in the file) |