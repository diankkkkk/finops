# CFO Treasury Command Center — SETUP.md

## Overview

This demo is a **Databricks Asset Bundle** deploying a **Databricks App** that presents a "day in the life of a Treasurer" for a fictional ~$70B US super-regional bank. The application is a Flask + React single-page app served from a Databricks App resource, backed by governed **Unity Catalog** tables across a bronze/silver/gold medallion, with an embedded **Genie** natural-language assistant, AI-generated alert rail, real-time FedNow/Fedwire settlement telemetry, nine-quarter CCAR capital projections, and an agentic ALCO pre-read generator.

**Databricks products used:**
- **Databricks Apps** — hosts the Flask + React application
- **Unity Catalog** — governs all treasury data across bronze, silver, and gold schemas
- **Genie (AI/BI)** — embedded natural-language assistant over treasury tables
- **Databricks Asset Bundles (DAB)** — infrastructure-as-code deployment
- **Databricks SQL (Serverless Warehouse)** — query execution for dashboard and Genie
- **Databricks Marketplace** — Federal Reserve H.15 interest rate dataset (yield curve)
- **Lakeflow / Structured Streaming** (referenced in architecture tab) — real-time ingest pattern
- **Mosaic AI** (referenced in architecture tab) — intraday forecasting pattern

---

## Prerequisites

### Local tooling

| Tool | Version | Notes |
|------|---------|-------|
| Python | ≥ 3.10 | For local dev and setup scripts |
| Node.js + npm | ≥ 18 | For building the React frontend |
| Databricks CLI | ≥ 0.220 | `databricks bundle` commands; `databricks auth login` |

Install Python dependencies:

```bash
pip install -r requirements.txt
```

### Databricks workspace requirements

- A workspace with **Unity Catalog** enabled
- A **SQL Warehouse** (serverless recommended) — note its warehouse ID
- Permissions to create catalogs, schemas, and tables in Unity Catalog
- Permissions to create and deploy **Databricks Apps**
- Permissions to create **Genie spaces**
- (Optional) **Databricks Marketplace** access to install the Federal Reserve H.15 interest rates dataset

### Authentication

Authenticate the CLI before running any bundle or setup commands:

```bash
databricks auth login --host https://{your-workspace-host} --profile {your-profile}
```

Verify:

```bash
databricks auth env --profile {your-profile}
```

---

## Repository Structure (functional summary)

```
.
├── app.py                        # Flask entrypoint; serves React UI + API routes
├── app.yaml                      # Databricks App manifest (command, env vars, resources)
├── databricks.yml                # Asset Bundle definition (app, jobs, variables)
├── requirements.txt              # Python runtime dependencies
├── backend.py                    # Abstract backend interface
├── backend_mock.py               # Mock backend (reads dashboard_sections_snapshot.json)
├── backend_real.py               # Real backend (reads Unity Catalog via SQL warehouse)
├── config.py                     # Runtime config (env vars: catalog, schema, warehouse, Genie)
├── genie_service.py              # Genie Conversation API client
├── alert_rules.py                # KPI-catalog alert rule engine
├── market_data.py                # Marketplace H.15 yield curve queries
├── ontology.py                   # Semantic ontology + Unity Catalog lineage resolver
├── dashboard_sections_snapshot.json  # Checked-in export of the governed sections table
├── genie_space_export.json       # Full Genie space definition (for create/update)
├── genie_space_config.json       # Alternate Genie space config (gold schema variant)
├── frontend/                     # React app (Vite + TypeScript + Tailwind + Recharts)
│   ├── src/                      # React components, hooks, API client
│   └── dist/                     # Built output (must exist before deploy)
├── static/                       # Pre-built frontend assets (checked in)
├── templates/                    # Jinja2 templates (dashboard.html = built React entry)
├── scripts/
│   ├── fe_build_notebook.py      # Serverless notebook: builds React on Databricks
│   ├── seed_dashboard_sections.py # Seeds governed sections table from snapshot
│   ├── seed_typed_tables.py      # Recreates Genie typed tables + story views
│   ├── seed_story_tables.py      # Date-floating history/events views
│   ├── pull_dashboard_sections.py # Exports live table back to snapshot JSON
│   └── genie_mcp_proxy.py        # MCP bridge to workspace managed Genie endpoint
├── data_model/
│   └── treasury_data_model.py    # Databricks notebook: full medallion data model
└── setup/
    ├── setup.py                  # One-command lifecycle: UC + data + Genie + (optional) deploy
    ├── teardown.py               # Full teardown (dry-run without --yes)
    ├── seed_medallion.py         # Deterministic bronze/silver subledger generation
    ├── genie_space.py            # Create/update/delete Genie space from export JSON
    ├── common.py                 # Shared config + SQL/REST executor
    └── setup_data_notebook.py    # Notebook wrapper for the bundle's demo_setup job
```

---

## Step-by-Step Setup from Scratch

### Step 1 — Clone the repository

```bash
git clone {repo-url}
cd cfo-banking-treasury
```

### Step 2 — Configure bundle variables

The bundle uses three variables with defaults. Override them for your workspace:

| Variable | Default | Description |
|----------|---------|-------------|
| `catalog` | `treasury_catalog` (illustrative) | Unity Catalog catalog to hold demo data |
| `schema` | `treasury_cc` (illustrative) | Schema for all demo tables, views, and the build volume |
| `warehouse_id` | *(empty — first available)* | SQL warehouse for seeding and Genie |

Override at deploy time with `--var` flags or environment variables:

```bash
# Via CLI flags
databricks bundle deploy -t prod -p {your-profile} \
  --var="catalog={your-catalog}" \
  --var="schema={your-schema}" \
  --var="warehouse_id={your-warehouse-id}"

# Via environment variables
export BUNDLE_VAR_CATALOG={your-catalog}
export BUNDLE_VAR_SCHEMA={your-schema}
export BUNDLE_VAR_WAREHOUSE_ID={your-warehouse-id}
```

### Step 3 — Seed all governed demo data

Run the idempotent data setup job via the bundle (executes on serverless inside the workspace):

```bash
databricks bundle deploy -t prod -p {your-profile}
databricks bundle run demo_setup -t prod -p {your-profile}
```

This runs the notebook-based setup which:
1. Creates the Unity Catalog catalog and schema if they do not exist
2. Generates deterministic bronze subledgers (deposit accounts, loans, securities, funding lines, capital structure) using a fixed random seed — every re-run produces identical rows
3. Builds silver fact tables from bronze
4. Computes gold KPI tables (regulatory metrics, loan portfolio, RWA, funding mix, NII sensitivity, deposit stability, ALCO limits, CCAR projections)
5. Materializes the `lineage_edges` table from `system.access.table_lineage`
6. Seeds the `dashboard_sections` JSON table from the checked-in snapshot
7. Creates or updates the Genie space from `genie_space_export.json`

Alternatively, run setup locally (requires authenticated CLI or SDK):

```bash
python3 setup/setup.py --profile {your-profile}

# With explicit overrides
TREASURY_CATALOG={your-catalog} TREASURY_SCHEMA={your-schema} \
DATABRICKS_WAREHOUSE_ID={your-warehouse-id} \
python3 setup/setup.py --profile {your-profile}
```

### Step 4 — Build the React frontend

The frontend must be built before deploying the app. The built output (`frontend/dist`) is what the Flask app serves.

**Option A — Build locally (requires Node.js ≥ 18):**

```bash
cd frontend
npm ci
npm run build
cd ..
```

Confirm `frontend/dist/index.html` and `frontend/dist/assets/` exist.

**Option B — Build on Databricks serverless (no local npm required):**

```bash
databricks bundle run frontend_build -t prod -p {your-profile}
```

This runs the frontend build notebook on a serverless cluster, outputs artifacts to a Unity Catalog volume, and re-stages them. Commit the result before deploying.

**Option C — Use the shell script (wraps Option A and copies to Flask static paths):**

```bash
./build_frontend.sh
```

> **Note:** The React build is also checked in to `static/assets/` and `templates/dashboard.html`, so `deploy` + `run cfo_treasury` is sufficient to stand up the demo without rebuilding locally.

### Step 5 — Deploy and start the app

```bash
# Upload source + create/update all bundle resources
databricks bundle deploy -t prod -p {your-profile}

# Deploy and start the Databricks App
databricks bundle run cfo_treasury -t prod -p {your-profile}
```

The app will be available at the URL shown in the Databricks Apps UI.

### Step 6 — Grant permissions to the app's service principal

After the app is created, its service principal needs access to the data resources. Find the service principal in **Apps → {app-name} → Configure**.

```sql
-- Unity Catalog grants (run in a SQL editor or notebook)
GRANT USE CATALOG ON CATALOG {your-catalog} TO `{app-service-principal}`;
GRANT USE SCHEMA ON SCHEMA {your-catalog}.{your-schema} TO `{app-service-principal}`;
GRANT SELECT ON SCHEMA {your-catalog}.{your-schema} TO `{app-service-principal}`;

-- If using the gold schema separately
GRANT USE SCHEMA ON SCHEMA {your-catalog}.{your-gold-schema} TO `{app-service-principal}`;
GRANT SELECT ON SCHEMA {your-catalog}.{your-gold-schema} TO `{app-service-principal}`;
```

Also grant warehouse access:
- In **SQL Warehouses → {warehouse} → Permissions**, add the service principal with **Can use**.

### Step 7 — Attach app resources (SQL warehouse + Genie space)

In the Databricks UI: **Apps → {app-name} → Configure → App resources**:

1. **Add SQL warehouse resource**
   - Type: SQL warehouse
   - Select your warehouse
   - Resource key: `sql-warehouse`
   - This injects the warehouse ID into `DATABRICKS_WAREHOUSE_ID` at runtime

2. **Add Genie space resource**
   - Type: Genie space
   - Select the treasury Genie space created in Step 3
   - Permission: **Can run**
   - Resource key: `genie-space`
   - This injects the space ID into `GENIE_SPACE_ID` at runtime and grants the service principal **Can run**

3. **Configure User Authorization scopes** (for per-user data access):
   - In Configure → User authorization → + Add scope
   - Add: `sql`
   - Add: `dashboards.genie`
   - Save and restart the app

### Step 8 — Verify the deployment

Open the app URL. You should see the React dashboard with:
- A left sidebar with six navigation sections
- The Command Center tab loaded by default with live KPI tiles, market ticker, and alert rail
- The Treasury Assistant accessible via the Genie One sidebar link or the in-app chat

---

## Data: How It Is Sourced and Generated

### Data architecture

The demo uses a three-layer medallion architecture, all within `{catalog}.{schema}`:

```
Bronze (generated subledgers)
  └─ raw_deposit_account   — ~370,000 rows, 6 segments, deterministic seed
  └─ raw_loan              — ~378,000 rows, 6 loan types
  └─ raw_security          — 350 positions, HQLA-classified
  └─ raw_funding           — 4 wholesale funding lines
  └─ raw_capital_structure — 1 row (CET1, AT1, Tier 2, Fed balance, cash)

Silver (cleansed facts)
  └─ fact_deposit          — account-level deposit facts
  └─ fact_loan             — loan-level facts
  └─ fact_security         — securities with HQLA haircut factors

Gold (computed KPIs — Genie-facing)
  └─ reg_capital_metrics   — headline snapshot: LCR, NSFR, CET1, NIM, NII, etc.
  └─ loan_portfolio        — grouped by loan type with yield and risk weight
  └─ rwa_by_type           — credit / market / operational RWA
  └─ funding_mix           — core deposits + wholesale lines with rates
  └─ nii_sensitivity       — 12M NII change under parallel rate shocks
  └─ deposit_stability     — insured/uninsured/operational/core mix
  └─ ccar_projection       — 9-quarter CET1 by supervisory scenario
  └─ alco_limits           — limit utilization with RAG status and owner
  └─ lineage_edges         — materialized UC lineage snapshot

Serving
  └─ dashboard_sections    — one JSON row per tab section (the app reads this)
```

Additionally, the Genie space is configured with a richer set of tables including:
- `alco_decisions` — governance decision log
- `deposit_balances_daily` — 90-day daily deposit history
- `liquidity_metrics_daily` — 90-day LCR/NSFR/HQLA history
- `fed_settlement_events` — real-time settlement event stream
- `deposit_relationship_flows` — 8-week net flows per top-20 depositor
- `hedge_positions` — interest-rate hedge book
- `top_depositors` — top-20 institutional relationships with pricing

### Synthetic data generation approach

All data is **deterministically generated** using a fixed random seed (`SEED = 42`). The generation uses Spark SQL `hash()` and `pmod()` functions to produce pseudo-random values — every re-run of the setup produces identical rows. No external data sources are required for the core treasury tables.

Key calibration targets for the ~$70B bank:
- Total deposits: ~$62.5B across 6 segments
- Loan book: ~$49B across 6 loan types
- HQLA: ~$13.8B (78% Level 1, 17% Level 2A, 5% Level 2B)
- CET1: ~13.9% (well above the 7.0% regulatory floor)
- LCR: ~130.9% (above the 100% floor)
- Uninsured deposits: ~40.6% (at/above the 40% policy ceiling — the key watch item)

### Regenerating synthetic data

To regenerate all data from scratch (idempotent — safe to re-run):

```bash
# Via bundle job (recommended — runs on serverless)
databricks bundle run demo_setup -t prod -p {your-profile}

# Via local script
python3 setup/setup.py --profile {your-profile}

# Sandbox copy (does not touch the live demo schema)
TREASURY_SCHEMA={your-schema}-ci python3 setup/setup.py --profile {your-profile}
```

### Refreshing the dashboard sections snapshot

The `dashboard_sections` table is the single source of truth for every number the app displays. The checked-in `dashboard_sections_snapshot.json` keeps mock mode, seed scripts, and the live app telling the same story.

After editing the live table, refresh the snapshot:

```bash
# Pull live table → snapshot file
python3 scripts/pull_dashboard_sections.py

# Push snapshot file → live table (re-seed)
python3 scripts/seed_dashboard_sections.py
```

### Marketplace data (yield curve)

The market rates tile queries the **Federal Reserve H.15 Selected Interest Rates** dataset from Databricks Marketplace. Install it in your workspace from the Marketplace catalog browser. The module that queries it falls back to mock data automatically if the Marketplace dataset is not installed or the warehouse cannot reach it — the rest of the demo is unaffected.

---

## Running the App

### Run locally (mock data — no Databricks required)

```bash
# Install dependencies
pip install -r requirements.txt

# Build the frontend (required once)
cd frontend && npm ci && npm run build && cd ..

# Start with mock backend
USE_MOCK_BACKEND=true python app.py
```

Open http://localhost:8080. The mock backend reads `dashboard_sections_snapshot.json` — no warehouse or Genie space needed.

### Run locally (real Databricks data)

```bash
export USE_MOCK_BACKEND=false
export DATABRICKS_WAREHOUSE_ID={your-warehouse-id}
export DATABRICKS_CATALOG={your-catalog}
export DATABRICKS_SCHEMA_CC={your-schema}
export GENIE_SPACE_ID={your-genie-space-id}
# Authenticate via CLI profile or DATABRICKS_HOST + DATABRICKS_TOKEN
python app.py
```

### Run on Databricks (via Asset Bundle)

```bash
# Full deploy + start
databricks bundle deploy -t prod -p {your-profile}
databricks bundle run cfo_treasury -t prod -p {your-profile}
```

### Development target (isolated copy)

The `dev` target (default) deploys a prefixed copy (`dev-{username}-cfo-treasury`) for iteration without affecting the production app:

```bash
databricks bundle deploy -t dev -p {your-profile}
databricks bundle run cfo_treasury -t dev -p {your-profile}
```

---

## Teardown

Remove all resources created by setup (dry-run without `--yes`):

```bash
# Preview what will be removed
python3 setup/teardown.py --profile {your-profile}

# Execute teardown
python3 setup/teardown.py --profile {your-profile} --yes

# Teardown sandbox copy only (keep app)
TREASURY_SCHEMA={your-schema}-ci python3 setup/teardown.py --profile {your-profile} --keep-app --yes
```

The teardown script removes: bundle resources, the app and jobs by name, the Genie space, and then `DROP SCHEMA … CASCADE` on the target schema.

---

## Adopting an Existing App (one-time)

If a version of this app was deployed before the bundle existed, bind it instead of creating a duplicate:

```bash
databricks bundle deployment bind cfo_treasury {existing-app-name} -t prod -p {your-profile}
```

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| App crashes on start | Missing Python source files in deploy path | Ensure all `.py` files are synced; check `.syncignore` |
| `USE_MOCK_BACKEND=false` but shows mock data | `backend_real.py` import failed | Check app logs for the Python traceback |
| Treasury Assistant returns 403 / Invalid scope | User token missing `dashboards.genie` scope | Add `sql` and `dashboards.genie` in Configure → User authorization → + Add scope; restart app |
| "Tables missing" in Genie | Service principal lacks SELECT on gold tables | Grant `USE CATALOG`, `USE SCHEMA`, `SELECT` to the app's service principal |
| `MessageStatus.FAILED` from Genie | Warehouse paused or permission issue | Start the warehouse; verify service principal has `Can use` |
| React UI not loading (sees legacy dark dashboard) | `frontend/dist` not present | Run `cd frontend && npm ci && npm run build` then redeploy |
| `dashboard_sections_snapshot.json` missing or invalid | Snapshot not committed or corrupted | Run `python3 scripts/pull_dashboard_sections.py` to regenerate |