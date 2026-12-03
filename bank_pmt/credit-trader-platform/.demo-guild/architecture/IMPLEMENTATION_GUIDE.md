# Credit Trader RFQ Intelligence App
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: credit-trader-platform demo.

| Overview |  |
|---|---|
| What it is | Interactive trading-desk web app that analyzes synthetic credit RFQ and trade activity with low-latency queries backed by managed Postgres. It includes persona-based KPIs, charts, alerts, drilldowns, and an AI chat assistant that answers questions using a briefing plus a computed desk snapshot. |
| Intended audience | Teams pursuing Trading desk analytics; RFQ performance monitoring, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Databricks Apps, Lakebase, Mosaic AI / GenAI). |
| Time to deploy | About 45–60 minutes for the demo (including Lakebase provisioning, synthetic data seeding, and bundle deploy); 3–6 months to a production deployment. |
| Built with | Databricks Apps, Lakebase, Mosaic AI / GenAI |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Credit trading desks need millisecond-range query response, governed AI reasoning, and a single audit trail across structured market data and unstructured context — requirements that a stitched stack of a separate database, a separate LLM gateway, and a separate application host cannot meet without brittle integration work and fragmented lineage. Databricks solves this by collapsing all three layers onto one platform: Lakebase (managed Postgres inside the Databricks control plane) delivers low-latency transactional queries against live RFQ and trade data with Unity Catalog governance intact; Mosaic AI Foundation Model APIs provide on-platform LLM inference for briefings and conversational Q&A without data leaving the governed perimeter; and Databricks Apps hosts the full React/FastAPI application as a first-class workspace resource, so identity, secrets, and compute autoscaling are all managed in one place.

**The problem this solves:**

Credit traders responding to RFQs in investment-grade and high-yield corporate bonds or CDS must simultaneously assess live axes, recent trade history, desk metrics, and market context — information that today lives across a trading system, a separate analytics store, and unstructured commentary that requires manual synthesis. The result is slow, inconsistent pricing decisions and limited ability to review desk performance in real time. This solution replaces that fragmented workflow with a single AI-assisted interface that surfaces live RFQ data, auto-generates a structured desk briefing, and answers ad-hoc trader questions in natural language, compressing the time from inquiry to informed response.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Traders manually cross-reference live RFQs against trade history and market commentary spread across multiple disconnected systems. | A unified Databricks App surfaces live RFQ data, desk metrics, and AI-generated briefings in a single governed interface. |
| Desk performance analytics require manual pulls and offline aggregation, delaying intraday decision-making. | Lakebase-backed metrics tiles deliver low-latency, always-current desk statistics queryable directly from the application layer. |
| Ad-hoc market and positioning questions are answered by searching notes or asking colleagues, with no audit trail. | An on-platform Foundation Model chat assistant answers natural-language desk questions with cited, traceable reasoning inside the Databricks perimeter. |

## 2. Solution Components
The solution is composed of five capabilities delivered through a coordinated set of Databricks products, each addressing a distinct need of the credit trading desk.

| Capability | Purpose | Databricks products |
|---|---|---|
| Trading desk analytics | Real-time view of RFQ flow, fill rates, and spread performance across IG, HY, and CDS | Databricks Apps, Lakebase (managed Postgres) |
| RFQ performance monitoring | Track win/loss outcomes, response times, and dealer competitiveness across the book | Databricks Apps, Lakebase |
| Sales and coverage insights | Persona-filtered views of client activity and coverage metrics for sales and trading roles | Databricks Apps, Unity Catalog |
| AI assistant for desk Q&A | Natural-language chat against live desk data for on-demand analysis and briefings | Databricks Apps, Foundation Model APIs |
| Operational alerts and triage | Surface anomalies and priority RFQs requiring immediate attention | Databricks Apps, Lakebase, Foundation Model APIs |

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
| Synthetic credit market data (demo only) | RFQ blotter records for IG/HY corporate bonds and CDS, supporting trade history, desk metrics, and citation data | One-time seed script that applies the Postgres DDL and bulk-loads generated records into Lakebase via a psycopg connection pool | Static for the demo lifetime; re-seeded on each environment rebuild via the setup automation |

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
### Module 1 — RFQ Blotter and Trade Monitoring

**Purpose:** Give traders a real-time view of live and historical RFQ activity across the credit book. **Primary persona:** Credit trader.

**Functionality:** Users see a filterable, sortable blotter of RFQ records spanning investment-grade and high-yield corporate bonds and CDS, with status, spread, size, counterparty, and win/loss outcome surfaced per row. Selecting a record opens a detail drawer with full trade economics and context.

**Databricks products:** Databricks Apps (React/FastAPI front end), Lakebase (managed Postgres for low-latency RFQ and trade queries)

---

### Module 2 — Desk Performance Metrics

**Purpose:** Aggregate and display key trading-desk KPIs so traders and desk heads can assess performance at a glance. **Primary persona:** Desk head / senior trader.

**Functionality:** A metrics tile layer summarizes win rate, average spread, notional traded, and RFQ volume across configurable time windows, updating from the same low-latency data store that drives the blotter.

**Databricks products:** Databricks Apps (front-end metrics components), Lakebase (aggregation queries served via the FastAPI metrics route)

---

### Module 3 — Sales and Coverage Insights

**Purpose:** Surface counterparty- and salesperson-level activity patterns to support coverage decisions and client prioritization. **Primary persona:** Sales / coverage officer.

**Functionality:** Users can slice RFQ and trade data by counterparty or coverage relationship to identify flow concentration, response rates, and spread competitiveness by client segment. The persona selector in the UI tailors the default view and metric emphasis to the sales role.

**Databricks products:** Databricks Apps (persona-aware front end), Lakebase (counterparty and coverage dimension queries)

---

### Module 4 — AI Desk Briefing

**Purpose:** Automatically generate a concise, context-aware narrative summary of desk activity to orient traders at the start of a session or after a gap. **Primary persona:** Credit trader / desk head.

**Functionality:** On demand, the app calls a Foundation Model to synthesize recent RFQ outcomes, spread trends, and notable counterparty activity into a structured briefing paragraph, with cited data points linked back to underlying records.

**Databricks products:** Databricks Apps (collapsible AI Insights panel), Foundation Model APIs (large language model inference for briefing generation), Lakebase (data context injected into the prompt)

---

### Module 5 — Conversational Desk Q&A Assistant

**Purpose:** Let traders and sales staff ask free-form questions about RFQ flow, pricing, and counterparty behavior and receive grounded, cited answers. **Primary persona:** Credit trader / sales.

**Functionality:** A persistent chat thread accepts natural-language queries (for example, questions about recent win rates on a specific tenor or issuer sector), and the assistant responds using live desk data as context, returning answers with traceable citations to the underlying records.

**Databricks products:** Databricks Apps (chat panel UI), Foundation Model APIs (conversational inference via the chat route), Lakebase (query-time data retrieval to ground responses)

---

### Module 6 — Operational Alerts and Activity Triage

**Purpose:** Flag RFQs and trade events that require immediate attention so nothing falls through the cracks during high-volume periods. **Primary persona:** Credit trader / middle office.

**Functionality:** The blotter and metrics layer surface status badges and visual indicators for unanswered RFQs, anomalous spread outliers, and stale records, enabling rapid triage without manual scanning. In the demo, this is illustrated across a synthetic population of credit RFQs representative of a busy IG/HY desk.

**Databricks products:** Databricks Apps (badge and status components in the RFQ grid and detail drawer), Lakebase (low-latency status and recency queries supporting near-real-time triage)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI installed and configured with a profile pointing to a workspace that has Lakebase (managed Postgres) enabled, Foundation Model API access (Claude Sonnet 4.5 must be available as a shared workspace resource), Node.js and npm for the React/Vite frontend build, and `uv` (or pip) for Python dependency management.

**Compute:** Serverless (the app runs on Databricks Apps serverless compute; the seed job runs as a serverless workflow job). No pinned Databricks Runtime cluster is required.

```bash
# 1. Clone the repository and install tooling
git clone <repo-url> credit-trader && cd credit-trader
uv venv && uv pip install -r requirements.txt

# 2. Build the frontend bundle
cd frontend && npm install && npm run build && cd ..

# 3. Full automated setup: provisions the Lakebase project/branch/endpoint,
#    deploys the Asset Bundle (app + seed job), runs post-deploy configuration,
#    and seeds the database with synthetic credit RFQ data.
#    Every step is idempotent (get-or-create / --replace-existing / TRUNCATE before insert).
make setup PROFILE=<your-databricks-profile>

# --- Manual equivalent if you prefer step-by-step ---

# 3a. Create the Databricks App
databricks apps create credit-trader --description "Credit Trader RFQ Intelligence" -p <your-databricks-profile>

# 3b. Sync workspace files (excluding build artifacts and source-only dirs)
databricks sync . /Workspace/Users/${DATABRICKS_USERNAME}/credit-trader \
  --exclude node_modules --exclude .venv --exclude __pycache__ \
  --exclude .git --exclude "frontend/src" --exclude "frontend/public" \
  -p <your-databricks-profile>

# 3c. Deploy the app from the synced workspace path
databricks apps deploy credit-trader \
  --source-code-path /Workspace/Users/${DATABRICKS_USERNAME}/credit-trader \
  -p <your-databricks-profile>

# 3d. Seed the Lakebase database (creates schema and loads synthetic data)
cd data && python seed_lakebase.py --profile <your-databricks-profile> && cd ..
```

**Validation:** After `make setup` completes (or after the manual steps), confirm the deploy by navigating to the app in the Databricks Apps UI and verifying it shows a running status. In the app resource configuration, confirm the Lakebase project endpoint is attached as a resource named `lakebase` and that `LAKEBASE_HOST` is injected into the runtime environment. Open the app URL and verify the RFQ grid loads and the AI briefing panel returns a response, confirming both the Lakebase connection pool and the Foundation Model API are reachable.

> **Note:** The Lakebase project/branch/endpoint and the Foundation Model serving endpoint are not deployable via an Asset Bundle and must be handled separately. The Lakebase resources are provisioned by the setup script (get-or-create logic). The Foundation Model endpoint is a pre-existing shared workspace resource that is referenced at runtime, not created or destroyed by this deployment. After deploying the app, you must manually attach the Lakebase endpoint as a resource in the Databricks Apps UI so the platform can mint database credentials and inject the required connection environment variable.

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
