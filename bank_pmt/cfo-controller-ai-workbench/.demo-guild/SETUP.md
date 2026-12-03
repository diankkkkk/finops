# CFO / Controller AI Workbench — SETUP.md

## Overview

The **Agentic Controller Workbench** is a GL-to-Risk reconciliation demo for CFO-office controllers, deployed as a **Databricks App**. It demonstrates how data breaks between the General Ledger (GL) and the Risk system inflate Risk-Weighted Assets (RWA) and trap regulatory capital, and how an **agentic maker-checker workflow** drives each break to resolution: an AI analyst investigates the break against governed evidence in **Unity Catalog**, proposes a resolution, a human approves, and the fix is applied at source — auto-resolving on the next detection run — with a full audit trail.

All data is **fully synthetic**.

---

## Architecture Summary

```
React + Vite + Recharts (frontend)
        │  fetch /api/*
        ▼
FastAPI backend (uvicorn)
   ├── Unity Catalog          — immutable facts (GL/Risk positions, config, evidence)
   │      SQL Warehouse for reads/writes via Statement Execution API
   ├── Lakebase (Postgres)    — mutable workflow state (FSM, proposals, audit log)
   └── Foundation Model API   — agentic tool-calling investigation + Vector Search grounding
```

**Databricks Products used:**
- **Unity Catalog** — governed source of truth for all financial reference data and reconciliation output
- **Databricks Apps** — hosts the FastAPI backend + pre-built React frontend
- **Lakebase (Postgres)** — mutable workflow state (break FSM, maker-checker transitions, AI proposals, audit log)
- **SQL Warehouse** — executes all Unity Catalog reads and writes from the app
- **Vector Search** — DELTA_SYNC index over the resolved-break knowledge base, grounding AI proposals
- **Foundation Model APIs** — agentic tool-calling investigation (Claude) and embedding (GTE) endpoints
- **Databricks Asset Bundles (DABs)** — declarative app deployment per target

---

## Prerequisites

The following must exist **before** running setup:

| Requirement | Notes |
|---|---|
| **Databricks CLI** authenticated to the target workspace | `databricks auth login --host https://<workspace>.cloud.databricks.com --profile <profile>` |
| **Unity Catalog catalog** | Must already exist; the setup scripts create the schema, not the catalog |
| **SQL Warehouse** (running) | Pass its ID to setup scripts |
| **Foundation Model endpoints** | `databricks-claude-sonnet-4-5` (AI model) and `databricks-gte-large-en` (embedding) — standard Databricks Foundation Model APIs; setup verifies their presence and warns if absent |
| **Python 3** | For running setup scripts locally |
| **Git** | To clone the repository |
| **npm / Node.js** | Only required if you need to **rebuild** the frontend from source; the pre-built `app/dist` is committed and workspace-agnostic |

---

## Step-by-Step Setup

### Option A — One Command (Recommended)

The setup orchestration script takes a fresh workspace to a **running app** in a single run. It is **idempotent** — safe to re-run.

#### 1. Clone the repository

```bash
git clone <repo-url>
cd cfo-agent-controller-internal
```

#### 2. Run the full deploy

```bash
python setup/deploy_all.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   {catalog} \
  --schema    {schema} \
  --app       <app-name>
```

**All flags:**

| Flag | Required | Description |
|---|---|---|
| `--profile` | Yes | Databricks CLI profile for the target workspace |
| `--warehouse` | Yes | SQL Warehouse ID |
| `--catalog` | Yes | Unity Catalog catalog (must pre-exist) |
| `--schema` | Yes | Schema name to create (e.g. `rwa`) |
| `--app` | Yes | Databricks App name to create/deploy |
| `--lakebase` | No | Lakebase instance name; defaults to `rwa-recon-lakebase`, auto-created if absent |
| `--lakebase-capacity` | No | Lakebase capacity tier; default `CU_1` |
| `--pg-schema` | No | Postgres schema for workflow state; default `rwa_recon_agentic` |
| `--ai-model` | No | Foundation Model endpoint for AI investigation; default `databricks-claude-sonnet-4-5` |
| `--embedding-model` | No | Embedding endpoint for Vector Search; default `databricks-gte-large-en` |
| `--vs-endpoint` | No | Vector Search endpoint name; default `rwa-recon-vs` |
| `--build` | No | Rebuild the frontend from source (requires npm); omit to use the committed pre-built `app/dist` |
| `--npm-registry` | No | npm registry mirror (use with `--build` if the public registry is blocked) |
| `--force` | No | Delete and reload tables that already contain rows |
| `--skip-vector-search` | No | Create tables and data only; skip Vector Search provisioning |

#### 3. What the script does (seven phases)

1. **Data + infra setup** — verifies/creates the Lakebase instance; creates the Unity Catalog schema and 17 tables; loads ~3,400 rows of synthetic seed data; creates the Vector Search endpoint and DELTA_SYNC index; verifies Foundation Model endpoints; writes resolved values into the app configuration file.
2. **Frontend** — uses the committed pre-built frontend (`app/dist`); no npm required unless `--build` is passed.
3. **Create app** — creates the Databricks App if it does not already exist; resolves the app's service principal ID.
4. **Bind resources** — binds the SQL Warehouse (`CAN_USE`) and the Lakebase database (`CAN_CONNECT_AND_CREATE`) to the app via REST. The Lakebase `database` binding is **required** — without it the app cannot connect to Postgres and will return errors.
5. **Grant UC access** — grants the app's service principal `USE CATALOG` on the catalog and `USE SCHEMA`, `SELECT`, `MODIFY` on the reconciliation schema.
6. **Sync + deploy** — stages a clean bundle (backend + pre-built frontend), syncs to the workspace, and deploys the app.
7. **Wait for RUNNING** — polls until the app reports `RUNNING` / `ACTIVE`, then prints the URL.

The script prints the app URL on completion. If you see "Failed to load data" immediately after launch, wait a minute for UC grants to propagate and reload.

---

### Option B — Databricks Asset Bundle (DABs)

The app is also defined as a bundle resource in `databricks.yml`. Use this path when you want a declarative, per-target app deployment.

> **Note:** The bundle covers only the Databricks App and its SQL Warehouse + serving endpoint resource bindings. The Lakebase instance and its `database` binding, Vector Search, Unity Catalog tables and seed data, and shared Foundation Model endpoints are **not** bundle resources — provision them separately using the setup scripts described in Option A or the data-only setup below.

#### 1. Configure bundle variables

Per-workspace values are bundle variables. Set them under the target in `databricks.yml`, or pass them at deploy time with `--var`:

| Variable | Description |
|---|---|
| `warehouse_id` | SQL Warehouse ID |
| `catalog` | Unity Catalog catalog |
| `schema` | Unity Catalog schema |
| `lakebase_instance` | Lakebase instance name |
| `pg_schema` | Postgres schema for workflow state |
| `ai_model` | Foundation Model endpoint name |
| `embedding_model` | Embedding endpoint name |

The workspace host is **not** hardcoded in the bundle — it comes from the CLI auth profile (`-p <profile>`) or the `DATABRICKS_HOST` environment variable.

#### 2. Validate and deploy

```bash
databricks bundle validate -t dev -p <profile>

databricks bundle deploy -t dev -p <profile>
# Override a variable at deploy time:
databricks bundle deploy -t dev -p <profile> --var 'warehouse_id=<id>'
```

This deploys the app as `cfo-agent-controller-dev` (illustrative example; the name is `cfo-agent-controller-${bundle.target}`).

#### 3. Post-deploy: bind the Lakebase database resource

The bundle cannot express the Lakebase `database` app-resource binding. Apply it manually after `bundle deploy`:

```bash
databricks api patch /api/2.0/apps/<app-name> -p <profile> --json '{
  "resources": [
    {"name": "sql-warehouse", "description": "SQL warehouse",
     "sql_warehouse": {"id": "<warehouse-id>", "permission": "CAN_USE"}},
    {"name": "lakebase", "description": "Lakebase",
     "database": {"database_name": "databricks_postgres",
                  "instance_name": "<lakebase-instance-name>",
                  "permission": "CAN_CONNECT_AND_CREATE"}}
  ]
}'
```

Then redeploy the app so the binding takes effect.

#### 4. Post-deploy: grant UC access to the app's service principal

```sql
GRANT USE CATALOG ON CATALOG {catalog} TO `<app-service-principal-client-id>`;
GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA {catalog}.{schema} TO `<app-service-principal-client-id>`;
```

#### 5. Provision data and infra (not covered by the bundle)

Run the data-only setup script (see below) to create the Unity Catalog schema, tables, seed data, Lakebase instance, and Vector Search index.

---

### Option C — Data-Only Setup (No App Deploy)

Use this when you only need to (re)provision the data and infrastructure layer, without deploying or redeploying the app.

```bash
python setup/setup.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   {catalog} \
  --schema    {schema} \
  --lakebase  <lakebase-instance-name>
```

**Additional options:**

| Flag | Description |
|---|---|
| `--lakebase-capacity` | Lakebase capacity tier; default `CU_1` |
| `--pg-schema` | Postgres schema name; default `rwa_recon_agentic` |
| `--ai-model` | AI model endpoint name |
| `--vs-endpoint` | Vector Search endpoint name |
| `--embedding-model` | Embedding endpoint name |
| `--force` | Delete and reload tables that already have rows |
| `--skip-vector-search` | Create tables and data only |
| `--skip-app-yaml` | Do not update the app configuration file |

This script:
1. Verifies/creates the Lakebase instance
2. Creates the Unity Catalog schema and 17 tables (DDL from the SQL table-creation script)
3. Loads seed data from the bundled JSON snapshots
4. Creates the Vector Search endpoint and DELTA_SYNC index over the resolved-break knowledge base
5. Verifies Foundation Model endpoints
6. Writes resolved configuration values into the app configuration file

> The Lakebase/Postgres workflow tables (`break_current_state`, `break_transitions`, `users`, `ai_proposals`, etc.) are **not** created here — the FastAPI backend creates and seeds them automatically on first startup.

---

## Data: Source, Generation, and Re-generation

### What data is loaded

All data is **fully synthetic**. The setup scripts load a point-in-time snapshot (~3,400 rows) from bundled JSON files into 17 Unity Catalog Delta tables:

| Group | Tables |
|---|---|
| Reference / golden config (+ immutable seed copies) | Risk weight config, FX rates, counterparty master, counterparty credit status, collateral register — each with a `_seed` copy |
| Evidence (AI investigation tools) | GL entries, payment history |
| Core position snapshots | GL positions, Risk positions |
| Reconciliation output | Reconciliation breaks (with Change Data Feed enabled), reconciliation break trend |
| AI grounding knowledge base | Resolved break knowledge base (with Change Data Feed enabled) + Vector Search DELTA_SYNC index |

The `_seed` tables are immutable reference copies of the golden config. The live config tables (FX rates, counterparty master, collateral register, risk weight config) can be updated via the app's Uploads tab to correct breaks and trigger re-detection.

### How synthetic data was generated

The frontend data module contains a deterministic pseudo-random number generator (seeded) that generates 260 synthetic banking assets across realistic counterparties, asset types, currencies, and booking entities. Six break types are then injected by mutating the Risk positions relative to the GL positions:

- **COLLATERAL_GAP** — collateral present in GL but missing in Risk
- **FX_MISMATCH** — stale or divergent FX rate in Risk vs. the golden Treasury rate
- **MISCLASSIFICATION** — wrong exposure class / risk weight in Risk vs. regulatory policy config
- **CRM_INELIGIBLE** — collateral attached in Risk but flagged ineligible in the collateral register
- **MATURITY_MISMATCH** — maturity date differs between GL and Risk
- **LEI_MAPPING_GAP** — LEI in Risk does not match the KYC counterparty master

Break IDs are deterministic: `BRK-` + first 8 hex characters of `SHA1(asset_id + '|' + break_type)`, so FSM state, AI proposals, and comments survive across detection re-runs.

The JSON snapshot files in the `setup/data/` directory are the authoritative seed dataset loaded by the setup scripts.

### How to re-snapshot data from a live workspace

If you need to refresh the seed data from a live reference workspace (read-only operation):

```bash
python setup/extract_from_live.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   {catalog} \
  --schema    {schema}
```

This reads every table from the live workspace and writes updated JSON snapshot files to `setup/data/`. Commit the regenerated files to update the reference dataset.

### How to re-run break detection

Break detection can be triggered from within the running app (Uploads tab → "Run Detection"), or via the app's `/api/detect-breaks` endpoint. Detection compares Risk positions against the golden config tables in Unity Catalog using a SQL template that produces deterministic break IDs, then upserts results into the reconciliation breaks table. Breaks that disappear on a re-run (because the underlying data was corrected) auto-resolve.

---

## Running the App

### After deployment

Open the URL printed by the deploy script. The app starts with three seeded personas:

| Persona | Role | Capabilities |
|---|---|---|
| S. Chen | Finance Analyst (`analyst`) | Triage, investigate, propose fixes (AI-assisted) |
| L. Brennan | Lead Controller (`lead`) | All actions including approve, apply, verify, close |
| T. Okonkwo | Lead Controller (`lead`) | All actions including approve, apply, verify, close |

Switch identity using the **"Acting as"** selector in the app header. Two Lead Controllers are seeded so maker-checker always has a valid approver (the approver must differ from the analyst who worked the break).

### App tabs

| Tab | Description |
|---|---|
| **Overview** | Executive summary, RWA impact charts, break trend |
| **Breaks** | Filterable break table; click a break for detail, workflow, AI investigation |
| **Counterparties** | Counterparty-level exposure and break view |
| **Capital Impact** | RWA excess and CET1 capital trapped by open breaks |
| **Uploads** | Upload corrected config/feed files (Excel); commit to golden source and re-run detection |

### Workflow (maker-checker FSM)

```
Open → Investigating → Resolution Proposed → Approved
  → (data fix)    apply-at-source → Auto-Resolved (Data Corrected)
  → (external)    hand off → Pending External Remediation → Closed
side states: On Hold · Escalated · False Positive
```

Capital is released only on a true close (verified data correction or confirmed external remediation), never at hand-off.

---

## Local Development

```bash
cd app
npm install
npm run dev        # Vite dev server on port 3000 (frontend only)
```

The backend requires Databricks credentials and the environment variables listed in the app configuration file (`UC_CATALOG`, `UC_SCHEMA`, `DATABRICKS_WAREHOUSE_ID`, `PG_INSTANCE_NAME`, `PG_SCHEMA`, `AI_MODEL`). Set these in your shell environment along with a valid Databricks auth profile before starting the backend locally:

```bash
cd app
uvicorn api:app --host 0.0.0.0 --port 8000
```

Only rebuild the frontend (`npm run build`) if you edit files under `app/src/`. Commit the regenerated `app/dist` before deploying. Pass `--build` to the deploy script to trigger a rebuild as part of deployment.

---

## Teardown

The teardown script removes everything the setup path created, in dependency-safe order, idempotently. Default is a **dry run** — it prints what it would delete and exits without making changes. Pass `--yes` to actually delete.

```bash
python setup/teardown.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   {catalog} \
  --schema    {schema} \
  --app       <app-name> \
  --lakebase  <lakebase-instance-name> \
  --yes
```

**Teardown order:** App + deployed workspace source folder → Vector Search index → Vector Search endpoint → Lakebase instance → Unity Catalog schema (`DROP SCHEMA … CASCADE`, all tables).

**What teardown deliberately does NOT remove:** the Unity Catalog catalog (a prerequisite that must pre-exist) and the shared Foundation Model endpoints (not created by this demo).

**Skip flags:** `--keep-app`, `--keep-vector-search`, `--keep-lakebase`, `--keep-schema`

Running `setup → teardown → setup` returns a clean, working state.

---

## Configuration Reference

The app reads its runtime configuration from environment variables set in the app configuration file. The setup scripts write these values automatically.

| Variable | Description |
|---|---|
| `UC_CATALOG` | Unity Catalog catalog holding reconciliation facts |
| `UC_SCHEMA` | Unity Catalog schema holding reconciliation facts |
| `DATABRICKS_WAREHOUSE_ID` | SQL Warehouse used for all UC queries |
| `PG_INSTANCE_NAME` | Lakebase instance name |
| `PG_SCHEMA` | Postgres schema for workflow state (self-created on first startup) |
| `AI_MODEL` | Foundation Model serving endpoint for agentic investigation |

---

## Security Notes

- **No secrets in the repository or configuration files.** The app authenticates as its Databricks App service principal (OAuth M2M) and generates short-lived Lakebase credentials at runtime via the Databricks SDK — nothing needs to be placed in a secret scope.
- **Data:** all facts live in Unity Catalog; mutable workflow state lives in Lakebase. All demo data is fully synthetic.
- **Model calls:** routed through Databricks Foundation Model / AI Gateway serving endpoints.
- If a static secret is ever introduced, store it in a Databricks **secret scope** and bind it via the bundle app-resource `secret` type.