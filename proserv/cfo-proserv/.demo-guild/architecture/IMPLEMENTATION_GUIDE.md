# CFO Operations Platform for Professional Services
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: cfo-proserv demo.

| Overview |  |
|---|---|
| What it is | A deployable Databricks Asset Bundle that stands up a CFO operations platform for a professional-services firm: a governed medallion over ERP/CRM/HR data, persona-keyed AI insight tiles, a Genie-backed chat agent, two interactive dashboards, and an AI Cost & Governance tab that attributes model spend to clients, engagements, and practices. |
| Intended audience | Professional-services finance and operations leaders pursuing unified financial analytics and AI cost transparency, and the data and platform teams who support them. |
| Outcome delivered | One governed view spanning financial performance, operational KPIs, and AI-spend attribution — with self-serve natural-language analytics and AI-generated executive narratives on top. |
| Requirements | A Unity Catalog-enabled Databricks workspace with Lakeflow (Connect + Declarative Pipelines), Databricks SQL (serverless), AI/BI Dashboards, AI/BI Genie, the AI Gateway with Foundation Model access, and Databricks Apps. |
| Time to deploy | About 45–60 minutes for the demo (including the synthetic-data build and insight pre-cache); 3–6 months to a production deployment. |
| Built with | Lakeflow Connect, Lakeflow Declarative Pipelines, Unity Catalog, Databricks SQL, AI/BI Dashboards, AI/BI Genie, AI Gateway + Foundation Models, Databricks Apps |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

A CFO operations platform for professional services spans structured financial data (ERP, billing, payroll), CRM pipeline data, and the platform's own usage telemetry. Stitching those together across separate BI, ML, and chat tools creates governance gaps, stale joins, and duplicated compute. Databricks unifies every layer on one platform: Lakeflow transforms raw source data through bronze, silver, and gold layers; Databricks SQL and AI/BI Dashboards serve governed financial KPIs; a Genie space exposes those same gold tables to natural-language questions; Foundation Models routed through the AI Gateway power executive insight narratives; and a Databricks App delivers the CFO-facing interface. Unity Catalog enforces lineage and access control across all of it, so financial reporting, operational analytics, and AI-spend attribution share one governed data layer rather than three siloed ones.

**The problem this solves:**

Professional-services CFOs operate across fragmented systems: an ERP for actuals, spreadsheets for reforecasting, separate BI tools for utilization and pipeline, and no governed view of what AI tooling costs by client or practice. The result is slow month-end cycles, inconsistent KPIs across teams, and no ability to attribute GenAI spend to the engagements that generated it. This solution replaces that patchwork with a single governed platform that delivers real-time financial dashboards, natural-language self-service analytics, AI-generated root-cause narratives, and a transparent AI cost and governance layer tied to clients, engagements, and cost centers.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Financial KPIs live in disconnected ERP exports and spreadsheets, producing inconsistent numbers across teams and a slow, manual close. | Lakeflow pipelines and Databricks SQL maintain one governed gold layer, so dashboards and Genie answers always reflect the same authoritative figures. |
| Finance stakeholders open tickets and wait for data teams to answer questions about utilization, realization, or pipeline coverage. | A Genie space over the gold tables lets any finance stakeholder ask natural-language questions and get governed, auditable answers without analyst intervention. |
| GenAI tool costs are tracked as undifferentiated IT spend, with no visibility into which clients, engagements, or practices drive consumption. | An AI Cost and Governance layer built on platform system tables attributes model spend to clients, engagements, and cost centers in the same interface as operational financials. |

## 2. Solution Components
This solution assembles six integrated capabilities on Databricks, covering the full CFO operations workflow from raw data ingestion through executive-ready AI insight delivery.

| Capability | Purpose | Databricks products |
|---|---|---|
| Financial operations analytics | Unified reporting across revenue, margin, utilization, receivables, and cost-center data | Lakeflow, Unity Catalog, AI/BI Dashboards, Databricks SQL |
| Natural-language financial Q&A | Ad-hoc "why" questions over governed gold data, answered with root-cause drill-down | Genie, Databricks SQL, Unity Catalog |
| AI-generated executive insights | Persona-keyed root-cause narratives, pre-computed for the default view and generated on demand when filtered | AI Gateway + Foundation Models, Genie, Databricks Apps |
| Multi-persona dashboarding | Role-keyed insight tiles and chat UI tailored to each persona's remit | Databricks Apps, AI/BI Dashboards, Genie |
| GenAI cost attribution and governance | Attributes model-serving and gateway spend by client, engagement, practice, and cost center | AI Gateway, Unity Catalog (system tables), AI/BI Dashboards, Databricks Apps |
| Customer data onboarding | Semantic + LLM-assisted mapping from a customer's source schemas to the solution's data model, with confidence-flagged review | AI Gateway + Foundation Models, Unity Catalog, Lakeflow |

## 3. Reference Architecture

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog + AI Gateway | UC — grants, RLS/CLS, lineage to tile/answer, certified metrics. AI Gateway — AI governance: usage/cost telemetry, budgets, rate limits, guardrails |
| Store | Delta Lake / UC gold tables | Well-modeled marts (dims + facts + AI-cost aggregates) |
| Semantics | Genie instructions · metric views · comments | Grounding for trustworthy NL answers |
| Serve | Databricks SQL; AI Gateway + Foundation Models | Query execution for BI + Genie; model routing + inference for insight narratives |
| Experience | Databricks Apps · AI/BI Dashboards · Genie | Persona-keyed app + canonical visuals + NL querying |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | Source-shaped ingest → conformed dims and facts | bronze_workday_* / bronze_sfdc_* → silver_dim_clients, silver_dim_projects, silver_dim_employees |
| Gold | Well-modeled marts + AI-cost aggregates with certified metrics | gold_regional_pnl, gold_project_profitability, gold_receivables_wip_aging, gold_ai_cost_observability |
| Semantic | Genie grounding + dashboard datasets + insight cache | genie_config, Lakeview datasets, gold_persona_insights |

### 3.3 Governance
Governance spans two planes. Unity Catalog governs data and assets (grants, row/column-level security, masking, lineage from source to tile/answer, certified metrics). The AI Gateway governs AI traffic (usage/cost attribution, budgets, rate limits, guardrails). In the demo, all data is synthetic and lives in a single `cfo_proserv` schema; the RLS/masking/lineage model is applied when connecting real sources.

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| SAP S/4HANA | GL (ACDOCA, BKPF/BSEG), AP (BSIK/LFA1/RBKP), AR (BSID/KNA1/VBRK), cost & profit centers (CSKS/CEPC) | SAP Business Data Cloud (BDC) — Delta Sharing | Near-real-time (GL) to weekly |
| Salesforce | Pipeline, invoicing, contracts, accounts | Lakeflow Connect (Salesforce CDC) | Near-real-time to daily |
| Workday | Staffing, time & billing, skills, compensation, org structure | Lakeflow Connect (Workday Reports) | Daily to monthly |
| Databricks system tables | AI usage & spend (`system.billing.usage`, `system.ai_gateway.usage`, external model spend, list prices) | Already in-workspace — no ingestion step | Continuous |

> All data in the demo is synthetic. Real-data onboarding connects the sources above via Lakeflow Connect, Delta Sharing, or Lakehouse Federation, then maps to the bronze layer through the customer-mapping notebook (Module 6). The AI Cost & Governance tab draws from the Databricks system tables once that mapping is complete.

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (demo default: `main.cfo_proserv`). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|
| `gold_regional_pnl` | Gold | region, office, practice, industry, revenue, forecast | P&L sliced by org dimension; backs the Exec Summary filters |
| `gold_project_profitability` | Gold | project, client, revenue, cost, margin | Project-level margin and profitability |
| `gold_receivables_wip_aging` | Gold | client_name, project_name, unbilled_amount, avg_days_unbilled, collection_priority_score | Aging/unbilled receivables with collection scoring |
| `gold_te_contract_audit` | Gold | client_name, actual_te_spend, total_contract_value, te_utilization_pct | T&E spend vs. contract value; flags outliers >6% |
| `gold_persona_insights` | Gold | persona, filter_key, insights, action_areas | Pre-computed persona insight tiles (Key Insights cache) |
| `gold_ai_cost_observability` | Gold | client, engagement, practice, cost_center, ai_cost | AI spend attributed by organizational dimension |
| `gold_ai_cost_by_practice` / `_by_engagement` / `_by_cost_center` / `_monthly` | Gold | dimension, ai_cost | Pre-aggregated AI-cost cuts for the governance tab |

### 4.3 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/synthetic feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to populate the gold serving tables and backtest KPIs | Backfill Bronze/Silver before go-live |
| Governance | Access roles and masking for sensitive HR/finance data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2 and Module 6) |

## 5. Modules in Detail
Modules map to the app's pages, plus the onboarding notebook.

### Module 1 — Executive Summary
**Purpose:** Give executives a persona-keyed landing view — AI-generated root-cause narratives and natural-language chat over governed data. **Primary persona:** Managing Partner / CFO, Finance Leader, HR (via the persona switcher).
**Functionality:** The landing page presents persona-keyed Key Insights tiles: the default firmwide view per persona is pre-computed and cached in `gold_persona_insights` (read with no live model call); when a filter is applied, insights are generated on demand — Claude via the AI Gateway (`/chat/completions`) — and written back to the cache so the next identical filter combination is served from gold. A persona switcher rekeys the tiles and chips, and a Genie chat bar answers natural-language "why" questions grounded on the gold semantics.
**Databricks products:** Databricks Apps, AI Gateway + Foundation Models (Claude Opus 4.7 / Haiku 4.5), Genie, Databricks SQL, Unity Catalog

---

### Module 2 — Finance Overview
**Purpose:** Deliver a finance-leader deep dive into revenue, margin, receivables, and T&E, with actionable follow-ups. **Primary persona:** Finance Leader.
**Functionality:** An embedded AI/BI (Lakeview) dashboard covers P&L, receivables aging, and margins; below it, action tables surface aging/unbilled receivables and T&E outliers (>6% of contract value), each with a draft-communications workflow that generates collection and notification emails via `ai_query()` (Llama 3.1 8B, with a Mixtral fallback). All tables read gold-layer aggregates refreshed by the pipeline.
**Databricks products:** Databricks Apps, AI/BI Dashboards (Lakeview), Databricks SQL, Foundation Models (`ai_query`), Unity Catalog

---

### Module 3 — Admin Overview
**Purpose:** Give practice and operations leadership a firm-management view across practices, offices, and industries. **Primary persona:** Admin/COO, Managing Partner.
**Functionality:** An embedded AI/BI (Lakeview) dashboard covers revenue-per-partner, practice/office performance, and headcount; below it, action tables flag practices running behind revenue target and departments over run-rate budget, with the same nudge/notification workflow as Finance.
**Databricks products:** Databricks Apps, AI/BI Dashboards (Lakeview), Databricks SQL, Unity Catalog

---

### Module 4 — AI Cost & Governance
**Purpose:** Give finance and technology leadership visibility into AI consumption spend, attributed to clients, engagements, practices, and cost centers. **Primary persona:** CFO, Head of Technology, Finance Controller.
**Functionality:** This tab aggregates AI Gateway usage and billing system data into cost breakdowns by organizational dimension, with budget tracking and a Genie chat bar for decision-oriented questions (recoverable vs. absorbed spend, provider concentration risk). In the demo it runs on synthetic look-alikes of the Databricks system tables; on deploy you repoint the gold views at the real `system.*` tables.
**Databricks products:** Databricks Apps, AI Gateway, Unity Catalog (system tables for billing and AI Gateway usage), AI/BI Dashboards (Lakeview), Genie

---

### Module 5 — Customer Data Onboarding via Schema Mapping
**Purpose:** Accelerate the transition from synthetic demo data to a customer's real source systems by automating column-level schema reconciliation (not an app page — the onboarding accelerator). **Primary persona:** Data Engineer, Solution Architect.
**Functionality:** A mapping notebook profiles the customer's source schemas, uses embedding-based semantic similarity plus an LLM reranker to match source columns to the solution's required bronze schema, and produces a reviewed mapping artifact and a gap report. Confident matches are wired automatically; uncertain or conflicting mappings are flagged for human review before bronze views are materialized.
**Databricks products:** Foundation Models (Claude via AI Gateway; BGE embeddings via the Foundation Model API), Unity Catalog, Lakeflow

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI (current release; `databricks --version` to confirm). A Unity Catalog-enabled workspace with Foundation Model access via the AI Gateway (Claude Opus 4.7, Claude Haiku 4.5, BGE embeddings), Genie spaces, AI/BI Dashboards (Lakeview), and Databricks Apps active. Your user needs `CREATE SCHEMA` on the target catalog, plus `USE SCHEMA`, `CREATE TABLE`, `MODIFY`, and `SELECT` on the demo schema; `CAN USE` on a SQL warehouse; `CAN QUERY` on the serving/gateway endpoints; and workspace-level create permissions for jobs, apps, dashboards, and Genie spaces. Gather your CLI profile, target catalog, schema name, SQL warehouse ID, and a unique Genie space title before starting.

**Compute:** Serverless compute is used for the Databricks App and the SQL warehouse-backed Genie space and dashboards. The data pipeline runs on the warehouse you supply; no pinned Databricks Runtime cluster is required.

```bash
# 1. Clone the repository and move to the repo root
git clone <repo-url>
cd <repo-root>

# 2. Authenticate the CLI
databricks auth login --host https://<your-workspace>.cloud.databricks.com --profile <profile-name>
databricks current-user me --profile <profile-name>

# 3. Initial deploy — creates the schema, hydrates synthetic bronze data,
#    builds silver/gold tables, provisions the Genie space, deploys the two
#    dashboards and the app, and pre-caches the persona insight tiles.
./deploy.sh \
  --profile <your-cli-profile> \
  --catalog main \
  --schema cfo_proserv \
  --warehouse-id <your-warehouse-id> \
  --genie-space-title "CFO Demo"

# 4. (Optional) Map real source data — open the customer-mapping notebook
#    in the workspace UI, set the source/target schema widgets, run the
#    profiling + mapping steps, review the gap report, then build the
#    bronze views over your data.

# 5. Re-deploy against real data (after mapping) — repoints the pipeline,
#    app, and Genie space at your bronze views and rebuilds silver/gold.
./deploy.sh \
  --profile <your-cli-profile> \
  --catalog main \
  --schema cfo_proserv \
  --warehouse-id <your-warehouse-id> \
  --genie-space-id <existing-space-id> \
  --genie-space-title "CFO Demo" \
  --refresh-data \
  --skip-bronze-hydrate
```

**Validation:** The deploy script prints the App URL on completion. Open it and click any insight chip — a cached Claude response should appear within seconds (or 30–60 seconds if the background insight-cache job is still warming, which completes 25–30 minutes after the initial deploy). Confirm the Genie space answers a natural-language question against the financial data, and that the AI Cost & Governance tab renders its cost breakdowns.

> **Note:** The Genie space is created at pipeline runtime and has no Asset Bundle resource type, so it cannot be managed by `bundle destroy`; teardown is handled by a dedicated script invoked through `teardown.sh`. The AI Cost & Governance tab runs on synthetic data in the demo; repointing it to the real Databricks `system.*` tables is a manual step until it is covered by the mapping workflow.

### 6.2 Build it in your environment (with Databricks Professional Services, a partner, or your own team)
Databricks Professional Services (or a certified partner) can lead the production build end to end; §8 sizes the engagement. Connect production data via Lakeflow Connect (and Delta Sharing / Lakehouse Federation) into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), repoint the AI Cost views at the real `system.*` tables, and tune for your domain. Production guidance per the Well-Architected Framework:
- **Governance** — NL answers and BI share one governed semantic layer and access model; the AI Gateway governs AI spend, budgets, and guardrails.
- **Operational Excellence** — certified metrics prevent metric drift across teams.
- **Cost** — serverless SQL scales to concurrency without a fixed BI cluster; the AI Gateway attributes and caps model spend.

## 7. Project Plan & Timeline
| Phase | Activities | Outcome | Indicative duration |
|---|---|---|---|
| Discovery & data modeling | Assess existing data assets; gap analysis against the solution's data model; target data modeling and integration plan; stand up the reference demo to align on scope | Integration plan + mapped target model | 2–4 weeks |
| Environment & access foundation | Provision the workspace and compute; establish the Unity Catalog metastore, catalog/schema structure, and the workspace/identity access framework (object-level grants) | Governed environment ready to receive data | 1–2 weeks |
| Data integration & solution deployment | Connect sources; ingest to bronze; deploy the solution bundle (Databricks Asset Bundle) to build silver → gold and provision the pipeline, Genie space, dashboards, and app against the mapped data; data-quality expectations | Solution running on production data | 3–6 weeks |
| Governance & hardening | Apply row/column-level security and masking on the populated tables; validate lineage; CI/CD, observability; repoint the AI Cost views at the real `system.*` tables | Production-ready, governed | 2–3 weeks |
| Go-live | UAT, validation, cutover | Live | 1–2 weeks |

> Discovery is a standard early SOW activity: confirm what data already exists, identify gaps against the solution's data model, and model the target before building — accelerated by the customer-mapping notebook (Module 6). Governance is staged deliberately: the access framework is set up with the environment, while row/column-level security and masking are applied in hardening, once the data they protect actually exists.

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

---

*Prepared by Databricks Field Engineering.*
