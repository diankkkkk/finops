# Portfolio Monitor — Technical Overview (Databricks Demo Reference)

This demo implements a **portfolio monitoring platform** on Databricks for a banking/payments-adjacent capital markets workflow (private credit / PE-style portfolio monitoring). It showcases how Databricks can unify **structured market/operations data**, **unstructured quarterly reporting packages (PDFs)**, **governed analytics**, **ML early warning**, and an **AI supervisor experience**—all deployed as code.

> **Repo-grounded note:** The repo includes Lakeflow pipelines, Workflows jobs, a Databricks App (React + FastAPI), Model Serving resources, Unity Catalog governance scripts (including column masking), and scripted Genie space lifecycle.  
> **Not present / not used:** A **Vector Search endpoint/index is not deployed** in the verified setup scripts; the repo explicitly notes there is nothing to tear down for Vector Search. A standalone “Knowledge Assistant” is described historically but is **not currently deployed** as a separate asset.

---

## 1) Business Use Case & Outcomes

### Pain addressed
- **Quarterly covenant and KPI monitoring is slow and manual** when analysts re-key values from PDFs and reconcile across spreadsheets.
- **Positions and pricing disagree across systems**, requiring ongoing reconciliation.
- **Legacy warehouse data remains siloed**, making historical questions slow and dependent on specialists.

### Outcomes demonstrated
- **Automated ingestion + medallion curation** for multiple source-system feeds.
- **Document intelligence**: quarterly PDFs are parsed and extracted into structured tables with confidence metadata.
- **Continuous covenant monitoring** and portfolio health analytics from curated “gold” datasets.
- **ML early warning**: a credit-risk model is trained, registered, served, and used for batch + real-time scoring.
- **AI supervisor**: a served agent that can route portfolio questions to analytics (via Genie) and document search capabilities (implementation details vary; see notes in §8).

---

## 2) Databricks Products Used

### Lakehouse & Data Engineering
- **Delta Lake** (tables/views across bronze/silver/gold layers)
- **Lakeflow Declarative Pipelines (DLT)**  
  - Streaming ingestion (Auto Loader pattern)
  - Materialized views
  - SCD Type 2 via built-in CDC helpers
- **Auto Loader** (`cloudFiles`) for incremental ingestion from landing zones

### Governance
- **Unity Catalog**
  - Catalog/schema/table governance
  - Lineage (pipeline → tables → downstream consumption)
  - **Column masking** via `ALTER TABLE ... SET MASK` and masking functions

### AI & ML
- **Databricks AI Functions** used in pipelines / SQL:
  - `ai_parse_document`, `ai_classify`, `ai_extract` (document parsing/extraction)
  - `ai_gen` (generative enrichment of commentary)
- **MLflow**
  - Experiment tracking and model logging/registration (repo includes model logging utilities)
- **Model Serving**
  - Serves the credit-risk scorer model
  - Serves the supervisor agent model (and historically a second “financial expert” agent, which is marked deleted in the asset registry)

### Analytics & Consumption
- **Databricks SQL Warehouse** for app queries and Genie
- **Databricks Apps**
  - React frontend + FastAPI backend
  - Runs under an app service principal with explicit grants
- **Genie**
  - A Genie space is created/updated/deleted via scripted REST calls (not a bundle-native resource type)

### Data Federation / Legacy Bridge
- **Lakebase (managed PostgreSQL)** used to simulate a legacy warehouse
- **Lakehouse Federation** concepts are demonstrated via a scripted rebuild that creates legacy tables and exposes them for querying alongside lakehouse data

---

## 3) High-Level Architecture

```text
                 ┌─────────────────────────────────────────────────────┐
                 │                 Source Systems (Simulated)           │
                 │  - Fund accounting / portfolios / OMS / pricing      │
                 │  - Securities master                                 │
                 │  - CRM / content                                     │
                 │  - Quarterly reporting packages (PDFs)               │
                 │  - Legacy DW tables (via Lakebase PostgreSQL)        │
                 └───────────────┬───────────────────────┬─────────────┘
                                 │                       │
                                 │ (files)               │ (legacy DB)
                                 v                       v
┌──────────────────────────────────────────────────────────────────────────────┐
│                           Databricks Lakehouse                               │
│                                                                              │
│  UC Volumes landing zone ──► Auto Loader ──► Bronze (streaming tables)       │
│                                         └─► Bronze doc parsing proof tables │
│                                                                              │
│  Bronze ──► Silver (cleansed/enriched, SCD2 master, expectations) ──► Gold   │
│                                                                              │
│  Gold + ML features ──► ML training (MLflow) ──► UC model registry           │
│                                   └──────────► Model Serving (scorer)       │
│                                                                              │
│  Gold analytics ──► Genie space (NL→SQL)                                      │
│                                                                              │
│  Databricks App (React + FastAPI)                                            │
│    - Queries SQL Warehouse (gold/ml)                                         │
│    - Triggers Workflows jobs (batch scoring, quant analytics)                │
│    - Calls Model Serving (real-time scoring, supervisor agent chat)          │
│                                                                              │
│  Governance: Unity Catalog ACLs + column masking + lineage                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 4) Data Flow (Medallion: Bronze → Silver → Gold)

### Bronze: raw ingestion (streaming tables)
**Purpose:** land data “as-is” with minimal transformation and ingestion metadata.

Patterns implemented:
- **Auto Loader streaming reads** from a UC Volume landing zone (parquet drops in this repo’s generator).
- `_rescued_data` capture for schema drift.
- `_ingested_at` and `_source_file` metadata columns.

Bronze also includes **document intelligence staging**:
- A document catalog feed (metadata about PDFs)
- Extracted outputs (financials, covenants, commentary) that simulate AI extraction results
- A small “live parsing” proof path that runs `ai_parse_document` / `ai_classify` / `ai_extract` on a limited number of PDFs to show these functions in the pipeline DAG

> Repo-grounded note: The pipeline includes both (a) ingestion of pre-generated “extracted_*” datasets and (b) a limited live parsing path for demonstration.

### Silver: cleansed, validated, cross-source enriched
**Purpose:** enforce quality, standardize keys, and enrich across systems.

Key patterns:
- **Canonical master data hub**: a securities master is maintained as **SCD Type 2** using Lakeflow CDC helpers.
- **Cross-source joins**: positions and pricing are enriched by joining to the canonical master and reference pricing.
- **Quality flags**: e.g., stale/outlier pricing flags and reconciliation statuses.

### Gold: consumption-ready analytics
**Purpose:** provide curated, query-ready datasets for:
- Portfolio KPI scorecards and quarterly rollups
- Covenant compliance and headroom monitoring
- Fund performance views
- Position intelligence / pricing anomaly views
- Document extraction rollups and ingestion logs
- AI-enriched management commentary themes (see §6)

Gold is what the **Databricks App** and **Genie** are primarily built on.

---

## 5) Synthetic Data & Document Generation (Demo Inputs)

The repo includes local generators that produce:
- **Structured parquet feeds** representing multiple operational/market systems
- **Synthetic PDFs** representing quarterly packages (financial statements, compliance certificates, management letters, etc.)

A separate utility uploads:
- Parquet files into the **landing UC Volume** subdirectories for Auto Loader ingestion
- PDFs into a **document UC Volume** for document intelligence workflows and in-app viewing

> Important: These generators are local utilities; Databricks ingestion is performed by Lakeflow pipelines reading from UC Volumes.

---

## 6) Document Intelligence (AI Functions in Pipelines)

### What is implemented
- **Parsing and extraction functions** are used directly in pipeline logic:
  - `ai_parse_document(content)` to parse PDF binary content
  - `ai_classify(text, labels)` to classify document type
  - `ai_extract(text, fields)` to extract structured fields (e.g., debt, EBITDA, revenue)

### AI-enriched commentary
- A SQL update pattern uses `ai_gen()` to generate concise analyst-style commentary based on structured KPI context.

### What is *not* implemented as a separate product
- There is **no deployed Vector Search endpoint/index** in the verified setup.
- The repo references a historical “Knowledge Assistant” concept, but it is **not currently deployed** as a standalone asset.

---

## 7) ML: Credit Risk Early Warning (Training → Registry → Serving)

### Feature engineering
- A pipeline-managed ML feature dataset is built as a curated view/table in the **ML layer** (engineered features such as rolling averages, deltas, covenant proximity, and labels).

### Training & registration
- Training notebooks log runs to **MLflow**, then register the model into **Unity Catalog model registry**.

### Serving & scoring
- **Model Serving** hosts the credit-risk scorer.
- The app supports:
  - **Real-time scoring** (calls the serving endpoint with minimal inputs such as company + quarter)
  - **Batch scoring** (a Workflows job writes predictions to an ML table for downstream dashboards)

> Repo-grounded note: The app UI explicitly calls a backend route that invokes Model Serving for live scoring and triggers Workflows jobs for batch scoring and quant analytics.

---

## 8) AI Supervisor + Genie (Natural Language Analytics)

### Genie
- A **Genie space** is created/updated/deleted via a scripted REST workflow (because Genie is not a bundle-native resource type).
- Genie is configured to query curated gold datasets and apply domain terminology.

### Supervisor agent
- The repo includes agent code and MLflow model logging utilities for a **supervisor-style agent** served via Model Serving.
- The agent is described as routing between:
  - **Genie** for NL→SQL analytics
  - A **document search tool** capability (implementation details are described in repo metadata; however, a standalone Vector Search deployment is not present in the verified setup scripts)

> Plain statement (repo-grounded): The repo’s asset registry indicates document Q&A capability was folded into the supervisor agent, while also stating no Vector Search endpoint/index exists in the workspace at verification time. Treat “document search” as a logical capability in the agent design; the exact retrieval backend is not deployed as Vector Search in the verified environment.

---

## 9) Databricks App (React + FastAPI)

### What it does
The app is the primary demo surface and provides:
- Portfolio analytics dashboards (KPIs, scorecards, trends)
- Covenant modeling views (headroom, breaches, drilldowns)
- Credit risk scoring (live + batch)
- Quant analytics outputs (stress tests, concentration, executive summaries)
- Document intelligence browsing and PDF viewing (served from UC Volumes)
- AI agent chat (calls the supervisor endpoint)
- Platform/federation views (legacy data access demonstration)

### How it connects to Databricks
- Uses **Databricks SQL Warehouse** for querying curated datasets.
- Uses **Model Serving** for inference and agent chat.
- Uses **Workflows Jobs API** to trigger batch scoring and quant analytics jobs.
- Runs as a **Databricks App** under its own **service principal**, with permissions granted via a combination of bundle resources and UC grants.

---

## 10) Governance & Security

### Unity Catalog access control
- The app service principal is granted:
  - Warehouse usage
  - Select access to curated schemas/tables
  - Read access to document volumes as needed

A repo utility verifies and can repair:
- Workspace object permissions (warehouse, jobs, serving endpoints)
- Unity Catalog grants required by the app

### Column masking (PII-style demo)
- Masking functions are created in UC.
- A managed Delta table is created from legacy client account data specifically to support `SET MASK`.
- The app includes a runtime toggle pattern (mask/unmask) by executing `ALTER TABLE ... SET/UNSET MASK`.

> Repo-grounded note: Masking is implemented via declarative UC column masks; it is not row-level security.

---

## 11) Deployment Model (Asset Bundle + Scripts)

### Databricks Asset Bundle (DAB)
The bundle defines and deploys (per repo description):
- Lakeflow pipelines
- Workflows jobs
- SQL alerts (declared as resources in the bundle)
- Model Serving endpoints
- Databricks App resources

### Scripted components (outside DAB resource types)
- Genie space lifecycle is fully scripted via REST calls.
- Legacy warehouse simulation and federation rebuild is scripted.

> Repo-grounded note: The setup/teardown scripts are designed to be idempotent (create-if-not-exists / create-or-replace / tolerant teardown).

---

## 12) Prerequisites

### Workspace capabilities
- Unity Catalog enabled
- A SQL Warehouse available (serverless recommended)
- Permissions to create:
  - Catalog objects (schemas, volumes, tables/views)
  - Lakeflow pipelines and Workflows jobs
  - Model Serving endpoints
  - Databricks Apps
  - Genie spaces (via API)

### Local tooling (for full rebuild)
- Databricks CLI authenticated to the target workspace/profile
- Python 3.10+ for data/PDF generation utilities
- Additional local dependencies for PDF generation (HTML→PDF tooling) and legacy DB rebuild (psql + Python DB driver), as described in the repo scripts

---

## 13) What to Emphasize in a Live Demo (Product → Value Mapping)

- **Lakeflow Declarative Pipelines**: “single pipeline DAG” for medallion + quality + enrichment.
- **Unity Catalog**: governed access, lineage, and masking—critical for regulated financial workflows.
- **AI Functions**: document parsing/extraction and SQL-native generation (`ai_gen`) embedded in pipelines.
- **MLflow + Model Serving**: end-to-end ML lifecycle with real-time and batch scoring.
- **Genie**: business-friendly NL analytics over governed gold datasets.
- **Databricks Apps**: a secure, first-class application surface that operational teams can live in.
- **Lakebase + Federation concept**: pragmatic bridge to legacy systems while migrating.

---

## 14) Known Gaps / Non-Goals (Repo-Verified)

- **Vector Search**: not deployed in the verified environment; no endpoint/index to manage.
- **Standalone Knowledge Assistant**: described historically; not currently deployed as a separate asset.
- **Dashboards (Lakeview/AI-BI)**: the asset registry indicates a dashboard is not present in the verified workspace state; the app may link to a listing page rather than a specific dashboard.

---

## 15) Placeholder Conventions (Reusable Reference)

When adapting this demo, use placeholders rather than hard-coded names:
- Catalog/schema/table: `{catalog}.{schema}.{table}`
- Volumes: `{catalog}.{schema}.{volume}`
- Warehouse: `{warehouse_id}`
- Serving endpoints: `{serving_endpoint_name}`
- Jobs: `{job_id}`
- Genie space: `{genie_space_id}`

This keeps the demo portable across workspaces and environments.