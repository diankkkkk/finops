# Helix: AI-Native Financial Data Provider on Databricks
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: helix-data-provider demo.

| Overview |  |
|---|---|
| What it is | Helix is a reference implementation of a fictional financial data provider (market data, indexes, research, analytics) built end-to-end on Databricks. It demonstrates how a data publisher can govern a single copy of data in Unity Catalog and serve it simultaneously through SQL, natural-language Genie spaces, embedded AI/BI dashboards, Vector Search over research notes, and an AI assistant—all with one consistent metric definition and a full audit trail. The demo is designed for FinTech/data-provider accounts and the FINS SAs who sell to them. |
| Intended audience | Teams pursuing Financial data distribution and monetization; Governed metric views as single source of truth, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Unity Catalog (Governance), AI/BI Genie, AI/BI Dashboards, Vector Search, Model Serving, Lakebase). |
| Time to deploy | About 15 minutes for the demo (including the data build); 3 to 6 months to a production deployment. |
| Built with | Unity Catalog (Governance), AI/BI Genie, AI/BI Dashboards, Vector Search, Model Serving, Lakebase |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Financial data providers distribute the same underlying data across feeds, portals, APIs, and AI agents, and every channel traditionally demands its own copy, its own metric definitions, and its own entitlement logic. Databricks eliminates that fragmentation by serving every surface from one governed platform. Unity Catalog enforces a single definition of each measure and a single entitlement policy, whether the consumer is a SQL analyst, an embedded AI/BI Dashboard, a Genie space for natural-language analytics, or a subscriber's own AI agent reaching data through Vector Search and managed MCP. Model Serving powers the AI assistant layer, Lakebase persists conversation history and audit state, and Databricks Apps delivers the subscriber-facing portal, all without data ever leaving the governed perimeter. One platform, one lineage trail, zero definition drift across channels.

**The problem this solves:**

Data providers today maintain parallel pipelines for every delivery channel: flat files for one subscriber segment, a portal for another, and ad-hoc extracts for AI use cases. Each copy carries its own metric logic, creating reconciliation risk and compliance exposure when definitions diverge. Entitlements are re-implemented in each channel, multiplying the surface area for errors. This solution collapses all delivery channels onto a single governed data layer, so every subscriber, whether querying through SQL, conversational AI, or their own agent, reads from the same certified metrics under the same access controls, with a unified audit trail covering both data reads and AI-generated answers.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Each delivery channel maintains its own copy of the data with independently defined metrics, creating reconciliation risk and version drift across subscribers. | A single Unity Catalog layer with certified metric views serves every channel, so SQL workbenches, Genie spaces, dashboards, and external AI agents all resolve to the same definition. |
| Entitlement logic is re-implemented per channel, multiplying compliance exposure and making subscriber permission changes a multi-system operation. | Unity Catalog governs access once, and every surface, from embedded dashboards to Vector Search queries to Model Serving-powered assistants, inherits the same policy automatically. |
| AI and natural-language access to financial data is bolted on outside the governed stack, with no audit trail linking AI-generated answers back to the underlying data reads. | Lakebase captures both data-access events and live AI assistant turns in a single timeline, giving providers a complete, auditable record of how data was consumed and what answers were generated. |

## 2. Solution Components
This solution assembles five tightly integrated capabilities on Databricks, covering the full lifecycle from governed data distribution to subscriber-facing AI analytics.

| Capability | Purpose | Databricks products |
|---|---|---|
| Financial data distribution and monetization | Publish governed data products to subscribers with consistent entitlements across every delivery channel | Unity Catalog, Databricks Marketplace |
| Governed metric views as single source of truth | Define each measure once so every surface, query, and AI answer uses the same certified calculation | Unity Catalog metric views, serverless SQL warehouse |
| Natural-language analytics over market and research data | Let subscribers query market data, risk metrics, and research in plain English without writing SQL | Genie, Vector Search, AI/BI Dashboards |
| AI-assisted index construction and product publishing | Guide analysts through methodology design, screening, and constituent selection with an embedded AI workflow | Model Serving, Genie, Unity Catalog |
| Subscriber-facing AI assistant with audit trail | Deliver a branded conversational assistant with full lineage of data reads and AI turns for compliance | Databricks Apps, Model Serving, Lakebase, Unity Catalog |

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
|---|---|---|---|
| Yahoo Finance | Daily prices for S&P 500 equities and bond ETFs, dividends, and splits | Script-based pull via the Yahoo Finance API, landing results as Parquet in a Unity Catalog volume | Daily (run before each demo via the data-refresh script) |
| FRED (Federal Reserve Economic Data) | 29 macroeconomic series (rates, spreads, and economic indicators) | Script-based pull via the FRED API, landing results as Parquet in a Unity Catalog volume | Daily (same data-refresh script) |
| Public company financials | Quarterly financial statements for a sample of US banks; earnings data for large-cap equities | Script-based pull, stored as Parquet snapshots in Unity Catalog | Daily (same data-refresh script) |
| Committed Parquet snapshot | Baseline historical market data seeded at install time; provides coverage before live pulls begin | Bundled with the repository and loaded during setup via Databricks Asset Bundles | Static baseline; live data layered on top at each refresh |
| Synthetic data generator (demo only) | Mid-cap fundamental data, news, analyst research notes, audit events, and subscriber personas | Generated at setup and refresh time by a synthetic-data generation script; written directly to Unity Catalog tables | Dates advance forward with each data refresh; no external source |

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
### Module 1 — Financial Data Distribution and Monetization

**Purpose:** Expose governed data products to subscribers through a self-service catalog with embedded analytics, query access, and semantic discovery. **Primary persona:** Data product manager or subscriber analyst.

**Functionality:** Subscribers browse a catalog of data products, inspect schemas and business ontology, run queries directly against certified metric views, explore embedded AI/BI dashboards, and discover related assets through semantic search -- all from a single portal surface. Each product entry surfaces the same governed definition regardless of the access channel, eliminating per-channel copies and divergent logic.

**Databricks products:** Unity Catalog, Metric Views, AI/BI Dashboards, Vector Search, Databricks Apps

---

### Module 2 — Governed Metric Views as Single Source of Truth

**Purpose:** Define each financial measure once in Unity Catalog and surface it consistently across SQL workbenches, dashboards, Genie spaces, and AI agents. **Primary persona:** Data engineer or analytics engineer.

**Functionality:** Analysts query certified measures using the `MEASURE()` syntax against metric views, ensuring that every consumer -- whether a human writing SQL or an AI agent generating it -- resolves to the same business logic. The workbench environment lets power users compose and validate these queries interactively before they propagate to downstream surfaces.

**Databricks products:** Unity Catalog, Metric Views, Serverless SQL Warehouse, Databricks Apps

---

### Module 3 — Natural-Language Analytics over Market and Research Data

**Purpose:** Let analysts ask questions in plain English against market data, bond risk, stress-testing scenarios, and research content without writing SQL. **Primary persona:** Buy-side analyst or risk manager.

**Functionality:** Curated Genie spaces -- each scoped to a domain such as equity markets, bond risk, or stress testing -- translate natural-language questions into SQL against the underlying metric views, with provider-supplied instructions and trusted SQL shaping the answers. A separate research space combines Vector Search over analyst notes with Genie to blend structured data answers with relevant document passages.

**Databricks products:** Genie (Conversation API), Metric Views, Vector Search, Serverless SQL Warehouse, Databricks Apps

---

### Module 4 — Embedded AI for Company, Market, and Asset Intelligence

**Purpose:** Deliver contextual AI-generated insights inline on company, market, and asset pages so analysts do not leave the portal to get narrative context. **Primary persona:** Portfolio analyst or relationship manager.

**Functionality:** Page-level agents automatically generate profiles, factor and ESG lenses, and market-mover summaries when a page loads or is refreshed; an AI screener proposes filter criteria in natural language and translates them into structured queries. Each agent draws on live structured data from Unity Catalog and, where relevant, retrieved research passages from Vector Search.

**Databricks products:** Model Serving (Claude), Vector Search, Metric Views, Serverless SQL Warehouse, Databricks Apps

---

### Module 5 — AI-Assisted Index Construction and Product Publishing

**Purpose:** Guide index methodologists through rule definition, constituent selection, and backtest review using an AI co-pilot, then publish the resulting index as a governed data product. **Primary persona:** Index product manager or quantitative analyst.

**Functionality:** The index builder surfaces an AI assistant that proposes methodology rules, screens the investable universe against those rules, and presents a constituent list and performance scorecard for review. Once approved, the index methodology and outputs are registered as a versioned data product in the catalog, available to subscribers through the same governed distribution layer as all other products.

**Databricks products:** Model Serving (Claude), Unity Catalog, Metric Views, Serverless SQL Warehouse, Databricks Apps

---

### Module 6 — Subscriber-Facing AI Assistant with Audit Trail

**Purpose:** Provide subscribers with a persistent, context-aware AI assistant available throughout the portal while capturing every interaction for compliance and usage review. **Primary persona:** Subscriber analyst (end user) and compliance officer.

**Functionality:** The assistant dock, present on every page, answers questions by combining a large language model on Model Serving with the subscriber's current context; conversation history persists in Lakebase so sessions are resumable. Every data read and every AI turn is written to a unified audit timeline, giving compliance teams a single view of what data was accessed, what questions were asked, and what answers were returned.

**Databricks products:** Model Serving (Claude), Lakebase, Vector Search, Genie (Conversation API), Databricks Apps

---

### Module 7 — Programmatic AI Connectivity for Subscriber Agents

**Purpose:** Allow subscribers to connect their own AI agents and workflows directly to Helix data and intelligence through a managed, governed API surface. **Primary persona:** Fintech developer or data engineer at a subscriber firm.

**Functionality:** Subscribers reach Genie spaces and Vector Search indexes through Databricks-managed MCP endpoints, enabling their own agents to issue natural-language queries or semantic searches against the same governed data that powers the portal -- with the same entitlement logic applied. This module demonstrates how a data provider can extend its distribution model to AI-native consumers without building or maintaining a separate API layer.

**Databricks products:** Genie (Conversation API via MCP), Vector Search, Unity Catalog, Model Serving, Databricks Apps

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks workspace with Unity Catalog, a serverless SQL warehouse, Databricks Apps, Vector Search, and Model Serving with a Claude endpoint. Lakebase (Postgres) is optional but required for chat history and the live AI-turn audit trail. You must be able to create a schema in an existing catalog; one workspace-admin action is required to allow the app's domain to embed dashboards. Local tools: Databricks CLI authenticated to the target workspace (`databricks auth login --profile <name>`), `uv` (`brew install uv`), Node 20, and `pnpm`.

**Compute:** Serverless SQL warehouse (no pinned Databricks Runtime required).

```bash
# 1. Configure the deployment
cp helix.config.example.env helix.config.env
#    Fill in: CLI profile, warehouse ID, target catalog, schema, and app name

# 2. Build the data foundation, deploy all workspace objects, and wire grants
#    (~10 min): creates the schema, loads data, defines metric views, provisions
#    Genie spaces, Vector Search indexes, AI/BI dashboards, the Databricks App,
#    and Lakebase; records generated IDs back into helix.config.env
scripts/setup.sh

# 3. Build the Next.js app for this workspace and deploy it to Databricks Apps
#    (~1 min)
scripts/deploy.sh

# 4. Validate the deployment
scripts/smoke.sh
```

**Validation:** Run `scripts/smoke.sh` (~30 seconds). It executes 19 checks against the deployed app, covering SQL reachability, Vector Search, Genie, Model Serving, and the app front end. All 19 checks passing confirms a good deploy.

> **Note:** There are no Databricks Asset Bundles to deploy independently in this solution. `setup.sh` invokes `databricks bundle deploy` internally as part of the full setup sequence; the bundle owns the schema and its seed volume. There is no separate bundle deploy step to run manually.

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
