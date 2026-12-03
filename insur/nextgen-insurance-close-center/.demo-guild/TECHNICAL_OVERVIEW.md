# NextGen Insurance Close Center — Technical Overview

## Table of Contents
1. [Demo Summary](#1-demo-summary)
2. [Business Problem & Outcome](#2-business-problem--outcome)
3. [Architecture Overview](#3-architecture-overview)
4. [Databricks Products Used](#4-databricks-products-used)
5. [Data Model & Medallion Layers](#5-data-model--medallion-layers)
6. [Component Deep-Dives](#6-component-deep-dives)
7. [Application & Persona Layer](#7-application--persona-layer)
8. [Deployment & Infrastructure](#8-deployment--infrastructure)
9. [Prerequisites](#9-prerequisites)
10. [Setup & Teardown](#10-setup--teardown)
11. [Key Demo Metrics](#11-key-demo-metrics)

---

## 1. Demo Summary

**Industry:** Life Insurance (Financial Close / Accounting Operations)

**Fictitious carrier:** A $50B life insurance company running a quarterly financial close cycle.

This demo shows how a life insurance carrier can compress its financial close cycle from **15 business days to 7 business days** by replacing spreadsheet-based reconciliation with automated Lakeflow pipelines, an AI exception agent, and persona-specific views served through a Databricks App. The platform covers six source systems, three reconciliation domains (reinsurance, investment, GL/actuarial), and an ASC 944 LDTI CSM roll-forward across 96 cohorts.

---

## 2. Business Problem & Outcome

### Pain Points (Before)
- **15-day close cycle** driven by manual, spreadsheet-based reconciliation across 6+ source systems
- Reinsurance reconciliation alone takes **3 days** — analysts manually cross-reference treaty documents, bordereaux emails, and ceded ledger exports
- LDTI/ASC 944 CSM roll-forward runs **sequentially** in the actuarial system, taking 72 hours
- A single reconciliation break (e.g., a $2M+ treaty mapping error) discovered on Day 9 costs **2–3 additional days** to diagnose and resolve
- No real-time visibility for the CFO — close status is communicated via Slack and email

### Outcomes (After)
| Metric | Before | After | Improvement |
|---|---|---|---|
| Close cycle | 15 days | 7 days | 53% reduction |
| Reinsurance reconciliation | 3 days | Hours | Automated pipeline |
| LDTI CSM calculation | 72 hours | 4 hours | Parallel Spark across cohorts |
| Exception diagnosis | 4 hours (analyst) | ~60 seconds (AI agent) | ~240× faster |
| Auto-resolution rate | 0% | ~40% of breaks | No human intervention needed |

---

## 3. Architecture Overview

```
╔══════════════════════════════════════════════════════════════════════════════════════════╗
║                        NEXTGEN LIFE — FINANCIAL CLOSE PLATFORM                          ║
╠══════════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                          ║
║  SOURCE SYSTEMS          BRONZE (Lakeflow)       SILVER (Lakeflow)      GOLD (Lakeflow) ║
║  ─────────────           ────────────────        ────────────────       ──────────────  ║
║  Policy Admin  ────────► bronze_policy_tx ──────► silver_reins_recon ──► gold_close_sum ║
║  (FAST/CSC)                                  ╔══► silver_invest_recon ──► gold_workstream║
║                                              ║ ╔► silver_gl_act_recon ──► gold_csm_wfall║
║  General Ledger ───────► bronze_gl ──────────╬═╝ silver_ldti_cohorts ──► gold_reins_var ║
║  (SAP S/4HANA)                               ║                           gold_brk_by_typ║
║                                              ║                                          ║
║  Actuarial Sys ────────► bronze_actuarial ───╝                                          ║
║  (AXIS)                                                                                  ║
║                                              ╔══► silver_recon_breaks ──► (all domains) ║
║  Ceded Ledger ─────────► bronze_ceded ───────╣                                          ║
║  (Internal)                                  ║                                          ║
║                                              ║                                          ║
║  Reinsurer     ────────► bronze_bordereaux ──╝                                          ║
║  Bordereaux                                                                              ║
║                                                                                          ║
║  Investment    ────────► bronze_investment ──────► silver_invest_recon                  ║
║  (Bloomberg/                                                                             ║
║   Custodian)                                                                             ║
╠══════════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                          ║
║  COMPUTE & AI LAYER                                                                      ║
║  ──────────────────                                                                      ║
║  Lakeflow Pipeline ──────────────────────────────────────────────────────────────────── ║
║    Bronze → Silver → Gold (serverless, Photon, continuous-off / triggered)               ║
║                                                                                          ║
║  LDTI CSM Roll-Forward Notebook ─────────────────────────────────────────────────────── ║
║    Parallel Spark across 96 cohorts; writes csm_rollforward_detailed to Delta            ║
║                                                                                          ║
║  Mosaic AI Exception Agent ──────────────────────────────────────────────────────────── ║
║    Tool-calling agent (Model Serving / Claude) queries Delta tables,                     ║
║    cross-references bordereaux, drafts resolution memos                                  ║
║                                                                                          ║
║  Close Orchestrator Notebook ────────────────────────────────────────────────────────── ║
║    Reads Gold tables, computes projected close date, writes orchestration_snapshot       ║
╠══════════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                          ║
║  PRESENTATION LAYER                                                                      ║
║  ──────────────────                                                                      ║
║  Databricks App (Streamlit) ─────────────────────────────────────────────────────────── ║
║    5 personas: CFO · Controller · Reinsurance Analyst · Chief Actuary · Finance Eng      ║
║    Reads Gold Delta tables via SQL Warehouse (Statement Execution API)                   ║
║    Embeds AI/BI Dashboard · Hosts Genie room · Triggers jobs/pipeline via SDK            ║
║                                                                                          ║
║  AI/BI Dashboard (Lakeview) ─────────────────────────────────────────────────────────── ║
║    5 pages: Close Overview · Workstream Health · Recon Breaks · LDTI/CSM · Reins Var    ║
║    Created programmatically via Databricks SDK (lakeview.create / lakeview.publish)      ║
║                                                                                          ║
║  Genie Room ─────────────────────────────────────────────────────────────────────────── ║
║    Natural-language Q&A over Gold Delta tables for CFO persona                           ║
║    Context instructions define domain vocabulary and trusted tables                      ║
╠══════════════════════════════════════════════════════════════════════════════════════════╣
║                                                                                          ║
║  GOVERNANCE (Unity Catalog)                                                              ║
║  ──────────────────────────                                                              ║
║  {catalog}.{schema}  ←  all Delta tables registered here                                ║
║  App Service Principal granted USE CATALOG · USE SCHEMA · SELECT                        ║
║  Delta time-travel → full audit trail for external auditors                              ║
║  All agent model calls stay within Databricks security perimeter                         ║
╚══════════════════════════════════════════════════════════════════════════════════════════╝
```

---

## 4. Databricks Products Used

### 4.1 Lakeflow Pipelines (Delta Live Tables)
The core data transformation engine. Three pipeline notebooks are bundled into a single Lakeflow pipeline:

| Notebook (by function) | Layer | Purpose |
|---|---|---|
| Bronze ingestion notebook | Bronze | Streaming ingestion from 6 source system Delta tables; DLT data quality expectations (`@dlt.expect_or_drop`) enforce schema and nullability at ingest |
| Silver reconciliation notebook | Silver | Declarative reconciliation logic — joins ceded claims ↔ bordereaux, GL ↔ actuarial reserves, internal accruals ↔ custodian amounts; surfaces breaks automatically |
| Gold metrics notebook | Gold | Aggregated close KPIs, workstream health, CSM waterfall, reinsurance variance by treaty — consumed by Genie and the AI/BI dashboard |

**Pipeline configuration:**
- Serverless compute, Photon enabled
- Triggered (not continuous) — runs on-demand or via the orchestrator job
- Source catalog and schema passed as pipeline configuration variables, enabling multi-environment deployment

### 4.2 Databricks Apps
A Streamlit application deployed as a Databricks App. It serves as the primary demo vehicle and the end-user interface for all five personas. Key characteristics:

- **Authentication:** Uses the app's managed service principal (OAuth) for all Databricks SDK calls — no PAT required in production
- **Data access:** Queries Gold Delta tables via the Statement Execution API against a SQL Warehouse
- **Job/pipeline control:** Triggers Lakeflow pipeline updates and Databricks Jobs via the SDK from within the UI
- **Embedded dashboard:** Renders the AI/BI Lakeview dashboard in an iframe within the CFO view
- **Genie integration:** Embeds the Genie room for natural-language Q&A within the CFO persona tab
- **Environment configuration:** All resource IDs (warehouse, pipeline, jobs, dashboard, Genie space) are injected as environment variables at deploy time by the setup job

### 4.3 AI/BI (Lakeview Dashboards)
A five-page dashboard created **programmatically** via the Databricks SDK (`lakeview.create` / `lakeview.publish`). Pages cover:

1. **Close Overview** — KPI counters (current day, target, legacy, days saved, AI resolution rate), close cycle bar chart, AI vs. human resolution donut
2. **Workstream Health** — table with RAG status, day target vs. actual, blockers
3. **Recon Breaks** — break exposure by domain, AI-resolved vs. human-review split, break detail table
4. **LDTI / CSM** — opening/closing CSM by product, waterfall table across 6 movement components
5. **Reinsurance Variance** — treaty-level ceded vs. settled variance, treaty mismatch amounts

All datasets are SQL queries against Gold Delta tables in `{catalog}.{schema}`.

### 4.4 Genie (AI/BI Genie Rooms)
A Genie room is configured over the Gold Delta tables to give the CFO persona natural-language query capability. The Genie room is set up manually following provided configuration instructions that define:
- Domain vocabulary (treaty types, break categories, close day semantics)
- Trusted tables (Gold layer only)
- Sample questions for the demo narrative

The Genie space ID is passed to the Databricks App as an environment variable so the app can embed the Genie room directly in the CFO view.

### 4.5 Mosaic AI — Model Serving
The exception agent calls a large language model (Claude, accessed via a Databricks Model Serving endpoint) using the OpenAI-compatible SDK interface (`/serving-endpoints` base URL). The agent:
- Uses tool-calling (function calling) to query live Delta tables
- Stays entirely within the Databricks security perimeter — no external API calls with raw data
- Is invoked both from the Databricks App (interactive, streaming tool-call display) and from a batch notebook job

The model endpoint name is configurable via an environment variable; the demo uses an illustrative Claude model alias as an example.

### 4.6 MLflow
MLflow is imported in the exception agent notebook for model tracking context, though the primary agent invocation uses the OpenAI-compatible SDK. The notebook is structured to support MLflow model logging (`set_model`) for productionization — registering the agent as a logged model in Unity Catalog for governance and versioning.

### 4.7 Unity Catalog
All Delta tables are registered in Unity Catalog under `{catalog}.{schema}`. Governance features used:

- **Fine-grained access control:** The app's service principal is granted `USE CATALOG`, `USE SCHEMA`, and `SELECT` on the target schema; warehouse `CAN_USE` is granted via the Permissions API
- **Delta time-travel:** Every transformation is version-controlled; any balance can be reproduced at any point in time for external audit
- **Audit logging:** All data accesses by the agent and the app are logged through Unity Catalog
- **Schema declaration:** The target schema is declared in the bundle resources YAML and provisioned idempotently by the setup job

### 4.8 Databricks Asset Bundles (DABs)
The entire solution is packaged as a Databricks Asset Bundle (`databricks.yml`). The bundle declares:
- Variables for catalog, schema, warehouse ID, app name, workspace host, and source catalog — all overridable per target
- Two deployment targets: `dev` (default, development mode) and `prod` (production mode with shared root path)
- Resources: Lakeflow pipeline, Databricks Jobs (close orchestrator, synthetic data generator), Databricks App, Unity Catalog schema, setup/teardown jobs

### 4.9 Databricks SQL (SQL Warehouse)
A SQL Warehouse (serverless recommended) serves two roles:
1. **Statement Execution API** — the Databricks App queries Gold Delta tables synchronously for all dashboard data
2. **AI/BI Dashboard** — the Lakeview dashboard datasets execute against the same warehouse

The warehouse ID is a bundle variable, injected into the app environment at deploy time.

---

## 5. Data Model & Medallion Layers

### 5.1 Synthetic Data Generation
A data generation notebook creates all source Delta tables with intentional reconciliation breaks seeded in to drive the demo narrative. Tables generated (illustrative row counts):

| Table | ~Rows | Intentional Breaks |
|---|---|---|
| Policy transactions | 5,000 | — |
| GL entries | ~2,400 | 1 reserve mismatch |
| Actuarial reserves | 96 cohorts | 1 GL/actuarial mismatch |
| Reinsurance ceded claims | ~803 | 3 breaks seeded |
| Reinsurer bordereaux | ~803 | 3 mismatches (treaty map, timing, rounding) |
| Investment accruals | ~601 | 1 custodian gap |
| Recon breaks (summary) | 5 | Pre-seeded |
| Close status | 8 workstreams | 2 at-risk |
| CSM roll-forward | 96 cohorts | — |

### 5.2 Bronze Layer
Raw ingestion tables with DLT data quality expectations. Each table carries metadata columns (`_ingestion_ts`, `_source_system`, `_pipeline_version`). Quality rules enforce non-null primary keys, positive amounts, and valid reference fields — rows failing hard expectations are dropped; soft expectations are logged as metrics.

```
bronze_policy_transactions     ← Policy Admin (FAST/CSC)
bronze_gl_entries              ← General Ledger (SAP S/4HANA)
bronze_actuarial_reserves      ← Actuarial system (AXIS)
bronze_reinsurance_ceded_claims← Internal ceded ledger
bronze_reinsurer_bordereaux    ← Reinsurer bordereaux files
bronze_investment_accruals     ← Bloomberg / custodian feed
```

### 5.3 Silver Layer
Reconciliation logic implemented as declarative DLT tables. Breaks are detected automatically — not discovered by an analyst on Day 9.

```
silver_reinsurance_recon    ← ceded claims ⟕ bordereaux
                               break_flag: TREATY_MISMATCH | TIMING_DIFFERENCE |
                                           AMOUNT_MISMATCH | ROUNDING_DIFFERENCE |
                                           MISSING_BORDEREAUX | CLEAN
                               auto_resolvable: TRUE if rounding < $500 threshold

silver_investment_recon     ← internal accruals vs. custodian amounts
                               break_flag: ACCRUAL_GAP | ROUNDING_DIFFERENCE | CLEAN

silver_gl_actuarial_recon   ← GL account 21000 balance vs. actuarial total reserve
                               break_flag: RESERVE_MISMATCH | MISSING_GL |
                                           MISSING_ACTUARIAL | CLEAN

silver_recon_breaks         ← UNION of all break domains
                               domain: REINSURANCE | INVESTMENT | GL_ACTUARIAL
                               auto_resolvable flag propagated

silver_ldti_cohorts         ← actuarial reserves ⟕ policy transactions
                               enriched with measurement model, CSM eligibility,
                               discount rate sensitivity
```

### 5.4 Gold Layer
Aggregated, business-ready tables consumed by the Genie room, AI/BI dashboard, and Databricks App. All gold tables carry `period` and `as_of_ts` for time-series tracking.

```
gold_close_summary              ← Top-level KPIs: close day, days saved,
                                   break counts, AI resolution rate, on_track flag

gold_recon_breaks_by_type       ← Break count and $ exposure by domain + type
                                   resolution_rate_pct per category

gold_workstream_health          ← Workstream status with RAG indicators
                                   (GREEN/AMBER/RED/GRAY), days_variance, on_track

gold_csm_waterfall              ← CSM roll-forward aggregated by product type
                                   P&L movement, OCI movement, cohort count

gold_reinsurance_variance_by_treaty ← Treaty-level ceded vs. settled variance
                                       treaty_mismatch_amt, timing_diff_amt,
                                       variance_pct
```

### 5.5 Additional Tables (Written by Notebooks)
```
csm_rollforward_detailed    ← Written by LDTI notebook; cohort-level CSM
                               with P&L/OCI split, effective yield group

orchestration_snapshot      ← Written by close orchestrator; projected close
                               date, open break count, days saved — append-only
                               for time-series tracking
```

---

## 6. Component Deep-Dives

### 6.1 Lakeflow Pipeline DAG

```
                    ┌─────────────────────────────────────────────────────┐
                    │                  BRONZE LAYER                        │
                    │  bronze_policy_tx  bronze_gl  bronze_actuarial       │
                    │  bronze_ceded  bronze_bordereaux  bronze_investment   │
                    └──────────────────────┬──────────────────────────────┘
                                           │
                    ┌──────────────────────▼──────────────────────────────┐
                    │                  SILVER LAYER                        │
                    │                                                      │
                    │  bronze_ceded ──────────────────────────────────┐   │
                    │  bronze_bordereaux ──► silver_reinsurance_recon ─┤   │
                    │                                                  │   │
                    │  bronze_investment ──► silver_investment_recon ──┤   │
                    │                                                  ├──►│silver_recon_breaks
                    │  bronze_gl ─────────────────────────────────┐   │   │
                    │  bronze_actuarial ──► silver_gl_act_recon ───┘   │   │
                    │                                                  │   │
                    │  bronze_actuarial ──────────────────────────┐   │   │
                    │  bronze_policy_tx ──► silver_ldti_cohorts ──┘   │   │
                    └──────────────────────┬──────────────────────────┘   │
                                           │                               │
                    ┌──────────────────────▼──────────────────────────────┐
                    │                   GOLD LAYER                         │
                    │                                                      │
                    │  silver_recon_breaks ──► gold_close_summary          │
                    │  silver_recon_breaks ──► gold_recon_breaks_by_type   │
                    │  silver_reinsurance_recon ► gold_reins_variance      │
                    │  close_status (static) ──► gold_workstream_health    │
                    │  csm_rollforward (static)► gold_csm_waterfall        │
                    └─────────────────────────────────────────────────────┘
```

### 6.2 Exception Agent Architecture

The AI exception agent is a tool-calling agent built with the OpenAI-compatible SDK against Databricks Model Serving. It implements a standard agentic loop:

```
User request (break_id)
        │
        ▼
┌───────────────────┐
│  System Prompt    │  Domain context: reinsurance reconciliation,
│  (domain expert)  │  treaty structures, journal entry format
└────────┬──────────┘
         │
         ▼
┌────────────────────────────────────────────────────────┐
│                    TOOL-CALLING LOOP                    │
│                                                        │
│  Tool 1: query_recon_breaks(break_id)                  │
│    → Queries recon_breaks Delta table via Spark SQL    │
│                                                        │
│  Tool 2: lookup_treaty_detail(treaty_id)               │
│    → In-memory treaty master (type, reinsurer,         │
│      cession %, lines of business)                     │
│                                                        │
│  Tool 3: cross_ref_bordereaux(claim_id)                │
│    → Joins ceded_claims ↔ bordereaux Delta tables      │
│    → Returns discrepancy type + explanation            │
│                                                        │
│  Tool 4: draft_resolution_memo(...)                    │
│    → Generates structured memo with journal entry      │
│    → Includes audit trail (model, timestamp, Delta ver)│
└────────────────────────────────────────────────────────┘
         │
         ▼
  Resolution memo + journal entry
  (ready for Controller sign-off)
```

The agent is invoked both interactively (from the Databricks App, with streaming tool-call display) and in batch (from a Databricks Job task in the close orchestrator).

### 6.3 LDTI CSM Roll-Forward

The LDTI notebook implements ASC 944-40 CSM roll-forward logic as a Spark transformation across all cohorts in parallel:

```
P&L movements (at locked-in discount rate):
  + New business
  − CSM release (unwinding of discount)
  ± Experience adjustments
  ± Assumption changes

OCI movements (at current discount rate, net of locked-in):
  ± Rate change OCI = (current_rate − locked_rate) × opening_CSM × duration
  ± FX / other OCI

Closing CSM = Opening + New Business + P&L movements + OCI movements
```

The notebook flags cohorts with material assumption changes (> $500K) for Chief Actuary review — available on Day 2 rather than Day 8 in the legacy process.

### 6.4 Close Orchestrator

The orchestrator notebook reads from Gold Delta tables and computes a projected close date using a heuristic:
- Base: maximum `day_actual` across in-progress workstreams
- Adjustment: +1 day per open break requiring human review (AI handles parallel review)
- Result written to an `orchestration_snapshot` Delta table (append-only, timestamped)

This table feeds the Genie room's time-series queries and the AI/BI dashboard's day-over-day progress tile.

---

## 7. Application & Persona Layer

### 7.1 Persona Matrix

| Persona | Primary Views | Key Databricks Features Shown |
|---|---|---|
| **CFO** | Close Dashboard (KPI tiles, workstream health), embedded AI/BI Dashboard, Genie room | AI/BI Lakeview, Genie natural-language Q&A |
| **Controller** | Close Dashboard, Exception Agent workbench, Pipeline Controls | Mosaic AI agent, job triggering via SDK |
| **Reinsurance Analyst** | Exception Agent workbench | Tool-calling agent, Delta cross-reference |
| **Chief Actuary** | LDTI / CSM roll-forward view | Parallel Spark, ASC 944 waterfall |
| **Finance Engineering** | Pipeline Controls (architecture diagram, trigger buttons) | Lakeflow pipeline status, job orchestration |

### 7.2 App Data Flow

```
Databricks App (Streamlit)
        │
        ├── Statement Execution API ──► SQL Warehouse ──► Gold Delta tables
        │   (load_close_summary, load_workstreams,          (Unity Catalog)
        │    load_recon_breaks, load_csm_waterfall,
        │    load_treaty_variance)
        │
        ├── Serving Endpoints API ──► Model Serving ──► LLM (Claude)
        │   (exception agent invocation)                (stays in perimeter)
        │
        ├── Pipelines API ──► Lakeflow pipeline (start_update)
        │
        ├── Jobs API ──► Databricks Jobs (run_now)
        │   (orchestrator, LDTI, exception batch, synth data)
        │
        └── iframe embed ──► AI/BI Dashboard (published URL)
                         └── Genie room (space ID)
```

### 7.3 App Configuration

The app is entirely environment-variable driven. Required variables (app fails fast if missing):
- `DATABRICKS_CATALOG`, `DATABRICKS_SCHEMA` — Unity Catalog target
- `DATABRICKS_WAREHOUSE_ID` — SQL Warehouse for queries
- `DATABRICKS_HOST` — Workspace URL

Optional variables (features degrade gracefully if absent):
- `DATABRICKS_DASHBOARD_ID` — AI/BI dashboard embed
- `DATABRICKS_GENIE_SPACE_ID` — Genie room embed
- `DATABRICKS_PIPELINE_ID` — pipeline trigger button
- `DATABRICKS_JOB_*` — job trigger buttons
- `DATABRICKS_MODEL` — LLM endpoint name (defaults to an illustrative Claude alias)

All optional variables are populated automatically by the setup job via `w.apps.update()`.

---

## 8. Deployment & Infrastructure

### 8.1 Bundle Structure

```
databricks.yml                    ← Bundle root; variables, targets (dev/prod)
resources/
  pipeline.yml                    ← Lakeflow pipeline (3 notebooks, serverless, Photon)
  jobs.yml                        ← Close orchestrator job + synthetic data job
  setup_job.yml                   ← Environment setup + teardown jobs
  app.yml                         ← Databricks App (source path, compute size, warehouse resource)
  schema.yml                      ← Unity Catalog schema + account-users grants
```

### 8.2 Job Orchestration DAG

```
[Close Orchestrator Job]
        │
        ├── Task 1: run_pipeline (Lakeflow pipeline — Bronze→Silver→Gold)
        │
        ├── Task 2: exception_agent notebook  ─┐  (parallel, both depend on Task 1)
        │                                       │
        ├── Task 3: ldti_csm_rollforward nb  ───┘
        │
        └── Task 4: close_orchestrator nb  (depends on Tasks 2 + 3)
```

### 8.3 Multi-Environment Deployment

The bundle supports two targets:

| Target | Mode | Catalog | App Name |
|---|---|---|---|
| `dev` (default) | development | `{dev_catalog}` (illustrative) | `{app-name}-dev` (illustrative) |
| `prod` | production | `{prod_catalog}` (illustrative) | `{app-name}` (illustrative) |

The `source_catalog` variable enables a "mirror" pattern: in shared environments, the pipeline can read from a shared source catalog and write to a target catalog, with views created in the target schema pointing to source tables.

---

## 9. Prerequisites

### Databricks Platform
- Databricks workspace with **Unity Catalog** enabled
- **Serverless compute** enabled (required for Lakeflow serverless pipeline and serverless SQL warehouse)
- A **SQL Warehouse** (serverless recommended) — warehouse ID required as a bundle variable
- **Databricks Apps** enabled in the workspace
- **Model Serving** access to a supported LLM endpoint (Claude or equivalent)
- **AI/BI Genie** enabled (for the Genie room feature)

### Access & Permissions
- Workspace admin or sufficient privileges to:
  - Create catalogs and schemas in Unity Catalog
  - Create and deploy Databricks Apps
  - Create Lakeflow pipelines and Databricks Jobs
  - Grant permissions to service principals
  - Create AI/BI dashboards and Genie spaces
- The app's managed service principal needs: `USE CATALOG`, `USE SCHEMA`, `SELECT` on the target schema; `CAN_USE` on the SQL Warehouse

### Local Development
- Databricks CLI configured with a profile pointing to the target workspace
- Python 3.10+
- Bundle variables set for `workspace_host`, `catalog`, `schema`, `warehouse_id`

### Python Dependencies (App)
```
streamlit>=1.35.0
plotly>=5.22.0
pandas>=2.0.0
openai>=1.30.0
databricks-sdk>=0.28.0
```

---

## 10. Setup & Teardown

### Full Deployment (Recommended)

```bash
# 1. Deploy all bundle resources (pipeline, jobs, app, schema)
databricks bundle deploy --target dev

# 2. Run environment setup (creates schema, generates data, grants permissions, syncs app env vars)
databricks bundle run environment_setup --target dev

# 3. Run the close orchestrator (populates all Gold tables)
databricks bundle run close_orchestrator --target dev

# 4. Create the AI/BI dashboard (programmatic SDK script)
DATABRICKS_WAREHOUSE_ID={warehouse_id} \
DATABRICKS_CATALOG={catalog} \
DATABRICKS_SCHEMA={schema} \
python create_dashboard.py

# 5. Configure the Genie room
# Follow the Genie room setup instructions and paste the context instructions
# into the Genie space description in the Databricks UI.
# Then update DATABRICKS_GENIE_SPACE_ID in the app environment.
```

### Teardown

```bash
# Remove all tables (preserves schema by default)
databricks bundle run environment_teardown --target dev

# To also drop the schema:
# Set drop_schema=true in the teardown job parameters
```

The setup and teardown notebooks are idempotent — safe to re-run. The setup notebook also handles:
- Creating mirror views if a `source_catalog` is specified (multi-tenant pattern)
- Granting the app service principal permissions on the pipeline, jobs, dashboard, and Genie space
- Pushing all resource IDs as environment variables to the running app via `w.apps.update()`

---

## 11. Key Demo Metrics

These numbers are embedded in the synthetic data and demo narrative. They are illustrative values for a fictitious $50B life carrier:

| Metric | Value | Source |
|---|---|---|
| Close cycle reduction | 15 days → 7 days (53%) | Gold close summary KPI |
| Days saved per quarter | 8 business days | `days_saved` field |
| Total break exposure | ~$3.8M | Sum of `recon_breaks.amount` |
| AI auto-resolution rate | ~40% | `ai_resolution_rate_pct` |
| Largest single break | $2.1M (treaty mapping error) | Seeded in synthetic data |
| LDTI cohorts processed | 96 | `csm_rollforward` table |
| LDTI time reduction | 72 hours → 4 hours | Demo narrative |
| Exception diagnosis | 4 hours → ~60 seconds | Demo narrative |
| Source systems integrated | 6 | Bronze layer tables |
| Workstreams tracked | 8 | `close_status` table |

---

*Technical overview prepared for the FINS Demo Guild · NextGen Life Insurance Co. is a fictitious carrier · Q1 2026*