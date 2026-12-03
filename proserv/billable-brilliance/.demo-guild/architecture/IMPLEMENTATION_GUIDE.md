# Billable Brilliance: AI-Powered Professional Services Staffing Demo
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: billable-brilliance demo.

| Overview |  |
|---|---|
| What it is | A self-contained Databricks demo for professional services firms showing how rising utilization, skill-gap contracting, and unstaffed pipeline silently erode margin. The demo surfaces these leaks on an AI/BI dashboard and lets users act in a Resource Command Center—swapping contractors for bench FTEs using Vector Search recommendations and Claude-powered chat—turning 'we think we're leaking margin' into named people to swap and margin points recovered. |
| Intended audience | Teams pursuing Resource & Staffing Optimization; Margin Recovery, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Vector Search, Mosaic AI / GenAI, AI/BI Dashboards, AI/BI Genie, Unity Catalog (Governance)). |
| Time to deploy | About 30 to 45 minutes for the demo (including the data build and Vector Search index sync); 6 to 12 weeks to a production deployment. |
| Built with | Databricks Apps, Vector Search, Mosaic AI / GenAI, AI/BI Dashboards, AI/BI Genie, Unity Catalog (Governance) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Professional services margin analytics fails when structured workforce data (rosters, bill rates, utilization) and unstructured content (RFPs, statements of work) live in separate systems with no shared governance layer. Databricks solves this by unifying both on Delta Lake under Unity Catalog, so a single governed data model drives every surface in the solution: AI/BI Dashboards for trend visualization, a Genie space for natural-language analytics over the same tables, Vector Search indexes for semantic talent matching against employee skill profiles and document corpora, and Foundation Model APIs for conversational recommendations, all served through a Databricks App front end. Elastic SQL Warehouse compute means the same platform handles ad hoc analyst queries and real-time app interactions without a separate BI stack, a separate search service, or a separate LLM gateway to govern and maintain.

**The problem this solves:**

In a professional services firm, margin erodes silently across three failure modes that no single system exposes together: senior consultants sitting underutilized while demand rises, expensive contractors backfilling skill gaps that bench talent could cover at higher margin, and signed pipeline sitting unstaffed because matching required skills to available people is a manual, slow process. The result is revenue left on the bench, contractor spend climbing in the forecast, and sold contract value outrunning assigned headcount. This solution makes all three leaks visible on a single analytics surface and then closes the loop, letting delivery leaders act directly by surfacing semantically matched bench candidates, modeling the margin impact of a resource swap, and answering follow-up staffing questions in natural language against the same governed data.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Utilization, contractor spend, and pipeline staffing gaps live in separate reports with no unified view, so margin erosion is only visible after the fact. | An AI/BI Dashboard and Genie space surface utilization trends, outsourcing cost forecasts, and open headcount gaps together in real time against a single governed data model. |
| Identifying bench talent to replace a contractor requires manual cross-referencing of skill lists, availability trackers, and rate sheets across disconnected tools. | Vector Search over employee skill profiles instantly ranks semantically matched bench candidates for any open role, with projected margin impact computed on the spot. |
| Answering ad hoc staffing questions ("who on the bench covers this skill gap?") means waiting for a data analyst to run a query and return results. | A Genie space and an in-app AI chat drawer let delivery leaders ask natural-language questions directly against the governed workforce tables and get immediate, cited answers. |

## 2. Solution Components
This solution combines five AI-powered capabilities on Databricks to help professional-services leaders close the gap between billable capacity and delivered margin.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Resource & Staffing Optimization | Identify underutilized consultants and flag contractor-for-FTE swap opportunities with AI-generated recommendations | Databricks Apps, Model Serving (Foundation Models), Vector Search, Unity Catalog |
| Margin Recovery | Recompute projected engagement margin in real time when a staffing swap is applied | Databricks Apps, Model Serving (Foundation Models), Unity Catalog, SQL Warehouse |
| Talent Matching | Rank available bench consultants against open RFP skill requirements using semantic similarity | Vector Search, Model Serving (embeddings), Unity Catalog, Databricks Apps |
| Pipeline Management | Surface unstaffed pipeline deals with required skills and match bench capacity to near-signed work | Databricks Apps, Vector Search, Unity Catalog, SQL Warehouse |
| Workforce Analytics | Visualize utilization trends, outsourcing cost trajectories, and skill demand-supply gaps; support natural-language follow-up questions | AI/BI Dashboard, Genie, Unity Catalog, Lakeflow |

## 3. Reference Architecture
*(Bound reference architecture: `arch_rag_agentic` — bind_with_review @ MED.)*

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
|--------|--------------|-----------------|---------|
| Synthetic seed snapshot (demo-only) | Consultant roster with skills, bill/cost rates, seniority, availability; active projects with financials and per-seat staffing; RFP pipeline with deal values and required skills; monthly utilization and outsourcing-cost metrics; sold-project trends; skill demand-vs-supply gaps; RFP/SOW narrative documents | Pre-generated NDJSON and DDL files shipped with the bundle are loaded into Unity Catalog tables by a setup notebook at install time; no live external connection | One-time load per deployment; re-run the seed-load task to reset to the original snapshot |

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
### Module 1 — Workforce Analytics Dashboard

**Purpose:** Give finance and delivery leadership a single, governed view of the utilization, margin, and skill-supply trends driving staffing decisions. **Primary persona:** CFO / COO / Head of Delivery.

**Functionality:** The user reviews an embedded AI/BI dashboard covering consultant utilization rates, outsourcing cost trends, sold project value versus open headcount, and a skills demand-supply matrix across a rolling 12-month window (six months actual, six months forecast). The dashboard surfaces where margin erosion is occurring and which skill gaps are driving contractor spend.

**Databricks products:** AI/BI Dashboards, Unity Catalog (SQL Warehouse), Databricks Apps

---

### Module 2 — Natural-Language Workforce Q&A

**Purpose:** Let business users ask ad hoc questions about workforce data in plain English without writing SQL. **Primary persona:** CFO / COO / Head of Delivery.

**Functionality:** A Genie space embedded within the Analytics view answers conversational questions (for example, "How many consultants are available in the next 30 days?" or "Which skills have the widest demand gap?") by querying the governed workforce and project tables and returning results with a natural-language explanation.

**Databricks products:** AI/BI Genie, Unity Catalog (SQL Warehouse), Databricks Apps

---

### Module 3 — Skill-Gap and Margin Recovery Analysis

**Purpose:** Identify the specific roles and skill categories where contractor back-fill is eroding project margin and quantify the recovery opportunity. **Primary persona:** Head of Delivery / Resource Manager.

**Functionality:** The Resource Management view flags active project seats filled by contractors where a lower-cost internal consultant could substitute, and recomputes projected project margin in real time when a swap is proposed. In the demo, this surfaces roles such as AI specialist and Tax SME as the highest-cost contractor categories.

**Databricks products:** Unity Catalog (SQL Warehouse), Databricks Apps, Foundation Model APIs (Claude)

---

### Module 4 — Talent Matching via Semantic Search

**Purpose:** Surface bench consultants whose skills best match an open project or RFP requirement using semantic similarity rather than exact keyword lookup. **Primary persona:** Resource Manager / Staffing Coordinator.

**Functionality:** When a user requests candidates for a flagged role, a Vector Search index over the consultant roster retrieves semantically similar profiles ranked by skill fit, returning a shortlist with match grades so the resource manager can act immediately rather than manually scanning the bench.

**Databricks products:** Vector Search, Unity Catalog (SQL Warehouse), Foundation Model APIs (embeddings), Databricks Apps

---

### Module 5 — RFP and Document Intelligence

**Purpose:** Make unstructured proposal and statement-of-work content searchable and retrievable alongside structured pipeline data. **Primary persona:** Head of Delivery / Pursuit Manager.

**Functionality:** A Vector Search index over ingested RFP and SOW documents enables retrieval-augmented lookup so that users and the AI assistant can ground responses in actual contract language, required deliverables, and skill specifications from the active pipeline.

**Databricks products:** Vector Search, Unity Catalog (SQL Warehouse), Foundation Model APIs (embeddings), Databricks Apps

---

### Module 6 — Pipeline Staffing and Resource Assignment

**Purpose:** Connect the sales pipeline to the available bench so that signed and near-signed work can be staffed before delivery gaps open. **Primary persona:** Head of Delivery / Resource Manager.

**Functionality:** The Resource Management view presents pipeline proposals alongside their required skills and deal value, and lets the user assign bench consultants to open seats; the system validates skill fit using the same Vector Search index that powers talent matching and updates projected staffing coverage on the spot.

**Databricks products:** Vector Search, Unity Catalog (SQL Warehouse), Databricks Apps, Foundation Model APIs (Claude)

---

### Module 7 — AI-Assisted Resource Recommendations and Chat

**Purpose:** Provide a context-aware conversational assistant that answers staffing questions and explains swap recommendations within the resource management workflow. **Primary persona:** Resource Manager / Head of Delivery.

**Functionality:** A chat drawer in the Resource Management view lets users ask questions such as which bench consultants can fill a specific skill gap; the assistant draws on the governed workforce tables and the active project context to return named recommendations with reasoning, without requiring the user to leave the workflow.

**Databricks products:** Foundation Model APIs (Claude), Unity Catalog (SQL Warehouse), Databricks Apps

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI ≥ 0.281.0 (`databricks --version`; earlier versions reject dashboard fields and have a Terraform download bug); a configured CLI profile authenticated to the target workspace (`databricks auth login`); a Unity Catalog catalog that already exists with `CREATE SCHEMA` privileges for the deploying identity; a running SQL Warehouse (note its ID); Foundation Model APIs enabled in the workspace (confirm with `databricks serving-endpoints list --profile <profile> | grep claude`); permissions to create Vector Search endpoints/indexes and Genie Spaces; network access to the workspace (VPN/IP allowlist if enforced).

**Compute:** Serverless compute is used for the setup job notebooks; the app runs on Databricks Apps managed compute. No pinned Databricks Runtime is required.

```bash
# 1. Clone the repository
git clone https://github.com/emersonbayuk/billable-brilliance-handoff.git
cd billable-brilliance-handoff

# 2. Validate the bundle
# Expect output ending in "Validation OK!"
databricks bundle validate -t dev --profile <profile>

# 3. Deploy bundle-managed resources
# Creates the schema, volume, AI/BI dashboard, app, and setup job.
# Expect output ending in "Deployment complete!"
# Override defaults as needed with --var flags (catalog, schema, warehouse_id, etc.)
databricks bundle deploy -t dev --profile <profile> \
  --var "catalog=<catalog>" \
  --var "schema=<schema>" \
  --var "warehouse_id=<warehouse_id>"

# 4. Run the setup pipeline (data + Vector Search + Genie Space)
# Three tasks run in order:
#   Task 1 - seed-data loader: recreates the 10 demo tables from the shipped snapshot
#   Task 2 - Vector Search builder: creates the endpoint (if needed) and both indexes,
#            and grants the app service principal SELECT on the indexes
#   Task 3 - Genie/config setup: creates runtime tables, grants the app service principal
#            USE CATALOG, creates the Genie Space, and records its ID in the config table
# Takes ~10-20 minutes; most time is Vector Search index sync.
# Expect: run reaches TERMINATED ... SUCCESS with all three tasks green.
databricks bundle run data_generation_pipeline -t dev --profile <profile> \
  --var "catalog=<catalog>" \
  --var "schema=<schema>" \
  --var "warehouse_id=<warehouse_id>"

# 5. Start the app
# Expect: "App started successfully" followed by the app URL.
databricks bundle run billable_brilliance_cfo -t dev --profile <profile> \
  --var "catalog=<catalog>" \
  --var "schema=<schema>" \
  --var "warehouse_id=<warehouse_id>"
```

**Validation:** Confirm each layer using the checks below. Supply your fully-qualified schema and warehouse ID where indicated.

- **Data:** Query `SHOW TABLES IN <catalog>.<schema>` via the SQL Statements API and confirm all 10 demo tables plus the runtime config and reserved tables are present.
- **Vector Search indexes:** Run `databricks vector-search-indexes get-index <catalog>.<schema>.employees_vsi --profile <profile>` and `...documents_vsi` -- both should return `status.ready = true` with non-zero indexed row counts.
- **Genie Space wired:** Query `SELECT * FROM <catalog>.<schema>._app_config WHERE key='genie_space_id'` -- expect one row with a space ID.
- **App running:** Run `databricks apps get <app_name>-dev --profile <profile>` -- expect `app_status.state = RUNNING`.
- **Grants in place:** Call `databricks api get "/api/2.1/unity-catalog/permissions/schema/<catalog>.<schema>" --profile <profile>` -- the app service principal should hold `USE_SCHEMA`, `SELECT`, and `MODIFY`.
- **End-to-end UI:** Open the app URL; confirm the Home page renders, the Analytics tab embeds the AI/BI dashboard, the Resource Management tab populates project cards and bench roster, the chat drawer returns a Foundation Model Claude answer, the Find Candidates button returns Vector Search-ranked results, and the Genie panel answers a natural-language question.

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
