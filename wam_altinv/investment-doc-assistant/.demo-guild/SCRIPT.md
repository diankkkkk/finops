# Investment Document Knowledge Assistant — Demo Script

## Overview

This document is a talk-track guide for Solutions Architects presenting the **Investment Document Knowledge Assistant** demo to wealth and asset management / alternative investment audiences. The demo runs approximately 5 minutes and is designed to be delivered live inside the running Databricks App.

---

## Audience & Pain Point

**Target personas:** Private credit analysts, distressed debt teams, loan workout and restructuring professionals, portfolio managers monitoring covenant compliance, and LP/GP investment vehicles managing side-pocket positions.

**The pain:** A single deal can accumulate dozens of documents over its life — original credit agreements, articles of incorporation, amendments, intercreditor agreements, side letters, and financial statements. Answering a question as simple as *"what is the current leverage covenant?"* requires manually reading multiple documents, identifying which terms have been superseded by amendments, and synthesizing the current state. That process routinely takes 30–45 minutes per question, and the risk of missing a relevant amendment is real.

**The outcome:** Natural-language Q&A across the full document set, with answers returned in seconds and every answer backed by clickable citations to the source PDF — all without data ever leaving the Databricks environment.

---

## Architecture in One Sentence

PDFs are uploaded through a Databricks App → stored in a **Unity Catalog Volume** → parsed, chunked, and written to a **Delta table** by a **Databricks Workflow** → automatically embedded and indexed by **Vector Search** → queried by a **Knowledge Assistant (Agent Bricks)** that reasons across documents and returns cited answers back to the Streamlit UI.

---

## Demo Script — ~5-Minute Walkthrough

### Step 1 — Set the Stage (30 seconds)

**What to show:** The landing screen of the Databricks App — the chat interface with the welcome message and the document upload panel in the sidebar.

**What to say:**

> "What you're looking at is a Databricks App — a Streamlit application running natively inside the Databricks platform, so there's no separate hosting infrastructure and no data leaving the environment. The left panel is where an analyst uploads deal documents. The main area is a natural-language chat interface. Let me show you how it works end to end."

**Value to emphasize:** Everything runs inside Databricks. No third-party SaaS, no data egress to frontier models, no separate deployment pipeline.

---

### Step 2 — Upload the First Document (60 seconds)

**What to show:** The sidebar upload form. Upload the **original certificate of incorporation** (the synthetic demo document representing a fictional company's founding terms — Series A capital structure only). Enter an issuer name (e.g., *"Acme Corporation"* as an illustrative example) and a document type (e.g., *"Certificate of Incorporation"*). Click **Upload Document** and watch the status messages progress.

**What to say:**

> "An analyst drags in a PDF — in this case an original certificate of incorporation. They tag it with the issuer name and document type. That metadata travels with every chunk through the entire pipeline. When I click Upload, three things happen automatically: the file lands in a Unity Catalog Volume, a Databricks Workflow fires to parse and chunk the document using section-aware splitting tuned for legal structure — ARTICLE headings, Section numbers, subsection markers — and those chunks are written to a Delta table with Change Data Feed enabled. Vector Search picks up the new rows, generates embeddings using a managed embedding model, and updates the index. The analyst doesn't touch any of that."

**Value to emphasize:** The ingestion pipeline is fully automated and governed. Unity Catalog provides a single permission surface — one place to control who can read, write, or query any asset in the pipeline.

---

### Step 3 — Upload the Amendment (30 seconds)

**What to show:** Upload the **amended and restated certificate** (the synthetic document that introduces a senior Series B preferred with a 1.5× liquidation preference, superseding the original). Use the same issuer name and set the document type to *"Amended and Restated Certificate of Incorporation"*.

**What to say:**

> "Now I upload the amendment. Same issuer, different document type. The system ingests it the same way — it doesn't know yet that this document modifies the first one. That reasoning happens at query time. While this is processing, notice the document inventory panel in the sidebar — it's querying the Delta table live and showing every document currently indexed."

**Value to emphasize:** The document inventory is a live view of the Delta table — no separate metadata store, no manual catalog maintenance.

---

### Step 4 — Ask a Cross-Document Question (90 seconds)

**What to show:** In the chat input, type a question that requires reasoning across both documents — for example:

> *"What is the liquidation preference for Series B equity, and what do Series B holders get paid before Series A holders receive any distributions?"*

Wait for the response. Point out:
1. The answer synthesizes terms from both documents.
2. The assistant explicitly identifies that the amended certificate supersedes the original.
3. Citations appear below the answer as clickable links, each with a quoted passage from the source document.

**What to say:**

> "Here's where it gets interesting. I'm asking a question that can only be answered correctly if the system understands that the amendment supersedes the original. Watch what happens. [Pause for response.] The Knowledge Assistant — built on Agent Bricks — retrieves relevant chunks from the Vector Search index, reasons about temporal precedence based on the system prompt we configured, and synthesizes the current state of the capital structure. It tells me the Series B has a 1.5× liquidation preference and ranks senior to Series A — information that only exists in the amendment. And critically, every claim is cited. I can click that link and go directly to the passage in the source PDF. That's the trust gap closed."

**Value to emphasize:** Cross-document temporal reasoning is the hard part — the system correctly identifies *current* terms versus *superseded* terms. Citations mean analysts can verify any answer in one click, which is essential for compliance and audit trails.

---

### Step 5 — Ask a Follow-Up Question (30 seconds)

**What to show:** Ask a follow-up that tests the conversation context, for example:

> *"What was the original liquidation preference before the amendment, and when was it changed?"*

**What to say:**

> "The assistant maintains conversation context, so I can ask follow-up questions naturally. It tells me the original Series A preference was 1.0× and the amendment introduced the Series B senior tranche. A question that would have required pulling two documents and reading them side by side is answered in seconds, with the source material right there."

**Value to emphasize:** This is the analyst workflow transformed — from 30–45 minutes of manual document review to seconds, with the same retrieval quality for every analyst on the team regardless of seniority.

---

### Step 6 — Point to the Assets Panel (30 seconds)

**What to show:** Expand the **Assets** panel in the sidebar. It contains direct links to the underlying Databricks resources: the Delta table, the Unity Catalog Volume, the Vector Search index, the Knowledge Assistant endpoint, and the ingestion job.

**What to say:**

> "Everything the app depends on is a first-class Databricks asset. The Delta table, the Volume, the Vector Search index, the Knowledge Assistant endpoint, the Workflow — all governed by Unity Catalog, all auditable, all taggable for cost attribution. There's no shadow infrastructure. If a compliance officer asks 'where does the data live and who can access it?' — the answer is Unity Catalog, and you can show them the permission surface right here."

**Value to emphasize:** Governance is not bolted on — it is the architecture. Unity Catalog is the single control plane for data, compute, models, and the AI assets built on top of them.

---

### Closing (30 seconds)

**What to say:**

> "To summarize what you just saw: a document-intensive workflow that typically takes 30–45 minutes per question, answered in seconds, with citations, cross-document reasoning, and full data governance — all running inside Databricks with no data egress. The same platform that runs your data pipelines and model training runs this application. That's the Databricks Data Intelligence Platform applied to the document-heavy reality of private investing."

---

## Key Value Points — Quick Reference

| Capability | Databricks Product | Business Value |
|---|---|---|
| Document storage and governance | Unity Catalog Volumes | Single permission surface; no data egress |
| Automated ingestion pipeline | Databricks Workflows | Zero-touch processing; section-aware chunking for legal docs |
| Semantic search across documents | Vector Search (Delta Sync, managed embeddings) | Always-current index; no manual sync |
| Cross-document temporal reasoning | Knowledge Assistant / Agent Bricks | Correctly identifies current vs. superseded terms |
| Cited answers with source links | Knowledge Assistant (Instructed Retriever) | Closes the trust gap; one-click verification |
| Hosted application | Databricks Apps (Streamlit) | No separate hosting; inherits workspace auth |
| Unified governance | Unity Catalog | One place to audit, tag, and control all assets |

---

## Suggested Demo Questions

The following questions work well with the two synthetic incorporation documents included in the demo:

- *"What is the liquidation preference for Series B equity, and what do Series B holders get paid before Series A holders receive any distributions?"* — demonstrates cross-document temporal reasoning
- *"What was the original liquidation preference before the amendment, and when was it changed?"* — demonstrates amendment awareness and context retention
- *"How many total shares is the company authorized to issue, and how does that break down by class?"* — demonstrates synthesis across the amended capital structure
- *"What are the dividend rights for Series B versus Series A preferred stockholders?"* — demonstrates multi-document comparison

---

## What This Demo Does Not Show

The following capabilities are **not present** in this repo and should not be claimed:

- OCR for scanned (image-based) PDFs — the ingestion notebook explicitly raises an error for documents with no extractable text
- Multi-tenant document isolation (per-deal or per-analyst access controls within the app) — permissions are set at the Unity Catalog level but the app UI does not enforce per-user document scoping
- Streaming or real-time document ingestion — ingestion is batch, triggered per upload
- A pre-built slide deck or pitch deck — referenced in the repo as an external Google Drive link, not included in the codebase