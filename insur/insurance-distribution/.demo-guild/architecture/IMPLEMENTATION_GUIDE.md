# Insurance Distribution Optimization App
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: insurance-distribution demo.

| Overview |  |
|---|---|
| What it is | A Databricks App that unifies captive insurer, non-captive agency, agent, and NPS views into a single distribution optimization platform. It embeds AI/BI dashboards and Genie conversational analytics, and uses an LLM to auto-generate personalized outreach emails for agents. The demo is fully deployable via a Databricks bundle with synthetic seed data. |
| Intended audience | Teams pursuing Insurance distribution analytics; Agent performance management, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Data Warehousing (Databricks SQL), Unity Catalog (Governance)). |
| Time to deploy | About 1–2 hours for the demo (including the data build); 8–12 weeks to a production deployment. |
| Built with | Databricks Apps, AI/BI Dashboards, AI/BI Genie, Mosaic AI / GenAI, Data Warehousing (Databricks SQL), Unity Catalog (Governance) |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**
Insurance distribution optimization sits at the intersection of structured policy and premium data, unstructured agent notes and market intelligence, and real-time scoring decisions — a combination that breaks stitched-together stacks. Databricks unifies all of it: Delta Lake provides a single, versioned data foundation across distribution hierarchies, producer performance, and product mix; Databricks SQL delivers low-latency warehouse queries that power AI/BI Dashboards and Genie spaces for natural-language analytics without data movement; Mosaic AI handles everything from embedding generation to agentic orchestration and Model Serving for scoring; and Unity Catalog enforces column-level governance across every asset. Databricks Apps then surfaces the entire capability as a governed, interactive front end — no glue code, no separate identity layer, no pipeline sprawl.

**The problem this solves:**
Insurance carriers and managing general agents struggle to translate distribution data into actionable channel strategy. Producer performance, product penetration, geographic opportunity, and competitive positioning live in separate systems, forcing analysts into slow, manual reconciliation before any decision can be made. Underwriting and distribution leaders lack a real-time view of which producers, products, or territories are underperforming and why. This solution replaces that fragmented workflow with an AI-driven application that continuously ingests, governs, and analyzes distribution signals, then surfaces prioritized recommendations — compressing the cycle from quarterly reviews to continuous, evidence-based optimization.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Producer and premium data is siloed across policy admin, CRM, and spreadsheets, requiring manual extraction before any analysis can begin. | A unified Delta Lake foundation consolidates all distribution data into a single governed layer, queryable in real time via Databricks SQL. |
| Analysts spend days building static reports that are outdated by the time leadership reviews them. | AI/BI Dashboards and a Genie space deliver self-service, natural-language analytics so distribution leaders get answers in minutes, not days. |
| Optimization recommendations are ad hoc, undocumented, and disconnected from the data that generated them. | A Mosaic AI agentic layer continuously scores opportunities, explains its reasoning, and surfaces prioritized actions through a governed Databricks App front end. |

## 2. Solution Components
This solution is composed of five integrated capabilities, each built on purpose-fit Databricks products and unified through a single governed data layer in Unity Catalog.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Insurance distribution analytics | Self-service natural-language querying of premium, policy, and channel performance data | Genie, Unity Catalog |
| Agent performance management | Track and benchmark individual and team producer metrics against targets | Genie, Lakeflow, Unity Catalog |
| Net Promoter Score tracking | Monitor customer satisfaction trends and correlate NPS signals with distribution outcomes | Lakeflow, Unity Catalog, Genie |
| AI-generated customer outreach | Produce personalized, context-aware outreach content for agents to deploy with customers | Model Serving, Agent Bricks, Unity Catalog |
| Non-captive agency lead management | Score, prioritize, and route leads across independent agency channels | Model Serving, Agent Bricks, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_bi_genie_analytics` — bind_with_review @ MED.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | Grants, RLS/CLS, lineage to tile/answer, certified metrics |
| Store | Delta Lake / UC gold tables | Well-modeled marts / dims+facts |
| Semantics | Genie instructions · metric views · comments | Grounding for trustworthy NL answers |
| Serve | Databricks SQL | Query execution for BI + Genie |
| Experience | AI/BI Dashboards · Genie | Canonical visuals + NL querying |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | (upstream) raw → conformed | (from bound ingestion pattern) |
| Gold | Well-modeled marts with certified metrics + descriptions | sales_mart, kpi_metrics |
| Semantic | Genie grounding + dashboard datasets | genie_room, dashboard_ds |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| *(No external sources are defined for this solution; all data is generated or configured within the platform.)* | | | |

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
### Module 1 — Distribution Analytics
**Purpose:** Deliver self-service, natural-language analytics over insurance distribution performance data. **Primary persona:** Distribution strategy analyst.
**Functionality:** Users ask plain-English questions about premium volume, channel mix, policy counts, and growth trends; the Genie space interprets the query, runs it against the curated distribution data, and returns charts and summaries without requiring SQL knowledge.
**Databricks products:** Genie, Databricks Apps, Unity Catalog

---

### Module 2 — Agent Performance Management
**Purpose:** Surface individual and team-level producer metrics so sales leaders can identify coaching opportunities and top performers. **Primary persona:** Sales manager / regional director.
**Functionality:** A Genie space lets managers explore agent-level KPIs such as conversion rates, policy persistency, and activity ratios through conversational queries, returning ranked comparisons and trend breakdowns on demand.
**Databricks products:** Genie, Databricks Apps, Unity Catalog

---

### Module 3 — Net Promoter Score Tracking
**Purpose:** Monitor customer satisfaction signals across distribution channels and correlate them with retention and growth outcomes. **Primary persona:** Customer experience lead.
**Functionality:** Users explore NPS trends by channel, product line, and time period through a Genie space, enabling them to pinpoint satisfaction drivers and flag at-risk segments before they affect retention.
**Databricks products:** Genie, Databricks Apps, Unity Catalog

---

### Module 4 — AI-Generated Customer Outreach
**Purpose:** Produce personalized, compliance-aware outreach content for agents to use in customer communications. **Primary persona:** Agent / producer.
**Functionality:** A multi-agent system, orchestrated by a Multi-Agent Supervisor, combines a retrieval agent backed by a Vector Search index over product and policy content with a generation agent served through Model Serving; together they draft tailored emails or messages that agents can review and send.
**Databricks products:** Mosaic AI Agent Framework (Multi-Agent Supervisor), Model Serving, Vector Search, Databricks Apps, Unity Catalog

---

### Module 5 — Non-Captive Agency Lead Management
**Purpose:** Help independent and non-captive agency partners prioritize and act on leads most likely to convert. **Primary persona:** Non-captive agency partner / independent agent.
**Functionality:** A propensity scoring model, deployed on Model Serving, ranks prospects and surfaces the highest-priority leads to agency users; agents can then trigger AI-generated outreach directly from the same interface, closing the loop between scoring and action.
**Databricks products:** Model Serving, Lakeflow, Mosaic AI Agent Framework, Databricks Apps, Unity Catalog

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** No deployment prerequisites, runtime requirements, workspace capabilities, or CLI dependencies are specified in the available sources.

**Compute:** No compute or runtime configuration is specified in the available sources.

```bash
# No deployment commands are available in the sources.
# Consult your Databricks account team for current deployment instructions.
```

**Validation:** No validation steps or check scripts are specified in the available sources.

> **Note:** Deployment metadata indicates no Asset Bundles, no setup scripts, and no manual components have been defined for this solution. Full deployment guidance should be obtained directly from the solution maintainers.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Governance** — NL answers and BI share one governed semantic layer and access model.
- **Operational Excellence** — certified metrics prevent metric drift across teams.
- **Cost** — serverless SQL scales to concurrency without a fixed BI cluster.
- **Production gap-fill (for IGs):** curate + certify the full metric set, tune Genie instructions,
  add RLS/masking, and establish a semantic-layer review process.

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
