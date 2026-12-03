# Knowledge Intelligence Hub — Technical Overview

## 1. Purpose

The **Knowledge Intelligence Hub** is a Databricks App that turns a professional-services firm's scattered, sensitive engagement work into governed, reusable knowledge. It implements a full AI-assisted lifecycle:

```
Intake → Sanitize → Manage & Measure → Discover
```

Only cleared, sanitized assets are discoverable; retrieval is entitlement-aware. All data in the demo is synthetic (a fictional firm, "Meridian Advisory").

---

## 2. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────────────────┐
│                    Unity Catalog — Governance, Entitlements & Lineage                       │
│                                                                                             │
│  ┌──────────────┐   ┌──────────────────────────────────────────────────────────────────┐   │
│  │   Sources    │   │              Lakeflow / SDP Pipeline                             │   │
│  │              │   │  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌─────────────┐  │   │
│  │ KM Portal    │──▶│  │  Bronze  │──▶│  Silver  │──▶│   Gold   │   │  Doc Text   │  │   │
│  │ SharePoint   │   │  │ Raw      │   │ Classified│   │ Cleared  │   │ (parsed +   │  │   │
│  │ Box          │   │  │ Assets   │   │ Sanitized │   │ Health   │   │  summarized)│  │   │
│  │ iManage /    │   │  └──────────┘   └──────────┘   └──────────┘   └─────────────┘  │   │
│  │ NetDocs      │   └──────────────────────────────────────────────────────────────────┘   │
│  │ UC Volume    │                │                │                │                        │
│  │ (PDF docs)   │                ▼                ▼                ▼                        │
│  └──────────────┘   ┌────────────────────────────────────────────────────────────────┐     │
│                     │              Compute & AI Layer                                │     │
│                     │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │     │
│                     │  │ Serverless   │  │  AI Functions│  │  Metric View         │ │     │
│                     │  │ SQL Warehouse│  │ (parse/      │  │  (Knowledge Health   │ │     │
│                     │  │              │  │  classify/   │  │   KPIs)              │ │     │
│                     │  │              │  │  extract)    │  │                      │ │     │
│                     │  └──────────────┘  └──────────────┘  └──────────────────────┘ │     │
│                     │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │     │
│                     │  │   Genie      │  │ Vector Search│  │  Triage Classifier   │ │     │
│                     │  │ (NL Analytics│  │ (Semantic    │  │  (Model Serving,     │ │     │
│                     │  │  + doc text) │  │  Index)      │  │   real-time)         │ │     │
│                     │  └──────────────┘  └──────────────┘  └──────────────────────┘ │     │
│                     └────────────────────────────────────────────────────────────────┘     │
│                                          │                                                  │
│                     ┌────────────────────▼───────────────────────────────────────────┐     │
│                     │                  Lakebase                                      │     │
│                     │          (App State + AI Tags, PostgreSQL)                     │     │
│                     └────────────────────────────────────────────────────────────────┘     │
│                                          │                                                  │
│                     ┌────────────────────▼───────────────────────────────────────────┐     │
│                     │         Knowledge Intelligence Hub (Databricks App)            │     │
│                     │   React/TypeScript client + Express/Node.js server             │     │
│                     │   Modules: Intake · Sanitize · Manage & Measure · Discover     │     │
│                     │   Ask Assistant (Genie tool + Vector Search tool, MLflow trace) │     │
│                     └────────────────────────────────────────────────────────────────┘     │
│                                          │                                                  │
│                     ┌────────────────────▼───────────────────────────────────────────┐     │
│                     │                 Genie One                                      │     │
│                     │         (NL interface, workspace-embedded)                     │     │
│                     └────────────────────────────────────────────────────────────────┘     │
│                                          │                                                  │
│                                     End Users                                               │
│                          (Admins · Consultants · Knowledge Owners)                          │
└─────────────────────────────────────────────────────────────────────────────────────────────┘

────────────────────────────────────────────────────────────────────────────────────────────────
Lakeflow Jobs — Orchestration, Weekly Retraining & Validation (spans all layers above)
────────────────────────────────────────────────────────────────────────────────────────────────
```

---

## 3. Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Lakeflow Pipelines (SDP)** | Bronze → Silver → Gold medallion pipeline; SQL notebooks process raw asset metadata through classification and sanitization stages |
| **Lakeflow Jobs** | Orchestrates the full setup sequence (pipeline → metric view → ML train/score → Genie deploy → Vector Search deploy); weekly triage model retraining; nightly sanitization validation |
| **Unity Catalog** | Single governance layer for all Delta tables, volumes (raw documents), registered ML models, and entitlement enforcement; all assets live in `{catalog}.{schema}` |
| **Serverless SQL Warehouse** | Powers AI Functions (classify, parse, extract), Genie queries, metric view materialization, and the app's analytics queries |
| **AI Functions** | `ai_classify`, `ai_parse_document`, and extraction functions run inside the Silver pipeline to tag assets against the firm taxonomy and detect sensitive entities |
| **Databricks Model Serving** | Hosts the real-time triage classifier endpoint; the app calls it on every new document upload to route it to the correct sanitization queue |
| **MLflow** | Tracks triage model experiments, registers the champion model in Unity Catalog, and traces every agent turn (tool calls, LLM calls, reasoning) — the app's "View trace" link deep-links into the MLflow experiment |
| **Genie (AI/BI)** | A curated Genie space over the Gold tables and metric view provides natural-language analytics ("How many cleared assets per practice?"); the agent's `ask_genie` tool calls this space programmatically |
| **Vector Search** | Semantic index over parsed document text; the agent's `knowledge` tool queries it for document retrieval; entitlement filtering is applied at query time |
| **Lakebase** | PostgreSQL-compatible managed database (Databricks-native); stores all mutable app state: conversations, messages, taxonomy edits, AI tags, feedback, scope overrides, triage labels, activity log |
| **Databricks Apps** | Hosts the full-stack React + Express application; uses AppKit for resource bindings (SQL warehouse, Genie space, Lakebase); OAuth scopes (`model-serving`, `genie`, `sql`) enable on-behalf-of-user calls |
| **Databricks Asset Bundles (DAB)** | Single `databricks.yml` defines and deploys all resources: pipeline, jobs, app, permissions, variables |

---

## 4. Data Flow — Medallion Architecture

### 4.1 Bronze Layer
- **Input:** Raw asset metadata synced from connected sources (KM portal, SharePoint, Box, iManage/NetDocs) and uploaded PDFs stored in a Unity Catalog Volume
- **Processing:** SQL pipeline notebook ingests raw Parquet files from the volume into Delta tables; no transformation — raw fidelity preserved
- **Content:** Asset metadata (title, source system, author, engagement, dates), raw document text (from `ai_parse_document` on PDFs)

### 4.2 Silver Layer
- **Processing:** AI Functions run inside the pipeline:
  - `ai_classify` tags each asset against the five-facet consulting taxonomy (practice, sub-practice, industry, sub-industry, geography)
  - Entity detection identifies sensitive fields (client names, financials, PII, project codenames, competitor names)
  - Triage classifier (Model Serving endpoint) assigns a sanitization route and confidence score
- **Content:** Classified assets with AI taxonomy tags, detected entities, triage route, confidentiality tier

### 4.3 Gold Layer
- **Processing:** Cleared assets (reviewer-approved in the Sanitize module) are promoted; knowledge-health KPIs are computed (freshness score, reuse count, coverage metrics)
- **Content:** Cleared, reusable assets with full taxonomy tags, health scores, and entitlement metadata; feeds Genie, Vector Search, and the Discover module

### 4.4 Document Text Table
- **Processing:** PDFs parsed via `ai_parse_document`; text chunked and summarized
- **Content:** Chunk-level text with asset linkage; indexed by Vector Search for semantic retrieval; also surfaced to Genie for document-grounded Q&A

### 4.5 Metric View
- A dedicated metric view (created by a setup notebook) aggregates Gold-layer KPIs (assets by practice/industry/tier, freshness distribution, reuse rates) for Genie to query and for the Manage & Measure dashboard

---

## 5. Application Architecture

### 5.1 Databricks App Structure

The app is a full-stack TypeScript application:

- **Client:** React 19 + React Router 7, Vite build, Tailwind CSS, shadcn/ui components via `@databricks/appkit-ui`
- **Server:** Express (Node.js), TypeScript, compiled with tsdown; serves the React SPA and all API routes
- **AppKit plugins:** `analytics` (SQL warehouse), `genie` (Genie space), `lakebase` (PostgreSQL), `server` (Express + static serving)

### 5.2 Server-Side Components

| Component | Function |
|---|---|
| **Agent / chat stream** | Streaming SSE endpoint; runs an OpenAI Agents SDK agent with two tools: `ask_genie` (calls the Genie space for structured data queries) and `knowledge` (calls Vector Search for document retrieval); every turn is traced in MLflow |
| **Triage classifier client** | Calls the Model Serving endpoint on document upload; returns route + confidence |
| **Vector Search client** | Queries the semantic index with entitlement filtering; falls back to keyword matching if the index is unavailable |
| **MLflow client** | Creates/resolves the agent's MLflow experiment at boot; attaches human feedback assessments to traces via the MLflow Assessments API |
| **Lakebase (Drizzle ORM)** | All mutable state: conversations, messages, taxonomy (practices/industries/geographies/coverage matrix), AI tags, triage labels, scope overrides, feedback, activity log, demo seed data |
| **SQL Warehouse queries** | Analytics queries for Discover (asset cards, experts, access requests), Manage & Measure KPIs, Intake source stats — all via the AppKit analytics plugin |
| **Auth** | On-behalf-of-user OAuth (forwarded access token from Databricks Apps runtime); the app requests `model-serving`, `genie`, and `sql` scopes |

### 5.3 Application Modules

| Module | Persona | Function |
|---|---|---|
| **Intake** | Knowledge admin | Connect sources (KM portal, SharePoint, Box, iManage/NetDocs); upload documents; every upload triggers real-time triage classification via Model Serving |
| **Sanitize** | Knowledge admin | Review triage route and confidence; AI-assisted redaction (before/after view); entity detection; reviewer decisions feed the weekly retraining job |
| **Manage & Measure** | Knowledge Hub owner | Taxonomy Manager (practices, industries, geographies, coverage matrix); one-click AI re-tagging; curation worklist; knowledge-health KPIs; search ontology; activity log; scope configuration (admin) |
| **Discover** | Consultant, Auditor | Personalized scopes (Narrow / Recommended / Broaden / All); facet filters over AI taxonomy tags; keyword + semantic search; expert finder; Genie One deep link; document viewer |
| **Ask Assistant** | All | Floating chat dock (persistent) + full-page chat view; agent uses Genie for structured queries and Vector Search for documents; reasoning trail visible per message; MLflow trace link per turn; thumbs up/down feedback persisted to Lakebase and MLflow |

---

## 6. AI & ML Components

### 6.1 Triage Classifier
- **Framework:** XGBoost + scikit-learn, tuned with Optuna
- **Training data:** Gold-layer asset features + human-confirmed labels from the Sanitize module (`triage_labels` table in Lakebase)
- **Deployment:** Registered in Unity Catalog Model Registry; served via a Model Serving real-time endpoint
- **Retraining:** Weekly Lakeflow Job retrains on accumulated human labels; promotes only if dual-review recall is at least as good as the current champion

### 6.2 AI Functions (in-pipeline)
- `ai_classify` — tags assets against the five-facet taxonomy during Silver processing
- `ai_parse_document` — extracts text from PDFs stored in Unity Catalog Volumes
- Entity extraction — detects client names, financials, PII, project codenames, competitor names for the Sanitize redaction workflow

### 6.3 Ask Assistant Agent
- Built with the OpenAI Agents SDK (`@openai/agents`)
- Two tools:
  - **`ask_genie`** — submits natural-language questions to the Genie space; Genie translates to SQL against the Gold tables and metric view
  - **`knowledge`** — queries the Vector Search index for semantically relevant document chunks
- Every turn is traced end-to-end in MLflow (root span + child spans per tool call + LLM call)
- Human feedback (thumbs up/down + rationale) is written to Lakebase and attached to the MLflow trace as an Assessment

### 6.4 Vector Search
- Index built over parsed document text (Gold + document text tables)
- Queried by the agent's `knowledge` tool and by the Discover module's semantic search
- Entitlement filtering applied at query time (only cleared, entitled assets returned)
- A validation job checks index convergence nightly and self-heals if the index drifts

---

## 7. Governance & Entitlements

All data assets live in Unity Catalog under a single `{catalog}.{schema}` namespace:

- **Delta tables** for Bronze, Silver, Gold, document text, metric view
- **Unity Catalog Volumes** for raw document files (PDFs, PPTX, DOCX, XLSX)
- **Registered ML model** for the triage classifier (versioned, with champion promotion gating)
- **Vector Search indexes** registered as Unity Catalog objects
- **Entitlement enforcement:** Only cleared assets (lifecycle state = `cleared`) are indexed and discoverable; the app server enforces entitlement checks on every Discover and Vector Search query using the forwarded user OAuth token

---

## 8. Deployment & Orchestration

### 8.1 Databricks Asset Bundle
A single `databricks.yml` defines all resources with parameterized variables (`{catalog}`, `{schema}`, `{warehouse_id}`, etc.):

- **Pipeline:** Bronze → Silver → Gold (serverless, triggered)
- **Setup job:** Pipeline → metric view → triage model train/score → Genie space deploy → Vector Search deploy (sequential with dependencies)
- **Retraining job:** Weekly triage model retrain (Sundays, UTC)
- **Validation job:** Nightly entity DQ, sanitization coverage metrics, Vector Search sync check (paused by default for demo cost control)
- **App:** Databricks App with resource bindings for SQL warehouse, Genie space, and Lakebase

### 8.2 Setup Sequence (cold start)
1. Generate synthetic data locally (Python data generation scripts)
2. Upload document corpus and previews to Unity Catalog Volumes
3. Create Lakebase project and database (shell scripts)
4. Build the app locally (`npm run build:source`)
5. `databricks bundle deploy` — syncs all resources
6. Run the setup job — pipeline → ML → Genie → Vector Search
7. Build document tables and Vector Search index
8. Grant app service principal permissions
9. Start the app

### 8.3 Teardown
An idempotent teardown script removes all demo resources in order: app → jobs → pipeline → Model Serving endpoint → Vector Search indexes and endpoint → Genie space → Unity Catalog schema → Lakebase project. Supports `--keep-data` and `--keep-lakebase` flags.

---

## 9. Prerequisites

### Databricks Workspace
- Unity Catalog enabled
- Serverless compute available
- Serverless SQL warehouse
- Databricks Apps enabled
- Lakebase (PostgreSQL) available
- Vector Search enabled
- Model Serving enabled
- AI Functions enabled (`ai_classify`, `ai_parse_document`)
- Genie (AI/BI) enabled

### Local Development
- Databricks CLI v1.0+
- Node.js 20+
- Python 3.11+
- `psql` (for Lakebase setup scripts)
- A Databricks CLI profile with sufficient permissions to deploy bundles, create jobs, register models, and manage apps

### Permissions
- The deploying user needs `CREATE` on the target catalog/schema, `CAN_MANAGE` on the workspace app, and the ability to create Model Serving endpoints and Vector Search endpoints
- The app service principal needs `CAN_QUERY` on the triage endpoint and `CAN_CONNECT_AND_CREATE` on the Lakebase database

---

## 10. Key Design Decisions

| Decision | Rationale |
|---|---|
| **Lakebase for app state** | Mutable, transactional state (conversations, taxonomy edits, triage labels, feedback) needs ACID guarantees and low-latency reads; Lakebase provides a managed PostgreSQL instance co-located with the Databricks platform, eliminating external database dependencies |
| **Genie as the analytics tool** | Rather than writing bespoke SQL for every analytics question, the agent delegates structured data queries to Genie, which translates natural language to SQL against the Gold tables — demonstrating Genie's role as a reusable analytics layer |
| **Vector Search for document retrieval** | Semantic search over document chunks enables the agent to find relevant prior work even when the user's query doesn't match exact keywords; entitlement filtering at the index level enforces governance |
| **MLflow tracing** | Every agent turn is traced end-to-end; human feedback is attached as MLflow Assessments — demonstrating the full observability and evaluation loop on Databricks |
| **Weekly retraining loop** | Human reviewer decisions in the Sanitize module accumulate as labeled training data; the weekly job retrains the triage classifier on this feedback, closing the human-in-the-loop improvement cycle |
| **Medallion architecture** | Bronze preserves raw fidelity; Silver adds AI classification and entity detection; Gold contains only cleared, health-scored assets — enforcing the governance principle that nothing is discoverable until it has been reviewed |