# Setup Guide: LP / Investor Reporting — Buyside Office of the CFO

## Overview

This demo builds a governed, multi-agent LP investor reporting workflow on Databricks for a private-markets manager. It assembles per-LP quarterly reports following the **ILPA Reporting Template v2.0** — with side-letter term extraction via Vector Search, governed Unity Catalog metric functions, a four-agent concurrent assembly supervisor, four-eyes CFO approval, and a full chain-of-custody audit trail.

The demo is fully synthetic, seeded, and idempotent. All configuration resolves through a single Python config module; no catalog, schema, or resource name is hard-coded anywhere else. Re-pointing the demo to a new catalog/schema is a one-value change.

---

## Prerequisites

The following infrastructure must exist in the target workspace **before** running setup. This demo does not provision them — they are shared resources reused across demos.

| Prerequisite | Environment Variable | Notes |
|---|---|---|
| SQL Warehouse | `LPR_WAREHOUSE_ID` | Serverless recommended; auto-stops after ~10 min idle |
| Vector Search endpoint | `LPR_VS_ENDPOINT` | Storage-optimized endpoint |
| Lakebase instance | `LPR_LAKEBASE_INSTANCE` | Shared instance; app falls back to SQL Warehouse if not configured |
| Databricks CLI | — | Authenticated to the target workspace |

Run the prerequisite check before building:

```bash
python scripts/setup.py --check
```

This reports whether each prerequisite is present in the target workspace.

---

## Configuration

All catalog, schema, warehouse, Vector Search, and Lakebase references resolve through a single config module (`config/demo_config.py`). Resolution order: **environment variable → committed default**.

The committed defaults are the Demo Guild targets. In your own build workspace, supply real resource names via a local `.env` file (gitignored — never commit workspace-specific identifiers):

```bash
# .env (gitignored) — your build workspace's real resources
LPR_CATALOG=<your-catalog>
LPR_FUNDOPS_CATALOG=<your-catalog>
LPR_LAKEBASE_INSTANCE=<your-lakebase-instance>
LPR_VS_ENDPOINT=<your-vs-endpoint>
LPR_WAREHOUSE_ID=<your-warehouse-id>
LPR_PROFILE=<your-cli-profile>
```

Source the file before running any script:

```bash
set -a && . ./.env && set +a
```

### Key configuration variables

| Variable | Default (Guild target) | Description |
|---|---|---|
| `LPR_CATALOG` | `wam_altinv` | Unity Catalog catalog |
| `LPR_SCHEMA` | `cap_markets_lp_reporting` | UC schema for this demo |
| `LPR_FUNDOPS_CATALOG` | `wam_altinv` | Catalog for the upstream fund-ops schema |
| `LPR_FUNDOPS_SCHEMA` | `cap_markets_buy_side_fund_ops` | Upstream fund-ops schema (PRD 1) |
| `LPR_WAREHOUSE_ID` | *(build workspace value)* | SQL Warehouse ID |
| `LPR_VS_ENDPOINT` | `demo-vs-endpoint` | Vector Search endpoint name |
| `LPR_VS_INDEX` | `side_letters_idx` | Vector Search index name |
| `LPR_LAKEBASE_INSTANCE` | `demo-lakebase` | Lakebase instance name |
| `LPR_EMBED_MODEL` | `databricks-gte-large-en` | Embedding model for Vector Search |
| `LPR_APP_NAME` | `cap-markets-lp-reporting` | Databricks App name |
| `LPR_PERIOD` | `Q1 2026` | Reporting period label |
| `LPR_PERIOD_END` | `2026-03-31` | Reporting period end date |
| `LPR_HERO_FUND` | `F08` | Hero fund ID (illustrative example) |

A config-lint validation check (`I11`) enforces that no catalog, schema, or resource literal appears outside the config module. Run it at any time without a workspace connection:

```bash
python scripts/validate.py --config-lint
```

---

## Data: Sources and Generation

### Upstream foundation (fund-ops layer)

This demo consumes a fund-accounting foundation — funds, LP investors, LP commitments, daily NAV, NAV packs, and benchmarks — originally produced by the sibling `cap-markets-buy-side-fund-ops` demo (PRD 1).

**Option B (faithful local copy):** Rather than depending on a separate workspace at runtime, the upstream tables are extracted once into seed files in `data/seed/` and loaded into this demo's own schema with identical IDs and values. This means the build has no runtime dependency on another workspace.

The seed data represents a 12-fund, 10-investor, 57-account book (~$77B AUM) for a fictional manager.

To refresh the seed from the upstream workspace (only needed when the upstream demo changes):

```bash
# Requires a CLI profile with read access to the upstream workspace
# Set LPR_SRC_PROFILE and LPR_SRC_WAREHOUSE to point at the source
python scripts/extract_upstream.py
```

To load the committed seed into the target schema:

```bash
python scripts/load_upstream.py
```

### LP-reporting layer (generated)

The LP-reporting data layer is generated deterministically from the upstream foundation using a seeded random number generator. The same seed always produces byte-identical output (validated by invariant I12).

Key design constraints enforced by the generator:
- **Cash-flow reconciliation to the cent:** `Σ capital calls (≤ snapshot date) = lp_commitments.contributed_usd` and `Σ distributions (≤ snapshot date) = lp_commitments.distributed_usd` for every LP-fund account (invariants I2, I3).
- **Two-date design:** The snapshot date (2026-07-29, illustrative) is the fund-accounting contract date. The Q1 2026 investor letter reports the `≤ 2026-03-31` subset valued at quarter-end NAV — so ITD figures in the letter deliberately differ from the snapshot ratios, which is the point of governed lineage.
- **Planted story elements:** One hero LP account carries a planted fee anomaly (management fee charged at the base rate when an MFN clause entitles the LP to a lower rate — an overcharge of ~$1.56M, illustrative). One escalation LP account has genuinely ambiguous side-letter terms that cause the side-letter agent to decline and route to human review.

To generate the LP-reporting layer:

```bash
python scripts/generate_data.py
```

To check row counts without regenerating:

```bash
python scripts/generate_data.py --check
```

### Governed UC functions and semantic views

After data generation, create the Unity Catalog SQL functions and semantic views:

```bash
python scripts/apply_sql.py sql/02_uc_functions.sql
python scripts/apply_sql.py sql/03_semantic_views.sql
python scripts/apply_sql.py sql/04_vector_source.sql
```

These scripts substitute `{{SCHEMA}}` with the fully-qualified schema name from config at apply time.

**Governed metric functions created:**
- `fn_xirr` — ACT/365 bisection IRR with a horizon guard (returns NULL for sub-annual windows rather than a misleading annualized rate)
- `fn_dpi` — Distributions to Paid-In
- `fn_rvpi` — Residual Value to Paid-In
- `fn_tvpi` — Total Value to Paid-In (identity: TVPI = DPI + RVPI)
- `fn_moic` — Multiple on Invested Capital

**Semantic views created:**
- `vw_lp_capital_account` — ILPA Section 3 capital account roll + Section 9 metrics
- `vw_lp_performance` — metrics at QTD/YTD/ITD × LP/fund/GP
- `vw_lp_fee_reconciliation` — the anomaly queue (fee charged vs. side-letter entitlement)
- `vw_lp_requirements_matrix` — per-LP reporting requirements across 8 dimensions
- `vw_schedule_of_investments` — ILPA Section 4 schedule with MOIC via `fn_moic`
- `vw_lp_chain_of_custody` — full audit trail from source to signed report
- `vw_lp_expenses` — ILPA Section 7 expense detail

---

## Build from Zero: Step-by-Step

```bash
# 0. Source your build workspace environment
set -a && . ./.env && set +a

# 1. Confirm prerequisites exist in the target workspace
python scripts/setup.py --check

# 2. Create the UC schema (idempotent)
python scripts/setup.py

# 3. Load the upstream fund-ops foundation (faithful local copy)
python scripts/load_upstream.py

# 4. Generate the LP-reporting data layer (seeded, idempotent)
python scripts/generate_data.py

# 5. Create governed UC functions and semantic views
python scripts/apply_sql.py sql/02_uc_functions.sql
python scripts/apply_sql.py sql/03_semantic_views.sql
python scripts/apply_sql.py sql/04_vector_source.sql

# 6. Build the per-LP side-letter Vector Search index
#    (DELTA_SYNC, HYBRID, databricks-gte-large-en embedding model)
python scripts/build_vector_index.py

# 7. Validate the full build
python scripts/validate.py        # expect: 39 passed, 0 failed
python scripts/benchmark.py       # expect: 20/20 discovery benchmarks pass
```

---

## Databricks Asset Bundle Deploy

The `databricks.yml` bundle declares two resources:
- **UC schema** (`resources.schemas`) — the target schema for this demo
- **Databricks App** (`resources.apps`) — the FastAPI + React workflow application

### Bundle targets

| Target | Mode | Catalog |
|---|---|---|
| `dev` (default) | development | Resolved from `LPR_CATALOG` env var |
| `guild` | production | `wam_altinv` (Demo Guild sub-vertical catalog) |

### Deploy with the bundle

```bash
# Deploy to the default (dev) target
databricks bundle deploy

# Deploy to the Guild target
databricks bundle deploy -t guild

# Deploy to a specific workspace by profile
databricks bundle deploy -p <your-profile>
```

> **Note:** `databricks.yml` does not hardcode `workspace.host`. Provide it via the `DATABRICKS_HOST` environment variable or a CLI profile (`-p <profile>`).

> **Note:** The bundle's `${var.x}` templating only resolves under `databricks bundle deploy`. The app reads `config/demo_config.py` defaults at runtime; `app.yml` does not use DAB variable syntax.

---

## Build and Deploy the App

The Databricks App (`app/`) imports shared packages from the repo root (`config/`, `lib/`, `agents/`). Because a Databricks App runs from a single flat source tree, a staging step is required to vendor these shared packages alongside the app code.

### Build the frontend

The frontend uses an internal npm proxy. Do **not** pass `--registry` flags.

```bash
cd app/frontend
npm install
npm run build
cd ../..
```

### Stage and deploy

```bash
# Stage the flat tree and deploy (assumes frontend already built)
python scripts/deploy_app.py

# Build frontend, then stage and deploy
python scripts/deploy_app.py --build

# Stage only (inspect before deploying)
python scripts/deploy_app.py --stage-only
```

The deploy script:
1. Assembles a flat staging tree (`_bundle_stage/`, gitignored) containing `app.py`, `app.yml`, `requirements.txt`, `server/`, `config/`, `lib/`, `agents/`, and the built `frontend/dist/`
2. Injects any `LPR_*` environment variables from the local environment into the staged `app.yml` (not committed)
3. Imports the staged tree to the workspace
4. Runs `databricks apps deploy`

### App authentication

- **Deployed:** The app authenticates via its service principal using the Databricks SDK. No CLI is available in the app runtime.
- **Local development:** The SDK path is attempted first; the CLI is used as a fallback.

The app service principal must be granted:
- `USE CATALOG` / `USE SCHEMA` / `SELECT` / `EXECUTE` on `{catalog}.{schema}`
- `CAN_USE` on the SQL Warehouse

---

## Components Not Managed by the Asset Bundle

The following components require manual setup steps. Each is scripted and idempotent.

### Vector Search index

The Vector Search **endpoint** is a shared prerequisite (not provisioned here). The **index** over the side-letter clause chunks is created by:

```bash
python scripts/build_vector_index.py
```

This script:
- Chunks each side letter by clause (not fixed tokens), so each chunk maps to a citable clause reference
- Loads chunks into the `side_letter_chunks` Delta table (with Change Data Feed enabled for Delta Sync)
- Creates a DELTA_SYNC, HYBRID index using the configured embedding model
- Triggers an initial sync

To rebuild chunks only (without touching the index):

```bash
python scripts/build_vector_index.py --chunk-only
```

**Governance note:** Each chunk carries `account_id`. Retrieval is filtered to the requesting LP in-process, so an agent assembling one LP's report cannot retrieve another LP's side-letter terms. This is validated by check `P3-VS-INDEX`.

### Genie space

Create the Genie space manually in the workspace and point it at the governed semantic views and UC functions. The space instructions, table list, and the 20 benchmark questions are maintained in the planning artifacts. Genie answers ad-hoc questions against the same governed layer the app uses, so numbers match to the penny.

### Multi-agent supervisor (AgentBricks)

The supervisor and four specialist agents run as a Python pattern in `agents/`. Serving the supervisor as a Mosaic AI Model Serving endpoint follows the AgentBricks multi-agent pattern and is a manual step — it is not a DAB resource.

The four specialist agents are:
- **Side Letter Agent** — retrieves LP-scoped clauses via Vector Search, detects MFN variance, escalates on ambiguous terms
- **Capital Account Agent** — computes IRR/DPI/TVPI/RVPI by calling the governed `fn_*` UC functions (never recomputes)
- **Format Agent** — applies the LP's preferred template, assembles the Section 4 schedule of investments
- **Regulatory Agent** — appends required disclosures (SFDR, Form PF, AIFMD) per LP domicile

### Lakebase

The Lakebase **instance** is a shared prerequisite. The app falls back to the SQL Warehouse when Lakebase is not configured. To enable the Lakebase path, set `LPR_LAKEBASE_INSTANCE` and `LPR_LAKEBASE_HOST`.

---

## Run Locally (Development Loop)

```bash
# Backend (serves the built frontend as static files)
cd app
uvicorn app:app --reload --port 8000
# Open http://localhost:8000
```

The SDK path is attempted first; the CLI is used as a local fallback. Vector Search retrieval over-fetches and filters to the LP in-process (storage-optimized endpoints reject server-side filters), so the no-leakage guarantee holds regardless of ANN results.

---

## Validate the Build

```bash
# Full validation suite (39 checks)
python scripts/validate.py

# Subset options
python scripts/validate.py --config-lint    # config lint only (no workspace needed)
python scripts/validate.py --oracles        # metric oracle checks only (no workspace needed)
python scripts/validate.py --phase 1        # phase-1 checks only
python scripts/validate.py --list           # list all registered checks

# Discovery benchmark grading (20 questions against the live governed layer)
python scripts/benchmark.py
```

Expected results on a complete build: **39/39 checks pass**, **20/20 benchmarks pass**.

### Live smoke tests

After deploying the app, verify the key endpoints respond correctly (substitute your app host):

| Endpoint | Expected response |
|---|---|
| `GET /api/health` | Returns resolved schema name and reporting period |
| `GET /api/kpis` | Returns 57 LP accounts, 2 open exceptions, ~$1.56M fee at risk (illustrative) |
| `POST /api/assemble/{account_id}` | Runs four agents, returns timings with speedup ≥ 1.5× |

---

## Teardown

```bash
# Dry run — shows exactly what WOULD be deleted
python scripts/teardown.py

# Actually delete
python scripts/teardown.py --yes
```

Teardown removes only what this demo owns:
- The UC schema and all its tables, views, and functions (CASCADE)
- The Vector Search index inside the schema
- The Databricks App

Teardown **preserves** shared infrastructure: the SQL Warehouse, the Vector Search endpoint, and the Lakebase instance.

After teardown, rebuild from zero by re-running the build sequence above.

---

## Cost Notes

- The **SQL Warehouse** is serverless with a 10-minute auto-stop; it costs nothing while idle.
- The **storage-optimized Vector Search endpoint** bills continuously while it exists. Because it is shared infrastructure, teardown deliberately leaves it in place. If this demo is the only tenant on the endpoint, drop the endpoint separately after teardown.
- The **Databricks App** incurs no compute cost when idle (it is serverless).