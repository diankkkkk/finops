# Investment Document Knowledge Assistant — Business Value

## Executive Summary

Private markets investing is fundamentally a document-intensive discipline. A single deal can accumulate dozens of legal instruments over its lifetime — original credit agreements, certificates of incorporation, amendments, intercreditor agreements, financial statements, and side letters. When an analyst needs to answer a question as straightforward as "what is the current leverage covenant?" or "what do Series B holders receive before Series A in a liquidation?", the answer may be buried across multiple documents, some of which supersede others. The Investment Document Knowledge Assistant eliminates that manual search burden by enabling natural-language Q&A across an entire deal document portfolio — with cited, verifiable answers returned in seconds rather than the 30–45 minutes a manual review typically requires.

---

## Business Context & Customer Pain

### The Problem

Investment professionals in wealth and asset management — particularly those operating in private markets, alternative investments, and distressed credit — face a compounding document problem:

- **Volume**: A single deal generates dozens of documents across its lifecycle.
- **Temporal complexity**: Amendments supersede originals, but both documents remain in the file. Identifying the *current* state of a term requires reading across multiple instruments and reasoning about which version controls.
- **Search friction**: Traditional keyword search cannot synthesize across documents or reason about precedence. Analysts must open, read, and cross-reference PDFs manually.
- **Risk of omission**: When time pressure is high, analysts may miss a relevant amendment or side letter — creating compliance, covenant-monitoring, or investment-decision risk.
- **Talent leverage**: Junior analysts spend disproportionate time on document retrieval rather than analysis. Senior analysts cannot easily delegate document review without quality risk.

### The Demo Narrative

The demo illustrates this pain concretely using two synthetic incorporation documents for a fictional company. The original certificate establishes a Series A Preferred with a 1.0× liquidation preference. A subsequent Amended and Restated Certificate introduces a Series B Preferred that ranks *senior* to Series A with a 1.5× liquidation preference — a material change to the capital structure.

An analyst uploads both documents through the application's sidebar, tagging each with an issuer name and document type. Within minutes, both documents are chunked, embedded, and indexed. The analyst then asks in plain English: *"What is the liquidation preference for Series B Equity and what do the Series B holders get paid before the Series A holders receive any distributions?"*

The Knowledge Assistant searches across both documents, recognizes that the amended certificate supersedes the original, synthesizes the current liquidation waterfall, and returns a precise answer with clickable citations linking back to the exact passages in the source PDFs. The analyst can verify any claim with a single click — closing the trust gap that prevents AI adoption in regulated, high-stakes investment workflows.

---

## Target Persona & Audience

This demo is designed for practitioners across the private markets and alternative investment spectrum:

| Persona | Primary Pain Addressed |
|---|---|
| Distressed credit analysts | Covenant monitoring, amendment tracking, current vs. original term identification |
| Loan workout and restructuring teams | Rapid document review under time pressure |
| Portfolio managers | Ongoing covenant compliance monitoring across a portfolio of deals |
| Equity investors and bridge financing providers | Capital structure analysis, liquidation waterfall review |
| Investment banks | Deal due diligence, document synthesis across large data rooms |
| Limited Partner vehicles investing in GP side-pockets | Understanding deal terms in instruments they did not originate |

The application is positioned for the **WAM / Alternative Investments** sub-industry, where document complexity is highest and the cost of a missed term is greatest.

---

## Databricks Products & Capabilities Demonstrated

The solution is built entirely on the Databricks Data Intelligence Platform, showcasing a cohesive set of products working together:

### Unity Catalog
- **Volumes** serve as the secure landing zone for uploaded PDF documents. All files remain within the customer's Databricks environment — data never egresses to external model providers.
- **Delta Tables** store document chunks with full metadata (issuer, document type, source file, ingestion timestamp). Change Data Feed is enabled to support automatic Vector Search synchronization.
- **Centralized governance**: All data assets — volumes, tables, and indexes — are registered in Unity Catalog, providing a single permission surface. Access control is managed once and enforced everywhere.

### Databricks Vector Search
- A **Delta Sync index** is maintained automatically over the chunks table. As new documents are ingested and chunks are appended, the index updates continuously without manual intervention.
- **Managed embeddings** are generated using a Databricks-hosted embedding model, eliminating the need to manage a separate embedding service.
- The `doc_uri` column stored per chunk enables the Knowledge Assistant to generate citations that link directly back to source PDFs.

### Agent Bricks / Knowledge Assistants
- A **Knowledge Assistant** (Instructed Retriever architecture) is configured with the Vector Search index as its knowledge source and a system prompt tuned for temporal reasoning — explicitly instructing the model to treat later amendments as superseding earlier agreements.
- The assistant returns answers with **source citations** including document type, issuer, and a quoted passage, enabling one-click verification.
- The model is served via a **Databricks Model Serving endpoint**, keeping inference within the platform boundary.

### Databricks Workflows
- Document ingestion runs as a **Databricks Job** triggered programmatically via the Databricks SDK when a user uploads a file. This keeps the web application responsive while heavy PDF parsing and Delta writes happen asynchronously on cluster compute.
- The ingestion notebook implements **section-aware chunking** optimized for legal document structure — splitting on `ARTICLE`, `Section N.N`, and subsection markers rather than fixed character counts, preserving semantic boundaries that matter for retrieval quality.

### Databricks Apps
- The entire analyst-facing interface is a **Streamlit application deployed as a Databricks App**, hosted natively within the workspace. No external hosting infrastructure is required.
- The app provides a chat interface for natural-language queries, a document upload panel with metadata capture (issuer, document type), real-time job status polling, a document inventory panel showing all indexed documents, and an assets panel with direct links to the underlying Databricks resources.

### Databricks SDK
- The application uses the **Databricks SDK** throughout: for file upload to Unity Catalog Volumes, for triggering and polling ingestion jobs, for querying the Delta table to display the document inventory, and for authenticating to the Knowledge Assistant endpoint via the OpenAI-compatible Responses API.

---

## Key Business Value & Concrete Outcomes

| Outcome | Detail |
|---|---|
| **Speed** | Questions requiring 30–45 minutes of manual document review are answered in seconds |
| **Coverage** | Every query searches the full document set — no amendment or side letter is overlooked because an analyst ran out of time |
| **Trust** | Every answer includes citations with clickable links to the exact passage in the source PDF. Analysts verify any claim with one click |
| **Data sovereignty** | Documents never leave the Databricks environment. No data is sent to frontier model providers |
| **Governance** | Unity Catalog provides a single permission surface across all data assets. Access control is defined once and enforced at the platform level |
| **Talent leverage** | Junior and senior analysts receive the same retrieval quality. Senior analysts can delegate document review with confidence |
| **Temporal reasoning** | The system correctly identifies current terms vs. superseded ones — the core challenge in amendment-heavy deal files — through a system prompt that instructs the model to prioritize later documents |

---

## Where This Fits in the Sub-Industry

Alternative investment managers, private credit funds, distressed debt desks, and loan workout teams operate in a segment of financial services where:

1. **Document complexity is highest** — deals are bespoke, heavily negotiated, and amended repeatedly over multi-year holding periods.
2. **Data room scale is growing** — as deal volume increases and LP reporting requirements expand, the document burden per analyst grows faster than headcount.
3. **Regulatory and fiduciary stakes are high** — missing a covenant trigger or misreading a liquidation waterfall has direct financial and legal consequences.
4. **AI adoption has lagged** — because analysts cannot trust answers they cannot verify, and because data sensitivity makes external AI services a compliance concern.

This demo directly addresses all four dynamics: it handles document complexity through section-aware chunking and temporal reasoning; it scales to large document portfolios through automated ingestion and continuous index synchronization; it supports fiduciary accountability through citations; and it resolves the trust and data-sovereignty concerns by keeping everything within Databricks under Unity Catalog governance.

The Investment Document Knowledge Assistant is a production-ready reference architecture for any WAM or alternative investment customer evaluating Databricks as the platform for their private markets AI strategy.

---

## Related Resources

- Business overview and demo script: available via the project's linked slide deck (see repository README)
- Published blog post on the use case: available via the link in the business documentation
- Demo creator: Patrick Chan, DSA, InsWAM vertical — reachable via Slack at @Patrick.Chan