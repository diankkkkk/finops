# CFO Banking Treasury Command Center
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: cfo-banking-treasury demo.

| Overview |  |
|---|---|
| What it is | A Databricks App that delivers a treasurer-focused executive command center with liquidity, ALM, capital, governance, and real-time settlement views, plus embedded conversational analytics via Genie. It demonstrates how governed lakehouse data can power KPI tiles, alerts, scenario simulation, and an auto-generated ALCO pre-read in a single web experience. |
| Intended audience | Teams pursuing Treasury command center; Liquidity risk monitoring, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Unity Catalog (Governance), Delta Lake). |
| Time to deploy | About 90 minutes for the demo (including the data build and EDGAR pull); 3 to 6 months to a production deployment. |
| Built with | Databricks Apps, Data Warehousing (Databricks SQL), AI/BI Genie, Unity Catalog (Governance), Delta Lake |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

A treasury command center demands sub-second reads across structured position data, unstructured regulatory documents, and live settlement telemetry, all under strict governance. Stitching together a data warehouse, a separate AI layer, and a bespoke front end creates reconciliation gaps and audit blind spots that treasury cannot afford. The Databricks Data Intelligence Platform eliminates that fragility: Delta Lake provides a single, versioned source of truth for balance-sheet and liquidity data; Databricks SQL delivers the low-latency warehouse queries that power executive KPI views; Unity Catalog enforces column-level governance and lineage across every asset; AI/BI Genie exposes those governed tables through natural-language chat without a separate BI tool; and Databricks Apps hosts the interactive front end inside the same security perimeter, so no data ever leaves the platform boundary.

**The problem this solves:**

Treasury teams at large banks start each day reconciling position data from multiple upstream systems, manually assembling ALCO pre-reads, and chasing settlement exceptions across disconnected dashboards. The result is hours of preparation before any analysis begins, regulatory headroom figures that are stale by the time they reach the CFO, and no single view that connects cash positions, funding costs, deposit stability, and capital ratios. This solution replaces that fragmented workflow with a governed, real-time command center where liquidity KPIs, settlement telemetry, regulatory capital headroom, and AI-generated committee narratives are available in one place, reducing preparation time and giving treasury leadership a continuously current picture of the balance sheet.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Treasury analysts manually pull position and funding data from multiple systems each morning, spending hours on reconciliation before any decision-making can begin. | A Databricks App front end backed by Databricks SQL delivers real-time KPIs across cash, funding, deposits, and regulatory capital in a single governed dashboard. |
| ALCO pre-reads and regulatory capital summaries are assembled by hand in spreadsheets, introducing version-control risk and delaying committee readiness. | An agentic workflow automatically generates ALCO pre-read narratives from governed Delta Lake data, with a Genie space available for on-demand natural-language interrogation of the same tables. |
| Settlement exceptions and liquidity alerts surface through email or siloed monitoring tools, with no connection to the broader balance-sheet context. | A real-time alert rail embedded in the command center surfaces settlement and liquidity events in context, with Unity Catalog governance ensuring every alert traces back to an auditable, access-controlled data source. |

## 2. Solution Components
This solution assembles five treasury-focused capabilities on the Databricks platform, combining governed data, AI-assisted analytics, and a real-time operational front end into a single command center for treasury and finance teams.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Treasury command center | Unified executive dashboard surfacing cash position, balance sheet, and key treasury KPIs in real time | Databricks Apps, Unity Catalog, Databricks SQL |
| Natural-language treasury analytics | Embedded conversational interface letting treasury staff query governed data in plain English | Genie, Unity Catalog |
| Liquidity risk monitoring | Continuous visibility into intraday liquidity, funding gaps, and deposit stability with AI-generated alerts | Lakeflow, Unity Catalog, Databricks Apps |
| ALM and interest-rate risk analytics | Balance sheet sensitivity, repricing gap, and duration analysis supporting ALCO decision-making | Databricks SQL, Unity Catalog, Databricks Apps |
| Capital planning and stress testing | Multi-quarter regulatory capital projections and stress scenarios (in the demo, nine-quarter CCAR views) with an agentic ALCO pre-read generator | Agent Bricks, Model Serving, Unity Catalog |
| Real-time payments operations | Live settlement telemetry for high-value and instant payment rails with exception alerting | Lakeflow, Databricks Apps, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_bi_genie_analytics` — bind @ HIGH.)*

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
| *No external sources are declared in the manifest for this solution. All treasury data (executive KPIs, cash and fed positions, regulatory headroom, deposit stability, alerts, account and deposit balances, securities positions, and funding positions) is generated by idempotent setup and seeding scripts that populate governed Unity Catalog tables. These are demo/synthetic sources.* | | | |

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
### Module 1 — Treasury Command Center Dashboard
**Purpose:** Deliver a unified, real-time executive view of the bank's treasury position across liquidity, funding, capital, and regulatory headroom. **Primary persona:** Treasurer / CFO.
**Functionality:** The user monitors live KPI tiles covering cash positions, deposit stability, funding composition, and regulatory headroom, with an AI alert rail surfacing anomalies and threshold breaches as they occur. All metrics are drawn from governed Unity Catalog gold-layer aggregates and refresh continuously through a Databricks SQL warehouse.
**Databricks products:** Databricks Apps (React front end), Databricks SQL, Unity Catalog

---

### Module 2 — Treasury Assistant (Natural-Language Analytics)
**Purpose:** Let treasury staff ask ad hoc questions about positions, trends, and exposures in plain English without writing SQL. **Primary persona:** Treasurer, Treasury Analyst.
**Functionality:** A Genie space embedded as a chat panel in the dashboard interprets natural-language queries, generates and executes SQL against governed treasury tables, and returns results with explanatory narrative. Follow-up questions maintain conversational context so analysts can drill from a summary metric to underlying detail in a single session.
**Databricks products:** Genie (AI/BI Genie space), Databricks SQL, Unity Catalog

---

### Module 3 — Liquidity Risk Monitoring
**Purpose:** Provide continuous visibility into intraday and multi-day liquidity positions, buffer adequacy, and early-warning signals. **Primary persona:** Liquidity Risk Manager, Treasurer.
**Functionality:** The module surfaces account-level and aggregate cash balances, high-quality liquid asset buffers, and deposit-stability scores against regulatory minimums, with the AI alert rail flagging breaches or deteriorating trends in real time. Users can interrogate any metric through the embedded Genie chat to understand drivers without leaving the dashboard.
**Databricks products:** Databricks Apps, Databricks SQL, Unity Catalog, Genie

---

### Module 4 — Real-Time Payments Operations
**Purpose:** Monitor intraday settlement activity across high-value payment rails to detect operational risk and funding pressure as it develops. **Primary persona:** Payments Operations Manager, Treasurer.
**Functionality:** Live telemetry from FedNow and Fedwire settlement flows is displayed as running position and throughput metrics, enabling the operations team to spot settlement failures, queue build-up, or unexpected outflows within the current business day. Alerts are surfaced on the shared AI alert rail alongside other treasury events.
**Databricks products:** Databricks Apps, Databricks SQL (serverless, low-latency queries), Unity Catalog

---

### Module 5 — Asset-Liability Management and Interest-Rate Risk Analytics
**Purpose:** Quantify balance-sheet sensitivity to rate movements and support ALCO decision-making with current and scenario-based ALM metrics. **Primary persona:** ALM Manager, Chief Risk Officer.
**Functionality:** The module presents securities-portfolio positions, funding-mix composition, and rate-sensitivity measures drawn from governed silver- and gold-layer tables, allowing users to compare current exposures against policy limits and prior periods. The Genie space supports natural-language scenario queries so ALCO members can explore repricing gaps or duration shifts interactively.
**Databricks products:** Databricks SQL, Unity Catalog, Genie, Databricks Apps

---

### Module 6 — Capital Planning and Stress Testing (CCAR)
**Purpose:** Track regulatory capital ratios and stress-test trajectories across a nine-quarter forward horizon to support CCAR submissions and capital adequacy oversight. **Primary persona:** Capital Planning Director, CFO.
**Functionality:** Pre-computed stress scenarios and capital ratio projections are rendered as multi-quarter trend views, giving capital planners a single governed source of truth for CET1, Tier 1, and total capital headroom under baseline and adverse paths. Users can interrogate specific quarters or scenario assumptions through the Genie chat panel.
**Databricks products:** Databricks SQL, Unity Catalog, Genie, Databricks Apps

---

### Module 7 — ALCO Pre-Read Generator (Agentic)
**Purpose:** Automate the production of the ALCO meeting pre-read package by synthesizing current treasury data into a structured, narrative-ready document. **Primary persona:** Treasurer, ALCO Secretary.
**Functionality:** An agentic workflow queries governed treasury KPIs, liquidity metrics, capital ratios, and rate-risk exposures, then assembles them into a formatted pre-read with executive commentary, flagging material changes since the prior meeting. The output is ready for review and distribution, eliminating manual data gathering and slide assembly ahead of each ALCO cycle.
**Databricks products:** Mosaic AI Agent Framework (agentic workflow), Genie, Model Serving, Unity Catalog, Databricks Apps

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.200+ with a configured authentication profile (`databricks auth login`); a Databricks workspace with Unity Catalog enabled, Serverless compute available, and Databricks Apps enabled; Node.js and npm installed locally if you intend to build the React frontend on your machine rather than via the remote serverless job; a SQL warehouse and a Genie space provisioned against the governed treasury tables; the app's service principal granted `USE CATALOG`, `USE SCHEMA`, and `SELECT` on the treasury catalog and schema, `CAN USE` on the SQL warehouse, and `CAN RUN` on the Genie space.

**Compute:** The `frontend_build` and `demo_setup` bundle jobs run on serverless compute. The Databricks App itself runs on Databricks Apps managed compute. No pinned Databricks Runtime is required.

```bash
# 1. Clone the repository and enter the project root
git clone <repo-url>
cd cfo-play-app

# 2. (Optional) Build the React frontend locally before deploying
#    Skip this step if you will use the checked-in build artifacts or
#    the remote serverless build job instead.
cd frontend && npm ci && npm run build && cd ..

# 3. Validate the Asset Bundle against your target profile
databricks bundle validate -t prod -p <profile>

# 4. Seed all governed demo data (Unity Catalog containers + tables + Genie space)
#    This is idempotent and safe to re-run.
python3 setup/setup.py --profile <profile>

# 5. Deploy the bundle (uploads source, creates/updates the app and job resources)
databricks bundle deploy -t prod -p <profile>

# 6. Run the demo_setup job on serverless to seed governed data inside the workspace
databricks bundle run demo_setup -t prod -p <profile>

# 7. (Optional) Rebuild the React bundle on serverless if npm is unavailable locally
databricks bundle run frontend_build -t prod -p <profile>

# 8. Deploy and start the Databricks App
databricks bundle run cfo_treasury -t prod -p <profile>
```

**Validation:** After step 8, confirm the app is running by checking the Databricks App run page in the workspace UI; the app log should show `"Serving React UI from frontend/dist"` and `"Treasury Data Hub running on ... (React UI)"`. If the log shows `"legacy dashboard"` instead, the React build artifacts were not included in the deployed source; re-run the frontend build step and redeploy. To verify data availability, open the app and confirm the dashboard KPI tiles and the Treasury Assistant chat panel return live values rather than mock data. For a full environment teardown-and-rebuild cycle to validate idempotency, run `python3 setup/teardown.py --profile <profile> --yes` followed by `python3 setup/setup.py --profile <profile> --deploy prod`.

> **Note:** The Genie space and its resource binding in the app's **Configure > App resources** panel (SQL warehouse and Genie space `valueFrom` entries) must be wired manually in the workspace UI or via `app.yaml` before the app will serve live Genie chat. The bundle does not automate Genie space creation or permission grants; those steps are prerequisites. If the original app instance already exists in the workspace, bind it to the bundle resource rather than creating a duplicate: `databricks bundle deployment bind cfo_treasury <existing-app-name> -t prod`.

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
