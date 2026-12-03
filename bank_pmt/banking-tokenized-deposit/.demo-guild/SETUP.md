# Tokenized Deposit Control Tower (Banking Tokenized Deposits) — Setup Guide

This document is a **general, reusable** setup reference for the “Tokenized Deposit Control Tower” demo. It covers provisioning the governed **Lakehouse** data model in **Unity Catalog**, optional **Genie** configuration, optional **Lakebase** (managed Postgres) operational store, and deploying/running the **Databricks App** via a **Databricks Asset Bundle (DAB)**.

> Important constraints for this guide:
> - Use placeholders like `{catalog}.{schema}` instead of hardcoded catalog/schema/table paths.
> - Do **not** include workspace paths, local file paths, or specific endpoint/app instance names.
> - Where the repo contains hardcoded illustrative values (e.g., demo date), they are described as **examples**.

---

## 1) What this demo is (products + use cases)

### Business use case (banking payments / tokenized deposits)
A bank operates across **traditional payment rails** (e.g., SWIFT/FEDWIRE/ACH/core ledger postings) and a **tokenized deposit rail** (wallets + on-chain transfer events). Tokenization accelerates settlement, but does not solve:
- **Cross-rail intelligence** (seeing activity across both rails)
- **AML monitoring** (including cross-rail typologies)
- **Liquidity analytics** (intraday position impact by location/currency)
- **Reconciliation** (tokenized settlement vs. core posting)
- **Natural-language access** to governed metrics and facts

### Databricks products used
- **Unity Catalog**: governed storage for reference + bronze/silver/gold tables, plus semantic comments/metadata.
- **Databricks SQL (Serverless SQL Warehouse)**: query engine used by the app via the **SQL Statement Execution API**.
- **Databricks Apps**: hosts the demo UI (FastAPI backend + React frontend).
- **Mosaic AI Model Serving (Foundation Model endpoint)**: used for:
  - AML “investigation summary” generation (grounded on retrieved aggregates)
  - “Ask Genie” fallback when Genie is not configured
- **Genie** (optional): governed natural-language-to-SQL experience over a curated semantic layer.
- **Lakebase** (optional): managed Postgres used as an operational store (cases, notes, exceptions, etc.).

### What is *not* in scope
- No real blockchain integration is required; **all data is synthetic** and generated deterministically.
- No Delta Live Tables pipelines are defined in this repo.
- No custom model training is included; AML logic is deterministic rules in Python.

---

## 2) Prerequisites

### Accounts / permissions
You need a Databricks workspace where you can:
- Create and drop Unity Catalog objects (catalogs/schemas/tables/views)
- Use a SQL warehouse (serverless recommended)
- Deploy Databricks Apps via Asset Bundles
- (Optional) Create/manage Genie spaces
- (Optional) Create/manage Lakebase instances and connect to them

### Local tooling
- **Databricks CLI** (authenticated)
- **Python 3.11+**
- Python packages (at minimum): `databricks-sdk` (the setup scripts use it)
- **Node.js 18+** (only needed if you want to build the frontend locally; not required for bundle deployment)
- **psql** (Postgres client) if you enable Lakebase provisioning (the repo’s Lakebase setup expects `psql` available)

### Authentication
- Authenticate the Databricks CLI to the target workspace/profile:
  ```bash
  databricks auth login --profile <profile>
  ```
- Most scripts and the local server use the CLI profile via `DATABRICKS_CONFIG_PROFILE` (or `DATABRICKS_PROFILE`).

---

## 3) Configuration model (placeholders)

The repo is designed to be environment-driven. Use environment variables to avoid hardcoding.

### Core placeholders you will set
- `TD_CATALOG` — Unity Catalog catalog name (e.g., `{catalog}`)
- `TD_SCHEMA` — schema used by the app for analytics reads (typically `gold`)
- `DATABRICKS_WAREHOUSE_ID` — SQL warehouse id used by the app
- `SERVING_ENDPOINT` — Foundation Model serving endpoint name (for Mosaic AI calls)
- `TD_DEMO_DATE` — anchor date for deterministic “today” (example in repo: `2026-09-15`)
- (Optional) `GENIE_SPACE_ID` — Genie space id if you provision Genie
- (Optional) `LAKEBASE_INSTANCE` and Postgres connection env vars if using Lakebase

### Recommended: create a `.env` for local runs
The repo includes an `.env.example`. Copy it and fill placeholders:
```bash
cp .env.example .env
# edit .env with your values
```

---

## 4) End-to-end setup (from scratch)

### Step 4.1 — Create a Python environment
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
```

Install dependencies needed for setup scripts:
```bash
pip install databricks-sdk psycopg[binary,pool] openai pydantic fastapi uvicorn
```

> Note: the Databricks App has its own dependency list for runtime; the above is for local execution and setup convenience.

---

## 5) Provision the Lakehouse data model in Unity Catalog (synthetic data)

The repo provisions a full medallion-style model:

- **Reference**: customers, accounts, wallets, synthetic sanctions list  
- **Bronze**: raw blockchain/core/KYC/FX events  
- **Silver**: enriched token transactions + unified cross-rail payment events  
- **Gold**: curated analytics tables (transaction 360, AML alerts, liquidity positions, reconciliation status, cross-rail activity, executive metrics)  
- **Metric views**: KPI views used by Genie and executive queries

### Step 5.1 — Run the “all-in-one” setup (recommended)
This is the simplest path and is designed to be **idempotent** (safe to re-run):
```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export TD_CATALOG=<catalog>
# optional: export TD_SKIP_LAKEBASE=1
# optional: export TD_SKIP_GENIE=1

python setup/setup_all.py
```

What it does (high level):
1. Creates UC catalog + schemas + tables + metric views + governance comments
2. Generates deterministic synthetic reference + bronze data directly into UC
3. Builds silver + gold tables from bronze/reference using Python transformation logic
4. (Optional) Provisions Lakebase operational schema and seeds it
5. (Optional) Creates a Genie space from a serialized definition

### Step 5.2 — Verify the data build
```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export TD_CATALOG=<catalog>

python setup/verify.py
```

### Step 5.3 — Regenerate synthetic data (repeatable)
The synthetic data generation is deterministic (seeded). You can regenerate in two ways:

**Option A: rerun the full setup**
```bash
python setup/setup_all.py
```

**Option B: run the generation + rebuild steps explicitly**
```bash
# reference/master data
python setup/05_generate_reference_data.py

# bronze events
python setup/06_generate_transactions.py

# rebuild silver + gold from UC bronze/reference
python setup/rebuild_silver_and_gold.py
```

#### How data is sourced/generated (what’s actually happening)
- There are **no CSVs** staged locally or in object storage.
- The generators:
  - create deterministic synthetic entities and events (seeded randomness)
  - write directly to Unity Catalog tables using the Databricks SQL Statement Execution API
  - use a **TRUNCATE-then-INSERT** pattern to remain idempotent

---

## 6) Optional: Lakebase (operational store) provisioning

Lakebase is used as a low-latency operational store for items like:
- AML cases and investigator notes
- transaction exceptions
- wallet registry / payment instructions (seeded for demo workflows)

### Step 6.1 — Ensure `psql` is available
Lakebase setup requires `psql` on your PATH.

### Step 6.2 — Provision Lakebase via setup scripts
If you ran `setup/setup_all.py` without `TD_SKIP_LAKEBASE=1`, Lakebase provisioning is included.

To run Lakebase provisioning explicitly:
```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export LAKEBASE_INSTANCE=<lakebase_instance>

python setup/lakebase_setup.py
```

> If Lakebase is unreachable at runtime, the app is designed to **degrade gracefully** (it will still run, but operational panels may be limited).

---

## 7) Optional: Genie provisioning (governed NLQ)

Genie is optional. If not configured, the app’s “Ask Genie” page falls back to the Foundation Model over curated SQL evidence.

### Step 7.1 — Create the Genie space (idempotent)
```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export TD_CATALOG=<catalog>
export WAREHOUSE_ID=<warehouse_id>   # required by Genie setup

python setup/genie_setup.py
```

This creates (or reuses) a Genie space from a serialized definition that includes:
- linked gold tables + metric views + reference tables
- agent instructions
- example questions + verified SQL

Capture the returned `GENIE_SPACE_ID` and provide it to the app environment.

---

## 8) Deploy the Databricks App (DAB)

The Databricks Asset Bundle in `databricks.yml` deploys the **Databricks App** and attaches:
- a SQL warehouse (permission to use)
- a Lakebase database (permission to connect/create)
- a Foundation Model serving endpoint (permission to query)

### Step 8.1 — Configure bundle variables (recommended)
You can override bundle variables via environment variables or CLI `--var` flags (depending on your workflow). At minimum, ensure the bundle points to:
- your SQL warehouse id
- your UC catalog name
- your Lakebase instance/database (if used)
- your serving endpoint name

### Step 8.2 — Deploy
```bash
databricks bundle deploy -t dev -p <profile>
```

> Targets are defined in `databricks.yml`. Use `-t <target>` to select an environment.

### Step 8.3 — Post-deploy permissions (required)
The app runs as a service principal identity. Ensure that identity has at least **SELECT** on the demo catalog (and any required schemas/tables/views).

The repo notes this explicitly: if the app shows empty data, it is commonly due to missing UC grants.

---

## 9) Run the app

### Option A: Run as a deployed Databricks App (recommended)
After `databricks bundle deploy`, open the Databricks App from the workspace UI.

The app:
- serves a React SPA
- exposes `/api/*` endpoints via FastAPI
- queries the Lakehouse via SQL Statement Execution API
- optionally reads/writes operational state in Lakebase
- optionally routes NLQ to Genie (if configured)

### Option B: Run locally (developer workflow)
You can run the backend locally (and optionally the frontend dev server).

1) Export environment variables (example placeholders):
```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export TD_CATALOG=<catalog>
export TD_SCHEMA=gold
export DATABRICKS_WAREHOUSE_ID=<warehouse_id>
export SERVING_ENDPOINT=<serving_endpoint>
export TD_DEMO_DATE=<yyyy-mm-dd>   # illustrative example: 2026-09-15

# Optional Genie:
export GENIE_SPACE_ID=<genie_space_id>

# Optional Lakebase:
export LAKEBASE_INSTANCE=<lakebase_instance>
export PGHOST=<lakebase_host>
export PGDATABASE=<lakebase_db>
export PGPORT=5432
export PGSSLMODE=require
```

2) Start the API server:
```bash
python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

3) (Optional) Run the frontend in dev mode:
```bash
# from the frontend project directory
npm install
npm run dev
```

> The frontend dev server proxies `/api` to `http://localhost:8000`.

---

## 10) Teardown (clean removal)

### Step 10.1 — Remove the app deployment
```bash
databricks bundle destroy -t dev -p <profile>
```

### Step 10.2 — Remove UC + Lakebase + Genie resources
The teardown script is guarded; it will dry-run unless you pass `--yes`:
```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export TD_CATALOG=<catalog>
export LAKEBASE_INSTANCE=<lakebase_instance>   # if used

python setup/teardown.py --yes
```

What it removes (when present):
- Unity Catalog catalog (CASCADE)
- Lakebase instance (if created by the scripts)
- Genie space (matching the configured title)

---

## 11) Troubleshooting checklist

### App shows empty data
- Confirm the app identity has **SELECT** on `{catalog}` (and relevant schemas).
- Confirm the SQL warehouse is attached and usable by the app.

### Genie page falls back to FM
- `GENIE_SPACE_ID` is not set (or invalid), or Genie API calls fail.
- The demo is designed to run without Genie.

### Lakebase panels unavailable
- Lakebase instance not provisioned, unreachable, or permissions missing.
- The app degrades gracefully if Lakebase cannot be reached.

### Warehouse cold start / slow first load
- The app includes a warmup routine that runs a trivial query and prefetches key endpoints.
- First load may still be slower if the warehouse is cold.

---

## 12) (Optional) Run unit tests

The repo includes unit tests for AML rules, reconciliation, and liquidity logic:
```bash
python -m pytest tests/ -q
```

---

## 13) Demo data notes (synthetic + deterministic)

- All data is synthetic and generated with a fixed seed.
- The demo uses a fixed anchor date (`TD_DEMO_DATE`) so “today” is deterministic.
- The sanctions list is synthetic and explicitly **not** a real regulatory list.
- AML scoring is deterministic rules for demonstration, not a production AML model.

---

## Appendix: Minimal “happy path” command sequence

```bash
# 1) Authenticate
databricks auth login --profile <profile>

# 2) Build data + optional Lakebase + optional Genie
export DATABRICKS_CONFIG_PROFILE=<profile>
export TD_CATALOG=<catalog>
python setup/setup_all.py
python setup/verify.py

# 3) Deploy the app
databricks bundle deploy -t dev -p <profile>

# 4) (Later) Teardown
databricks bundle destroy -t dev -p <profile>
python setup/teardown.py --yes
```