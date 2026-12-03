# Investment Document Knowledge Assistant — Setup Guide

## Overview

This demo deploys a Retrieval-Augmented Generation (RAG) application on Databricks that enables investment analysts to upload deal documents (e.g., articles of incorporation, credit agreements, amendments) and query them in natural language. The system uses **Databricks Vector Search** for semantic retrieval, **Databricks Agent Bricks (Knowledge Assistants)** for reasoning and citation generation, **Databricks Workflows** for document ingestion, and **Databricks Apps** (Streamlit) as the analyst-facing interface. All data remains within the Databricks platform and is governed by **Unity Catalog**.

### Databricks Products Used

| Product | Role |
|---|---|
| Unity Catalog (Volumes, Tables) | Document storage, chunk storage, access governance |
| Delta Lake (with Change Data Feed) | Chunk table backing Vector Search sync |
| Vector Search (Delta Sync, managed embeddings) | Semantic index over document chunks |
| Agent Bricks / Knowledge Assistants | Instructed retriever + LLM reasoning with citations |
| Databricks Workflows (Jobs) | Async PDF parsing, chunking, and Delta writes |
| Databricks Apps | Streamlit hosting for the analyst UI |
| Databricks SQL Warehouse | DDL execution and document inventory queries |
| Databricks SDK | File upload, job triggering, permission grants |

---

## Architecture Summary

```
PDF Upload (App UI)
    → Unity Catalog Volume
    → Databricks Workflow (PDF parse → section-aware chunking → Delta append)
    → Delta Table (Change Data Feed enabled)
    → Vector Search Index (Delta Sync, continuous, managed embeddings)
    → Knowledge Assistant (Agent Bricks, Instructed Retriever)
    → Streamlit Chat UI (Databricks App, with citations)
```

---

## Prerequisites

Before starting, confirm you have:

- Python 3.9 or later
- [Databricks CLI](https://docs.databricks.com/dev-tools/cli/index.html) installed and configured
- Access to a Databricks workspace with:
  - Unity Catalog enabled
  - Permission to create schemas, tables, volumes, and serving endpoints
  - Permission to create and run Databricks Workflows
  - Permission to deploy Databricks Apps
- A Unity Catalog **catalog** already created (the setup scripts do not create the catalog itself)

---

## Step-by-Step Setup

### Step 1 — Clone the Repository

```bash
git clone <repo-url>
cd <repo-directory>
```

### Step 2 — Install Python Dependencies

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

> **Note:** `reportlab` (listed in `requirements.txt`) is only needed to regenerate synthetic sample PDFs. It is not required by the application at runtime.

### Step 3 — Authenticate with Your Workspace

```bash
databricks auth login --host https://<your-workspace>.cloud.databricks.com
```

Confirm authentication:

```bash
databricks current-user me
```

### Step 4 — Provision Infrastructure (`setup.py`)

The setup script creates all Unity Catalog and Vector Search resources. It is **idempotent** — existing resources are reused rather than recreated. It also applies Demo Guild tags to all created resources.

**Resources created:**

| Resource | Notes |
|---|---|
| UC Schema | `{catalog}.{schema}` |
| Delta Table | `{catalog}.{schema}.loan_chunks` (Change Data Feed enabled) |
| UC Volume | `{catalog}.{schema}.loan_documents` |
| Vector Search Endpoint | Reuses an existing endpoint if one is present; otherwise creates a new one |
| Vector Search Index | Delta Sync index over the chunks table, continuous pipeline, managed embeddings on `chunk_text` |
| SQL Warehouse | Reuses an existing serverless warehouse if available; otherwise creates one |

```bash
python setup.py \
  --host https://<your-workspace>.cloud.databricks.com \
  --catalog {catalog} \
  --schema {schema} \
  --profile <your-cli-profile>   # optional; omit to use the default profile
```

> The `--catalog` value must be an existing Unity Catalog catalog. The `--schema` value is created by the script.

### Step 5 — Create the Knowledge Assistant (Manual — Workspace UI)

The Knowledge Assistant (Agent Bricks) must be created through the Databricks workspace UI. The bundle does not manage this resource.

1. Navigate to **Agents** in the left sidebar of your workspace.
2. Click **Create Agent** → **Knowledge Assistant**.
3. Set the following:
   - **Name:** choose a descriptive name (e.g., `loan-doc-assistant`) — you will need this name later
   - **Description:** `Answer questions about loan documents including credit agreements, amendments, and financial covenants for distressed credit analysis`
4. Configure the knowledge source:
   - **Type:** AI Search Index
   - **Index:** `{catalog}.{schema}.loan_chunks_index`
   - **Doc URI column:** `doc_uri`
   - **Text column:** `chunk_text`
   - **Description:**
     ```
     Loan documents including credit agreements, amendments, and financial covenants
     for distressed credit analysis. Contains sections about interest rates, leverage
     ratios, maturity dates, lender information, and covenant terms. Includes both
     original agreements and subsequent amendments with dates.
     ```
5. Paste the following into the **Instructions** field:

   ```
   You are an expert assistant for distressed credit analysts. Your role is to help
   analysts understand loan documents by answering questions about credit agreements,
   amendments, financial covenants, and related documents.

   Respond in a professional, conversational tone as if speaking with a fellow credit
   analyst in the office. Avoid overly formal language or unnecessary jargon, but
   maintain precision on financial terms and figures.

   When answering questions:

   1. ALWAYS search the loan_documents knowledge source to find relevant sections before answering
   2. Synthesize information across multiple documents when necessary
   3. Pay careful attention to dates and amendments - later amendments supersede earlier agreements
   4. When asked about "current" terms, identify the most recent amendment that modified those terms
   5. Provide specific citations including document type, issuer, and source file
   6. If information is ambiguous or conflicting, acknowledge this and explain the discrepancy
   7. Be concise but thorough - analysts need accurate details without unnecessary elaboration

   Citation format:
   "According to the [Document Type] for [Issuer] ([source_file]), [answer]."

   For time-sensitive queries (e.g., "current covenant"), explicitly state:
   - The current value after all amendments
   - When it was amended (if applicable)
   - What the original value was (if relevant for context)
   ```

6. Click **Create Agent**.
7. **Copy the full endpoint invocation URL** — you will need it in the next step. It will look like:
   `https://<your-workspace>.cloud.databricks.com/serving-endpoints/<endpoint-name>/invocations`

### Step 6 — Configure `app.yaml` (`configure_app.py`)

This script resolves the SQL warehouse ID and ingestion job ID automatically, then writes a fully populated `app.yaml` for the Databricks App.

Run this **after** creating the Knowledge Assistant in Step 5:

```bash
python configure_app.py \
  --host https://<your-workspace>.cloud.databricks.com \
  --catalog {catalog} \
  --schema {schema} \
  --ka-endpoint https://<your-workspace>.cloud.databricks.com/serving-endpoints/<endpoint-name>/invocations \
  --profile <your-cli-profile>   # optional
```

> If the ingestion job has not yet been deployed (Step 7 below), the script writes `"TBD"` for the job ID and you can re-run it after deployment.

### Step 7 — Deploy the Bundle (DAB)

The Databricks Asset Bundle deploys two resources defined in `databricks.yml`:

| Resource | Description |
|---|---|
| Databricks App (`loan-doc-assistant`) | Streamlit application hosting |
| Databricks Workflow (`loan-doc-ingestion`) | Notebook-based PDF ingestion job |

**Deploy to your personal dev workspace (default target):**

```bash
databricks bundle deploy -t dev
```

**Deploy to the FINS guild shared workspace:**

```bash
# fins-dev
databricks bundle deploy -t fins-dev

# fins-prod
databricks bundle deploy -t fins-prod
```

> The `fins-dev` and `fins-prod` targets use pre-configured catalog/schema variables. The workspace host resolves from your Databricks CLI profile or the `DATABRICKS_HOST` environment variable — no workspace URL is hardcoded in the bundle.

**After bundle deployment, re-run `configure_app.py`** if the job ID was `"TBD"` in Step 6, so that `app.yaml` contains the correct job ID.

### Step 8 — Deploy the App

Activate the Databricks App so it starts serving traffic:

```bash
databricks apps deploy loan-doc-assistant \
  --source-code-path /Workspace/Users/<your-email>/.bundle/loan-doc-assistant/dev/files \
  --profile <your-cli-profile>
```

> Replace `<your-email>` with your Databricks workspace user email. For `fins-dev`/`fins-prod` targets, adjust the bundle path accordingly.

### Step 9 — Grant Permissions (`grant_permissions.py`)

This script grants the Databricks App's service principal the permissions it needs to operate. Run it **after** the bundle has been deployed (Step 7), because the app service principal is created during deployment.

```bash
python grant_permissions.py \
  --host https://<your-workspace>.cloud.databricks.com \
  --catalog {catalog} \
  --schema {schema} \
  --endpoint-name <knowledge-assistant-endpoint-name> \
  --profile <your-cli-profile>   # optional
```

> `--endpoint-name` is the **name** of the Knowledge Assistant serving endpoint (e.g., `ka-xxxxxxxx-endpoint`), not the full invocation URL.

**Permissions granted:**

| Permission | Resource |
|---|---|
| `USE CATALOG` | `{catalog}` |
| `USE SCHEMA` | `{catalog}.{schema}` |
| `READ VOLUME` / `WRITE VOLUME` | `{catalog}.{schema}.loan_documents` |
| `SELECT` / `MODIFY` | `{catalog}.{schema}.loan_chunks` |
| `CAN_MANAGE_RUN` | Ingestion Workflow job |
| `CAN_MANAGE` | Vector Search endpoint |
| `CAN_QUERY` | Knowledge Assistant serving endpoint |

The script also applies Demo Guild tags to the Knowledge Assistant serving endpoint and the Vector Search endpoint.

---

## Resources Created (Summary)

| Resource | Created By | Notes |
|---|---|---|
| UC Schema | `setup.py` | `{catalog}.{schema}` |
| Delta Table | `setup.py` | `{catalog}.{schema}.loan_chunks`, CDF enabled |
| UC Volume | `setup.py` | `{catalog}.{schema}.loan_documents` |
| Vector Search Endpoint | `setup.py` | Reuses existing if present |
| Vector Search Index | `setup.py` | Delta Sync, continuous, managed embeddings |
| SQL Warehouse | `setup.py` | Reuses existing serverless if present |
| Knowledge Assistant | Manual (workspace UI) | Agent Bricks; created in Step 5 |
| Databricks App | `databricks bundle deploy` | Defined in `databricks.yml` |
| Ingestion Workflow | `databricks bundle deploy` | Defined in `databricks.yml` |

---

## Sample Data

### Overview

The demo uses two **fully synthetic** incorporation documents representing a fictional company. They contain no real customer data, company names, or PII. These documents are designed to demonstrate the Knowledge Assistant's cross-document temporal reasoning capability: the assistant must recognize that the amended certificate supersedes the original and synthesize current terms with citations to both sources.

### Documents

| Document | Purpose |
|---|---|
| Original Certificate of Incorporation | Series A Preferred only; 1.0× liquidation preference |
| Amended and Restated Certificate of Incorporation | Adds Series B Preferred (senior to Series A, 1.5× liquidation preference); supersedes the original |

### Pre-generated Files

The sample PDFs are committed to the repository in the `data/` directory and are ready to use without any generation step.

### Regenerating Sample Data

If you need to regenerate the PDFs from scratch (e.g., to modify terms or avoid relying on committed binary files):

```bash
# Install the generation dependency (not needed at runtime)
pip install reportlab

# Generate into the default data/ directory
python generate_sample_data.py

# Or specify a custom output directory
python generate_sample_data.py --output-dir /tmp/sample_docs
```

The generator script recreates both documents deterministically using `reportlab`. Legal section markers (`ARTICLE`, `Section N.N`, `(a)`, `(i)`) are preserved in the generated text so the section-aware chunker in the ingestion notebook splits them correctly.

---

## Running the Demo

### Upload Documents via the App UI

1. Open the deployed Databricks App in your browser (find the URL in the Apps section of your workspace).
2. In the **sidebar**, upload the **original** certificate first:
   - **Issuer:** `Acme Corporation` *(illustrative example)*
   - **Document Type:** `Certificate of Incorporation`
3. Wait for the ingestion job to complete (the sidebar shows live status; typically 1–2 minutes for small documents).
4. Upload the **amended** certificate second:
   - **Issuer:** `Acme Corporation` *(illustrative example)*
   - **Document Type:** `Amended and Restated Certificate of Incorporation`
5. Wait for ingestion to complete.
6. Wait an additional 1–2 minutes for the Vector Search index to sync before querying.

### Query the Assistant

Use the chat interface to ask natural language questions. Example question to demonstrate cross-document temporal reasoning:

> *"What is the liquidation preference for Series B Equity and what do the Series B holders get paid before the Series A holders receive any distributions?"*

The assistant will:
- Search the Vector Search index across both documents
- Identify that the amended certificate supersedes the original
- Synthesize the current liquidation waterfall
- Return the answer with clickable citations linking back to the source PDFs

### Document Inventory

The sidebar displays all documents currently indexed in the system, showing the source filename and document type for each.

### Assets Panel

The sidebar includes an **Assets** expander with direct links to the underlying Databricks resources (Delta table, UC Volume, Vector Search index, Knowledge Assistant endpoint, and ingestion job) for transparency and debugging.

---

## Teardown

To remove all resources created by `setup.py`:

```bash
python teardown.py \
  --host https://<your-workspace>.cloud.databricks.com \
  --catalog {catalog} \
  --schema {schema} \
  --profile <your-cli-profile>
```

**Optional flags:**

| Flag | Effect |
|---|---|
| `--drop-schema` | Also drops the UC schema after removing its objects |
| `--drop-warehouse` | Drops the SQL warehouse only if `setup.py` created it (matched by name) |
| `--drop-ka --ka-endpoint <name>` | Deletes the Knowledge Assistant serving endpoint |

**Not removed by default:**
- The Unity Catalog catalog (may be shared)
- Any pre-existing SQL warehouse that `setup.py` reused
- The Knowledge Assistant endpoint (unless `--drop-ka` is passed)
- The Databricks App and ingestion job (deployed via DAB; remove with `databricks bundle destroy -t <target>`)

> The teardown script removes resources in reverse dependency order (Vector Search index → Vector Search endpoint → Delta table → UC Volume → schema → warehouse) to avoid orphaned resources.

---

## Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `KNOWLEDGE_ASSISTANT_ENDPOINT not found` | `app.yaml` not configured | Re-run `configure_app.py` with the correct `--ka-endpoint` |
| `DATABRICKS_JOB_ID` is `"TBD"` | Bundle not yet deployed when `configure_app.py` ran | Re-run `configure_app.py` after `databricks bundle deploy` |
| Ingestion job fails | `pypdf` not available in cluster environment | The ingestion notebook installs `pypdf` at runtime via the bundle's environment spec; confirm the environment key is `default` |
| Document not queryable after ingestion | Vector Search index sync lag | Wait 1–2 minutes after ingestion completes; the index uses a continuous Delta Sync pipeline |
| `Permission denied` on upload | App service principal lacks volume permissions | Re-run `grant_permissions.py` |
| Authentication error in app | Databricks token expired | Run `databricks auth login` and redeploy the app |
| No text extracted from PDF | Scanned/image-based PDF | The ingestion notebook uses `pypdf` text extraction; scanned PDFs require OCR pre-processing (not included in this demo) |