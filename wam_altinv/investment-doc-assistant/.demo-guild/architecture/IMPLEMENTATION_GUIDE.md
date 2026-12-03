# Investment Document Knowledge Assistant
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: investment-doc-assistant demo.

| Overview |  |
|---|---|
| What it is | A RAG application that lets investment analysts upload deal documents (credit agreements, articles of incorporation, amendments, etc.) and query them in natural language. The system chunks and indexes documents using Vector Search, then uses Agent Bricks (Knowledge Assistant) to return answers with source citations and cross-document temporal reasoning—identifying when amendments supersede original terms. |
| Intended audience | Teams pursuing Private credit and distressed debt document analysis; Covenant compliance monitoring, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Agent Bricks, Vector Search, Delta Lake, Unity Catalog (Governance), Databricks Apps, Data Warehousing (Databricks SQL)). |
| Time to deploy | About 45–60 minutes for the demo (including document ingestion and infrastructure setup); 6–10 weeks to a production deployment. |
| Built with | Agent Bricks, Vector Search, Delta Lake, Unity Catalog (Governance), Databricks Apps, Data Warehousing (Databricks SQL) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Investment document workflows demand a platform that handles unstructured PDFs and structured deal metadata in the same governed environment, without stitching together separate vector stores, LLM gateways, and data warehouses. Databricks delivers this as a single stack: Delta Lake stores and versions parsed document chunks alongside structured deal data; Unity Catalog enforces access controls on every asset from raw documents to Vector Search indexes; Vector Search provides low-latency semantic retrieval directly over Delta-backed tables; Agent Bricks assembles the retrieval and generation logic into a governed, auditable agent; Databricks SQL enables structured querying of deal metadata in the same workspace; MLflow tracks and versions model behavior; and Databricks Apps surfaces the experience to analysts without a separate hosting layer. Governance, compute, and intelligence stay unified throughout.

**The problem this solves:**

Investment analysts in wealth and alternative asset management routinely work with dense legal and financial documents, including articles of incorporation, loan agreements, and offering memoranda, that are not queryable through standard data tools. Locating specific terms, obligations, or provisions means manual review across dozens of files, slowing diligence and increasing the risk of oversight. This solution replaces that process with a natural-language interface: analysts upload documents directly, the platform indexes them automatically, and an AI agent returns precise answers with citations drawn from the source text, compressing hours of document review into seconds while maintaining a full audit trail.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Analysts manually search through unstructured legal and financial documents to locate specific terms or provisions, a slow and error-prone process. | A Vector Search index over ingested document chunks enables an Agent Bricks-powered assistant to return cited, accurate answers to natural-language questions in seconds. |
| Document repositories and structured deal data live in separate systems with no unified access control or cross-asset querying capability. | Unity Catalog governs all assets, from uploaded PDFs to Delta tables and Vector Search indexes, within a single, auditable platform. |
| Sharing findings requires exporting results from multiple tools, with no traceable link back to source documents. | A Databricks App front end lets analysts upload documents, ask questions, and receive responses with direct citations, all within one governed workspace experience. |

## 2. Solution Components
This solution combines document ingestion, semantic retrieval, and agent-based reasoning into a single analyst-facing assistant for investment document workflows.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Private credit and distressed debt document analysis | Parse, chunk, and index complex legal and financial documents for structured retrieval | Lakeflow, Unity Catalog, Vector Search |
| Covenant compliance monitoring | Surface covenant terms and flag conditions across loan and credit documents via natural language queries | Agent Bricks, Vector Search |
| Cross-document temporal reasoning for amendments | Reconcile changes across document versions and amendments to track evolving terms | Vector Search, Agent Bricks |
| Natural language Q&A over legal and financial documents | Answer analyst questions with cited passages drawn from the indexed document corpus | Agent Bricks, Model Serving, Vector Search |
| Investment due diligence acceleration | Provide a self-service analyst interface for uploading documents and querying the knowledge base | Databricks Apps, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_rag_agentic` — bind @ HIGH.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog · AI Gateway | Corpus + endpoint governance; model policy, rate limits, safety |
| Ingest | Auto Loader · parsing/chunking | Documents + context into Volumes/tables |
| Index | Mosaic AI Vector Search | Embedding index over chunks |
| Intelligence | Model Serving · FMAPI · Agent Bricks | Retrieval-augmented generation; agents + tools |
| Experience | Databricks Apps | Chat / copilot / agent UI |
| Orchestrate | Workflows | Corpus refresh + index rebuild jobs |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze | Raw documents + context landed as-is | raw_docs, source_tables |
| Silver | Parsed, chunked, cleaned text + metadata | doc_chunks |
| Gold | Vector index + retrieval-ready views; eval sets | vs_index, eval_questions |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| Knowledge Assistant | Retrieval-augmented Q&A over the governed document corpus |
| Databricks App | Interactive front end for the solution |
| UC Volume | Governed storage for the solution's files/documents |
| Vector Search Endpoint | Vector index for retrieval over the corpus |
| Vector Search Index | Vector index for retrieval over the corpus |
| Databricks Job | Orchestrates the data build and scheduled runs |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| User-uploaded deal documents (PDFs) -- e.g. Articles of Incorporation, loan agreements, and similar investment documents (demo uses synthetic documents) | Unstructured text from investment and lending documents | Analysts upload files directly through the Streamlit app front end; a Databricks ingestion job parses, chunks, and writes content to a Delta table with Change Data Feed enabled | On-demand, triggered each time a document is uploaded |

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |


## 5. Modules in Detail
### Module 1 — Document Ingestion and Indexing
**Purpose:** Parse, chunk, and index uploaded investment documents so they are available for retrieval. **Primary persona:** Platform engineer / analyst onboarding new deals.
**Functionality:** A Lakeflow ingestion job accepts uploaded PDFs (articles of incorporation, loan agreements, amendments, and similar deal documents), parses and chunks them, writes the chunks to a Delta table with Change Data Feed enabled, and syncs them into a Vector Search index for downstream retrieval.
**Databricks products:** Lakeflow (ingestion job), Delta Lake (chunked document storage with CDF), Unity Catalog Volumes (raw document storage), Vector Search (Delta Sync index)

---

### Module 2 — Natural Language Q&A over Legal and Financial Documents
**Purpose:** Let analysts ask plain-English questions against the indexed document corpus and receive cited, grounded answers. **Primary persona:** Investment analyst.
**Functionality:** A Knowledge Assistant agent, backed by the Vector Search index over the document chunks, retrieves the most relevant passages and generates answers with source citations, enabling analysts to interrogate complex legal and financial language without manual document review.
**Databricks products:** Agent Bricks (Knowledge Assistant), Vector Search, Model Serving

---

### Module 3 — Private Credit and Distressed Debt Document Analysis
**Purpose:** Surface deal-specific terms, risk factors, and structural details from credit and distressed debt documents on demand. **Primary persona:** Credit analyst / portfolio manager.
**Functionality:** Analysts submit targeted queries about loan terms, collateral provisions, subordination structures, or distressed-debt-specific clauses; the agent retrieves and synthesizes the relevant document sections, reducing the time required to extract key deal economics from dense legal text.
**Databricks products:** Agent Bricks (Knowledge Assistant), Vector Search, Model Serving

---

### Module 4 — Covenant Compliance Monitoring
**Purpose:** Identify and extract covenant obligations and thresholds from loan and credit documents to support ongoing compliance tracking. **Primary persona:** Portfolio monitoring analyst.
**Functionality:** Analysts query the system for financial maintenance covenants, reporting obligations, and trigger events across one or more documents; the agent returns the precise covenant language with citations, giving compliance teams a reliable starting point for monitoring schedules.
**Databricks products:** Agent Bricks (Knowledge Assistant), Vector Search, Model Serving, Delta Lake

---

### Module 5 — Cross-Document Temporal Reasoning for Amendments
**Purpose:** Reconcile how amendments and subsequent agreements modify the terms of an original document over time. **Primary persona:** Legal analyst / deal counsel.
**Functionality:** By indexing multiple document versions together, the system allows analysts to ask how a specific provision has changed across amendments, and the agent synthesizes the relevant passages from each version to surface the effective current terms alongside the historical context.
**Databricks products:** Agent Bricks (Knowledge Assistant), Vector Search, Delta Lake, Model Serving

---

### Module 6 — Investment Due Diligence Acceleration
**Purpose:** Compress the time required to complete structured due diligence reviews by enabling rapid, repeatable interrogation of deal document sets. **Primary persona:** Investment analyst / deal team.
**Functionality:** Analysts run a standard set of due diligence questions across an uploaded document package and receive grounded, cited responses that can be reviewed and exported, replacing hours of manual document review with a guided, auditable Q&A workflow.
**Databricks products:** Agent Bricks (Knowledge Assistant), Vector Search, Model Serving, Databricks Apps (Streamlit front end)

---

### Module 7 — Analyst-Facing Document Upload and Chat Interface
**Purpose:** Provide a self-service web interface where analysts upload documents and interact with the knowledge assistant without requiring direct workspace access. **Primary persona:** Investment analyst.
**Functionality:** A Databricks App presents a chat interface and document upload panel; uploaded files are routed to the ingestion pipeline automatically, and query responses from the Knowledge Assistant are displayed inline with source citations.
**Databricks products:** Databricks Apps, Lakeflow (ingestion job trigger), Agent Bricks (Knowledge Assistant endpoint), Unity Catalog Volumes

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Python 3.8+, Databricks CLI v0.200+ (bundle-capable), a Unity Catalog-enabled workspace, a Vector Search endpoint available (or permission to create one), and a SQL warehouse. The workspace must have Agent Bricks (Agents UI) enabled to create the Knowledge Assistant.

**Compute:** The ingestion job and SQL warehouse prefer serverless compute; `setup.py` reuses an existing serverless warehouse if one is present.

```bash
# 1. Clone the repository and install dependencies
git clone <repo-url> dbx-loan-knowledge-assistant
cd dbx-loan-knowledge-assistant
pip install -r requirements.txt

# 2. Build the data foundation: create the UC schema, Delta table (CDF-enabled),
#    UC volume, Vector Search endpoint (or reuse existing), and Vector Search index
python setup.py --catalog <catalog> --schema <schema> [additional flags]

# 3. Create the Knowledge Assistant manually in the workspace UI:
#    Agents → Create Agent → Knowledge Assistant
#    Point it at the Vector Search index created in step 2.
#    Apply the system prompt from docs/Installation_README.md.
#    Copy the resulting endpoint URL for use in step 4.

# 4. Write app.yaml with resolved workspace host, catalog/schema,
#    warehouse ID, job ID, and Knowledge Assistant endpoint URL
python configure_app.py --catalog <catalog> --schema <schema> \
    --ka-endpoint <endpoint-url> [additional flags]

# 5. Grant the app service principal permissions on UC objects,
#    the ingestion job, the Vector Search endpoint, and the serving endpoint
python grant_permissions.py --catalog <catalog> --schema <schema> [additional flags]

# 6. Deploy the Databricks App and ingestion job via the Asset Bundle
databricks bundle deploy
```

**Validation:** Confirm the bundle deploy reports success for both the Databricks App and the ingestion job. In the workspace UI, verify the Vector Search index shows a synced/online status, the Knowledge Assistant endpoint is active, and the Databricks App is in a running state. Run a test document upload through the Streamlit interface and confirm a cited natural-language response is returned.

> **Note:** The UC schema, Delta table, UC volume, Vector Search endpoint, Vector Search index, and SQL warehouse are provisioned by `setup.py` outside the Asset Bundle because they are Unity Catalog objects or Vector Search infrastructure that the bundle format does not manage. The Knowledge Assistant agent endpoint must be created manually in the workspace Agents UI and is likewise outside the bundle. If decommissioning the demo, run `teardown.py` to remove setup-created resources in reverse dependency order; the Knowledge Assistant endpoint must be deleted separately in the UI.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Governance / Security** — governed corpus + AI-Gateway-mediated model access; no direct external LLM.
- **Reliability** — model failover and rate limits live in the gateway, not the app.
- **Performance Efficiency** — serverless retrieval + serving scale with demand.
- **Production gap-fill (for IGs):** real corpus + refresh, retrieval + answer evals, guardrails,
  human feedback loop, cost/telemetry monitoring.

## 7. Project Plan & Timeline
| Phase | Activities | Outcome | Indicative duration |
|---|---|---|---|
| Foundation | Workspace + UC + access; deploy the demo | Running reference | 1-2 weeks |
| Data integration | Connect sources; map to the target tables; data quality | Production data flowing | 2-4 weeks |
| Hardening | Governance, CI/CD, observability, tuning | Production-ready | 2-3 weeks |
| Go-live | UAT, validation, cutover | Live | 1-2 weeks |

## 8. Professional Services Sizing
| Scenario | Scope | Indicative PS effort |
|---|---|---|
| Small | Supported sources, light governance, single environment | S |
| Medium | Some custom ingestion, multi-environment, standard governance | M |
| Large | Complex/custom integration, strict compliance, multi-region | L |

## 9. Resources & Next Steps
| Resource | Location |
|---|---|
| Source code | demo repository |
| Product documentation | docs.databricks.com |
| Guided build | Engage your Databricks Solutions Architect or a partner |

*Prepared by Databricks Field Engineering. Generated from the demo's `.demo-meta.yaml` + Unity Catalog schema.*
