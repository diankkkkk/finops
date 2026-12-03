# SherlockAML (Agentic AML) — Technical Overview

## Purpose and target users

SherlockAML is an **agentic Anti–Money Laundering (AML) investigation workspace** built on the **Databricks Data Intelligence Platform**. It is designed to reduce the manual effort of investigating transaction-monitoring alerts by consolidating data, enabling governed analytics, and augmenting investigators with AI agents that can retrieve evidence, analyze patterns, and draft SAR narratives.

**Primary personas supported by the solution:**
- **AML Investigator / Analyst**: triage alerts, review transactions, explore entity networks, compile evidence, and draft SAR narratives.
- **AML Executive / Unit Lead**: monitor program KPIs, backlog, and outcomes via an executive dashboard and conversational analytics.

> Note: The repo includes a complete reference implementation (data generation + app). It does **not** include connectors to real bank source systems; the data pipeline generates **synthetic** AML data.

---

## Databricks products used

### Core Lakehouse & Governance
- **Unity Catalog (UC)**  
  Governs all structured tables and unstructured documents (Volumes). The app reads from UC-governed objects and relies on UC grants for access control.

- **Delta Lake tables**  
  The pipeline creates multiple Delta tables representing customers, accounts, transactions, alerts, cases, SAR filings, watchlist results, and graph tables.

- **UC Volumes**  
  Stores the unstructured “knowledge base” documents (e.g., EDD memos, adverse media reports, SAR narratives, case notes). These are used as sources for Knowledge Assistants.

### Data Engineering & Orchestration
- **Databricks Asset Bundles (DAB)**  
  The repo is packaged as **two bundles**:
  1. A **data bundle** that deploys a multi-task Job to generate data, build graph artifacts, create a dashboard, and provision agents.
  2. An **app bundle** that deploys a Databricks App (FastAPI backend + static React frontend).

- **Databricks Workflows (Jobs)**  
  Orchestrates the end-to-end pipeline as sequential tasks (dashboard processing → data generation → screening → graph model → knowledge base → agent provisioning), plus a separate teardown job.

- **Serverless compute for Jobs**  
  The data bundle is configured to run tasks on serverless compute.

> Lakeflow Pipelines / Delta Live Tables are **not** used in this repo; orchestration is implemented via Workflows Jobs.

### BI & Dashboards
- **Lakeview Dashboards**  
  An executive dashboard is deployed from a parameterized template that is rendered for the target `{catalog}.{schema}` at deploy time. The app embeds this dashboard for the executive surface.

### AI & Agentic Capabilities
- **Agent Bricks**
  - **Knowledge Assistants (KAs)**: RAG over UC Volume documents (EDD memos, adverse media, SAR narratives, case notes, correspondence, policies).
  - **Genie Spaces**: conversational analytics over curated tables for executive views (e.g., “Alert360” and “Case360” style spaces).
  - **Supervisor Agent (Multi-Agent Supervisor)**: orchestrates multiple sub-agents (KAs + Genie Spaces + optional external MCP tool) and is invoked by the app for investigation chat and SAR narrative drafting.

- **Model Serving (Serving Endpoints)**  
  The Supervisor Agent is accessed through a Databricks serving endpoint. The app is granted `CAN_QUERY` on that endpoint via Apps resource bindings.

- **Vector Search**
  - A **Vector Search endpoint** and **Delta Sync index** are provisioned for semantic search over graph nodes.
  - The app’s “semantic graph search” uses Vector Search to retrieve relevant nodes, then pulls subgraphs from graph tables.

- **AI Gateway (OpenAI-compatible)**
  - The app uses an OpenAI-compatible client pointed at **Databricks AI Gateway** for:
    - query rewriting for semantic graph search
    - short natural-language summaries of search results

> MLflow is referenced indirectly via the AI Gateway URL pattern used by the app, but the repo does **not** define MLflow experiments, model training, or model registry workflows.

### Optional: Low-latency Graph Reads
- **Lakebase (managed Postgres) — optional**
  - The app can route graph queries to Lakebase for sub-10ms reads.
  - If Lakebase is unavailable, the app falls back to SQL Warehouse queries against Delta tables.

---

## Solution components

### 1) Data bundle (synthetic data + AI resource provisioning)

**Responsibilities**
- Generate synthetic AML domain data (customers, accounts, transactions, alerts, cases, SAR filings, watchlist results).
- Build graph representations in Delta tables (`graph_nodes`, `graph_edges`) and additional graph features.
- Generate unstructured knowledge base documents into a UC Volume.
- Provision Vector Search endpoint + Delta Sync index for semantic graph search.
- Provision the full agent graph (KAs, Genie Spaces, Supervisor Agent), optionally including an external MCP server connection.

**Key outputs**
- Structured tables in `{catalog}.{schema}` (multiple domain tables + graph tables).
- Knowledge base documents in a UC Volume under `{catalog}.{schema}`.
- A Lakeview executive dashboard.
- Agent resources (KAs, Genie Spaces, Supervisor Agent) and Vector Search resources.

### 2) App bundle (Databricks App: FastAPI + React)

**Responsibilities**
- Provide three user-facing surfaces:
  - **Executive Overview** (embeds Lakeview dashboard + executive KPIs)
  - **Alert Investigation** (alert details, transactions, metrics, evidence, SAR drafting)
  - **Graph Explorer** (graph visualization + semantic search)
- Provide API endpoints for:
  - SQL Warehouse queries over UC tables
  - Supervisor Agent chat (including streaming)
  - SAR narrative generation + SAR PDF generation
  - Graph retrieval from Delta tables (or Lakebase)
  - Semantic graph search (Vector Search + AI Gateway summarization)
  - Dashboard embedding token flow

**Authentication model**
- Runs as a **Databricks App service principal** using **OAuth M2M** (client ID/secret injected by Apps runtime).
- PAT token is supported only as a fallback for local development.

---

## Data flow (medallion-style framing)

This repo does not explicitly implement a Bronze/Silver/Gold medallion architecture with separate layers and naming conventions. However, the pipeline can be described in medallion terms conceptually:

- **Bronze (raw-ish synthetic generation)**  
  Synthetic base entities and events are created (customers, accounts, transactions, alerts, cases, SAR filings).

- **Silver (enrichment / screening / derived features)**  
  Watchlist screening results and derived features are produced; relationships are shaped into graph-ready structures.

- **Gold (serving / semantic / agent-ready)**  
  - Graph tables (`graph_nodes`, `graph_edges`) used by the app’s graph explorer.
  - Knowledge base documents stored in UC Volumes and indexed by Knowledge Assistants.
  - Vector Search Delta Sync index over graph node descriptions for semantic retrieval.
  - Lakeview dashboard datasets for executive reporting.

---

## Architecture (end-to-end)

```text
                    ┌─────────────────────────────────────────────────────┐
                    │                 Databricks Workspace                │
                    │                                                     │
                    │  ┌───────────────┐        ┌──────────────────────┐ │
User (Analyst/Exec) ───► Databricks App │  HTTPS │  FastAPI Backend      │ │
                    │  │ (React UI)     │◄──────►│  (APIs)              │ │
                    │  └───────────────┘        └─────────┬────────────┘ │
                    │                                      │              │
                    │                                      │ SQL          │
                    │                                      ▼              │
                    │                           ┌──────────────────────┐ │
                    │                           │ SQL Warehouse         │ │
                    │                           │ (queries Delta tables)│ │
                    │                           └─────────┬────────────┘ │
                    │                                      │              │
                    │                                      ▼              │
                    │                           ┌──────────────────────┐ │
                    │                           │ Unity Catalog         │ │
                    │                           │ - Delta tables        │ │
                    │                           │ - Volumes (docs)      │ │
                    │                           └─────────┬────────────┘ │
                    │                                      │              │
                    │     Agentic path                     │ RAG sources  │
                    │  ┌──────────────────────┐            │              │
                    │  │ Model Serving        │            │              │
                    │  │ (Supervisor Agent)   │◄───────────┘              │
                    │  └─────────┬────────────┘                           │
                    │            │ orchestrates                            │
                    │            ▼                                         │
                    │   ┌───────────────────────────────┐                 │
                    │   │ Agent Bricks sub-agents        │                 │
                    │   │ - Knowledge Assistants (RAG)   │                 │
                    │   │ - Genie Spaces (table chat)    │                 │
                    │   │ - Optional external MCP tool   │                 │
                    │   └───────────────────────────────┘                 │
                    │                                                     │
                    │  Semantic graph search path                          │
                    │   ┌───────────────────────────────┐                 │
                    │   │ Vector Search (Delta Sync)     │                 │
                    │   └─────────┬─────────────────────┘                 │
                    │             │ top matches                             │
                    │             ▼                                         │
                    │   ┌───────────────────────────────┐                 │
                    │   │ Graph tables (nodes/edges)     │                 │
                    │   └───────────────────────────────┘                 │
                    │                                                     │
                    │  Optional low-latency graph reads                    │
                    │   ┌───────────────────────────────┐                 │
                    │   │ Lakebase Postgres (optional)   │                 │
                    │   └───────────────────────────────┘                 │
                    └─────────────────────────────────────────────────────┘
```

---

## Pipeline orchestration (data bundle)

The data bundle deploys a **multi-task Workflow Job** with tasks that run in order. At a high level:

1. **Render the Lakeview dashboard template**  
   A preprocessing step replaces `{catalog}` and `{schema}` placeholders in the dashboard JSON template before deployment.

2. **Generate base synthetic data**  
   Creates or replaces core AML tables.

3. **Watchlist screening**  
   Produces watchlist match outputs used for investigation and risk context.

4. **Graph model creation**  
   Builds graph tables (`graph_nodes`, `graph_edges`) used by the graph explorer.

5. **Knowledge base generation**  
   Generates unstructured documents (e.g., SAR narratives, EDD memos, adverse media) into a UC Volume.

6. **Provision agents**  
   Idempotently creates:
   - multiple Knowledge Assistants (each pointing at specific UC Volume folders)
   - multiple Genie Spaces (each configured with a set of UC tables)
   - a Supervisor Agent wiring them together
   - optional external MCP connection (requires a Databricks secret containing an API key)

In parallel with graph modeling, the job also provisions:
- **Vector Search endpoint + Delta Sync index** for semantic graph search.

---

## App runtime behavior (app bundle)

### SQL access pattern
- The FastAPI backend uses the **Databricks SQL Connector** to query a **SQL Warehouse**.
- Authentication uses an **OAuth service principal credentials provider** when running as a Databricks App.

### Agent chat & SAR drafting
- The app calls the **Supervisor Agent serving endpoint** using OAuth tokens.
- Supports both:
  - standard request/response chat
  - **SSE streaming** chat, mapping agent/tool events into user-friendly activity updates

### Graph explorer
Two complementary graph capabilities are implemented:

1. **Deterministic graph retrieval**
   - Queries `graph_nodes` and `graph_edges` to build a Cytoscape-friendly graph payload.
   - Supports depth-limited expansion and edge deduplication.
   - Can route reads through **Lakebase** when enabled.

2. **Semantic graph search**
   - Uses **Vector Search** to find relevant nodes based on natural language queries.
   - Pulls a subgraph around matched nodes from graph tables.
   - Uses **AI Gateway** to rewrite queries and generate a short summary.

### Dashboard embedding
- The app implements a token flow to embed a **published Lakeview dashboard**.
- The dashboard must be shared with the app’s service principal with appropriate permissions (the repo notes this as a manual step).

---

## Governance & security model

### Unity Catalog governance
- Tables and volumes are created under a user-specified `{catalog}.{schema}`.
- The app’s service principal is granted:
  - `USE_CATALOG` on the catalog
  - `USE_SCHEMA`, `SELECT`, and `READ_VOLUME` on the schema

### Principle of least privilege (demo posture)
- The app binds to:
  - a SQL Warehouse resource (`CAN_USE`)
  - a serving endpoint resource (`CAN_QUERY`)
- Secrets are used only for the optional external MCP integration (API key stored in a Databricks secret scope).

---

## Prerequisites

### Workspace features
To run the full demo as implemented in the repo, the target workspace must have:
- **Unity Catalog enabled**
- **Serverless compute for Jobs**
- **SQL Warehouse** available (and deployer has `CAN_USE`)
- **Databricks Apps** enabled (for hosting the FastAPI + React app)
- **Agent Bricks** enabled:
  - Knowledge Assistants
  - Supervisor Agents
- **Genie** enabled (Genie Spaces / data rooms)
- **Vector Search** enabled (endpoint + Delta Sync index provisioning)

Optional:
- **Lakebase** enabled if you want Postgres-backed graph reads.

### Deployer permissions
The deployer needs permissions to:
- Create and manage objects in the target `{catalog}.{schema}`
- Create Jobs and Dashboards
- Create Agent resources (KAs, Genie Spaces, Supervisor Agent)
- Create Vector Search endpoint/index
- Grant the app service principal access to UC objects (or otherwise ensure equivalent grants exist)

### Local tooling
- Databricks CLI (recent version; repo guidance indicates a modern CLI is required)
- A configured CLI profile for the target workspace

---

## What is *not* present in this repo (explicitly)

- No ingestion from real banking systems (core banking, KYC, sanctions vendors, etc.). Data is synthetic.
- No Lakeflow Pipelines / Delta Live Tables implementation.
- No explicit ML training pipeline, feature store usage, or MLflow model lifecycle (beyond AI Gateway usage patterns).
- No production-grade document upload persistence to UC Volumes (the app includes upload/note endpoints but they are implemented as demo-style stubs/logging rather than a full write path).

---

## Deployment dependencies between bundles (conceptual)

The solution is deployed in two stages:

1. **Deploy and run the data bundle**  
   Produces the UC tables/volumes, dashboard, Vector Search resources, and agent graph.

2. **Deploy the app bundle**  
   Configured to point at:
   - the same `{catalog}` and `{schema}`
   - the SQL Warehouse used for queries
   - the Supervisor Agent serving endpoint invocation URL
   - the Lakeview dashboard ID for embedding

Use placeholders like `{catalog}`, `{schema}`, `{warehouse_id}`, `{dashboard_id}`, and `{mas_endpoint_url}` when documenting commands or configuration.

---

## Operational considerations (demo-ready behaviors)

- **Idempotent provisioning**: agent provisioning and Vector Search provisioning are designed to skip existing resources by name.
- **Graceful degradation**:
  - If the Supervisor Agent endpoint is not configured, SAR narrative generation falls back to a template narrative.
  - If Lakebase is enabled but fails, graph queries fall back to SQL Warehouse reads.
- **Teardown support**:
  - A teardown workflow removes runtime-created resources that bundle destroy cannot reach (agents, Vector Search, and the UC schema contents).

---

## Appendix: Key logical data artifacts (no concrete names)

### Structured (Delta) artifacts
- Entity tables: customers, accounts, transactions
- AML workflow tables: alerts, cases, SAR filings, audit logs
- Screening outputs: watchlist results
- Graph artifacts: graph nodes, graph edges, graph features
- Vector Search source table for embeddings (derived from graph nodes)

### Unstructured artifacts (UC Volumes)
- EDD memos
- Adverse media reports
- SAR narratives
- Case notes
- Correspondence
- Policies and regulations documents

These are used as Knowledge Assistant sources and are governed by UC permissions.

---

*This document is intended as a reusable technical reference for the FINS Demo Guild. Replace all environment-specific values with placeholders (e.g., `{catalog}.{schema}`) when adapting to a new workspace.*