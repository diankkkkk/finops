# Knowledge Intelligence Hub for Professional Services Firms
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: knowledge-intelligence-hub demo.

| Overview |  |
|---|---|
| What it is | A full-lifecycle Databricks App that turns a consulting firm's scattered, sensitive engagement work into governed, reusable knowledge. It covers intake, AI-assisted sanitization and triage, taxonomy management, knowledge health measurement, and entitlement-aware semantic discovery—all backed by a conversational AI assistant. The demo uses a fictional firm ('Meridian Advisory') with fully synthetic data. |
| Intended audience | Teams pursuing Knowledge management lifecycle governance; AI-assisted document sanitization and triage, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Lakebase, Vector Search, Model Serving, Machine Learning (MLflow), AI/BI Genie). |
| Time to deploy | About 45–60 minutes for the demo (including data generation and index build); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Lakebase, Vector Search, Model Serving, Machine Learning (MLflow), AI/BI Genie |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**
Professional services knowledge spans structured metrics (utilization, win rates, engagement KPIs) and unstructured content (deliverables, frameworks, proposals) that rarely live in the same system. Databricks unifies both on one governed platform: Lakeflow pipelines move raw documents through a bronze-to-gold medallion architecture; Lakebase persists operational app state; Vector Search powers semantic retrieval over the sanitized document corpus; Model Serving hosts the triage and classification model with a weekly retraining loop tracked in MLflow; AI/BI Genie answers natural-language questions against structured knowledge metrics; and a Databricks App ties every module into a single, entitlement-aware interface. Unity Catalog enforces access control across all layers, so the same governance posture that protects client data also gates what each user can discover.

**The problem this solves:**
Consulting and professional services firms accumulate valuable intellectual property across engagements, but that knowledge is scattered across file shares, email, and siloed repositories, is rarely sanitized for reuse, and is almost never findable at the moment a practitioner needs it. Junior staff duplicate work that senior colleagues already solved; sensitive client detail leaks into reused materials; and knowledge-health is invisible to leadership. This solution replaces that fragmented state with a governed intake-to-discovery lifecycle: every document is classified, redacted, and curated before it becomes searchable, and retrieval respects the entitlements of the person asking.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Engagement knowledge is scattered across disconnected file stores with no consistent tagging, making reuse dependent on who you know rather than what exists. | A Lakeflow-powered intake pipeline classifies and routes every document automatically, building a curated, taxonomy-tagged corpus that any entitled practitioner can search semantically or by keyword. |
| Sensitive client detail is manually scrubbed (or not scrubbed at all) before materials are shared internally, creating compliance risk and slowing reuse. | A Model Serving triage model scores and routes each document for AI-assisted redaction, and only assets that pass reviewer approval are promoted to the discoverable index. |
| Leadership has no visibility into knowledge health, coverage gaps, or how the asset library is actually being used. | An AI/BI Genie space surfaces structured KPIs on curation status, search activity, and taxonomy coverage, giving knowledge owners a live operational picture. |

## 2. Solution Components
This solution delivers five integrated capabilities that span the full knowledge lifecycle, from raw document intake through governed discovery and conversational analytics.

| Capability | Purpose | Databricks products |
|---|---|---|
| Knowledge management lifecycle governance | Ingest, classify, and route firm documents through a structured intake and approval workflow with entitlement-aware access control | Lakeflow, Unity Catalog, Databricks Apps |
| AI-assisted document sanitization and triage | Score documents for sensitivity, apply AI-driven redaction, and surface reviewer decisions that continuously retrain the triage model | Model Serving, Databricks Apps, Unity Catalog |
| Semantic and keyword search over firm IP | Enable consultants to find cleared assets across narrow, recommended, and broadened scopes using both keyword and vector similarity retrieval | Vector Search, Unity Catalog, Databricks Apps |
| Knowledge health measurement and taxonomy management | Track curation KPIs, manage the firm taxonomy, trigger AI re-tagging at scale, and maintain a searchable ontology | Genie, Lakeflow, Unity Catalog, Databricks Apps |
| Conversational AI assistant over structured and unstructured firm data | Answer natural-language questions by routing to a Genie space for structured metrics and Vector Search for document retrieval, with full trace visibility | Genie, Vector Search, Model Serving, Databricks Apps |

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

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic firm knowledge corpus (demo only) | Engagement documents, framework slides, and sanitized deliverables representing a fictional professional services firm's knowledge base | Uploaded to workspace storage during deployment; ingested into Lakeflow bronze-to-gold pipeline | On-demand via pipeline run; reviewer decisions trigger weekly model retraining |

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
### Module 1 — Knowledge Intake and Automated Classification
**Purpose:** Capture new documents from connected sources and apply immediate AI-driven classification before any human review. **Primary persona:** Knowledge administrator.
**Functionality:** Practitioners upload or connect documents through the application, and an AI classification function tags each asset with practice area, document type, and sensitivity level in real time. Every submission enters a structured triage queue rather than an unmanaged file store.
**Databricks products:** Databricks Apps, AI Functions (ai_classify), Lakeflow pipelines, Unity Catalog

---

### Module 2 — AI-Assisted Document Sanitization and Triage
**Purpose:** Remove or redact sensitive client information from engagement documents before they enter the searchable knowledge base. **Primary persona:** Knowledge administrator.
**Functionality:** A scoring model served through Model Serving returns a triage route and confidence score for each document; reviewers see a side-by-side before-and-after redaction view and approve, reject, or escalate. Reviewer decisions feed a weekly retraining loop so the model improves continuously.
**Databricks products:** Model Serving, Databricks Apps, Lakeflow pipelines, Unity Catalog

---

### Module 3 — Knowledge Health Measurement and Taxonomy Management
**Purpose:** Give knowledge program owners visibility into the quality, coverage, and currency of the firm's asset library and the tools to maintain its taxonomy. **Primary persona:** Knowledge Hub owner.
**Functionality:** A dashboard of knowledge-health KPIs (coverage, staleness, tagging completeness) surfaces gaps across the library, while a Taxonomy Manager lets owners edit the classification ontology and trigger one-click AI re-tagging across all affected assets. A curation worklist and activity log provide an auditable record of every governance action.
**Databricks products:** Databricks Apps, AI Functions, Lakeflow pipelines, Unity Catalog, Genie

---

### Module 4 — Semantic and Keyword Search over Firm IP
**Purpose:** Let consultants and auditors find relevant precedents, frameworks, and expertise across the sanitized knowledge base using both meaning-based and exact-match retrieval. **Primary persona:** Consultant, auditor.
**Functionality:** Users query the corpus through three retrieval scopes (narrow, recommended, and broadened) with filters on AI-generated tags; results blend keyword matching with semantic similarity so that conceptually related assets surface even when terminology differs. Entitlement checks ensure each user sees only assets they are cleared to access.
**Databricks products:** Vector Search, Databricks Apps, Unity Catalog

---

### Module 5 — Conversational AI Assistant over Structured and Unstructured Firm Data
**Purpose:** Provide a single natural-language interface that answers questions drawing on both the document corpus and structured knowledge metrics. **Primary persona:** Consultant, knowledge administrator, auditor.
**Functionality:** The assistant routes questions to a Genie space for analytics over structured data (usage trends, health KPIs, taxonomy statistics) and to a Vector Search index for document-grounded answers, with all reasoning steps traced in MLflow for transparency and auditability. Users receive cited, entitlement-filtered responses without needing to know which underlying data source was consulted.
**Databricks products:** Genie, Vector Search, Model Serving, MLflow, Databricks Apps, Unity Catalog

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Unity Catalog, serverless compute, a serverless SQL warehouse, Databricks Apps, Lakebase, Vector Search, Model Serving, AI Functions, and Genie enabled in the target workspace. Local tooling: Databricks CLI v1.0+, Node 20+, Python 3.11+, and `psql`.

**Compute:** Serverless compute and a serverless SQL warehouse are required; no pinned Databricks Runtime is specified.

```bash
# 1. Clone the repository and install dependencies
git clone <repo-url>
cd <repo-dir>
pip install -r requirements.txt
(cd app && npm install)

# 2. Generate synthetic data and build the document corpus
python data_generation/<data-generation-script>.py

# 3. Upload document previews and the corpus to the workspace
python src/<upload-script>.py -p <profile>

# 4. Create the Lakebase instance
python src/<lakebase-setup-script>.py -p <profile>

# 5. Build the front-end bundle
(cd app && npm run build:source)

# 6. Deploy the Databricks Asset Bundle
databricks bundle deploy -t dev -p <profile>

# 7. Run the firm knowledge setup job (seeds catalog tables, grants, config)
databricks bundle run firm_knowledge_setup -t dev -p <profile>

# 8. Build document tables and the Vector Search index
python src/<document-index-script>.py -p <profile>

# 9. Grant the app service principal access and start the app
databricks bundle run firm_knowledge_app -t dev -p <profile>
```

**Validation:** Re-running the setup and teardown scripts is safe and idempotent. To confirm a good deploy, run the validation scripts in `src/` against the workspace; a dry-run of `teardown.sh -p <profile>` (without `--yes`) lists all deployed resources and confirms that the app, jobs, pipeline, Model Serving endpoints, Vector Search index, Genie space, Lakebase, and schema are all present.

> **Note:** The Genie space, Vector Search index, and Lakebase instance are not deployed via Asset Bundles. They are provisioned by the setup scripts in steps 7 and 8 above and must be torn down via `teardown.sh` rather than `databricks bundle destroy`.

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
