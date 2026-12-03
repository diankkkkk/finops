# Technical Architecture

## Overview

The Investment Doc Knowledge Assistant is a RAG application that enables
natural language Q&A across collections of deal documents. It uses Databricks
Knowledge Assistants (Agent Bricks) with Instructed Retriever architecture
to perform cross-document temporal reasoning with source citations.

## Architecture Diagram

Investment Doc Assistant Architecture: https://drive.google.com/drive/folders/1QCDZjePxv1HpNQRGDmhb8pgIF0hwNWTC?usp=drive_link

## Components

### 1. Application Layer (Streamlit + Databricks Apps)

A Streamlit application deployed as a Databricks App. Provides:

- Chat interface for natural language queries
- Document upload with metadata (issuer, document type)
- Automatic ingestion pipeline triggering
- Citation display with links to source PDFs
- Document inventory panel showing all indexed documents

**Source:** `app/`

### 2. Document Ingestion (Databricks Workflow)

A Databricks notebook triggered as a job via the SDK. Processes uploaded PDFs:

- Extracts text using pypdf
- Chunks using section-based splitting for legal documents (ARTICLE, Section,
  subsection boundaries), falling back to paragraph-based splitting
- Enforces chunk size constraints (50-3000 characters) with sentence-boundary
  splitting for oversized chunks
- Writes chunk records to a Delta table with metadata (chunk_id, issuer,
  doc_type, source_file, doc_uri, created_at)

**Source:** `notebooks/ingestion.py`

### 3. Embedding and Indexing (Vector Search with Delta Sync)

Databricks Vector Search automatically:

- Generates embeddings for each chunk using a managed embedding model
- Maintains a synchronized index that updates as new chunks are appended
- Tracks doc_uri per chunk for citation attribution

### 4. Knowledge Assistant (Agent Bricks)

Configured through the Databricks UI with:

- Vector Search index as the knowledge source
- System prompt tuned for temporal reasoning (amendments supersede originals)
- Instructed Retriever architecture for constraint-aware search
- Returns answers with citations (source document + quoted passage)

**Configuration:** `config/knowledge_assistant.yaml`, `config/system_prompt.txt`

## Data Flow

```
PDF Upload → Unity Catalog Volume → Databricks Job (chunking) →
Delta Table → Vector Search Index (auto-sync) → Knowledge Assistant →
Streamlit Chat UI (with citations)
```

## Data Model

### Chunks Table: `<catalog>.<schema>.loan_chunks`

| Column | Type | Description |
|--------|------|-------------|
| chunk_id | STRING | Unique ID (issuer_doctype_0001 format) |
| chunk_text | STRING | Chunk content (50-3000 chars) |
| issuer | STRING | Borrower/company name |
| doc_type | STRING | Document type (Credit Agreement, Amendment, etc.) |
| source_file | STRING | Original PDF filename |
| doc_uri | STRING | Full UC Volume path to source PDF |
| created_at | TIMESTAMP | Ingestion timestamp |

### Vector Search Index: `<catalog>.<schema>.loan_chunks_index`

- Type: Delta Sync (auto-updates from chunks table)
- Embedding column: chunk_text
- Doc URI column: doc_uri (enables citations)

## Databricks Features Used

- Unity Catalog (Volumes, Tables)
- Vector Search (Delta Sync, managed embeddings)
- Knowledge Assistants / Agent Bricks (Instructed Retriever)
- Databricks Workflows (job-based ingestion)
- Databricks Apps (Streamlit hosting)
- Databricks SDK (file upload, job triggering)
- AI Gateway (model serving endpoint)

## Dependencies

- databricks-sdk >= 0.51.0
- streamlit >= 1.28.0
- openai >= 1.0.0 (for Knowledge Assistant Responses API)
- requests >= 2.31.0
- python-dotenv >= 1.0.0
- pypdf (installed at runtime in notebook)

## Key Design Decisions

1. **Section-based chunking over fixed-size:** Legal documents lack paragraph
   breaks in extracted text. Splitting on structural markers (ARTICLE, Section)
   preserves semantic boundaries.

2. **Temporal reasoning via system prompt:** The system prompt instructs the
   LLM to prioritize amendments over original agreements and explicitly state
   current vs. original values.

3. **doc_uri enables citations:** Every chunk stores the full path to its
   source PDF, allowing the Knowledge Assistant to generate clickable citations.

4. **Job-based ingestion over synchronous processing:** Chunking and writing
   happens in a Databricks Workflow, keeping the Streamlit app responsive.
