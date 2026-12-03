# AI Spend Intelligence
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: ai-spend-intelligence demo.

| Overview |  |
|---|---|
| What it is | A Databricks App that turns AI/LLM consumption into a CFO-grade spend cockpit for banking, combining governed spend and budget tables with live telemetry overlays and a natural-language Genie experience. It demonstrates persona-based views, interactive filtering with client-side recomputation, and action workflows like drafting internal emails to budget owners. |
| Intended audience | Teams pursuing AI spend governance; FinOps chargeback/showback, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Model Serving, Unity Catalog (Governance), Delta Lake). |
| Time to deploy | About 45–60 minutes for the demo (including the data seed and Genie space provisioning); 6–10 weeks to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Model Serving, Unity Catalog (Governance), Delta Lake |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

AI spend data is inherently multi-modal: structured token-consumption metrics and cost allocations sit alongside unstructured provider contracts, policy documents, and model-risk narratives. A stitched stack forces separate pipelines, separate governance, and separate access controls for each layer. The Databricks Data Intelligence Platform eliminates that fragmentation. Delta Lake and Databricks SQL provide a single, ACID-governed warehouse for all spend and chargeback data. Unity Catalog enforces lineage and access policy across every asset. AI/BI Genie exposes that governed data to finance stakeholders through natural-language queries, with no SQL required. Model Serving handles any scoring or classification workloads. Databricks Apps delivers the CFO-grade cockpit as a fully integrated, platform-native application, so compute, data, governance, and the user interface share one security boundary and one deployment model.

**The problem this solves:**

AI infrastructure costs in banking and payments are growing rapidly, but they land in general IT budgets with no line-of-business attribution, no budget guardrails, and no connection to business value or provider risk. CFOs cannot treat AI as a managed opex category because the raw consumption data from model-serving infrastructure is never surfaced in a finance-ready form. This solution ingests token-level consumption telemetry, applies cost allocation and chargeback logic, and presents the result as a governed, interactive spend cockpit, giving finance and technology leadership the visibility to budget, allocate, and govern AI expenditure with the same rigor applied to any other material cost line.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| AI consumption costs are buried in undifferentiated IT spend with no line-of-business attribution or budget tracking. | Every token consumed is allocated to a cost centre, measured against a budget, and visible in a governed CFO-grade dashboard. |
| Finance teams must request manual data extracts from engineering to answer basic spend questions. | A Genie space for natural-language analytics lets finance stakeholders query spend, variance, and chargeback data directly, without SQL or engineering support. |
| Provider concentration and model-risk exposure are invisible until contract or incident review. | Spend by provider and surface is continuously monitored alongside value metrics, making risk concentration visible in real time. |

## 2. Solution Components
The solution is composed of five capabilities, each delivered by a distinct combination of Databricks products working against a governed data foundation.

| Capability | Purpose | Databricks products |
|---|---|---|
| AI Spend Governance | Enforce cost accountability by tracking AI consumption per team, model, and surface against Unity Catalog-governed spend data | Unity Catalog, Lakeflow, Databricks Apps |
| FinOps Chargeback and Showback | Allocate and report AI costs back to lines of business with auditable, medallion-quality data | Unity Catalog, Databricks Apps |
| Budget Monitoring and Controls | Surface real-time spend versus budget thresholds and trigger alerts before overruns occur | Databricks Apps, Unity Catalog, SQL Warehouse |
| Provider Concentration Risk Reporting | Quantify dependency on individual AI providers and flag diversification risk across the portfolio | Databricks Apps, Unity Catalog |
| Executive AI Spend Reporting | Deliver CFO-grade summaries and natural-language Q&A over AI spend trends and forecasts | Genie, Databricks Apps, Unity Catalog |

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

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| Genie Space | Natural-language analytics over the solution's gold tables |
| Databricks App | Interactive front end for the solution |
| Databricks Job | Orchestrates the data build and scheduled runs |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| Databricks system tables (`system.ai_gateway`, `system.serving`) | Live AI/LLM token consumption, request volume, provider and surface mix, serving telemetry | Direct query via SQL warehouse (Statement Execution API); overlaid at runtime onto the medallion tables | Live / query-time |
| Synthetic seed data (demo only) | Simulated AI spend transactions, cost-centre allocations, budget targets, and chargeback records populating the Unity Catalog medallion | Seeded by an idempotent setup script that creates and populates the medallion tables; a mock backend can serve an identical in-memory payload when Unity Catalog is unreachable | On-demand (re-run setup job to refresh) |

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
### Module 1 — AI Spend Governance Dashboard
**Purpose:** Give finance and FinOps teams a single, CFO-grade view of AI/LLM consumption as a real operating-expense line. **Primary persona:** CFO / Finance Controller.
**Functionality:** The dashboard aggregates token consumption, cost, and usage trends across providers, surfaces, and lines of business, presenting them as structured opex metrics with period-over-period comparisons. Users can monitor total AI spend at a glance and drill into the dimensions that drive cost.
**Databricks products:** Databricks Apps (React front end served by Flask), Databricks SQL (serverless SQL warehouse executing queries via the Statement Execution API), Unity Catalog (governed medallion tables as the authoritative cost ledger), system tables for live gateway and serving telemetry.

---

### Module 2 — FinOps Chargeback and Showback
**Purpose:** Allocate AI spend to individual lines of business or cost centres for internal chargeback or showback reporting. **Primary persona:** FinOps Analyst / Business Finance Partner.
**Functionality:** The module breaks down token consumption and associated cost by organisational unit, enabling finance teams to produce allocation statements that either inform (showback) or formally charge (chargeback) each business unit for its AI usage. Allocation logic is derived from usage metadata stored in the governed cost ledger.
**Databricks products:** Databricks Apps, Databricks SQL, Unity Catalog.

---

### Module 3 — Budget Monitoring and Controls
**Purpose:** Track AI spend against approved budgets in real time and surface breaches or at-risk positions before they become overruns. **Primary persona:** FinOps Analyst / Cost Centre Owner.
**Functionality:** Users see current spend plotted against budget thresholds, with visual indicators for on-track, at-risk, and over-budget states across cost centres and time periods. The module supports automated alert-style action emails so stakeholders are notified when spend approaches or crosses a control limit.
**Databricks products:** Databricks Apps, Databricks SQL, Unity Catalog, an LLM-backed action-email capability (in the demo, Claude generates the alert email copy via the app's LLM service layer).

---

### Module 4 — Provider Concentration Risk Reporting
**Purpose:** Quantify and visualise the organisation's dependency on individual AI providers to support risk and procurement decisions. **Primary persona:** Chief Risk Officer / Procurement Lead.
**Functionality:** The module calculates spend and token-volume share by provider, flags concentration above policy thresholds, and presents trend data so risk teams can assess whether dependency on any single provider is growing. Outputs support both internal risk reviews and vendor-negotiation preparation.
**Databricks products:** Databricks Apps, Databricks SQL, Unity Catalog, system tables for live provider and surface mix telemetry.

---

### Module 5 — Executive AI Spend Reporting
**Purpose:** Deliver a concise, board-ready summary of AI investment, efficiency, and risk for senior leadership. **Primary persona:** CFO / C-Suite Executive.
**Functionality:** A summary view surfaces the headline metrics executives need: total AI opex, cost-per-outcome efficiency indicators, budget adherence, and provider risk posture, formatted for rapid consumption without requiring drill-down. The view is derived from the same governed data that underpins the operational modules, ensuring consistency between management and operational reporting.
**Databricks products:** Databricks Apps, Databricks SQL, Unity Catalog.

---

### Module 6 — Natural-Language Spend Analytics
**Purpose:** Let any persona ask ad-hoc questions about AI spend in plain English without writing SQL. **Primary persona:** Finance Analyst / Business Stakeholder.
**Functionality:** An embedded Genie space accepts natural-language questions about cost, usage, trends, and allocations, translates them into SQL against the governed cost tables, and returns answers with supporting data. This removes the barrier to self-service analysis for non-technical finance users.
**Databricks products:** Genie (natural-language analytics space queried via the Genie Conversation API with server-sent event streaming), Databricks SQL, Unity Catalog, Databricks Apps (chat UI embedded in the application).

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.200+ (Asset Bundle support); a Unity Catalog-enabled workspace with access to `system.ai_gateway` and `system.serving` system tables; an existing serverless SQL warehouse (referenced by variable `warehouse_id`); Node.js and npm available locally for the React build step; Python 3.9+ with `pip`.

**Compute:** Serverless SQL warehouse (shared, pre-existing). The app runtime uses Databricks Apps (serverless). No pinned Databricks Runtime cluster is required.

```bash
# 1. Clone the repository and install Python dependencies
git clone <repo-url> && cd ai-spend-intelligence
pip install -r app/requirements.txt

# 2. Build the React frontend into Flask's static assets
cd app && bash build_frontend.sh && cd ..

# 3. Validate the Asset Bundle
databricks bundle validate -t dev

# 4. Deploy the bundle (Databricks App + UC schema + setup/teardown jobs)
databricks bundle deploy -t dev

# 5. Seed synthetic and live data via the bundle-managed setup job
databricks bundle run setup -t dev

# 6. Provision the Genie space (out-of-band; not covered by the bundle)
export DATABRICKS_WAREHOUSE_ID=<warehouse_id>
python app/setup/genie_space.py
# Copy the printed GENIE_SPACE_ID into app/app.yaml (env var GENIE_SPACE_ID)
```

**Validation:** After `databricks bundle run setup -t dev` completes, confirm the job exits with status `SUCCESS` in the Databricks Jobs UI or via the CLI. After the Genie space script runs, verify it prints a `GENIE_SPACE_ID` value. Open the deployed Databricks App URL and confirm the `/api/dashboard` endpoint returns a populated payload (all dashboard sections present). If Unity Catalog connectivity is uncertain, set `USE_MOCK_BACKEND=true` in the app environment to verify the frontend renders correctly against the synthetic backend before switching to the live backend.

> **Note:** Two components are not deployable via Asset Bundle and require manual steps: (1) the **Genie space**, provisioned by the setup script above (Genie spaces have no DAB resource type); and (2) the **SQL warehouse**, which must exist in the workspace before deployment and is referenced by the `warehouse_id` bundle variable. Override that variable per target to point at a different warehouse.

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
