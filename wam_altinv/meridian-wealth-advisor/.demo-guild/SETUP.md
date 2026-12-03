# Meridian Wealth Advisor Intelligence (Meridian Partners) — Setup

This guide documents how to stand up the **Meridian Wealth Advisor Intelligence** demo from scratch as a **Databricks App** using **Databricks Asset Bundles (DAB)** and the repo’s automation scripts. It is written as a **general, reusable reference** for the FINS Demo Guild.

All households, beneficiaries, trusts, documents, and figures in this demo are **synthetic** and fabricated for illustration.

---

## What you are deploying (Databricks products + use cases)

### Primary Databricks products used
- **Databricks Apps (AppKit)**: hosts the full-stack React + Node/Express application.
- **Unity Catalog**: governs structured tables and unstructured documents (via Volumes).
- **Databricks SQL Warehouse**: executes all parameterized analytics queries used by the UI.
- **AI/BI Genie**: embedded natural-language querying over the governed dataset.
- **Mosaic AI Model Serving**: powers the “agentic” chat and outreach drafting routes.
- **Mosaic AI Vector Search + Knowledge Assistant**: retrieval over uploaded documents (provisioned by scripts).
- **Lakebase (Postgres)**: operational persistence for app CRUD/audit-style interactions (provisioned/restored by scripts).
- **Databricks Asset Bundles (DAB)**: deploys the app and associated resources via `databricks bundle ...`.

### Demo use cases represented in the app
- **Wealth advisor 360° household view** (KPIs, relationship insights, opportunities)
- **Trust & estate complexity** (beneficiary map, trust inventory, workflow)
- **Clause-level document intelligence** (citations back to source documents)
- **Leadership oversight** (aggregated KPIs and drill-ins)
- **Natural-language analytics** (Genie embedded in-app)
- **Agentic workflows** (outreach drafting + assistant chat)

> Note: The repo provisions AI resources via scripts, but the exact internal configuration of those AI assets is not fully described in the repo docs beyond “provisioned automatically.” This guide sticks to what is present.

---

## Prerequisites

### Local tooling
- **Node.js v22+** and **npm**
- **Databricks CLI** with `databricks bundle` support

### Databricks workspace capabilities
You need a workspace that supports:
- **Databricks Apps**
- **Unity Catalog**
- **A SQL Warehouse** you can use for query execution
- **Model Serving**
- **Vector Search**
- **Lakebase (Postgres)** (optional but expected by the full demo)

### Permissions
At minimum, the deploying identity should be able to:
- Deploy a Databricks App via DAB
- Create/modify UC schemas and tables in your chosen `{catalog}.{schema}`
- Write to a UC **Volume** used for documents
- Use the target SQL Warehouse
- Provision or bind to Model Serving / Vector Search / Genie / Lakebase resources (depending on how you run the scripts)

---

## Repo configuration model (what you must provide)

This repo is designed so that **workspace-specific values are not hardcoded**. You provide them via:
- A **Databricks CLI profile** (recommended), and
- A **deploy config file** (cloud-neutral key/value file), and
- DAB **variables** (either in `databricks.yml` targets, via `--var`, or via `DATABRICKS_BUNDLE_VAR_*` env vars)

### Key DAB variables (from `databricks.yml`)
You will need values for:
- `app_name` (must be unique per instance)
- `catalog` and `schema` (demo data location; use `{catalog}.{schema}`)
- `sql_warehouse_id`
- A UC **Volume** securable for documents (bound to the app as a “files” resource)
- `genie_space_id` / `genie_space_name`
- `serving_endpoint_name` (supervisor/agent endpoint)
- `outreach_model_endpoint_name` (defaults to a workspace-hosted foundation model endpoint if available)
- `postgres_branch` and `postgres_database` (Lakebase resource names)

> The repo includes multiple example deploy config files for different clouds. Use them as templates, but do not rely on their placeholder IDs.

---

## Step-by-step setup (from scratch)

### 1) Clone and install dependencies

```bash
git clone <repo-url>
cd <repo-root>
npm install
```

What happens during install:
- `npm install` triggers AppKit type generation (`appkit generate-types`) based on the SQL query registry.

---

### 2) Authenticate to Databricks (CLI)

Authenticate using OAuth (recommended):

```bash
databricks auth login --host https://<your-workspace-host> --profile <profile-name>
databricks current-user me --profile <profile-name>
```

You can also set `DATABRICKS_HOST` in your environment, but the repo’s deployment flow is designed around CLI profiles + config.

---

### 3) Create a deploy configuration file

Copy the example and fill in values for your target workspace/cloud:

```bash
cp deploy.config.example deploy.config.<target>
```

Populate (at minimum) the fields referenced by the deployment runbook:
- `DATABRICKS_HOST`
- `DATABRICKS_PROFILE`
- `CLOUD` (e.g., `aws|azure|gcp` — used by the scripts)
- `SQL_WAREHOUSE_ID`
- `CATALOG` and `SCHEMA` (your `{catalog}.{schema}` destination)
- UC Volume identifiers / Lakebase identifiers / Genie identifiers as required by your target

The repo provides a helper that prints profile setup instructions:

```bash
bash scripts/deploy.sh --config deploy.config.<target> --setup-profile
```

This prints guidance and exits without deploying.

---

### 4) Decide how you will source the demo data

This repo supports two practical data paths:

#### Option A (recommended for portability): Deploy from the committed snapshot
A “captured-live” snapshot exists under the repo’s snapshot directory and includes:
- Delta table DDL
- Table rows as Parquet
- Document files for the UC Volume
- A Lakebase dump

This is the **canonical replication source** for cross-cloud deployment per the repo docs.

You do **not** need to regenerate anything to use this path.

#### Option B (from-scratch authoring): Build tables via the idempotent setup SQL
The repo includes an idempotent multi-statement SQL setup that:
- Creates the configured schema (if needed)
- Rebuilds app-facing tables with **synthetic** data (`CREATE OR REPLACE` pattern)

This is invoked via the deploy script using `--data-source setup-sql`.

> The repo also contains Python generators for documents and synthetic families. They exist, but the repo docs do not provide a single “one command” supported workflow that wires those generators into the full deployment automatically. Use them only if you are intentionally modifying the authored dataset.

---

### 5) Deploy everything (app + data + documents + AI layer)

Run the orchestrated deployment:

```bash
bash scripts/deploy.sh --config deploy.config.<target>
```

Per the repo’s deployment runbook, the script performs ordered, idempotent steps including:
- Preflight validation
- UC catalog/schema/volume creation
- Data load (snapshot replay by default; or setup SQL if configured)
- Document upload to the UC Volume
- Grants for the app identity
- DAB deploy + start of the Databricks App
- Provisioning of Vector Search + Knowledge Assistant
- Lakebase restore
- Genie provisioning/binding
- Model Serving endpoint provisioning/binding
- Verification against the snapshot manifest

#### Running only the DAB deployment commands (manual DAB flow)
If you want to run DAB directly (without the full orchestrator), the repo supports:

```bash
databricks bundle validate -t <target> -p <profile-name>
databricks bundle deploy   -t <target> -p <profile-name>
databricks bundle run app  -t <target> -p <profile-name>
```

You must ensure all required bundle variables are set (via `databricks.yml`, `--var`, or `DATABRICKS_BUNDLE_VAR_*`).

> The full demo experience typically requires the script-driven provisioning steps as well; DAB alone deploys the app and binds declared resources, but does not by itself guarantee the data snapshot replay, document upload, or AI resource provisioning unless those are separately executed.

---

## Data and document sourcing details

### Structured data (tables)
The UI reads from precomputed “gold-style” application tables queried via SQL files under the repo’s query configuration directory. The app calls these queries through the AppKit Analytics plugin against your SQL Warehouse.

You can populate these tables via:
- **Snapshot replay** (DDL + Parquet reload), or
- **Idempotent setup SQL** (synthetic data generation in SQL)

### Unstructured documents (files)
The repo includes synthetic documents under a local data directory (SEC filings, transcripts, advisor notes, trust/estate docs). During deployment, documents are uploaded into a **Unity Catalog Volume** and served to the app via the AppKit Files plugin (inline PDF viewing is supported in the UI).

### Synthetic data regeneration (what is present vs not)
The repo includes generators that, by function:
- Generate synthetic documents
- Generate new synthetic families/households
- Render PDFs (fallback renderer)
- Upload documents to the UC Volume
- Materialize schema tokens / run setup SQL

However:
- The repo docs do not describe a single canonical “regenerate everything from generators” workflow as the default path.
- The supported, documented “from scratch” path is the **setup SQL** route, and the supported “replicate anywhere” path is the **snapshot replay** route.

If you choose to regenerate synthetic content, treat it as a customization exercise and validate the app end-to-end afterward.

---

## Run the app

### A) Run as a deployed Databricks App (recommended)
After `scripts/deploy.sh` completes, it prints the Databricks App URL. Open it in a browser.

### B) Local development mode (optional)
1) Create a `.env` file:

```bash
cp .env.example .env
```

2) Fill in required runtime values (warehouse id, volume path, Genie space id, Lakebase endpoint, serving endpoint names, etc.).  
3) Start the dev server:

```bash
npm run dev
```

> Local dev still requires connectivity to Databricks resources (SQL Warehouse, Volume, Genie, Serving, Lakebase) because the app uses AppKit plugins and backend routes that call those services.

---

## Verification checklist (post-deploy)

Use the repo’s acceptance guidance (summarized):
- App loads and navigation works across roles/personas
- Household pages render (KPIs, insights, trust & estate, clause intelligence)
- Inline document viewing works (served from UC Volume)
- Agent orchestration page renders and outreach draft appears (may be cached/fallback)
- Genie page loads (if Genie is provisioned and bound)
- Assistant chat responds (if Model Serving endpoint is provisioned and bound)

You can also re-run the deploy script’s verification step:

```bash
bash scripts/deploy.sh --config deploy.config.<target> --only verify
```

---

## Teardown (clean removal)

Default teardown removes the configured schema (and optionally heavier resources depending on flags):

```bash
bash scripts/teardown.sh --config deploy.config.<target>
```

For a full cleanup (illustrative example; use the flags supported by the repo’s teardown script/runbook):

```bash
bash scripts/teardown.sh --config deploy.config.<target> --drop-ai --drop-lakebase --destroy-app
```

> Teardown is designed to be idempotent (`IF EXISTS`-safe). The shared catalog may be left intact depending on the teardown mode.

---

## Common deployment patterns

### Deploy only the data layer (no app / no AI)
Useful for validating tables and queries first:

```bash
bash scripts/deploy.sh --config deploy.config.<target> --only data
bash scripts/deploy.sh --config deploy.config.<target> --only docs
```

### Deploy only the app (after data exists)
```bash
bash scripts/deploy.sh --config deploy.config.<target> --only app
```

### Skip AI provisioning (bring up UI without agentic features)
```bash
bash scripts/deploy.sh --config deploy.config.<target> --skip vska --skip genie --skip mas
```

(Exact step names and behavior are defined by the repo’s deploy script.)

---

## Notes / constraints (explicitly not enforced by the app)
- Persona switching in the UI is a **demo affordance** and is **not** a security boundary. Governance/RBAC is described verbally in the narrative; the app itself uses role-aware navigation and route guards, but not full row-level enforcement in the UI state.

---

## Placeholders you will need to substitute

Use placeholders rather than hardcoding:
- `{catalog}.{schema}` for the UC destination
- `<profile-name>` for Databricks CLI profile
- `<target>` for DAB target (e.g., `dev|prod|aws|gcp` as defined in the bundle)
- `<your-workspace-host>` for workspace URL
- `<sql-warehouse-id>` for the SQL Warehouse backing analytics queries

Where a concrete value is unavoidable, treat it as an **illustrative example only**.