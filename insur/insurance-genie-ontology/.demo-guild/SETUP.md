# SETUP.md — Insurance Genie Ontology Demo

## Overview

This demo proves that the **Databricks Genie Ontology** — the governed semantic layer in Unity Catalog — is what turns natural-language data access from a party trick into something a regulated P&C insurer can actually trust.

The entire demo turns on one question:

> **"What was our loss ratio for Commercial General Liability, accident year 2025?"**

That question has at least six defensible answers from the same rows, depending on actuarial choices (paid vs. incurred vs. ultimate losses, gross vs. net of reinsurance, accident-year vs. calendar-year, etc.). A raw AI agent picks one confidently without disclosing which. The Genie Ontology — metric views, domains, Pages, certification — is what makes the correct answer reachable, explainable, and citable.

The demo is built on **~120K synthetic P&C policy terms** across Personal Auto, Homeowners, Farm & Ag, and Commercial Lines (2022–2026). All data is illustrative and synthetic; nothing here is actuarial work product.

---

## Databricks Products Used

| Product | Role in Demo |
|---|---|
| **Unity Catalog** | Governs all tables, metric views, tags, certification/deprecation, column masks, and row filters |
| **Genie Ontology** (metric views, domains, Pages, certification) | The semantic layer the demo proves out — 20 components exercised end-to-end |
| **Genie Agents** | Five curated natural-language interfaces (Underwriting, Claims, Actuarial, Catastrophe Response, plus an ungoverned control) |
| **Genie One** | Single plain-English entry point; cites governed Pages in answers |
| **AI/BI Dashboards** | Executive Loss Ratio & Reserve Health dashboard reading the same metric views the agents use |
| **Databricks Apps** | Hosts the FastAPI + React demo application |
| **Delta Lake** | Storage for all bronze/silver/gold tables and the A/B cache |
| **SQL Warehouses (Serverless)** | Executes all queries via the SQL Statement Execution API |
| **Unity Catalog Discover / Domains** | Live domain tree browsed in the app |

---

## Prerequisites

### Workspace & Account

- Databricks CLI authenticated to the target workspace (`databricks configure --profile <profile>`)
- A **provisioned Unity Catalog schema** (`{catalog}.{schema}`) in which you have `CREATE TABLE`, `CREATE VIEW`, `CREATE FUNCTION`, and `CREATE VOLUME` privileges — the demo writes into this schema but never creates or drops it
- A **Serverless SQL warehouse** (PRO channel, `DBSQL 2026.36` or later, which provides metric-view semantic metadata ≥ version 17.3)
- A **Databricks App** already provisioned for this workspace (the bundle adopts it; see [Bind the App](#bind-the-app))
- The **shared parent domain** (e.g. `Acme Mutual`) must already exist at the account level before notebook 05 runs — it is read-only to this demo (see ADR-0008)
- Account groups `acme_pc_claims_pii_readers` and `acme_pc_all_states` must exist for the masking/row-filter demo

### Preview Features (Account/Workspace Admin — No API)

These **must be enabled before running the build**:

| Feature | Level |
|---|---|
| Domains and Discover Page | Account |
| Discover Page | Workspace |
| Pages (Beta) | Account console → Previews |

### Local Tooling

- Databricks CLI v1.17+ (`databricks --version`)
- Python 3.10+
- Node.js 18+ and npm (for the React frontend)
- `git clone` of this repository

### Domain Quota

Domains are an **account-level resource with a hard combined cap of 1,000** (subdomains count against the same cap). Before running notebook 05, verify available slots:

```bash
python3 scripts/domain_quota_report.py --profile <profile>
```

If the account is at the cap, free at least **4 slots** (a human decision — never delete another team's domain without checking) before proceeding.

---

## Step-by-Step Setup

### 1. Local Pre-flight

Run the actuarial assumption checker locally (sub-second, no cluster required). This catches assumption-table bugs before they cost a cluster run:

```bash
python3 scripts/check_assumptions.py
```

### 2. Resolve the Warehouse ID

The warehouse ID is not stored in the bundle; resolve it at deploy time:

```bash
export BUNDLE_VAR_warehouse_id=$(scripts/resolve_warehouse.sh --profile <profile>)
```

Or set it explicitly:

```bash
export BUNDLE_VAR_warehouse_id=<warehouse-id>
```

### 3. Configure Bundle Variables

The bundle's `dev` target carries default values for `catalog`, `schema`, and `app_name`. For a different workspace, either add a new target to `databricks.yml` or override variables at the command line:

```bash
# Override for a different workspace
export BUNDLE_VAR_catalog=<catalog>
export BUNDLE_VAR_schema=<schema>
export BUNDLE_VAR_app_name=<app-name>
```

Key bundle variables:

| Variable | Description | Default |
|---|---|---|
| `catalog` | Unity Catalog catalog holding the provisioned schema | *(required)* |
| `schema` | Provisioned schema for all demo objects | *(required)* |
| `warehouse_id` | SQL warehouse for the dashboard, agents, and app | *(required)* |
| `raw_prefix` | Table-name prefix for the ungoverned twin tables | `raw_` |
| `volume_name` | Volume for Pages bulk-import source material | `ontology_sources` |
| `app_name` | Databricks App name (lowercase, hyphens, ≤26 chars) | `insurance-genie-ontology` |
| `data_seed` | Fixed seed for deterministic data generation | `20260922` |

### 4. Bind the App

Do this **once** so the bundle manages the app and `bundle destroy` removes it:

```bash
databricks bundle deployment bind genie_ontology_app <existing-app-name> \
  -t dev --profile <profile>
```

> If the CLI rejects `bind` for an app, use the generate approach instead:
> ```bash
> databricks bundle generate app \
>   --existing-app-name <existing-app-name> \
>   --key genie_ontology_app
> ```

### 5. Build the Frontend

The built React bundle is gitignored but must be present for the app to deploy. Build it once before deploying:

```bash
cd app/frontend && npm install && npm run build && cd ../..
```

The bundle's `sync.include` ships `app/frontend/dist/**` explicitly so the built assets are uploaded even though they are gitignored.

### 6. Deploy the Bundle

```bash
databricks bundle deploy -t dev --profile <profile>
```

This deploys:
- The build job (`build_pc_genie_ontology`) — notebooks 01–08 in dependency order
- The AI/BI dashboard (`loss_ratio_reserve_health`)
- The Databricks App (`genie_ontology_app`)

### 7. Run the Build Job

```bash
databricks bundle run build_pc_genie_ontology -t dev --profile <profile>
```

The job runs notebooks in this dependency order:

| # | Notebook function | Produces | Gate |
|---|---|---|---|
| 01 | Synthetic bronze generator | Policies, claims, transactions across 4 LOBs | — |
| 02 | Silver/gold pipeline | Exposure (pro-rated), gold facts, triangles, comments, PK/FK | — |
| 03 | Validation report | 33 actuarial plausibility checks | **BLOCKS if data is implausible** |
| 04 | Metric views | 5 metric views, 110 synonyms, 6 named loss-ratio bases | — |
| 05 | Domains, tags, certification, ABAC | Subdomains, governed tags, column masks, row filters | Needs 4 free domain slots |
| 06 | Pages glossary staging | `ontology_pages` table + Volume files for bulk import | Pages import is manual (see below) |
| 07 | Genie Agents | 5 agents, 30-question eval benchmark, agent registry table | — |
| 08 | Ungoverned baseline | `raw_`-prefixed twin tables, legacy view | — |

Notebooks 04 and 08 run in parallel after the validation gate (03). Notebook 07 depends on both 05 and 08.

---

## Manual Steps (No API Exists)

Two steps cannot be automated and must be performed by a person.

### Pages Bulk Import (~1 hour, once)

Pages have no programmatic create API (verified against REST, CLI, and Python SDK — see ADR-0003). Notebook 06 stages everything; the import itself is UI-driven:

1. In the Databricks workspace, navigate to **Discover → Pages → Create page → Genie Code pane → Bulk import pages**
2. Attach the consolidated glossary document from the Volume at `{catalog}.{schema}.ontology_sources` (path: `pages/glossary_all.md`)
3. Review the proposed Pages, resolve any flags, create as drafts
4. **Publish all Pages** — this is critical: published Pages are available in all Genie One conversations; draft Pages are only visible to the Page owner. An unpublished Page will not cite for anyone else presenting the demo
5. After publishing, run the URL-capture script to write live Page URLs back into the `ontology_pages` table:
   ```bash
   python3 scripts/capture_page_urls.py --profile <profile>
   ```

> **Budget ~1 hour** for the import and review. Per-term fallback files are also staged in the Volume if the consolidated import mangles any term.

### Genie Agent Eval Benchmarks (Optional)

The 30 benchmark questions are stored in the `ontology_eval_benchmark` table. Add them per-agent in the Benchmarks tab of each Genie Agent in the workspace UI, then trigger eval runs. This step is optional but recommended for the "Ontology Health" scorecard tab.

---

## Set the Dashboard ID

After the bundle deploys the dashboard, retrieve its ID and set it in `app/app.yaml`:

```bash
databricks dashboards list --profile <profile>
# Find the "Acme Mutual P&C — Loss Ratio & Reserve Health" dashboard and copy its ID
```

Edit `app/app.yaml` and set:
```yaml
env:
  - name: DASHBOARD_ID
    value: "<dashboard-id>"
```

Then redeploy the app:
```bash
databricks bundle deploy -t dev --profile <profile>
```

---

## Data: How It Is Sourced and Generated

### Approach

All data is **deterministic synthetic data** — no real Acme Mutual data, no PII, no real policy or claim identifiers. The fixed seed (default `20260922`) guarantees identical results across runs.

**Key design principle:** Losses are generated from **frequency × severity × development first principles**, never back-solved from a target loss ratio. Loss ratios are an emergent property of the generated claims. This is what makes the data actuarially credible — back-solving produces internally inconsistent triangles that an actuary spots immediately.

### What Is Generated

- **~120K synthetic policy terms** across Personal Auto, Homeowners, Farm & Ag, and Commercial Lines (2022–2026)
- **Four lines of business** with genuinely different payout patterns:
  - Short-tail (Auto physical damage): ~99% paid at 12 months
  - Long-tail (Commercial General Liability): ~20% paid at 12 months — this is what makes the central demo question unanswerable without an ontology
- **Named catastrophe events** (fictional, e.g. *Storm Corwin* — a Q2 2025 hailstorm in OH/TX)
- **Five planted insights** discoverable through the ontology and invisible without it (cat distortion, long-tail trap, reserve strengthening, gross/net inversion, mix-shift masking)

### Determinism

All randomness is derived from `xxhash64(stable_key, salt)` mapped to `[0,1)` — partition-independent and fully reproducible regardless of cluster size or execution order. Changing the `data_seed` bundle variable produces a different but equally valid synthetic book.

### Regenerating Data

To regenerate from scratch with the same seed:

```bash
databricks bundle run build_pc_genie_ontology -t dev --profile <profile>
```

To regenerate with a different seed:

```bash
databricks bundle run build_pc_genie_ontology -t dev --profile <profile> \
  --python-params '{"data_seed": "20261001"}'
```

Or set the bundle variable:
```bash
databricks bundle run build_pc_genie_ontology -t dev --profile <profile> \
  --var data_seed=20261001
```

### Actuarial Assumptions

All frequency, severity, development patterns, and large-loss thresholds are written to `ref_*` parameter tables in `{catalog}.{schema}` by notebook 01. The app reads these same tables, so there is exactly one source of truth for every assumption.

---

## Running the App

### Locally (Development)

```bash
cd app
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..

DATABRICKS_CONFIG_PROFILE=<profile> \
DATABRICKS_HOST=https://<workspace-host> \
DEMO_CATALOG=<catalog> \
DEMO_SCHEMA=<schema> \
WAREHOUSE_ID=<warehouse-id> \
  .venv/bin/python -m uvicorn app:app --port 8777
```

Navigate to `http://127.0.0.1:8777`. The app drives live workspace data via your CLI profile.

### On Databricks Apps (Production)

The app is a bundle resource. After setting `DASHBOARD_ID` in `app/app.yaml` and rebuilding the frontend:

```bash
cd app/frontend && npm install && npm run build && cd ../..
databricks bundle deploy -t dev --profile <profile>
```

Retrieve the app URL:
```bash
databricks apps get <app-name> --profile <profile>
```

### App Architecture

The app calls Databricks **as the signed-in viewer** (forwarded OAuth token via `X-Forwarded-Access-Token`), not as the app's service principal. This is required for three reasons:
1. The ABAC demo is only real if row filters and column masks apply to the person on screen
2. Genie usage by users is free; service principal usage is billed
3. An app querying as a service principal shows every viewer identical data — the failure the demo argues against

A service-principal fallback is present for cases where the viewer token lacks the required OAuth scope, so data always renders. The Trust & ABAC tab notes when this fallback is active.

---

## Pre-flight Checklist (Before a Live Demo)

Run these within the hour before presenting:

1. **Warm the warehouse** — it auto-stops:
   ```bash
   curl https://<app-url>/api/health
   # Expect: {"warehouse_responding": true, ...}
   ```

2. **Warm the app caches** — pre-computes all surfaces (~8s cold):
   ```bash
   curl -X POST https://<app-url>/api/warmup
   ```

3. **Confirm the central answer**:
   ```bash
   python3 scripts/ab_test.py --profile <profile>
   ```
   The governed agent must answer on an ultimate basis and cite the Loss Ratio Page. The ungoverned agent should return a materially lower number.

4. **Confirm Pages are published**: Discover → Pages → filter State = Published → expect 27 Pages

5. **Confirm preview features are on** (Domains and Discover Page, Pages Beta)

---

## Teardown

```bash
# Dry run — prints what would be deleted
export DEMO_CATALOG=<catalog>
export DEMO_SCHEMA=<schema>
scripts/teardown.sh

# Apply — removes only artifacts this demo created
scripts/teardown.sh --apply

# Remove the bundle-managed resources (job, dashboard, app)
databricks bundle destroy -t dev --profile <profile>
```

> The teardown script removes only objects this demo created. It never touches the shared parent domain, the schema itself, or any object belonging to another demo.

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| A surface shows an error card but the rest works | One API or query failed | Intended behavior (graceful degradation); retry the card |
| Scorecard shows a component as "not countable" | Genie One, lineage, verified answers, and the dashboard are not countable from system tables | Expected — shown as unknown, not asserted |
| Genie A/B governed side omits the basis or citation | Loss Ratio Page unpublished, or agent instruction lost | Re-publish the Loss Ratio Page; re-run the Genie Agents notebook |
| `tag-policies` returns 404 or FEATURE_DISABLED | Using the deprecated 2.0 API path | The correct path is `/api/2.1/tag-policies` |
| App shows identical data for all viewers | App is querying as the service principal | Verify `X-Forwarded-Access-Token` is being forwarded; check app auth configuration |
| Notebook 05 fails with `RESOURCE_EXHAUSTED` or HTTP 500 | Account is at the 1,000-domain cap (500 and 429 are returned interchangeably at the cap) | Run `scripts/domain_quota_report.py`, free 4 slots, re-run notebook 05 |
| `databricks sync` silently skips the built frontend | Root `.gitignore` excludes `dist/` | The bundle's `sync.include` overrides this; if deploying manually, use `workspace import-dir` |
| Metric view YAML not returned by `SHOW CREATE TABLE` | Warehouse version below 17.3 | Confirm the warehouse is on DBSQL `2026.36` or later (Current channel) |

---

## What Is Not Automated

The following components are created by the build job or require a person, and are **not** declared as bundle resources:

| Component | Created by | Why not a bundle resource |
|---|---|---|
| Genie Agents (5) | Genie Agents notebook via REST API; registered in `ontology_genie_agents` table | Agents depend on tables and metric views created after `bundle deploy`; definitions are generated from live UC metadata |
| Domains and subdomains | Domains/tags notebook via account-level REST APIs | Account-level objects shared with other demos; parent domain is human-created and read-only |
| Tables, metric views, masks/row filters, Volume | Notebooks 01–08 | Built from generated data inside the provisioned schema; the bundle never creates or drops the schema |
| **Pages (27)** | **Manual — Genie Code bulk import** | **No create API exists** (verified against REST, CLI, and Python SDK) |

Knowledge Assistants, Supervisor Agents, Vector Search, and model-serving endpoints are **not used** in this demo (out of scope per the project intent).