# AWM Advisor Intelligence — Wealth Management AI Platform
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: awm-advisor demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App that gives a wealth advisor a single governed workspace for their morning: structured portfolio data, unstructured SEC filings, AI-generated alerts, IPS drift analysis, and client communications in one application. It demonstrates how structured and unstructured data work together automatically — from a live portfolio dashboard and document intelligence to a three-agent orchestration cascade that drafts personalized client outreach before the advisor opens their laptop. |
| Intended audience | Teams pursuing Portfolio monitoring and IPS drift analysis; Document intelligence from SEC filings and earnings transcripts, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Vector Search, Unity Catalog (Governance)). |
| Time to deploy | About 2 hours for the demo (including the data build and EDGAR pipeline pull); 6 to 12 weeks to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Vector Search, Unity Catalog (Governance) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Wealth management intelligence fails when structured portfolio data, unstructured filings, and AI-generated insights live in separate systems with no shared governance. Databricks solves this by unifying every layer on one platform: Lakeflow pipelines ingest and refine data from raw to serving-ready; Databricks SQL powers low-latency dashboard queries; Unity Catalog enforces lineage and access control across every asset; Vector Search indexes unstructured documents for semantic retrieval; Mosaic AI hosts the scoring models and orchestrates a multi-agent supervisor with specialized sub-agents; AI/BI Genie exposes governed data to natural-language queries; Lakebase provides transactional state for operational workflows; and a Databricks App ties every capability into a single advisor-facing interface. No stitched stack, no governance gaps, no context switching.

**The problem this solves:**

Wealth advisors today open their morning across five or more disconnected tools: a portfolio system for drift and performance, a document repository for filings, a CRM for client targets, a separate analytics environment for ad-hoc queries, and email or chat for AI-generated summaries. Each handoff introduces latency, reconciliation risk, and ungoverned data movement. This solution collapses that fragmentation into one governed workspace where portfolio KPIs, IPS drift signals, document-derived insights, and AI-drafted client communications are produced from a single lineage-tracked data layer and surfaced through a unified application, so advisors act on consistent, auditable information rather than reconciling five versions of the truth.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Advisors toggle between siloed portfolio, document, and CRM systems with no shared data layer, producing reconciliation errors and delayed morning prep. | A single Databricks App surfaces portfolio KPIs, IPS drift, filing-derived signals, and AI-drafted communications from one governed, lineage-tracked platform. |
| Unstructured filings and earnings transcripts are read manually or summarized by ungoverned point tools disconnected from portfolio positions. | Vector Search indexes over the document corpus feed a Knowledge Assistant sub-agent that grounds filing insights directly against live portfolio holdings. |
| Ad-hoc portfolio questions require analyst support or raw SQL access, creating bottlenecks and bypassing access controls. | An AI/BI Genie space lets advisors ask natural-language questions over the governed portfolio dataset with Unity Catalog permissions enforced automatically. |

## 2. Solution Components
The solution is composed of five AI-powered capabilities, each mapped to a specific Databricks product layer and unified under a single governed workspace.

| Capability | Purpose | Databricks products |
|---|---|---|
| Portfolio monitoring and IPS drift analysis | Surfaces AUM, performance, allocation drift, and rebalance-to-target detail across advisor, client, and account levels | Lakeflow, Unity Catalog, Databricks Apps |
| Document intelligence from SEC filings and earnings transcripts | Extracts per-holding KPI deltas, covenant health, and management tone from unstructured filings with grounded citations | Vector Search, Model Serving, Unity Catalog |
| Multi-agent client communication drafting | Orchestrates a research-to-construction-to-personalization agent cascade that produces human-reviewable client communications | Agent Bricks, Model Serving, Databricks Apps |
| BDC covenant surveillance | Monitors covenant conditions and flags breaches or deterioration as live alerts within the advisor workflow | Lakeflow, Unity Catalog, Databricks Apps |
| Natural-language portfolio Q&A | Lets advisors query governed portfolio data in plain English without writing SQL | Genie, Unity Catalog, Databricks Apps |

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
| Genie Space | Natural-language analytics over the solution's gold tables |
| Knowledge Assistant | Retrieval-augmented Q&A over the governed document corpus |
| MAS Serving Endpoint | Serves the solution's model for real-time/batch scoring |
| Lakeview Dashboard | Curated dashboards over the gold tables |
| Databricks App | Interactive front end for the solution |
| Vector Search Index | Vector index for retrieval over the corpus |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| Synthetic portfolio and client data (demo only) | Client profiles, account holdings, AUM/performance metrics, IPS targets, drift calculations, and alerts | Idempotent setup script executed via Databricks Asset Bundle job; populates gold-layer serving tables in Unity Catalog | On-demand (re-run setup job to reset) |
| SEC filings corpus (demo only) | Per-holding KPI deltas, covenant health signals, management-tone indicators, and grounded source citations | Lakeflow pipeline ingesting filing documents into bronze/silver tables; Vector Search indexes built over the processed corpus | Pipeline-driven; documented as a separate data-engineering project outside the app bundle |
| Earnings transcripts corpus (demo only) | Earnings call content used for signal extraction and natural-language retrieval | Lakeflow pipeline; Vector Search index built over transcript documents | Pipeline-driven; same data-engineering project as SEC filings |
| Market signals corpus (demo only) | Structured signals used for retrieval-augmented analytics | Lakeflow pipeline; Vector Search index built over signals data | Pipeline-driven; same data-engineering project as above |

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
### Module 1 — Portfolio Monitoring and KPI Intelligence

**Purpose:** Give advisors a real-time, consolidated view of AUM, performance, drift risk, and active alerts across their book of business. **Primary persona:** Wealth advisor.

**Functionality:** The module surfaces aggregated KPIs (AUM, performance versus benchmark, clients at risk), an asset-allocation breakdown, a top-holdings summary, and a live alert feed — all computed from pre-aggregated gold-layer tables served through a SQL Warehouse. Advisors arrive each morning with a prioritized picture of where attention is needed before opening any other system.

**Databricks products:** Lakeflow (bronze-to-gold pipeline producing the serving tables), Unity Catalog (governed data layer), Databricks SQL (SQL Warehouse powering dashboard queries), Databricks Apps (React front end rendering the KPI surfaces)

---

### Module 2 — IPS Drift Analysis

**Purpose:** Identify and quantify Investment Policy Statement drift at the advisor, client, and account level so rebalancing decisions can be made quickly and precisely. **Primary persona:** Wealth advisor / portfolio analyst.

**Functionality:** The module computes each account's deviation from IPS target and tolerance bands, then surfaces both dollar-to-band and dollar-to-target rebalance figures at every level of the advisory hierarchy. Advisors can drill from a book-level drift summary down to the specific account and asset class requiring action.

**Databricks products:** Lakeflow (pipeline maintaining position and IPS target data), Databricks SQL (warehouse executing drift calculations against the gold layer), Databricks Apps (hierarchical drill-down UI)

---

### Module 3 — Document Intelligence

**Purpose:** Extract, structure, and surface material insights from SEC filings and earnings transcripts at the holding level so advisors can assess fundamental risk without reading raw documents. **Primary persona:** Wealth advisor / research analyst.

**Functionality:** For each holding, the module presents KPI deltas derived from the most recent filings, a covenant-health indicator, and a management-tone signal, each grounded with citations to the source passage. Advisors can verify any AI-generated finding by inspecting the underlying excerpt directly in the interface.

**Databricks products:** Lakeflow (ingestion and processing pipeline for SEC filings and earnings transcripts), Vector Search (index over the filing and transcript corpus enabling retrieval-augmented generation), Model Serving (LLM endpoint performing extraction, tone analysis, and covenant assessment), Unity Catalog (lineage and governance for document assets), Databricks Apps (document intelligence UI with citation rendering)

---

### Module 4 — BDC Covenant Surveillance

**Purpose:** Continuously monitor Business Development Company covenant metrics and flag breaches or deterioration before they become compliance events. **Primary persona:** Wealth advisor / credit analyst.

**Functionality:** The module tracks covenant-relevant financial ratios extracted from filings against defined thresholds, surfacing a health gauge and trend for each monitored issuer. Alerts are generated automatically when a metric approaches or crosses a covenant boundary, feeding the active-alerts feed in the portfolio monitoring surface.

**Databricks products:** Lakeflow (pipeline extracting and refreshing covenant metrics from filings), Vector Search (retrieval over covenant-relevant filing passages), Model Serving (LLM extraction of structured covenant data from unstructured text), Databricks SQL (threshold evaluation and alert generation), Databricks Apps (covenant health display and alert integration)

---

### Module 5 — Multi-Agent Client Communication Drafting

**Purpose:** Automate the research-to-draft workflow for client-facing communications by orchestrating specialized AI agents, while keeping the advisor in final control. **Primary persona:** Wealth advisor / client relationship manager.

**Functionality:** A Multi-Agent Supervisor sequences three agents — a research agent that retrieves relevant market and portfolio context, a portfolio construction agent that frames the investment rationale, and a client personalization agent that tailors tone and content to the specific client — producing a complete draft communication ready for advisor review and approval. The advisor can inspect each agent's reasoning step before sending.

**Databricks products:** Mosaic AI Agent Bricks (Multi-Agent Supervisor orchestrating the three-agent cascade), Vector Search (retrieval of filing, signal, and portfolio context for the research agent), Model Serving (LLM inference for each agent step), MLflow (agent trace logging for auditability), Databricks Apps (orchestration UI with human-in-the-loop approval workflow)

---

### Module 6 — Natural-Language Portfolio Q&A

**Purpose:** Let advisors query the governed portfolio dataset in plain English without writing SQL, accelerating ad hoc analysis during client meetings or morning prep. **Primary persona:** Wealth advisor.

**Functionality:** An embedded Genie space translates natural-language questions into SQL executed against the gold-layer portfolio tables, returning answers with the underlying query visible for transparency. Advisors can ask questions ranging from simple lookups ("which clients are overweight equities?") to comparative analysis across the book, with results grounded in the same governed data that powers every other module.

**Databricks products:** AI/BI Genie (natural-language-to-SQL interface over the portfolio dataset), Databricks SQL (warehouse executing Genie-generated queries), Unity Catalog (schema governance ensuring Genie operates only on authorized tables), Databricks Apps (embedded Genie surface within the advisor workspace)

---

### Module 7 — Conversational Portfolio Assistant

**Purpose:** Provide advisors with a persistent, streaming chat interface for open-ended portfolio questions and morning briefing summaries accessible from anywhere in the application. **Primary persona:** Wealth advisor.

**Functionality:** A floating assistant streams responses from a Model Serving endpoint through the AI Gateway, drawing on portfolio context to answer questions, surface alerts, and generate briefing narratives in real time. The morning briefing capability proactively synthesizes overnight developments — market moves, new alerts, and IPS drift changes — into a concise advisor-ready summary on demand.

**Databricks products:** Model Serving (LLM endpoint backing the streaming chat), Mosaic AI Gateway (routing and governance for model calls), Databricks Apps (floating chat UI and morning briefing notification component)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Node.js v22+, npm, and the Databricks CLI installed locally. The target workspace must have a SQL Warehouse, Unity Catalog enabled, access to Mosaic AI (Model Serving, Agent Bricks, Vector Search), a Genie space, and a Lakebase (Postgres) instance. Before running the deploy steps below, provision all manual components (see the note at the end of this section) and record their IDs. Set `DATABRICKS_HOST` in your environment or configure a CLI profile, then populate all bundle variables (`sql_warehouse_id`, `genie_space_id`, `serving_endpoint_name`, `postgres_branch`, `postgres_database`, and related) in `databricks.yml` or via `--var` / `DATABRICKS_BUNDLE_VAR_*`.

**Compute:** The app targets a serverless SQL Warehouse for all dashboard queries. No pinned Databricks Runtime is required for the application itself; the data-setup job runs on the warehouse defined by `sql_warehouse_id`.

```bash
# 1. Install frontend/backend dependencies (also runs TypeScript codegen)
npm install

# 2. Copy the environment template and fill in workspace-specific values
cp .env.example .env

# 3. Validate the bundle configuration against the target workspace
databricks bundle validate -t dev

# 4. Seed the governed data foundation (idempotent; safe to re-run)
databricks bundle run awm_advisor_setup -t dev

# 5. Deploy the Databricks App via the Asset Bundle
databricks bundle deploy -t dev

# 6. Start the app
databricks bundle run app -t dev
```

**Validation:** After step 6, confirm the app is running and all resource bindings are healthy. The `npm run test` command executes the Vitest suite plus smoke tests against the built server and can be run locally against the deployed environment to verify API routes respond correctly. On the Tech Stack screen of the running app, deep-links into workspace assets (jobs, agents, MLflow traces, Genie, lineage) should resolve without errors, confirming that all bundle variables were wired correctly.

> **Note — components not deployable via Asset Bundle:** The following must be provisioned manually before `bundle deploy`, then referenced by ID through bundle variables. Detailed instructions are in `MANUAL_DEPLOY.md`.
>
> - **Genie space** for natural-language analytics over the portfolio dataset (not a DAB resource type; create in the Genie UI and copy the space ID).
> - **Mosaic AI Supervisor Agent and its Model Serving endpoint** (created through Agent Bricks, outside DABs).
> - **Knowledge Assistant sub-agent and Vector Search indexes** over the filings and signals corpus (Vector Search indexes are not DAB-deployable; attach to the Knowledge Assistant after creation).
> - **Bronze/silver/gold Unity Catalog tables and Lakeflow pipeline** (lives in a separate data-engineering project; the app only requires a warehouse pointed at the finished schema).
> - **Lakebase (Postgres) instance** (provisioned separately; supply the branch and database names as bundle variables).
> - **Lakeview (AI/BI) dashboard** (optional; can be promoted to bundle-managed by exporting the dashboard JSON and adding a `dashboards` resource, but is otherwise maintained manually).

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
