# FI Research Intelligence Platform — Technical Overview

## Purpose and demo scope

This demo showcases a **governed, end-to-end fixed income research platform** on Databricks for **Wealth & Asset Management / Alternative Investments** teams. It unifies:

- **Structured market & fundamentals data** (rates, spreads, issuer metrics)
- **Unstructured documents** (SEC filings, FOMC minutes, synthetic forward-looking docs)
- **Experimentation & model lifecycle** (MLflow tracking + UC model registry + serving)
- **AI-assisted workflows** (Genie NLQ, Knowledge Assistant over documents, Multi-Agent Supervisor for surveillance/escalations)
- **Interactive application UX** (Databricks Apps with a full-stack web app)

The narrative is anchored on a single “fallen angel” credit arc (Boeing deterioration vs. a stable control issuer), but the architecture is reusable for other issuers/strategies.

> This document is grounded in the repository contents. Where a Databricks capability is not implemented in this repo (e.g., Vector Search), it is called out explicitly.

---

## Databricks products used (as implemented)

### Core data + governance
- **Unity Catalog (UC)**  
  Governs all data assets:
  - Delta tables across multiple layers (dimensions, macro, documents, signals, strategy outputs, optimizer outputs, narrative outputs)
  - UC Volumes for document and staging file storage
  - UC registered model for the factor model (via MLflow registration)

- **Delta Lake**  
  Storage format for all generated tables (idempotent `CREATE OR REPLACE` / `IF NOT EXISTS` patterns).

- **Databricks SQL Warehouse**  
  Used for:
  - Executing the SQL generators that build the layered tables
  - Serving interactive queries from the Databricks App (via AppKit Analytics plugin)
  - Powering Genie spaces (NLQ over governed tables)

### Orchestration & deployment
- **Databricks Asset Bundles (DABs)**  
  Two bundles are present:
  - A **root bundle** for UC objects + jobs + model serving configuration
  - An **app bundle** for the Databricks App and its resource permissions

- **Jobs (Workflows)**  
  The repo includes job definitions in bundle resources. The documented “verified rebuild path” is also available as a local script-driven pipeline that:
  - Bootstraps UC schema/volumes
  - Fetches external data
  - Uploads to volumes
  - Runs SQL phases in order
  - Executes a story-check gate

> **Lakeflow Pipelines (Delta Live Tables)** are **not** implemented in this repo. The pipeline is SQL-generator driven and orchestrated via scripts/jobs rather than DLT.

### AI + ML
- **MLflow**  
  Used for:
  - Running a factor-model sweep (logged runs, metrics, tags)
  - Registering a champion model into UC Model Registry

- **Unity Catalog Model Registry (via MLflow registration)**  
  Stores the registered factor model and supports aliasing (e.g., “Champion”) and governance.

- **Model Serving**  
  A serving configuration is included in bundle resources to deploy the registered model for inference.

- **AI/BI Genie**  
  Genie spaces are used for natural-language querying over the governed SQL tables. The Databricks App embeds Genie chat experiences via AppKit.

- **Mosaic AI Agent Bricks**
  - **Knowledge Assistant**: built over the filings/minutes corpus stored in UC Volumes (manual provisioning required)
  - **Multi-Agent Supervisor (MAS)**: used for a surveillance/breach “cascade” workflow (manual provisioning required)

> **Vector Search** is **not present** in the repo (no index definitions, no embedding pipeline, no vector queries). Document retrieval is implemented via Knowledge Assistant rather than a Vector Search index.

### Applications + operational state
- **Databricks Apps (AppKit)**  
  A full-stack app (React + Node/Express) provides the user experience across multiple “screens” (research, surveillance, alternative signals, portfolio construction).

- **Lakebase (managed Postgres)**  
  Used by the app for **transactional/OLTP state**, such as saved experiments, audit logs, and maker-checker escalation state. Provisioning is manual; the app bundle wires connectivity via an AppKit plugin.

---

## High-level architecture

### Text diagram (logical)

```
Public data sources + synthetic docs
(FRED, SEC EDGAR, FOMC, synthetic text)
        |
        |  (Python fetchers) -> local artifacts
        |  (CLI upload) -> UC Volumes (staging + filings)
        v
+---------------------------+
| Unity Catalog + Delta     |
|  - Volumes (documents)    |
|  - Delta tables (D1..D10) |
+---------------------------+
        |
        | SQL generators (ordered phases) + story-check gates
        v
+---------------------------+        +----------------------+
| Databricks SQL Warehouse  |<------>| AI/BI Genie Spaces   |
| (queries + app analytics) |        | (NLQ over tables)    |
+---------------------------+        +----------------------+
        |
        | ML features/labels from Delta tables
        v
+---------------------------+        +----------------------+
| MLflow Tracking           |------->| UC Model Registry    |
| (sweep + evaluation)      |        | (registered model)   |
+---------------------------+        +----------------------+
                                            |
                                            | deploy
                                            v
                                   +------------------+
                                   | Model Serving    |
                                   | (online scoring) |
                                   +------------------+

        +--------------------------------------------------------------+
        | Databricks App (AppKit: React UI + Express API)               |
        |  - Queries SQL Warehouse                                      |
        |  - Embeds Genie chat                                          |
        |  - Proxies MAS/KA chat (manual endpoints)                     |
        |  - Stores app state in Lakebase (Postgres)                    |
        +--------------------------------------------------------------+
```

---

## Data flow and medallion-style layering

The data foundation is built as **ordered SQL phases** (D0–D10 plus additional “plan” layers), with **idempotent generators** and **gating checks** after each phase.

### Ingestion and landing (Volumes + Bronze)
1. **External fetchers** pull from public sources:
   - Macro/rates/spreads time series (FRED)
   - Central bank minutes (FOMC)
   - SEC filings (EDGAR)
   - Synthetic forward-looking issuer documents (generated)

2. Data is written to:
   - A **staging volume** for CSV metadata handoff
   - A **filings/documents volume** for raw text documents (recursive folder upload)

3. SQL generators load these into **Bronze** Delta tables:
   - Macro daily series
   - FOMC metadata/content
   - Document inventory and raw document records

### Silver (cleaned/derived)
Silver tables derive normalized and enriched datasets, including:
- Issuer spread series and other market-derived series
- Document-derived extractions (e.g., sentiment/event features)
- Cross-source agreement features and daily signal features

### Gold (analytics-ready + use-case outputs)
Gold tables support the app screens and downstream AI:
- Factor model predictions, parameters, and lift/attribution summaries
- Watchlists and backtest summaries
- Strategy book, drift metrics, breach details, and citations
- Optimizer inputs and outputs for portfolio construction
- Narrative and alert/citation outputs for “explainability” and reporting

### Quality gates (“story checks”)
A dedicated gate script runs a large set of assertions (implemented as SQL checks) to ensure:
- Tables exist and are populated
- Key relationships hold (dimensions ↔ facts)
- The narrative arc is consistent (e.g., events align with time series and signals)

This gate is required to pass before the demo is considered “ready.”

---

## Application layer (Databricks Apps + AppKit)

### What the app does
The Databricks App provides a multi-screen UX that demonstrates distinct workflows:
- **Research Accelerator**: experiment-driven research with persistent “research memory” backed by Delta + MLflow artifacts
- **Strategy Sentinel**: continuous monitoring and breach diagnosis with escalation workflows
- **Alternative Signal Engine**: document-driven NLP signals and factor-model lift exploration
- **Portfolio Construction**: natural-language problem definition leading to constrained optimization and explanation

### How the app connects to Databricks
The app uses AppKit plugins and workspace-injected resources:
- **Analytics plugin**: executes parameterized SQL queries against a SQL Warehouse
- **Genie plugin**: embeds Genie chat experiences (multiple spaces/rooms)
- **Files plugin**: reads/writes governed files in UC Volumes (for document access and generated artifacts)
- **Lakebase plugin**: persists transactional state in managed Postgres
- **Server plugin**: Express backend routes (including SSE-style streaming proxies)

> The repo includes server routes for agent chat proxies and dataset/escalation APIs. The MAS and Knowledge Assistant endpoints themselves are **not created by the bundle** and must be provisioned manually.

---

## ML lifecycle (MLflow → UC Model → Serving)

### Training/experimentation
- Notebooks implement an **MLflow-tracked sweep** for an alternative-signal factor model.
- Runs log metrics relevant to quant research (e.g., Sharpe, drawdown, turnover, IR) and tags for configuration.

### Registration and governance
- A selected run is registered as a **UC model**.
- The model is promoted via aliasing (e.g., “Champion”) and can be certified/tagged under UC governance.

### Online inference
- A **Model Serving** configuration is included to deploy the registered model for low-latency scoring.
- The app can call serving for interactive experiences (where wired).

---

## AI experiences (Genie + Agent Bricks)

### Genie (NLQ over governed tables)
- Genie spaces are created in the workspace and scoped to the demo schema.
- The app embeds Genie chat to let users ask questions in natural language and receive SQL-backed answers.

### Knowledge Assistant (document Q&A with citations)
- Built over the filings/minutes corpus stored in UC Volumes.
- Used to answer issuer-specific questions with citations back to source documents.

### Multi-Agent Supervisor (surveillance + escalation)
- Implements a multi-step diagnostic workflow (detect → constrain → root-cause → evidence → recommend).
- The app proxies chat interactions to the supervisor and persists escalation state in Lakebase.

> These Agent Bricks assets are **manual deploy items** in this repo (documented as such). They are referenced by the app configuration but not created by DAB deployment.

---

## Deployment model

### Bundles
- **Root bundle** deploys what can be automated:
  - UC schema/volumes (and other UC assets defined in bundle resources)
  - Jobs for data build and ML tasks
  - Model serving configuration

- **App bundle** deploys:
  - The Databricks App
  - Resource bindings and permissions (warehouse usage, volume write, Genie run, Lakebase connect)

### Manual provisioning (required)
Some assets cannot be created via `databricks bundle deploy` in this repo and must be created once per workspace:
- Genie spaces
- Knowledge Assistant endpoint
- Multi-Agent Supervisor endpoint
- Lakeview dashboard(s)
- Lakebase project/branch/database

---

## Prerequisites

### Workspace capabilities
A Unity Catalog–enabled Databricks workspace with:
- **Unity Catalog** (catalog + ability to create schemas, tables, volumes)
- **Databricks SQL Warehouse**
- **Databricks Apps** enabled (for AppKit deployment)
- **AI/BI Genie**
- **MLflow** and **UC Model Registry**
- **Model Serving**
- **Mosaic AI Agent Bricks** (for Knowledge Assistant and MAS)
- **Lakebase** (managed Postgres) for app state

### Local tooling (for the script-driven build path)
- Python 3.9+
- Node.js v22+ (for app development/build)
- Databricks CLI with bundle support (DABs-capable)
- Network egress to public sources (FRED, SEC EDGAR, Federal Reserve) if running fetchers

> In restricted/egress-controlled environments, the repo explicitly notes that the “verified rebuild path” is local; alternatively, copy pre-fetched documents into the governed volume before running SQL builds.

---

## What is *not* in this repo (explicitly)

- **Vector Search**: no vector index definitions or embedding pipelines are included.
- **Lakeflow Pipelines / Delta Live Tables**: not implemented; orchestration is via scripts/jobs and ordered SQL execution.
- **Automated provisioning of Genie/Agent Bricks/Lakebase/Lakeview via DABs**: documented as manual steps.

---

## Reuse guidance (how to adapt safely)

- Treat `{catalog}.{schema}` as the portable namespace boundary; the repo parameterizes these values via configuration and bundle variables.
- Keep the **ordered phase build** (D0 → D10 + checks) intact; downstream app queries assume those curated outputs exist.
- If swapping issuers or narratives, update:
  - Document ingestion scope (EDGAR tickers/CIKs, synthetic docs)
  - Story-check assertions that encode narrative expectations
  - Genie space table scope and app query templates (SQL files used by the app)

---

## Roles and responsibilities (typical)

- **Data Engineer / Analytics Engineer**
  - Runs ingestion + SQL phase builds
  - Maintains story-check gates and table contracts
  - Manages UC permissions and warehouse access

- **ML Engineer / Quant Researcher**
  - Runs MLflow sweeps and selects champion configurations
  - Registers and promotes models in UC
  - Validates serving behavior and model transparency outputs

- **App Developer**
  - Maintains the Databricks App UI/API
  - Integrates Genie and agent endpoints
  - Uses Lakebase for transactional state and auditability

- **Platform Admin / Governance**
  - Provisions Genie spaces, Agent Bricks endpoints, Lakebase resources
  - Ensures UC policies, access controls, and audit requirements are met