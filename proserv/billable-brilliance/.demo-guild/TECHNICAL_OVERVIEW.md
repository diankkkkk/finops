# Billable Brilliance — Technical Overview

## Table of Contents
1. [Demo Summary](#1-demo-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Databricks Products Used](#3-databricks-products-used)
4. [Data Model & Medallion Pattern](#4-data-model--medallion-pattern)
5. [Data Flow](#5-data-flow)
6. [Application Layer](#6-application-layer)
7. [AI & GenAI Layer](#7-ai--genai-layer)
8. [Deployment & Infrastructure](#8-deployment--infrastructure)
9. [Prerequisites](#9-prerequisites)
10. [Portability Design](#10-portability-design)

---

## 1. Demo Summary

**Billable Brilliance** is a professional-services (ProServ) industry demo targeting the CFO, COO, or Head of Delivery persona at a mid-to-large consulting, staffing, or systems-integration firm — a firm whose product *is* its billable people.

**The business pain** manifests in three silent margin leaks:

| Leak | Symptom | Root Cause |
|------|---------|------------|
| Utilization drift | Senior consultants below target billable utilization while demand rises | No single system of record |
| Skill-gap contracting | Expensive contractors back-fill scarce skills (AI, Tax SME, SQL, Healthcare SME) | Internal FTE supply lags demand |
| Unstaffed pipeline | Signed/near-signed work sits unstaffed | No fast way to match bench talent to required skills |

**The outcome** the demo delivers: the margin leak is made visible on an AI/BI analytics dashboard, then the user *acts on it* in a Resource Command Center — Vector Search surfaces bench FTEs whose skills match a flagged role, swapping a contractor for an FTE recomputes projected margin on the spot, and a Foundation Model chat assistant answers follow-up questions against the same governed tables.

---

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS APP  (Flask / Python)                         │
│                                                                                 │
│  ┌──────────┐  ┌──────────────────┐  ┌──────────────────┐  ┌────────────────┐  │
│  │   Home   │  │ Talent Matching  │  │    Analytics     │  │   Resource     │  │
│  │  (nav)   │  │ (VS similarity   │  │ (AI/BI dashboard │  │   Command      │  │
│  │          │  │  search + grade) │  │  iframe + Genie) │  │   Center (RCC) │  │
│  └──────────┘  └────────┬─────────┘  └────────┬─────────┘  └───────┬────────┘  │
└───────────────────────────────────────────────────────────────────────────────┘
          │                │                     │                    │
          │ SQL Warehouse  │ Vector Search        │ Genie API          │ FM Claude
          │ (JDBC/REST)    │ similarity_search()  │ Conversation API   │ (chat +
          │                │                     │                    │  swap explain)
          ▼                ▼                     ▼                    ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         UNITY CATALOG  ({catalog}.{schema})                     │
│                                                                                 │
│  Core Tables (seed snapshot, ~930 rows)                                         │
│  ┌──────────────────┐  ┌─────────────────┐  ┌──────────────────────────────┐   │
│  │  employees /     │  │  projects_cfo + │  │  rfp_extract_structured_cfo  │   │
│  │  employees_cfo   │  │  project_       │  │  (pipeline / RFPs)           │   │
│  │  (roster +       │  │  staffing_cfo   │  └──────────────────────────────┘   │
│  │   skills_embed)  │  │  (per-seat      │                                     │
│  └────────┬─────────┘  │   margins)      │  ┌──────────────────────────────┐   │
│           │            └─────────────────┘  │  monthly_metrics_cfo +       │   │
│           │                                 │  sold_projects_monthly_cfo + │   │
│           │  Delta sync (CDF)               │  skill_demand_supply_cfo     │   │
│           ▼                                 └──────────────────────────────┘   │
│  ┌──────────────────┐  ┌─────────────────┐                                     │
│  │  employees_vsi   │  │  documents_vsi  │  Runtime tables:                    │
│  │  (Vector Search  │  │  (Vector Search │  employees_reserved, _app_config    │
│  │   delta-sync     │  │   delta-sync    │                                     │
│  │   index)         │  │   index)        │  Volume: documents/                 │
│  └──────────────────┘  └─────────────────┘  (RFP/SOW text files)              │
└─────────────────────────────────────────────────────────────────────────────────┘
          │                                                           │
          ▼                                                           ▼
┌──────────────────────┐                               ┌─────────────────────────┐
│  AI/BI Dashboard     │                               │  Foundation Model APIs  │
│  (People Analytics   │                               │  • Claude (chat/explain)│
│   — embedded iframe) │                               │  • GTE-large-en (embed) │
└──────────────────────┘                               └─────────────────────────┘
          │
          ▼
┌──────────────────────┐
│  Genie Space         │
│  (NL Q&A over demo   │
│   tables; id stored  │
│   in _app_config)    │
└──────────────────────┘
```

---

## 3. Databricks Products Used

### 3.1 Databricks Apps
The entire user-facing experience is a **Databricks App** — a Flask/Python web application deployed and managed by the platform. The app is defined as a bundle resource and runs under a dedicated service principal. All environment variables (catalog, schema, warehouse ID, model endpoints, Vector Search endpoint, dashboard ID) are injected at deploy time by the Asset Bundle, making the app fully portable.

**Key app capabilities:**
- Serves four UI tabs: Home, Talent Matching, Analytics, Resource Command Center
- Calls the SQL Warehouse via the Databricks SDK (`statement_execution`) for all structured data reads
- Calls Vector Search indexes via the `databricks-vectorsearch` SDK for similarity search
- Calls Foundation Model endpoints via the OpenAI-compatible client (`openai` SDK pointed at the workspace serving URL)
- Self-discovers the Genie Space ID from a runtime config table at startup

### 3.2 Unity Catalog
All demo data lives in a single Unity Catalog schema (`{catalog}.{schema}`). Unity Catalog provides:
- **Governance**: the app's service principal is granted only `USE_SCHEMA`, `SELECT`, and `MODIFY` on the schema, and `READ_VOLUME` on the documents volume — least-privilege access declared in the bundle
- **Table & column comments**: every table and key column carries semantic `COMMENT` metadata (set by a data generation notebook), which Genie uses to understand domain context and generate accurate SQL
- **Delta tables**: all tables are Delta format, enabling Change Data Feed (CDF) for Vector Search delta-sync indexes
- **Volumes**: a managed volume stores RFP/SOW text files referenced by the documents table

### 3.3 Databricks SQL / SQL Warehouse
All structured data reads from the app go through a **SQL Warehouse** via the Databricks SDK's `statement_execution` API. The warehouse is bound to the app as a resource in the bundle, so the app's service principal token is automatically scoped to it. The AI/BI dashboard also runs against the same warehouse.

### 3.4 Vector Search
Two **Delta-sync Vector Search indexes** power semantic talent matching and document retrieval:

| Index | Source Table | Primary Key | Embedding Column | Purpose |
|-------|-------------|-------------|-----------------|---------|
| `{catalog}.{schema}.employees_vsi` | `employees` | `employee_id` | `skills_embed` | Find bench FTEs matching project skill requirements |
| `{catalog}.{schema}.documents_vsi` | `documents_cfo` | `document_id` | `content` | Retrieve relevant RFP/SOW documents |

Both indexes use **managed embeddings** via the `databricks-gte-large-en` Foundation Model embedding endpoint and `TRIGGERED` sync mode. The setup job enables Change Data Feed on source tables before creating the indexes. The app degrades gracefully to a SQL fallback if a Vector Search index is unavailable.

### 3.5 Foundation Model APIs (Model Serving)
The app uses two **Foundation Model Claude** endpoints (no API keys required — workspace-native):

| Variable | Role |
|----------|------|
| `LLM_MODEL_OPUS` (illustrative: a Claude Opus variant) | Chat assistant in the Resource Command Center drawer; swap-explanation generation |
| `LLM_MODEL_SONNET` (illustrative: a Claude Sonnet variant) | Reserved for content generation (biographies, RFP/SOW documents) |

The app uses the OpenAI-compatible client pointed at `{DATABRICKS_HOST}/serving-endpoints`, making it portable to any workspace with Foundation Model APIs enabled. The embedding endpoint (`databricks-gte-large-en`) is used by Vector Search at index-build time.

### 3.6 Genie (AI/BI Genie)
A **Genie Space** is created by the setup job over the seven core demo tables. The Genie Space is configured with:
- All seven tables registered as data sources
- Rich table- and column-level `COMMENT` metadata (set by a dedicated data generation notebook) that teaches Genie the domain vocabulary — e.g., which skills are scarce, what the 35% margin target means, how `gap_headcount` drives contractor costs
- The Genie Space ID is written to a runtime config table (`_app_config`) at setup time; the app reads it from there at startup (with an env-var override available), so no hardcoded IDs need to be edited per workspace

The Genie panel is embedded in the Analytics tab of the app, allowing users to ask natural-language questions like *"Why are contractor costs increasing?"* and receive SQL-backed answers citing specific skill gaps.

### 3.7 AI/BI Dashboards (Lakeflow Dashboards)
A **People Analytics AI/BI dashboard** is deployed as a bundle resource. It contains:
- Summary KPI tiles: Partner/Non-Partner headcount vs budget, Utilization Rate vs target, Outsourcing Rate vs budget, Project Gross Margin
- Utilization trend chart (actual + forecast, by seniority level)
- Skills matrix heatmap (headcount by skill × seniority, with Low/Medium/High density buckets)
- Outsourcing cost trend (FTE cost vs contractor cost, actual + forecast)
- Sold projects vs open headcount combo chart (the "money left on the table" visual)

The dashboard is embedded in the app's Analytics tab via an iframe. The embed URL is constructed at runtime from the bundle-deployed dashboard ID (injected as `DASHBOARD_ID` env var) and the workspace host — no hardcoded IDs.

### 3.8 Databricks Asset Bundles (DABs)
The entire demo is packaged as a **Databricks Asset Bundle** (`databricks.yml`). The bundle declares:
- The Flask app resource (with env var injection and SQL warehouse binding)
- The Unity Catalog schema and volume (with declarative grants to the app service principal)
- The AI/BI dashboard (with `dataset_catalog`/`dataset_schema` for portable table resolution)
- A three-task setup job (seed data load → Vector Search → Genie Space)
- A teardown job (Genie Space → VS indexes → demo tables)
- All configurable values as bundle variables with sensible defaults

Targets (`dev`, `prod`) control naming prefixes and workspace root paths.

### 3.9 MLflow (Indirect)
MLflow is not directly invoked in the demo application layer. The Foundation Model endpoints used for chat and embeddings are served through Databricks Model Serving, which is built on the MLflow model registry infrastructure. The data generation notebooks that produce employee biographies and RFP documents call these endpoints directly via the OpenAI-compatible API.

---

## 4. Data Model & Medallion Pattern

The demo uses a **flattened, analytics-ready data model** rather than a strict three-layer medallion architecture. All tables are loaded from a shipped seed snapshot (DDL + NDJSON) and are immediately query-ready. The conceptual layers are:

### Bronze / Seed Layer
Raw structured data loaded from the seed snapshot by the setup job:
- `employees` — base employee roster (96 original employees)
- `rfp_extract_structured` — raw RFP pipeline data

### Silver / Enriched Layer
Enriched versions of the base tables, produced by the original data generation notebooks (01–11, kept as reference):
- `employees_cfo` — employees enriched with seniority levels, billing/cost rates, availability, utilization, career advisors, skills arrays, and LLM-generated biographies
- `rfp_extract_structured_cfo` — RFPs enriched with pipeline status, received dates, deal values, partner assignments, and headcount requirements
- `documents_cfo` — LLM-generated RFP/SOW document content with file paths into the Volume

### Gold / Aggregated Layer
Pre-aggregated metrics tables ready for dashboard consumption:
- `projects_cfo` — active engagements with contract values, margin targets vs actuals, required skills
- `project_staffing_cfo` — per-seat staffing assignments with per-seat margin calculations
- `monthly_metrics_cfo` — 12-month (6 actual + 6 forecast) workforce metrics by seniority and region: headcount, utilization, FTE cost, contractor cost
- `sold_projects_monthly_cfo` — 12-month sold contract value vs open headcount trend
- `skill_demand_supply_cfo` — monthly demand vs FTE supply per skill, with gap severity and contractor fill counts

### Runtime Tables
Created by the Genie setup notebook, not part of the seed snapshot:
- `employees_reserved` — tracks resource reservations made through the app
- `_app_config` — key-value store for runtime configuration (notably `genie_space_id`)

### Entity Relationships

```
employees_cfo ──────────────────────────────────────────────────────────────────┐
     │                                                                           │
     │ employee_id                                                               │
     ▼                                                                           │
project_staffing_cfo ──── project_id ──── projects_cfo                          │
                                               │                                │
                                               │ required_skills (array)        │
                                               ▼                                │
                                    skill_demand_supply_cfo                     │
                                    (skill vocabulary bridge)                   │
                                                                                │
rfp_extract_structured_cfo ── required_skills (array) ──────────────────────────┘
     │                                                    (same skill vocabulary)
     │ assigned_partner
     ▼
projects_cfo.partner_name

monthly_metrics_cfo ── seniority_level ── employees_cfo.seniority_level
sold_projects_monthly_cfo ── (standalone trend table)
documents_cfo ── reference_id ── rfp_extract_structured_cfo.RFP_ID / projects_cfo.project_id
```

---

## 5. Data Flow

### 5.1 Setup / Data Pipeline Flow

```
Bundle Deploy
     │
     ├─► Schema + Volume created (declarative, bundle)
     ├─► AI/BI Dashboard deployed (bundle)
     └─► App deployed (bundle, service principal provisioned)

Setup Job (3 tasks, sequential where dependent)
     │
     ├─► Task 1: Load Seed Data
     │     Reads DDL (.create.sql) + rows (.ndjson) from seed snapshot
     │     Stages NDJSON to UC Volume → Spark reads with captured schema
     │     Writes 10 tables to {catalog}.{schema}
     │
     ├─► Task 2: Create Vector Search  (depends on Task 1)
     │     Enables Change Data Feed on employees + documents_cfo tables
     │     Creates/reuses VS endpoint
     │     Creates delta-sync indexes (employees_vsi, documents_vsi)
     │       └─► Embedding: skills_embed / content → GTE-large-en FM endpoint
     │     Grants app SP SELECT on both indexes
     │
     └─► Task 3: Setup Genie Space  (depends on Task 1)
           Creates employees_reserved + _app_config tables
           Grants app SP USE CATALOG on the catalog
           Creates Genie Space over 7 demo tables
           Writes Genie Space ID → _app_config table
```

### 5.2 Runtime / Request Flow

```
User Browser
     │
     ▼
Databricks App (Flask)
     │
     ├─► Talent Matching tab
     │     1. SQL Warehouse: SELECT from rfp_extract_structured_cfo → populate RFP dropdown
     │     2. SQL Warehouse: SELECT skills_embed from rfp_extract_structured_cfo for chosen RFP
     │     3. Vector Search: employees_vsi.similarity_search(query_text=skills_embed, n=k)
     │     4. App: calculate_match_grade() → A+/A/B+/B/C+/C/D+/D/F based on percentile rank
     │     5. Render ranked candidate table
     │
     ├─► Analytics tab
     │     1. App builds embed URL from DASHBOARD_ID env var + workspace host
     │     2. Render AI/BI dashboard in iframe
     │     3. Genie panel: app reads genie_space_id from _app_config (or GENIE_SPACE_ID env var)
     │        → Genie Conversation API for NL Q&A
     │
     └─► Resource Command Center tab
           1. SQL Warehouse: SELECT from projects_cfo + project_staffing_cfo → project cards + margins
           2. SQL Warehouse: SELECT from rfp_extract_structured_cfo → pipeline proposals
           3. [Find Candidates] Vector Search: employees_vsi.similarity_search() → ranked bench FTEs
           4. [AI Chat] Foundation Model Claude: context-aware chat with project/staffing context
           5. [Submit Changes] SQL Warehouse: INSERT/UPDATE employees_reserved
```

---

## 6. Application Layer

The Databricks App is a **Flask** web application with the following structure:

### Routes & Pages

| Route | Page | Primary Data Sources |
|-------|------|---------------------|
| `/` | Home — navigation dashboard, recent RFPs sidebar | `rfp_extract_structured_cfo` (SQL) |
| `/talent-matching` | Talent Matching — RFP selector, VS search, ranked results table, analytics tab, export | `rfp_extract_structured_cfo` (SQL), `employees_vsi` (VS) |
| `/review-team` | Review Team — selected candidate stats, cost projections, reserve action | Session state |
| `/genie-chat` | Genie Chat — conversational Q&A about reserved team members | Genie Conversation API |
| `/analytics` | Analytics — embedded AI/BI dashboard + Genie panel | Dashboard iframe, `_app_config` (SQL) |
| `/resource-management` | Resource Command Center — project cards, staffing margins, swap candidates, AI chat | `projects_cfo`, `project_staffing_cfo`, `rfp_extract_structured_cfo` (SQL); `employees_vsi` (VS); FM Claude |

### Key Utility Modules

| Module | Responsibility |
|--------|---------------|
| Databricks client utility | Manages `WorkspaceClient` and `VectorSearchClient` initialization from env vars; provides `get_workspace_client()`, `get_vector_search_client()`, `get_warehouse_id()` helpers |
| Talent matching utility | `find_talent_matches()` — orchestrates RFP detail lookup → VS similarity search → grade calculation → budget/margin optimization; supports `skills` and `margin` optimization modes |
| RFP PDF service | Generates professional RFP response PDFs (ReportLab) and Staffing Change Summary PDFs for export |

### Graceful Degradation
- If Vector Search is unavailable, the app falls back to SQL-based candidate lookup
- If the Genie Space ID is not yet in `_app_config`, the Genie panel shows a configuration message
- If Foundation Model endpoints are unavailable, the chat drawer returns a non-AI fallback message
- The Resource Command Center includes mock data structures that activate when the Databricks connection is unavailable (useful for offline demos)

---

## 7. AI & GenAI Layer

### 7.1 Vector Search — Talent Matching
The core AI capability for talent matching is **semantic similarity search** over employee skill profiles:

1. Each employee in the `employees` table has a `skills_embed` column — a text representation of their skills (space-separated skill names)
2. Each RFP in `rfp_extract_structured_cfo` has a `required_skills_embed` column — the same format for required skills
3. At query time, the app calls `employees_vsi.similarity_search(query_text=rfp_skills_text, num_results=k)` — the index embeds the query on the fly using the GTE-large-en FM endpoint and returns the top-k employees by cosine similarity
4. The app converts raw similarity scores to letter grades (A+ through F) based on percentile rank within the result set

### 7.2 Foundation Model Chat — Resource Command Center
The AI chat drawer in the Resource Command Center uses **Foundation Model Claude** for:
- **Context-aware staffing advice**: the app injects project details, current staffing, flagged margins, and bench candidates into the system prompt before each conversation
- **Swap explanations**: when a user selects a swap candidate, Claude generates a natural-language explanation of why the swap improves margin, citing specific cost rates and seniority levels
- **General Q&A**: users can ask open-ended questions like *"Who on the bench can fill an AI skills gap?"*

The client is initialized as:
```python
# Illustrative — actual endpoint names are bundle variables
client = OpenAI(
    api_key=<workspace_token>,
    base_url=f"{DATABRICKS_HOST}/serving-endpoints"
)
```

### 7.3 Genie — Natural Language Analytics
The **Genie Space** is configured over all seven core demo tables with rich semantic metadata:
- Table comments explain business context (e.g., "scarce skills with insufficient internal supply: AI, Tax SME, SQL, Healthcare SME")
- Column comments explain calculation logic (e.g., "`gap_headcount`: demand minus supply — positive values mean more demand than internal supply")
- The firm's 35% margin target is documented in the `projects_cfo` table comment

This metadata enables Genie to answer multi-hop questions like:
- *"Why are contractor costs increasing?"* → joins `skill_demand_supply_cfo` to find Critical gaps → explains AI/Tax SME/SQL/Healthcare SME shortfalls
- *"Which projects are below margin target?"* → queries `projects_cfo` WHERE `actual_margin < margin_target`
- *"How many employees are available?"* → queries `employees_cfo` WHERE `is_available = TRUE`

### 7.4 LLM-Generated Content (Data Generation)
The data generation notebooks (reference only, not run at deploy time) used Foundation Model Claude to generate:
- **Employee biographies** (400–600 words each): professional background, project history with measurable outcomes, colleague references, performance ratings — designed to provide rich semantic signals for agent-based matching
- **RFP documents** (800–1,200 words each): full RFP text with scope, timeline, technical requirements, team requirements, evaluation criteria
- **SOW documents** (800–1,200 words each): Statement of Work documents for active projects, including the actual team roster from `project_staffing_cfo`

These generated documents are stored in the `documents_cfo` table and the `documents` Volume, and indexed by `documents_vsi` for retrieval.

---

## 8. Deployment & Infrastructure

### 8.1 Databricks Asset Bundle Structure

```
databricks.yml                    Bundle root: variables, targets, includes
resources/
  schema_volume.yml               UC schema + documents volume + app SP grants
  app.yml                         Databricks App: env vars, warehouse binding, permissions
  dashboards.yml                  AI/BI dashboard: file path, warehouse, dataset catalog/schema
  data_generation.job.yml         Setup job: 3 tasks (seed → VS → Genie)
  teardown.job.yml                Teardown job: Genie + VS indexes + demo tables
src/
  app/                            Flask application
    app.py                        Main Flask app: routes, API endpoints, Genie ID discovery
    utils/
      databricks_client.py        Workspace + VS client management
      talent_matching.py          VS search, grade calculation, optimization modes
      rfp_pdf_service.py          PDF generation (RFP responses, staffing change summaries)
    templates/                    Jinja2 HTML templates (base, home, talent-matching,
                                  analytics, resource-management, review-team, genie-chat)
    static/
      css/                        Databricks-themed CSS (main, components, resource-management)
      js/                         Page-specific JavaScript (talent-matching, resource-management,
                                  genie-chat, review-team, charts)
  dashboards/
    people_analytics.lvdash.json  AI/BI dashboard definition (7 datasets, 1 page)
  data_generation/
    00_load_seed_data.py          Deployed: loads seed snapshot into UC tables
    12_create_vector_search.py    Deployed: creates VS endpoint + indexes + grants
    13_setup_genie_space.py       Deployed: runtime tables + catalog grant + Genie Space
    99_teardown.py                Deployed: teardown (Genie + VS + tables)
    01–11_*.py                    Reference only: original data generation notebooks
    seed_data/                    Shipped snapshot: <table>.create.sql + <table>.ndjson
    genie_space_template.json     Genie Space definition (catalog/schema templated)
    dashboard_datasets/           Dataset SQL queries (reference)
```

### 8.2 Bundle Variables

| Variable | Default (illustrative) | Purpose |
|----------|----------------------|---------|
| `catalog` | `financial_services` | Target UC catalog (must pre-exist) |
| `schema` | `billable_brilliance` | Target UC schema (bundle creates it) |
| `warehouse_id` | *(workspace-specific)* | SQL Warehouse for app + setup job |
| `vs_endpoint` | *(shared endpoint name)* | Vector Search endpoint |
| `embedding_model` | `databricks-gte-large-en` | FM embedding endpoint |
| `llm_model_opus` | *(Claude Opus variant)* | FM chat/explain endpoint |
| `llm_model_sonnet` | *(Claude Sonnet variant)* | FM content generation endpoint |
| `app_name` | `bb-cfo` | App base name (target suffix appended) |
| `notification_email` | *(deploying user)* | Setup job failure notifications |

### 8.3 Targets

| Target | Mode | Notes |
|--------|------|-------|
| `dev` (default) | `development` | Name-prefixed resources (e.g., `[dev] ...`) |
| `prod` | `production` | No prefix; explicit root path |

### 8.4 Setup Job Tasks

```
data_generation_pipeline
├── load_seed_data          (no dependencies)
│     Recreates 10 demo tables from seed snapshot
│     ~2–3 minutes
│
├── create_vector_search    (depends on: load_seed_data)
│     Enables CDF on source tables
│     Creates/reuses VS endpoint
│     Creates employees_vsi + documents_vsi (delta-sync, triggered)
│     Grants app SP SELECT on indexes
│     ~10–20 minutes (VS index sync dominates)
│
└── setup_genie_space       (depends on: load_seed_data)
      Creates employees_reserved + _app_config tables
      Grants app SP USE CATALOG
      Creates Genie Space over 7 tables
      Writes Genie Space ID to _app_config
      ~2–3 minutes
```

### 8.5 Teardown Job

```
teardown_pipeline
└── teardown
      1. Reads genie_space_id from _app_config → deletes Genie Space
      2. Deletes employees_vsi + documents_vsi indexes
      3. Optionally deletes VS endpoint (guarded: refuses to delete shared endpoints)
      4. Drops all tables/views in the demo schema
      (Run BEFORE bundle destroy)
```

---

## 9. Prerequisites

| # | Requirement | Details |
|---|-------------|---------|
| 1 | **Databricks CLI ≥ 0.281.0** | Earlier versions reject `dataset_catalog`/`dataset_schema` dashboard fields |
| 2 | **CLI profile configured** for target workspace | `databricks auth login --host ... --profile ...` |
| 3 | **Unity Catalog catalog pre-exists** | Bundle creates the schema; catalog must already exist with `CREATE SCHEMA` permission |
| 4 | **Running SQL Warehouse** | Warehouse ID supplied as bundle variable |
| 5 | **Foundation Model APIs enabled** | Workspace must have Claude and GTE-large-en endpoints available |
| 6 | **Permissions for deploying identity** | `CREATE SCHEMA/VOLUME/TABLE` in target catalog; ability to `GRANT`; permission to create VS endpoints/indexes and Genie Spaces |
| 7 | **Network access** | If workspace enforces IP allowlist, deployer must be on the allowed network |

---

## 10. Portability Design

The demo is designed to deploy into **any Databricks workspace** without editing source files:

| Concern | Mechanism |
|---------|-----------|
| **Catalog / schema** | Bundle variables; every notebook reads `catalog`/`schema` job parameters; app reads `DATABRICKS_CATALOG`/`DATABRICKS_SCHEMA` env vars |
| **Workspace URL** | Not hardcoded in `databricks.yml`; supplied at deploy time via `--profile` or `DATABRICKS_HOST` env var |
| **LLM endpoints** | Bundle variables (`llm_model_opus`, `llm_model_sonnet`); app uses OpenAI-compatible client pointed at `{DATABRICKS_HOST}/serving-endpoints` |
| **Embedding endpoint** | Bundle variable (`embedding_model`); used only at VS index creation time |
| **Vector Search endpoint** | Bundle variable (`vs_endpoint`); created if it does not exist |
| **Dashboard ID** | App env var `DASHBOARD_ID` is set by the bundle to `${resources.dashboards.people_analytics.id}` — always points at the bundle-deployed dashboard |
| **Genie Space ID** | Setup notebook writes the ID to `_app_config`; app reads it at runtime — no redeploy needed, no hardcoded ID |
| **Grants** | Declarative in bundle (schema/volume); setup job handles catalog-level and VS index grants that are not bundle resources |
| **Teardown safety** | Teardown script refuses to delete VS endpoints whose names match shared/protected prefixes |