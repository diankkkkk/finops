# Meridian Wealth Advisor Intelligence App
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: meridian-wealth-advisor demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App that gives ultra-high-net-worth wealth advisors a single governed workspace for their day: 360° household data, AI-surfaced relationship insights, trust & estate complexity, clause-level document intelligence, multi-agent outreach drafting, and a leadership dashboard — all in one application instead of five siloed systems. It demonstrates how Databricks unifies structured portfolio analytics, unstructured legal and SEC filing documents, and agentic AI workflows under Unity Catalog governance. |
| Intended audience | Teams pursuing Wealth advisor morning briefing automation; AI-powered trust & estate document clause intelligence, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving, Vector Search). |
| Time to deploy | About 45–60 minutes for the demo (including the data build and AI layer provisioning); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving, Vector Search |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Wealth advisory intelligence fails when structured portfolio data and unstructured legal documents live in separate systems with separate governance. Databricks solves this by unifying both on a single Data Intelligence Platform. Databricks SQL powers pre-computed household analytics at warehouse scale. A Genie space delivers natural-language querying over that governed dataset without writing SQL. Vector Search and a Knowledge Assistant agent bring clause-level retrieval over trust and estate documents. A Multi-Agent Supervisor orchestrates the full insight pipeline, with Model Serving handling outreach generation and Lakebase persisting human-approved outputs. Unity Catalog enforces lineage and access control across every layer. A Databricks App ties it together as a role-aware advisor interface, eliminating the stitched-stack fragility that comes from bolting a separate AI service, document store, and BI tool onto a data warehouse.

**The problem this solves:**

Ultra-high-net-worth wealth advisors manage households of extraordinary complexity: layered trust structures, held-away assets, multi-generational beneficiary relationships, and dense legal documents that no one has time to read clause by clause. Today that work is spread across a CRM, a portfolio system, a document repository, and ad-hoc analyst requests, so relationship risk surfaces late, wallet-share opportunities go unworked, and trust review flags get missed. This solution consolidates the full advisory workflow into a single governed application, surfacing AI-generated relationship insights, document intelligence, and a leadership view so advisors act on the right household at the right moment.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Advisors toggle between a CRM, portfolio system, and document repository to assemble a household picture manually. | A single Databricks App delivers a 360-degree household view, AI-surfaced insights, and clause-level document intelligence in one governed workspace. |
| Trust and estate document review is manual and episodic, so complex-clause risk and review-needed flags surface only when a problem escalates. | A Vector Search index and Knowledge Assistant agent continuously surface clause-level findings with plain-English interpretation and next-step guidance. |
| Leadership has no real-time, AI-enriched view across the advisor book, relying on static reports assembled after the fact. | A live leadership dashboard aggregates book-wide KPIs with AI-generated drill-in evidence, powered by Databricks SQL and Mosaic AI. |

## 2. Solution Components
The solution assembles five AI-powered capabilities on a unified Databricks stack, each mapped to a distinct advisor or leadership workflow.

| Capability | Purpose | Databricks products |
|---|---|---|
| Morning briefing automation | Surfaces daily AI-prioritized household insights and relationship alerts at session start | Model Serving, Lakeflow, Unity Catalog |
| Trust and estate document clause intelligence | Extracts, interprets, and risk-rates clauses from legal documents with source citations | Vector Search, Model Serving, Unity Catalog |
| Multi-agent client outreach drafting with human-in-the-loop approval | Orchestrates an agent cascade across account, CRM, and document context to draft and stage advisor-approved outreach | Multi-Agent Supervisor, Model Serving, Lakeflow, Unity Catalog |
| Natural-language portfolio querying | Lets advisors ask plain-English questions over governed household and portfolio data | Genie, SQL Warehouse, Unity Catalog |
| Leadership book-of-business analytics and attrition monitoring | Aggregates cross-advisor KPIs, growth trends, and attrition signals for leadership review | Genie, SQL Warehouse, Databricks Apps, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind @ HIGH.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog · Lakebase roles | Analytical governance + operational access; unified identity |
| Store — OLTP | Lakebase (Postgres) | Low-latency app state, transactional reads/writes |
| Store — analytical | Delta Lake / UC tables | Governed system of record + analytics/ML |
| Sync | Lakebase ↔ lakehouse | Keep operational + analytical copies coherent |
| Intelligence | Model Serving · Genie · SQL | Endpoints the app calls |
| Experience | Databricks Apps | Interactive UI / API |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Operational | App reads/writes to Lakebase (OLTP) | app_sessions, transactions |
| Silver/Gold | Synced into the governed lakehouse; conformed + aggregated | orders, daily_activity |
| Serving | Governed endpoints the app calls back into | scoring_endpoint, genie_room |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| Synthetic demo dataset (fabricated) | Household 360° profiles, managed assets, held-away estimates, wallet share, attrition risk scores, propensity scores, liabilities, net worth, trust entities, beneficiary relationships, CRM activities, advisor notes, and leadership aggregates | Idempotent SQL setup script populates pre-computed gold tables in Unity Catalog via a SQL Warehouse; portable cross-cloud export/deploy tooling replicates the full dataset across workspaces | Seeded on demand; outreach-email drafts cached at most once per household per day in Lakebase |
| Synthetic trust and estate documents (fabricated PDFs) | Legal document corpus for clause-level intelligence: detected clauses with article/page/line citations, plain-English interpretations, risk and suitability indicators | PDF files stored in a Unity Catalog Volume and served inline by the Files AppKit plugin; a Vector Search index and Knowledge Assistant are provisioned automatically by the deploy script | Seeded on demand via the deploy script |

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
### Module 1 — Advisor Morning Briefing
**Purpose:** Deliver a personalized, AI-generated daily briefing to each advisor before their first client interaction. **Primary persona:** Wealth advisor.
**Functionality:** A notification surface in the application sidebar surfaces a synthesized summary of the advisor's book — flagged attrition risks, pending trust reviews, and priority relationship actions — generated fresh each day. The briefing is produced by the Foundation Model API and cached in Lakebase so it renders instantly on demand.
**Databricks products:** Foundation Model API, Lakebase, Databricks Apps

---

### Module 2 — 360° Household Intelligence Cockpit
**Purpose:** Give advisors a single governed view of every household's financial position, relationship health, and AI-surfaced opportunities. **Primary persona:** Wealth advisor.
**Functionality:** The cockpit aggregates managed assets, held-away estimates, wallet share, trust entity counts, and attrition risk scores into a KPI row, then surfaces AI-generated insight cards with grounded source evidence drawn from advisor notes and financial data. Propensity scores, liability summaries, and relationship context are presented in the same view, eliminating the need to toggle between systems.
**Databricks products:** Databricks Apps, SQL Warehouse (via Analytics plugin), Model Serving, Unity Catalog

---

### Module 3 — Trust and Estate Document Clause Intelligence
**Purpose:** Automate clause-level review of legal trust and estate documents so advisors and trust officers can identify risk and complexity without manual document parsing. **Primary persona:** Trust officer, wealth advisor.
**Functionality:** Uploaded legal documents are indexed and analyzed at the clause level; each detected clause is source-cited to its article, page, and line, accompanied by a plain-English interpretation, recommended next steps, and an AI risk and suitability indicator. Documents are served inline from Unity Catalog Volumes so the advisor can read the original PDF alongside the AI findings.
**Databricks products:** Vector Search, Model Serving, Unity Catalog (Volumes), Databricks Apps

---

### Module 4 — Multi-Agent Client Outreach Drafting with Human-in-the-Loop Approval
**Purpose:** Orchestrate a multi-step agent cascade that drafts a personalized client outreach communication and holds it for advisor review before any action is taken. **Primary persona:** Wealth advisor.
**Functionality:** A Multi-Agent Supervisor sequences specialized agents covering account analysis, CRM activity review, trust-clause findings, and recommendation synthesis, then produces a draft outreach message grounded in that evidence. The advisor inspects the agent reasoning trace and approves, edits, or rejects the draft before it leaves the platform.
**Databricks products:** Model Serving (Multi-Agent Supervisor), Foundation Model API, Lakebase, Databricks Apps

---

### Module 5 — Natural-Language Portfolio Querying
**Purpose:** Let advisors ask plain-English questions about their household data without writing SQL or opening a separate analytics tool. **Primary persona:** Wealth advisor.
**Functionality:** An embedded Genie space translates natural-language questions into queries against the governed household dataset and returns answers with the underlying data, enabling ad hoc exploration of positions, allocations, and client attributes on demand.
**Databricks products:** AI/BI Genie, SQL Warehouse, Unity Catalog, Databricks Apps

---

### Module 6 — Leadership Book-of-Business Analytics and Attrition Monitoring
**Purpose:** Provide firm leadership with an aggregated, AI-annotated view of advisor performance, growth trends, and attrition risk across the entire book. **Primary persona:** Leader (regional or firm-level manager).
**Functionality:** A leadership dashboard presents KPI cards spanning assets under management, wallet share expansion, attrition exposure, and regional concentration, each annotated with an AI-generated insight and drill-in evidence panel. Growth forecasts, risk distributions, and advisor-level breakdowns allow leadership to identify where intervention or coaching is needed.
**Databricks products:** Databricks Apps, SQL Warehouse (via Analytics plugin), Model Serving, Unity Catalog

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Node.js v22+, npm, Databricks CLI, and a Databricks workspace with a SQL Warehouse. OAuth authentication is strongly recommended; set `DATABRICKS_HOST` in your environment or configure a CLI profile before running any deploy step.

**Compute:** The app and data layer use a SQL Warehouse (serverless or provisioned) declared as a resource binding in `app.yaml`. No pinned Databricks Runtime cluster is required for the application itself.

```bash
# 1. Install dependencies (also runs TypeScript codegen)
npm install

# 2. Configure environment
cp .env.example .env
# Edit .env: set DATABRICKS_HOST and all required resource IDs

# 3. Authenticate the Databricks CLI
databricks auth login --host https://<your-workspace-host>

# 4. Build the demo data foundation (idempotent; safe to re-run)
#    Runs the SQL setup script to populate all pre-computed gold tables
bash scripts/deploy.sh --config deploy.config.meridian --only data --data-source setup-sql

# 5. Deploy the full AI and application layer
#    Provisions structured data, generated PDFs, Lakebase rows, the Genie space,
#    Vector Search index, Knowledge Assistant, Multi-Agent Supervisor, and the
#    Databricks App — no manual UI steps required
bash scripts/deploy.sh --config deploy.config.meridian

# 6. (Optional) Validate the bundle configuration before deploying to a named target
databricks bundle validate -t dev

# 7. Deploy via Asset Bundle and start the app
databricks bundle deploy -t dev
databricks bundle run app -t dev
```

**Validation:** The deployment runbook in `DEPLOYMENT.md` defines a browser acceptance gate. After `databricks bundle run app` completes, open the app URL surfaced by the CLI, confirm the Advisor Cockpit home screen loads with KPI cards and AI Top Insight cards, navigate to the Genie screen to verify the natural-language analytics surface is reachable, and open the Agent Orchestration screen to confirm the multi-agent cascade renders. A smoke-test suite is also available locally via `npm run test`.

> Note: No Asset Bundle definitions (`bundles: None`) are present in the sources. The full deploy is driven by `scripts/deploy.sh` together with `databricks bundle deploy`; the bundle targets (`dev`, `prod`, `aws`, `gcp`) are configured in `databricks.yml` and accept per-target resource IDs as bundle variables or `DATABRICKS_BUNDLE_VAR_*` environment variables.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Performance Efficiency** — Postgres-native OLTP for the app; lakehouse for analytics/ML.
- **Governance** — one governed analytical system of record behind the operational tier.
- **Reliability** — managed Postgres + coherent sync instead of a bolted-on external DB.
- **Production gap-fill (for IGs):** real auth/SSO, connection pooling + scaling, sync SLAs and
  conflict handling, backup/DR for the operational tier.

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
