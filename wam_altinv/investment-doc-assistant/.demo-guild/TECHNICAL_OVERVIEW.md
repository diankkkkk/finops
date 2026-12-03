# Technical Overview: Investment Document Knowledge Assistant

## Overview

The Investment Document Knowledge Assistant is a Retrieval-Augmented Generation (RAG) application purpose-built for the wealth and asset management / alternative investments sub-industry. It enables investment analysts to upload deal documents (articles of incorporation, credit agreements, amendments, intercreditor agreements, etc.) and query them in natural language. The system performs cross-document temporal reasoning — correctly identifying that later amendments supersede original agreements — and returns answers with source citations linking back to the originating PDF passages.

The solution is built entirely on Databricks, with no data egressing to external frontier model providers. All governance is centralized through Unity Catalog.

---

## Business Context

Private investing is document-intensive. A single deal can accumulate dozens of documents over its lifecycle. Answering a question such as "what is the current leverage covenant?" requires reading multiple documents, identifying which terms have been amended, and synthesizing the current state. This application reduces that process from 30–45 minutes of manual searching to seconds, with citations that allow analysts to verify any answer with one click.

**Target personas:** equity investors, bridge financing investors, investment banks, distressed credit analysts, loan workout and restructuring teams, portfolio managers monitoring covenant compliance, and LP vehicles investing in private side-pockets.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        ANALYST BROWSER                                  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTPS
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    DATABRICKS APPS (Streamlit)                          │
│                                                                         │
│  ┌─────────────────────┐        ┌──────────────────────────────────┐   │
│  │   Sidebar Component  │        │        Chat Component            │   │
│  │  - PDF file upload   │        │  - Conversation history          │   │
│  │  - Issuer / doc-type │        │  - Citation rendering            │   │
│  │    metadata input    │        │  - Source text fragments         │   │
│  │  - Document inventory│        └──────────────┬───────────────────┘   │
│  └──────────┬──────────┘                        │                       │
└─────────────┼─────────────────────────────────── ┼─────────────────────┘
              │ Databricks SDK                      │ OpenAI-compatible
              │ Files API                           │ Responses API
              ▼                                     ▼
┌─────────────────────────┐          ┌──────────────────────────────────┐
│   UNITY CATALOG VOLUME  │          │  KNOWLEDGE ASSISTANT ENDPOINT    │
│   (PDF document store)  │          │  (Agent Bricks / Model Serving)  │
└──────────┬──────────────┘          └──────────────┬───────────────────┘
           │ Databricks SDK                          │ Vector Search query
           │ Jobs API (run_now)                      ▼
           ▼                          ┌──────────────────────────────────┐
┌─────────────────────────┐          │   VECTOR SEARCH INDEX            │
│  DATABRICKS WORKFLOW    │          │   (Delta Sync, managed           │
│  (Ingestion Notebook)   │          │    embeddings)                   │
│                         │          └──────────────┬───────────────────┘
│  1. Extract text (pypdf)│                         │ auto-sync
│  2. Section-aware chunk │                         ▼
│  3. Write → Delta table │◄────────┐  ┌──────────────────────────────────┐
└─────────────────────────┘         │  │   DELTA TABLE (chunks)           │
                                    │  │   Unity Catalog governed         │
                                    │  │   CDF enabled for VS sync        │
                                    └──┤   {catalog}.{schema}             │
                                       └──────────────────────────────────┘
```

### Data Flow Summary

```
PDF Upload
  → Unity Catalog Volume (raw PDF storage)
  → Databricks Workflow triggered via Jobs API (chunking notebook)
  → Delta Table (chunk records with metadata, CDF enabled)
  → Vector Search Index (Delta Sync, auto-embedding via managed model)
  → Knowledge Assistant endpoint (Instructed Retriever over VS index)
  → Streamlit Chat UI (answer + citations with clickable source links)
```

---

## Components

### 1. Databricks Apps — Streamlit Web Application

The user-facing interface is a Streamlit application deployed and hosted as a **Databricks App**. It provides:

- **Chat interface:** Conversational Q&A with conversation history, citation rendering (clickable links to source PDFs), and quoted text fragments from source passages.
- **Document upload sidebar:** PDF file upload with analyst-supplied metadata (issuer/borrower name, document type). Validates inputs, uploads the file to a Unity Catalog Volume via the Databricks SDK Files API, triggers the ingestion Workflow, and polls job status — all within the UI.
- **Document inventory panel:** Queries the Delta chunks table via Databricks SQL to display all currently indexed documents.
- **Assets pane:** Deep links to the underlying Delta table, UC Volume, Vector Search index, Knowledge Assistant endpoint, and ingestion job in the workspace UI.

Authentication is handled transparently by the Databricks SDK using the App's service principal credentials.

### 2. Unity Catalog Volume — Document Store

Uploaded PDF files are stored in a **Unity Catalog Volume**. The Volume path is passed as a parameter to the ingestion Workflow. Unity Catalog governs access to the Volume; the App's service principal is granted `READ VOLUME` and `WRITE VOLUME` privileges. The FUSE mount provided by Unity Catalog Volumes allows the ingestion notebook to read PDFs using standard file I/O.

### 3. Databricks Workflows — Document Ingestion Job

A **Databricks Workflow** (notebook-based job) handles all document processing. It is triggered on-demand by the Streamlit app via the Databricks SDK Jobs API (`run_now`), with notebook parameters supplying the file path, issuer, document type, and target catalog/schema.

The notebook performs:

1. **PDF text extraction** using `pypdf`, reading the file directly from the Unity Catalog Volume FUSE mount.
2. **Section-aware chunking:** Splits on legal structural markers (ARTICLE, Section N.N, lettered subsections) to preserve semantic boundaries. Falls back to paragraph-based splitting if no section markers are detected. Enforces minimum (50 chars) and maximum (3,000 chars) chunk sizes, with sentence-boundary splitting for oversized chunks.
3. **Delta write:** Appends chunk records (chunk ID, chunk text, issuer, document type, source filename, full UC Volume URI, ingestion timestamp) to the governed Delta table with Change Data Feed enabled.
4. **Index sync trigger:** Calls the Vector Search SDK to trigger an immediate sync of the Delta Sync index after writing.

The job environment installs `pypdf` at runtime via the bundle's environment spec.

### 4. Unity Catalog — Governance Layer

**Unity Catalog** provides the central governance surface for all data assets:

- **Delta Table** (`{catalog}.{schema}`): Stores document chunks. Change Data Feed (CDF) is enabled, which is required for Vector Search Delta Sync. The table schema includes `chunk_id`, `chunk_text`, `issuer`, `doc_type`, `source_file`, `doc_uri`, and `created_at`.
- **Volume** (`{catalog}.{schema}`): Stores raw uploaded PDFs.
- **Vector Search Index** (`{catalog}.{schema}`): Registered as a Unity Catalog object; permissions are managed alongside other data assets.
- **Permissions:** A dedicated setup script grants the App's service principal `USE CATALOG`, `USE SCHEMA`, `READ/WRITE VOLUME`, `SELECT`, and `MODIFY` on the relevant objects. All permissions are applied through Unity Catalog's single permission surface.
- **Tagging:** All UC objects and serving endpoints are tagged with Demo Guild metadata for discoverability and cost attribution.

### 5. Databricks Vector Search — Embedding and Retrieval

A **Vector Search** index is created as a **Delta Sync** index over the chunks Delta table. Key characteristics:

- **Sync mode:** Continuous pipeline — the index updates automatically as new rows are appended to the Delta table (aided by CDF). The ingestion notebook also triggers an explicit sync after each write.
- **Managed embeddings:** The index uses a Databricks-managed embedding model endpoint (GTE-Large, as configured at setup time) to generate embeddings for the `chunk_text` column. No external embedding API calls are required.
- **Doc URI column:** Each chunk stores the full Unity Catalog Volume path to its source PDF (`doc_uri`), enabling the Knowledge Assistant to generate clickable citations.
- **Vector Search Endpoint:** A dedicated Vector Search endpoint hosts the index. The setup script reuses an existing endpoint if one is present, or creates a new one.

### 6. Knowledge Assistant (Agent Bricks) — RAG Agent

The **Knowledge Assistant** is a Databricks Agent Bricks agent created through the workspace Agents UI. It uses the **Instructed Retriever** architecture:

- **Knowledge source:** The Vector Search index, configured with the `chunk_text` column for retrieval and the `doc_uri` column for citation attribution.
- **System prompt:** Instructs the LLM to always search the knowledge source before answering, synthesize across multiple documents, apply temporal reasoning (later amendments supersede originals), state current vs. original values for time-sensitive queries, and format citations with document type, issuer, and source file.
- **LLM backbone:** Configured to use a Databricks-hosted foundation model (e.g., Meta Llama 3.1 405B Instruct or best available model in the workspace).
- **Endpoint:** Deployed as a **Model Serving** endpoint, exposed via the standard Databricks serving-endpoints API. The Streamlit app calls it using the OpenAI-compatible Responses API (`client.responses.create`), authenticating with a token obtained from the Databricks SDK.

> **Note:** The Knowledge Assistant endpoint is created manually through the workspace Agents UI (not via the Databricks Asset Bundle), because Agent Bricks agents are not currently a bundle-managed resource type.

### 7. Databricks Asset Bundle (DABs) — Deployment Automation

A **Databricks Asset Bundle** (`databricks.yml`) manages deployment of:

- The **Databricks App** (source code path, permissions)
- The **ingestion Workflow job** (notebook task, environment spec with `pypdf` dependency, Demo Guild tags)

The bundle supports multiple deployment targets (`dev`, `fins-dev`, `fins-prod`) with variable substitution for catalog and schema names, allowing any SA to deploy into their own workspace with a single CLI command.

### 8. Setup, Configuration, and Teardown Scripts

Four Python utility scripts (using the Databricks SDK) handle the lifecycle of resources that are outside the bundle:

- **Setup script:** Creates the UC schema, Delta table (with CDF), UC Volume, Vector Search endpoint (or reuses an existing one), and Vector Search index. Applies Demo Guild tags to all resources. Idempotent.
- **Configuration script:** Resolves the SQL warehouse ID and ingestion job ID from the workspace, then writes the application configuration file (`app.yaml`) with all required environment variables.
- **Permissions script:** Grants the App's service principal all required UC, job, Vector Search endpoint, and serving endpoint permissions. Also applies Demo Guild tags to the Knowledge Assistant endpoint.
- **Teardown script:** Removes all setup-created resources in reverse dependency order (VS index → VS endpoint → Delta table → UC Volume → schema → warehouse). Catalog is never dropped. The Knowledge Assistant endpoint must be deleted manually in the UI (or via an explicit opt-in flag).

---

## Data Model

### Chunks Delta Table (`{catalog}.{schema}`)

| Column | Type | Description |
|---|---|---|
| `chunk_id` | STRING (NOT NULL) | Unique identifier in `{issuer}_{doc_type}_{index}` format |
| `chunk_text` | STRING (NOT NULL) | Chunk content (50–3,000 characters) |
| `issuer` | STRING (NOT NULL) | Borrower or company name supplied at upload |
| `doc_type` | STRING (NOT NULL) | Document type supplied at upload |
| `source_file` | STRING (NOT NULL) | Original PDF filename |
| `doc_uri` | STRING | Full Unity Catalog Volume path to source PDF (used for citations) |
| `created_at` | TIMESTAMP | Ingestion timestamp |

**Table properties:** `delta.enableChangeDataFeed = true` (required for Vector Search Delta Sync).

### Vector Search Index (`{catalog}.{schema}`)

- **Type:** Delta Sync (continuous pipeline)
- **Primary key:** `chunk_id`
- **Embedding column:** `chunk_text` (managed embedding model)
- **Doc URI column:** `doc_uri` (surfaces clickable citations in the Knowledge Assistant)

---

## Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Databricks Apps** | Hosts the Streamlit analyst interface; provides service principal identity for all SDK calls |
| **Unity Catalog (Tables)** | Stores document chunks as a governed Delta table with CDF |
| **Unity Catalog (Volumes)** | Stores raw uploaded PDF files; FUSE-mounted for notebook access |
| **Unity Catalog (Governance)** | Single permission surface for all data assets; tagging for discoverability |
| **Databricks Vector Search** | Delta Sync index with managed embeddings; powers semantic retrieval |
| **Agent Bricks / Knowledge Assistant** | Instructed Retriever RAG agent with temporal reasoning system prompt |
| **Model Serving** | Hosts the Knowledge Assistant as a queryable endpoint (OpenAI-compatible API) |
| **Databricks Workflows** | On-demand notebook job for PDF extraction, chunking, and Delta writes |
| **Databricks Asset Bundles (DABs)** | Deploys the App and ingestion job; multi-target (dev/fins-dev/fins-prod) |
| **Databricks SDK (Python)** | Used throughout: file upload, job triggering, SQL execution, permissions, VS sync |
| **Databricks SQL (Serverless Warehouse)** | Executes DDL (schema/table/volume creation), GRANT statements, and document inventory queries |

> **MLflow / Lakeflow Pipelines:** These products are not used in this demo. The ingestion pipeline is implemented as a Databricks Workflow notebook job rather than a Lakeflow (DLT) pipeline. MLflow is not used for model tracking, as the Knowledge Assistant is configured through the Agents UI rather than trained or registered via MLflow.

---

## Chunking Strategy

Legal documents present a specific challenge: PDF text extraction typically produces single-newline-separated lines with no blank-line paragraph breaks, causing naive paragraph splitting to produce one enormous chunk. This demo addresses that with a **section-aware chunker**:

1. **Primary strategy:** Split on legal structural markers — `ARTICLE [Roman numeral]`, `Section N.N`, `(a) [Uppercase]`, `(i) [Roman numeral]` — which are reliably present in incorporation documents and credit agreements.
2. **Fallback:** If no section boundaries are detected, fall back to double-newline paragraph splitting.
3. **Size enforcement:** Chunks shorter than 50 characters are merged into the preceding chunk. Chunks longer than 3,000 characters are split further at sentence boundaries (period + space + uppercase letter), avoiding splits on abbreviations.

This approach preserves semantic boundaries aligned with legal document structure, improving retrieval precision.

---

## Temporal Reasoning

The Knowledge Assistant's system prompt explicitly instructs the LLM to:

- Treat later-dated documents as superseding earlier ones
- When answering questions about "current" terms, identify the most recent amendment that modified those terms
- State the current value, when it was amended, and the original value for context

This is demonstrated with synthetic sample documents: an original certificate of incorporation (Series A only, 1.0× liquidation preference) and an amended/restated certificate (adds senior Series B with 1.5× liquidation preference). The assistant correctly synthesizes the current capital structure from both documents.

---

## Prerequisites

### Workspace Requirements

- Databricks workspace with **Unity Catalog** enabled
- Permission to create catalogs, schemas, tables, volumes, and serving endpoints
- A **Vector Search** endpoint available (or permission to create one)
- Access to **Databricks Apps** (to deploy the Streamlit application)
- Access to **Agent Bricks / Agents UI** (to create the Knowledge Assistant)
- A **SQL Warehouse** available (serverless preferred; setup script reuses an existing one or creates a new one)

### Local Development Requirements

- Python 3.9+
- Databricks CLI installed and configured (`databricks auth login`)
- `databricks-sdk`, `streamlit`, `openai`, `requests`, `python-dotenv` (see `requirements.txt`)
- `reportlab` only if regenerating synthetic sample PDFs (not required at runtime)

### Deployment Order

1. Run the **setup script** → creates UC schema, Delta table, Volume, VS endpoint, VS index
2. Create the **Knowledge Assistant** manually in the Agents UI → copy the endpoint URL
3. Run the **configuration script** → writes `app.yaml` with resolved resource IDs
4. Run `databricks bundle deploy` → deploys the App and ingestion job via DABs
5. Run `databricks apps deploy` → activates the App
6. Run the **permissions script** → grants the App service principal all required access
7. Upload sample documents through the App UI and begin querying