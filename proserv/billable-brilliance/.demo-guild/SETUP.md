# Billable Brilliance — Setup Guide

## Table of Contents
1. [Demo Overview](#1-demo-overview)
2. [Architecture Summary](#2-architecture-summary)
3. [Prerequisites](#3-prerequisites)
4. [Configuration Variables](#4-configuration-variables)
5. [Step-by-Step Deployment](#5-step-by-step-deployment)
6. [Data: Seed Snapshot & Generation Approach](#6-data-seed-snapshot--generation-approach)
7. [Running the Application](#7-running-the-application)
8. [Application Tabs & Features](#8-application-tabs--features)
9. [Validation Checklist](#9-validation-checklist)
10. [Deploying to Production](#10-deploying-to-production)
11. [Teardown](#11-teardown)
12. [Troubleshooting](#12-troubleshooting)

---

## 1. Demo Overview

**Billable Brilliance** is a professional-services staffing and margin-intelligence demo targeting the CFO, COO, or Head of Delivery persona at a mid-to-large consulting, staffing, or systems-integration firm — a firm whose product *is* its billable people.

### The Pain

Margin silently erodes in three ways that no single system of record captures:

| Problem | Symptom | Root Cause |
|---------|---------|------------|
| **Utilization drift** | Senior consultants slip below target billable utilization while demand rises | Revenue left on the bench |
| **Skill-gap contracting** | Demand for scarce skills (AI, Tax SME, SQL, Healthcare SME) is filled with expensive contractors instead of lower-cost FTEs | Contractor spend spikes 30–50% above FTE equivalent |
| **Unstaffed pipeline** | Signed and near-signed work sits unstaffed because no one can quickly see who on the bench matches required skills | Sold contract value outruns assigned headcount |

### The Outcome

The demo makes the leak visible on an **AI/BI Analytics dashboard** (utilization dipping, contractor cost climbing in the forecast, a widening sold-value vs. open-headcount gap), then lets the user *act on it* in the **Resource Management** command center: Vector Search surfaces bench FTEs whose skills match a flagged role, and swapping a contractor seat for an FTE recomputes projected margin on the spot. A Foundation Model–powered chat drawer and a Genie panel answer follow-up questions against the same governed Unity Catalog tables.

---

## 2. Architecture Summary

```
┌──────────────────────────────────────────────────────────────────────┐
│  Databricks App  (Flask — served via Databricks Apps)                │
│  Home · Talent Matching · Analytics · Resource Management            │
└──────────────────────────────────────────────────────────────────────┘
        │                   │                   │               │
        │ SQL (Warehouse)   │ Vector Search     │ Foundation    │ Genie
        │                   │ similarity_search │ Model Claude  │ Conversation API
        ▼                   ▼                   ▼               ▼
  Unity Catalog        {catalog}.{schema}   databricks-      Genie Space
  {catalog}.{schema}   employees_vsi /      claude-* +       (id self-discovered
  (~10 tables)         documents_vsi        gte-large-en     from _app_config)
        ▲
        │  AI/BI Dashboard (embedded via iframe; id wired from bundle-deployed dashboard)
```

**Key design decisions:**

- **All reads go through a SQL Warehouse** against Unity Catalog; no data leaves UC.
- **Seed snapshot** — demo tables are loaded from shipped NDJSON + DDL files; no LLM generation is required at install time.
- **Two Delta-sync Vector Search indexes** (`employees_vsi`, `documents_vsi`) power talent matching and document retrieval. The app degrades gracefully to a SQL fallback if an index is unavailable.
- **Foundation Model Claude** endpoints (workspace-hosted) handle chat and swap explanations — no external API keys required.
- **Genie Space** is created by the setup job and its ID is written to a `_app_config` table; the app self-discovers it at runtime.
- **Full portability** — catalog, schema, warehouse, VS endpoint, model endpoints, and app name are all bundle variables; no hardcoded IDs anywhere in the deployed resources.

---

## 3. Prerequisites

Before deploying, confirm the following:

### 3.1 Databricks CLI ≥ 0.281.0

```bash
databricks --version
```

Upgrade if needed:

```bash
# macOS
brew upgrade databricks

# Or follow: https://docs.databricks.com/dev-tools/cli/install.html
```

> **Why this version?** Earlier versions reject the `dataset_catalog` / `dataset_schema` fields used by the AI/BI dashboard resource and have a known Terraform download bug.

### 3.2 Configured CLI Profile

```bash
databricks auth login \
  --host https://<your-workspace>.cloud.databricks.com \
  --profile <your-profile>

# Verify
databricks current-user me --profile <your-profile>
```

### 3.3 Unity Catalog — Existing Catalog

The bundle creates the **schema** but not the **catalog**. The target catalog must already exist and your deployment identity must have `CREATE SCHEMA` on it.

> Catalog creation requires a metastore admin and is intentionally left as a prerequisite.

### 3.4 Running SQL Warehouse

Note the warehouse ID (visible in the Databricks UI under **SQL Warehouses → Connection details**). You will pass it as a bundle variable.

### 3.5 Foundation Model APIs Enabled

The app uses `databricks-claude-*` (chat/swap explanations) and `databricks-gte-large-en` (embeddings for Vector Search). Verify availability:

```bash
databricks serving-endpoints list --profile <your-profile> | grep -E "claude|gte"
```

If the default endpoint names are not present in your workspace, override them with `--var` flags at deploy time (see [§4](#4-configuration-variables)).

### 3.6 Permissions

The identity used to deploy needs:

- `CREATE SCHEMA`, `CREATE VOLUME`, `CREATE TABLE` in the target catalog
- Ability to `GRANT` on that catalog (the setup job grants the app service principal `USE CATALOG`)
- Permission to create Vector Search endpoints/indexes
- Permission to create Genie Spaces

### 3.7 Network Access

If the workspace enforces an IP allowlist or requires VPN, ensure you are connected before running any CLI commands.

---

## 4. Configuration Variables

All settings are declared as **bundle variables** in `databricks.yml` with defaults. Override any of them at deploy/run time with `--var "name=value"`.

| Variable | Default | Purpose |
|----------|---------|---------|
| `catalog` | `financial_services` *(illustrative)* | Target Unity Catalog catalog — must already exist |
| `schema` | `billable_brilliance` *(illustrative)* | Target schema — created by the bundle |
| `warehouse_id` | *(demo warehouse ID)* | SQL Warehouse for the app and setup job |
| `vs_endpoint` | *(shared endpoint name)* | Vector Search endpoint — created if it does not exist |
| `embedding_model` | `databricks-gte-large-en` | Foundation Model embedding endpoint |
| `llm_model_opus` | `databricks-claude-opus-4-6` | Foundation Model Claude endpoint for chat and swap explanations |
| `llm_model_sonnet` | `databricks-claude-sonnet-4-6` | Foundation Model Claude endpoint reserved for content generation |
| `app_name` | `bb-cfo` *(illustrative)* | Base name for the Databricks App (target suffix is appended automatically) |
| `notification_email` | *(current user)* | Email address for setup-job failure notifications |

### Workspace URL

The workspace URL is intentionally **not hardcoded** in `databricks.yml` because the `workspace.host` field does not support variable interpolation. Supply it at deploy time via:

```bash
# Recommended — CLI profile
--profile <your-profile>

# Alternative — environment variable
export DATABRICKS_HOST=https://<your-workspace>.cloud.databricks.com
```

---

## 5. Step-by-Step Deployment

### Step 0 — Clone the Repository

```bash
git clone <repository-url>
cd billable-brilliance-handoff
```

### Step 1 — Validate the Bundle

```bash
databricks bundle validate -t dev --profile <your-profile>
```

**Expected output:** a resource summary ending in `Validation OK!`

If you see `unknown field: dataset_catalog`, your CLI is below the minimum version — see [§3.1](#31-databricks-cli--02810).

### Step 2 — Deploy Resources

```bash
databricks bundle deploy -t dev --profile <your-profile>
```

To target a non-default catalog, schema, or warehouse, append `--var` flags:

```bash
databricks bundle deploy -t dev --profile <your-profile> \
  --var "catalog={your-catalog}" \
  --var "schema={your-schema}" \
  --var "warehouse_id={your-warehouse-id}"
```

This command:
- Uploads all source code to the workspace
- Creates the Unity Catalog **schema** and **documents volume**
- Deploys the **AI/BI dashboard** (wiring its ID into the app environment)
- Registers the **Databricks App** with its service principal and environment variables
- Creates the **setup job** and **teardown job**
- Applies declarative `USE_SCHEMA`, `SELECT`, `MODIFY`, and `READ_VOLUME` grants to the app service principal

**Expected output:** `Deployment complete!`

### Step 3 — Run the Setup Pipeline

```bash
databricks bundle run data_generation_pipeline -t dev --profile <your-profile>
```

If you used `--var` flags in Step 2, repeat them here:

```bash
databricks bundle run data_generation_pipeline -t dev --profile <your-profile> \
  --var "catalog={your-catalog}" \
  --var "schema={your-schema}" \
  --var "warehouse_id={your-warehouse-id}"
```

This job runs three tasks in sequence:

| Task | What it does | Approx. time |
|------|-------------|--------------|
| `load_seed_data` | Recreates all demo tables from the shipped seed snapshot | 2–5 min |
| `create_vector_search` | Creates the VS endpoint (if needed) + both Delta-sync indexes; grants the app SP `SELECT` on each index | 10–15 min (index sync) |
| `setup_genie_space` | Creates `employees_reserved` and `_app_config` runtime tables; grants the app SP `USE CATALOG`; creates the Genie Space and writes its ID to `_app_config` | 2–3 min |

**Total: ~15–25 minutes.** Monitor progress via the Run URL printed at the top of the CLI output, or in **Workflows → Jobs** in the Databricks UI.

**Expected output:** `TERMINATED ... SUCCESS` with all three tasks green.

### Step 4 — Start the Application

```bash
databricks bundle run billable_brilliance_cfo -t dev --profile <your-profile>
```

**Expected output:** `App started successfully` followed by the application URL (e.g., `https://{app-name}-dev-{workspace-id}.{region}.databricksapps.com`).

Open the URL in a browser. You will be prompted to authenticate with your Databricks identity.

---

## 6. Data: Seed Snapshot & Generation Approach

### 6.1 What Data Is Loaded

The setup job loads approximately 930 rows across 10 demo tables into `{catalog}.{schema}`:

| Table | Description | Approx. Rows |
|-------|-------------|-------------|
| `employees` | Base consultant roster with skills embeddings for Vector Search | ~96 |
| `employees_cfo` | Extended roster with seniority, billing/cost rates, availability, utilization, and skill arrays | ~133 |
| `projects_cfo` | Active client engagements with contract values and margin data | ~16 |
| `project_staffing_cfo` | Per-seat staffing assignments with per-seat margin calculations | ~100+ |
| `rfp_extract_structured` | Base RFP table | varies |
| `rfp_extract_structured_cfo` | Pipeline of RFP opportunities with status, deal value, and required skills | varies |
| `monthly_metrics_cfo` | 12 months (6 actual + 6 forecast) of utilization, headcount, and outsourcing cost by seniority | ~84 |
| `sold_projects_monthly_cfo` | 12 months of sold contract value vs. open headcount | ~12 |
| `skill_demand_supply_cfo` | Monthly demand vs. FTE supply per skill with gap severity | ~132 |
| `documents_cfo` | RFP and SOW narrative text for Vector Search document retrieval | ~32 |

Two additional runtime tables are created by the setup job:

- `employees_reserved` — tracks resource reservations made through the app
- `_app_config` — key/value store for runtime configuration (notably `genie_space_id`)

### 6.2 How the Seed Snapshot Works

The seed snapshot consists of paired files in the `seed_data/` directory:

- **`{table}.create.sql`** — the full `CREATE TABLE` DDL including column types, comments, and Delta properties. A placeholder token is substituted at load time with the actual `{catalog}.{schema}` value, making the snapshot portable across catalogs and schemas.
- **`{table}.ndjson`** — the row data in newline-delimited JSON format.

The seed-loading notebook:
1. Reads each DDL file, substitutes the catalog/schema placeholder, and executes `DROP TABLE IF EXISTS` followed by the `CREATE TABLE` statement.
2. Copies the NDJSON file into a temporary staging location within the Unity Catalog Volume (required for Serverless compute to access the file via Spark's JSON reader).
3. Reads the staged file using the table's captured schema and appends the rows.
4. Cleans up the staging files.

This approach means the demo **does not depend on LLM generation succeeding at install time** — the data is fully pre-baked.

### 6.3 How the Original Data Was Generated (Reference)

The `src/data_generation/` directory contains the original generation notebooks (`01` through `11`) kept for reference. They are **not run by the deployed pipeline** — only notebooks `00`, `12`, and `13` are executed by the setup job.

The original generation approach was:

1. **Notebooks 01–06** — Modified and extended base tables (employee seniority/rates, projects, staffing, RFP pipeline, monthly metrics, skill demand/supply) using deterministic random seeds for reproducibility.
2. **Notebook 07** — Added semantic `COMMENT` metadata to all tables and key columns so Genie can understand the data model and generate accurate SQL for natural-language questions.
3. **Notebooks 08–09** — Inserted mock staffing data for the Resource Command Center and synced the extended employee roster to the base `employees` table (which feeds the Vector Search index).
4. **Notebook 10** — Generated rich 400–600 word employee biographies using a Foundation Model Claude endpoint. Biographies include specific certifications, project histories with dollar values and measurable outcomes, colleague references, and performance ratings — providing rich semantic signals for Vector Search matching.
5. **Notebook 11** — Generated full RFP documents (800–1,200 words each) and Statement of Work documents for active projects using a Foundation Model Claude endpoint. Documents are stored in the Unity Catalog Volume and indexed in `documents_cfo` for retrieval.

### 6.4 Regenerating the Seed Snapshot

If you need to regenerate the data from scratch (for example, to update the narrative or add new employees), you would need:

- The upstream base tables that notebooks 01–11 depend on
- Foundation Model API access for biography and document generation (notebooks 10 and 11)
- Approximately 45–90 minutes of generation time

For standard handoff and demo use, the shipped snapshot is the recommended path.

---

## 7. Running the Application

The application is a **Flask app** served by Databricks Apps. It is started by the bundle run command in [Step 4](#step-4--start-the-application).

### Environment Variables

The app reads all configuration from environment variables injected by the bundle's app resource definition. No manual configuration is needed after a successful `bundle deploy`. Key variables:

| Variable | Source | Purpose |
|----------|--------|---------|
| `DATABRICKS_CATALOG` | Bundle variable `catalog` | Unity Catalog catalog |
| `DATABRICKS_SCHEMA` | Bundle variable `schema` | Unity Catalog schema |
| `DATABRICKS_WAREHOUSE_ID` | SQL Warehouse resource binding | Warehouse for all SQL queries |
| `LLM_MODEL_OPUS` | Bundle variable `llm_model_opus` | Claude endpoint for chat and swap explanations |
| `LLM_MODEL_SONNET` | Bundle variable `llm_model_sonnet` | Claude endpoint for content generation |
| `VS_ENDPOINT` | Bundle variable `vs_endpoint` | Vector Search endpoint name |
| `DASHBOARD_ID` | Bundle-deployed dashboard resource ID | Embedded AI/BI dashboard |
| `GENIE_SPACE_ID` | *(not set — self-discovered)* | App reads from `_app_config` table at runtime |

The `GENIE_SPACE_ID` is intentionally not set as a static environment variable. The app queries `_app_config` at startup to discover the Genie Space ID written by the setup job. You can override this behavior by setting `GENIE_SPACE_ID` explicitly if needed.

### Authentication

The app uses the **Databricks App service principal** for all backend calls (SQL queries, Vector Search, Foundation Model, Genie). The service principal's credentials are injected automatically by the Databricks Apps runtime — no token management is required.

### Checking App Status

```bash
databricks apps get {app-name}-dev --profile <your-profile>
```

Look for `app_status.state = RUNNING`.

### Viewing App Logs

```bash
databricks apps logs {app-name}-dev --profile <your-profile>
```

---

## 8. Application Tabs & Features

The app's navigation bar exposes four tabs:

### Home
Landing page with navigation cards to each workspace, a live-loading list of recent RFPs from the database, and system overview statistics.

### Talent Matching
AI-powered semantic search to find bench consultants for a selected RFP/project.

- Select an RFP from the dropdown (loaded from `rfp_extract_structured_cfo`)
- Set the number of candidates, optional budget/duration/margin targets, and optimization priority (Skills First or Margin First)
- The app calls the `employees_vsi` **Vector Search** index using the RFP's required-skills text as the query
- Results are ranked by similarity score and assigned letter grades (A+ through F) based on relative percentile
- Select candidates and click **Review Team** to proceed to team composition analysis
- Export results as CSV, JSON, or a plain-text report

### Analytics
Embedded **AI/BI dashboard** showing workforce intelligence across six chart areas:

- Summary tiles: partner/non-partner headcount vs. budget, utilization rate vs. target, outsourcing rate vs. budget
- Utilization trend by seniority level (actual + forecast, with bridge point for continuity)
- Skills matrix heatmap: headcount per skill × seniority level, color-coded by density
- Outsourcing cost trend: FTE cost vs. contractor cost (actual + forecast)
- Sold projects vs. open headcount: combo chart showing the staffing gap widening
- Dashboard filters: region, office, industry, practice area, client

The dashboard also includes a built-in **Genie panel** for natural-language Q&A over the demo tables. The app self-discovers the Genie Space ID from `_app_config` — no hardcoded ID is required.

### Resource Management (Resource Command Center)
The primary action surface for the demo narrative.

**Active Projects section:**
- Cards for each active project showing contract value, actual vs. target margin, headcount, weeks remaining, and senior-mix percentage
- Projects below the margin target are flagged
- Click a project card to open a slide-in detail panel showing per-seat staffing with individual margins
- Flagged (low-margin) seats have a **Find Candidates** button that calls Vector Search to surface bench FTEs with matching skills
- Swap a flagged resource for a candidate — the projected margin is recomputed on the spot
- Submit changes to record the swap (written to `employees_reserved`)

**Pipeline Proposals section:**
- Cards for RFPs in `New` or `In Review` status, sorted by days waiting
- Shows required skills, deal value, and assigned partner
- Staff an RFP by selecting from recommended team slots (filled and unfilled)

**AI Assistant chat drawer:**
- Context-aware chat powered by Foundation Model Claude
- Aware of the currently open project, its staffing, and any pending swaps
- Answers questions like "Who on the bench can fill the AI skills gap?" or "What would happen to margin if I replaced the Principal with a Senior Consultant?"

**Data mode toggle:**
- Switch between live Databricks data (reads from Unity Catalog via the SQL Warehouse) and local mock data (for offline demos or when the warehouse is unavailable)

---

## 9. Validation Checklist

After completing all four deployment steps, verify each layer:

| ✓ | Check | How to verify |
|---|-------|---------------|
| ☐ | **Bundle deployed** | `databricks bundle validate -t dev --profile <your-profile>` returns `Validation OK!` |
| ☐ | **Schema exists** | `databricks schemas get {catalog} {schema} --profile <your-profile>` returns the schema |
| ☐ | **Data loaded** | Run `SHOW TABLES IN {catalog}.{schema}` via the SQL Warehouse — expect ~12 tables including `_app_config` and `employees_reserved` |
| ☐ | **Row counts sane** | `SELECT COUNT(*) FROM {catalog}.{schema}.employees_cfo` → ~133; `documents_cfo` → ~32; `projects_cfo` → ~16 |
| ☐ | **Vector Search indexes ready** | `databricks vector-search-indexes get-index {catalog}.{schema}.employees_vsi --profile <your-profile>` → `status.ready = true` with `indexed_row_count` > 0. Repeat for `documents_vsi` |
| ☐ | **Genie ID recorded** | `SELECT value FROM {catalog}.{schema}._app_config WHERE key = 'genie_space_id'` → returns one non-null row |
| ☐ | **App is running** | `databricks apps get {app-name}-dev --profile <your-profile>` → `app_status.state = RUNNING` |
| ☐ | **App grants in place** | Check Unity Catalog permissions on the schema — the app service principal should have `USE_SCHEMA`, `SELECT`, `MODIFY` |
| ☐ | **Home page loads** | Open the app URL → navigation dashboard renders with RFPs loaded |
| ☐ | **Resource Management has data** | Open the Resource Management tab → project cards, margins, and bench roster populate |
| ☐ | **AI chat works** | In the Resource Management chat drawer, ask *"Who on the bench can fill an AI skills gap?"* → a Claude response citing named employees |
| ☐ | **Swap candidates work** | On a flagged staff member, click **Find Candidates** → ranked candidates with skill-match grades appear |
| ☐ | **Genie Q&A works** | In the Analytics tab, open the Genie panel and ask *"How many employees are available?"* → a conversational answer |
| ☐ | **Analytics dashboard embeds** | Open the Analytics tab → the AI/BI dashboard renders in the iframe |

---

## 10. Deploying to Production

The `prod` target uses `mode: production` (no `[dev]` name-prefixing) and an explicit workspace root path.

```bash
# Validate
databricks bundle validate -t prod --profile <your-profile>

# Deploy
databricks bundle deploy -t prod --profile <your-profile> \
  --var "catalog={your-catalog}" \
  --var "schema={your-schema}" \
  --var "warehouse_id={your-warehouse-id}"

# Run setup pipeline
databricks bundle run data_generation_pipeline -t prod --profile <your-profile> \
  --var "catalog={your-catalog}" \
  --var "schema={your-schema}" \
  --var "warehouse_id={your-warehouse-id}"

# Start the app
databricks bundle run billable_brilliance_cfo -t prod --profile <your-profile> \
  --var "catalog={your-catalog}" \
  --var "schema={your-schema}" \
  --var "warehouse_id={your-warehouse-id}"
```

---

## 11. Teardown

Teardown is a two-step process. **Order matters** — run the teardown job before `bundle destroy`, because `bundle destroy` deletes the teardown job itself.

### Step 1 — Run the Teardown Job

```bash
databricks bundle run teardown_pipeline -t dev --profile <your-profile>
```

This notebook removes everything the **setup job** created that `bundle destroy` does not manage:

1. The **Genie Space** (its ID is read from `_app_config` before the tables are dropped)
2. The **Vector Search indexes** (`employees_vsi` and `documents_vsi`)
3. The **Vector Search endpoint** — only if `drop_endpoint=true` is passed **and** the endpoint name does not match a shared/protected prefix. The teardown script refuses to delete any endpoint whose name begins with a shared prefix (e.g., `one-env*`, `shared*`, `dbdemos*`).
4. Every **table and view** in the demo schema, leaving an empty schema

To delete a dedicated (non-shared) endpoint you own:

```bash
databricks bundle run teardown_pipeline -t dev --profile <your-profile> \
  --params drop_endpoint=true
```

### Step 2 — Destroy Bundle-Managed Resources

```bash
databricks bundle destroy -t dev --profile <your-profile>
```

This removes the Databricks App, setup/teardown jobs, AI/BI dashboard, Unity Catalog schema, and documents volume.

### Full Rebuild

After teardown, re-run [§5 Steps 1–4](#5-step-by-step-deployment) to return to a clean, working state. No manual cleanup is required between teardown and rebuild.

---

## 12. Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `unknown field: dataset_catalog` on validate | Databricks CLI below minimum version | Upgrade to ≥ 0.281.0 (see [§3.1](#31-databricks-cli--02810)) |
| App tabs load but data is empty / permission errors in logs | App service principal missing grants | Re-run `data_generation_pipeline`; verify the SP has `USE CATALOG` on the catalog and `USE_SCHEMA`/`SELECT`/`MODIFY` on the schema |
| Swap candidates fall back to mock data or return empty | Vector Search index not `ready`, or SP lacks `SELECT` on the index | Re-run the `create_vector_search` task; for a customer-managed endpoint, grant the app SP `CAN_USE` on the endpoint |
| Genie Q&A returns errors or empty responses | `_app_config.genie_space_id` is null, or the deploy identity lacks permission to create Genie Spaces | Re-run the `setup_genie_space` task; check Genie Space creation permissions |
| Chat drawer returns a non-AI fallback message | Foundation Model APIs not enabled, or the configured Claude endpoint name does not exist in this workspace | Run `databricks serving-endpoints list --profile <your-profile> \| grep claude`; override with `--var "llm_model_opus={correct-endpoint-name}"` |
| `ModuleNotFoundError: databricks.vector_search` | Only relevant if editing notebook 12 directly | The notebook already `%pip install`s the package on Serverless; ensure you are not running on a classic cluster without the package |
| `Source IP ... blocked by Databricks IP ACL` | Workspace enforces an IP allowlist | Connect to the required network or VPN |
| App URL returns 502 / app not starting | App failed to start; Flask error at boot | Check app logs: `databricks apps logs {app-name}-dev --profile <your-profile>` |
| Dashboard iframe shows blank or error | `DASHBOARD_ID` environment variable not set, or the dashboard was not deployed | Confirm `bundle deploy` completed successfully; check the app's environment variables in the Databricks UI |
| Genie Space ID not discovered at runtime | `_app_config` table missing or `setup_genie_space` task did not complete | Re-run the `setup_genie_space` task; alternatively set the `GENIE_SPACE_ID` environment variable on the app to override |
| Setup job fails on `create_vector_search` with timeout | Vector Search index sync exceeded the wait timeout | The index may still be syncing in the background; wait 5–10 minutes and check index status via `databricks vector-search-indexes get-index` |