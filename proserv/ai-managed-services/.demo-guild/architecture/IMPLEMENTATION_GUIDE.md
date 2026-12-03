# Managed Services Intelligence — Service Delivery Cockpit
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: ai-managed-services demo.

| Overview |  |
|---|---|
| What it is | A full-stack Databricks App that gives a managed-services delivery team a single cockpit to scan their entire client portfolio overnight, investigate root causes through natural-language Genie queries, and write approved remediation decisions, escalations, and client briefings back to an operational database. The demo follows a delivery director who discovers that mis-triage of ISO 20022 payments incidents is driving $620K in SLA credit exposure across three clients and resolves it in under 10 minutes. |
| Intended audience | Teams pursuing SLA risk management; Operational AI agent with write-back, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Engineering (Lakeflow), Lakeflow Connect, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving). |
| Time to deploy | About 45–60 minutes for the demo (including data generation and pipeline build); 3–6 months to a production deployment. |
| Built with | Data Engineering (Lakeflow), Lakeflow Connect, Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

A managed-services cockpit lives or dies on the join: ITSM tickets, contact-centre interactions, staffing, SLA contracts, and margin data must be correlated across every client simultaneously before a delivery manager can act. Databricks is the only platform where that join, the AI layer on top of it, and the write-back surface all sit under one governance model. Lakeflow Connect ingests from every operational source without custom plumbing; Lakeflow pipelines shape raw feeds into governed gold KPIs; Databricks SQL and AI/BI Genie let any persona query those KPIs in natural language; Mosaic AI and Model Serving power the in-app agent that routes questions, drafts remediation paths, and gates writes on human approval; Lakebase holds the live operational state the agent writes back to; MLflow traces every reasoning step; and Unity Catalog enforces tenant-scoped access across the entire stack. No stitching, no permission drift, no separate hosting.

**The problem this solves:**

Managed-services providers run dozens of client accounts across multiple practices, but the signals that predict an SLA breach or a margin leak are scattered across ITSM platforms, contact centres, staffing systems, and contract repositories. By the time a delivery manager notices a pattern, credits are already accruing and clients are already escalating. Correlating the data manually across systems takes days and still produces a static snapshot, not a ranked action plan. This solution compresses that cycle to minutes: an overnight portfolio scan surfaces ranked findings each morning, a natural-language agent traces root causes across all operational domains at once, and approved remediation actions write back to the live record immediately, closing the loop before the next client call.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Delivery managers piece together SLA exposure, ticket trends, and staffing data from separate systems, often discovering a structural problem only after service credits have accumulated over several weeks. | An overnight Lakeflow pipeline scan surfaces ranked findings each morning, and a Genie-powered agent traces root cause across all clients and domains in a single natural-language conversation. |
| Root-cause analysis requires manual cross-referencing of ITSM queues, contact-centre logs, and contract terms, producing a diagnosis that is already stale by the time it reaches the right person. | AI/BI Genie correlates incident routing, cohort benchmarks, and MSA constraints in real time, isolating the specific accounts, patterns, and intake failures driving a spike before the delivery manager leaves the briefing screen. |
| Remediation decisions live in email threads and slide decks, with no structured write-back to operational systems and no audit trail linking the decision to the outcome. | An approval-gated agent commits remediation tasks, escalations, and a decision log atomically to Lakebase, re-rendering the cockpit live so the finding flips to "in remediation" the moment the manager approves. |

## 2. Solution Components
The solution delivers five integrated capabilities across a single governed lakehouse, combining natural-language analytics, agentic write-back, and automated portfolio monitoring.

| Capability | Purpose | Databricks products |
|---|---|---|
| SLA risk management | Surface at-risk accounts, breach windows, and credit exposure across the client portfolio before they escalate | Lakeflow pipelines, AI/BI Genie, Unity Catalog |
| Operational AI agent with write-back | Investigate a service anomaly, draft ranked remediation options, and commit approved decisions, escalations, and tasks to the operational record | Model Serving, Lakebase, Databricks Apps, MLflow |
| Multi-client portfolio analytics | Provide a delivery VP view of margin, renewal risk, net revenue retention, and talent concentration across the full book of business | AI/BI Genie, Lakeflow pipelines, Unity Catalog |
| Root-cause investigation | Correlate incident trends, handoff patterns, and cohort benchmarks in natural language to isolate the structural driver of a service degradation | AI/BI Genie, Vector Search, Unity Catalog |
| Managed services delivery intelligence | Orchestrate nightly portfolio scans, rank morning-briefing findings, and keep the operational front end in sync with the lakehouse | Lakeflow Jobs, Lakebase, Databricks Apps, Unity Catalog |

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
|---|---|---|---|
| ITSM platform (e.g., ServiceNow) | IT incidents, ticket priority, queue routing, handoff activity, SLA breach events, mis-triage flags | Lakeflow Connect (talk track); raw parquet files in a Unity Catalog volume for the demo | Nightly via a Lakeflow Job; continuous in production |
| Contact centre platform (e.g., Zendesk) | Customer interactions (calls, chats), CSAT scores, first-contact resolution outcomes | Lakeflow Connect (talk track); raw parquet files in a Unity Catalog volume for the demo | Nightly via a Lakeflow Job; continuous in production |
| Workforce management / HR system (e.g., Workday) | Analyst roster, skill tags, seniority levels, utilization | Lakeflow Connect (talk track); raw parquet files in a Unity Catalog volume for the demo | Nightly via a Lakeflow Job |
| CRM / contract system (e.g., Salesforce) | Client MSA and SOW terms, SLA targets, ARR, renewal status, account ownership | Lakeflow Connect (talk track); raw parquet files in a Unity Catalog volume for the demo | Nightly via a Lakeflow Job |
| Engagement / financial system | Revenue, delivered cost, margin targets, fixed-fee flags, scope-creep tracking | Lakeflow Connect (talk track); raw parquet files in a Unity Catalog volume for the demo | Nightly via a Lakeflow Job |

> All sources are **synthetic / demo-only**. Raw data is generated by a data-generation script that biases behavior to reflect the story scenario (mis-triage wave, benchmark client intake design, fixed-fee scope creep) and lands as parquet in a Unity Catalog volume. In a production deployment these feeds would arrive via Lakeflow Connect with no custom plumbing.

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
### Module 1 — Morning Portfolio Briefing
**Purpose:** Surface overnight-detected findings and portfolio-wide KPI signals so a delivery manager can orient in under a minute. **Primary persona:** Service Delivery Director / Delivery Manager.
**Functionality:** On open, the cockpit presents ranked findings generated by the nightly portfolio scan, alongside KPI tiles covering SLA attainment, open backlog, first-contact resolution versus cohort, and cost-to-serve; each finding carries a computed credit-exposure figure and a breach-window countdown for at-risk clients. The user immediately sees which accounts require action and why, without running a single query.
**Databricks products:** Lakeflow (pipeline producing gold findings and signal tables; nightly job orchestrating the refresh and Lakebase sync), Lakebase (live finding queue the app reads on load), Databricks Apps (cockpit front end rendering the briefing screen)

---

### Module 2 — Natural-Language Operational Investigation
**Purpose:** Let a non-technical delivery manager ask plain-English questions about incident trends and receive evidence-backed, data-grounded answers without writing SQL. **Primary persona:** Service Delivery Director / Delivery Manager.
**Functionality:** The user types a question into the assistant dock; the in-app agent routes it to the appropriate Genie space (delivery operations or portfolio commercial), which queries the governed metric view and gold tables, then streams back a result card containing a chart, a data table, and the underlying SQL. The Thinking panel exposes every routing decision and tool call in real time, and MLflow Tracing records the full run for audit and iteration.
**Databricks products:** AI/BI Genie (two governed natural-language spaces over operational and portfolio data), Model Serving (Foundation Model API powering the in-app agent), MLflow Tracing (per-turn observability), Databricks Apps (assistant dock and Thinking panel)

---

### Module 3 — SLA Risk and Breach-Window Monitoring
**Purpose:** Quantify open SLA exposure across the client portfolio and identify which accounts are closest to contractual breach. **Primary persona:** Service Delivery Director / Delivery Manager.
**Functionality:** Gold tables tracking SLA attainment, credit exposure, and breach windows are surfaced as KPI tiles and finding details; the agent can answer follow-up questions about specific clients' remaining headroom against MSA floors, drawing on contract terms stored in the silver contract layer. In the demo, this surfaces a specific client's P2 attainment approaching its MSA floor within roughly eleven days and approximately $620K in credits at risk across affected accounts.
**Databricks products:** Lakeflow (pipeline computing SLA exposure and client scorecard gold tables), AI/BI Genie (natural-language queries against SLA and contract data), Databricks Apps (KPI tiles and finding detail cards), Lakebase (live scorecard mirror the app reads)

---

### Module 4 — Root-Cause Investigation and Cohort Benchmarking
**Purpose:** Isolate the structural driver of a service anomaly by comparing affected accounts against a normalized peer cohort and a portable counter-example. **Primary persona:** Service Delivery Director / Delivery Manager.
**Functionality:** The agent correlates incident trends, handoff rates, first-contact resolution, and mis-triage signals across all clients simultaneously, then ranks likely root causes and confirms whether the pattern is structural or noise by comparing it against cohort-median benchmarks; it also surfaces a benchmark client running the same tooling with a materially better intake design as a portable reference. In the demo, this isolates mis-triage at intake (no skill tag for a specific message-format failure) as the driver of roughly 70% of handoff growth.
**Databricks products:** AI/BI Genie (cross-client correlation and cohort comparison queries), Lakeflow (pipeline producing handoff-weekly, cohort-benchmark, and signal gold tables), Model Serving (agent reasoning over multi-domain evidence), MLflow Tracing (full investigation lineage), Databricks Apps (investigation thread and result cards)

---

### Module 5 — Ranked Remediation Planning with Contract Guardrails
**Purpose:** Generate prioritized remediation options for a confirmed root cause, each scored by impact and effort and checked against the relevant client contracts. **Primary persona:** Service Delivery Director / Delivery Manager.
**Functionality:** The agent drafts a ranked set of remediation paths drawn from the gold remediation-paths table, annotating each with MSA and SOW constraints so the delivery manager can evaluate options within contractual bounds; it also prepares a client escalation notice and a customer briefing draft for each affected account, then halts and waits for explicit human approval before taking any action.
**Databricks products:** AI/BI Genie (querying remediation and contract data), Model Serving (agent drafting and ranking logic), Lakebase (remediation-paths and findings mirror the agent reads), Databricks Apps (approval gate UI and remediation review panel)

---

### Module 6 — Human-in-the-Loop Write-Back and Decision Logging
**Purpose:** Commit approved decisions, escalations, and remediation tasks to the operational record with a full audit trail, and immediately reflect the outcome in the cockpit. **Primary persona:** Service Delivery Director / Delivery Manager.
**Functionality:** After the manager approves a remediation selection, the agent atomically writes remediation tasks, escalation records, and a customer briefing to Lakebase, appends an immutable decision-log entry (including the reasoning behind any rejected paths), and triggers a cockpit re-render so KPI tiles and the finding status update live; rejected recommendations are retained with the manager's rationale so future agent guidance can account for them.
**Databricks products:** Lakebase (transactional write surface for tasks, escalations, briefings, and the append-only decision log), Model Serving (agent tool-calling loop with hard approval gate), MLflow Tracing (audit span for every write), Databricks Apps (live re-render of KPI tiles and finding status after commit)

---

### Module 7 — Multi-Client Portfolio Analytics for Delivery Leadership
**Purpose:** Give a delivery VP a commercial view of margin, renewal risk, net revenue retention, and talent concentration across the full client book. **Primary persona:** Delivery VP / Practice Lead.
**Functionality:** A dedicated Genie space backed by practice-rollup and engagement gold tables answers portfolio-level questions about blended margin trends, ARR at renewal risk, NRR movement by vertical, senior-resource concentration on key accounts, and fixed-fee scope-creep leakage; the same governed metric view ensures the VP sees identical numbers to the delivery manager, just aggregated to the practice and portfolio grain.
**Databricks products:** AI/BI Genie (portfolio commercial natural-language space over practice-rollup, engagement, and SLA-exposure gold tables), Lakeflow (pipeline producing practice-rollup and engagement gold tables), Databricks Apps (VP-facing cockpit pages for practices, verticals, and QBR views)

---

### Module 8 — Governed Self-Serve Analytics via Genie
**Purpose:** Extend natural-language access to operational and portfolio data to any stakeholder outside the core delivery team without requiring app access or SQL skills. **Primary persona:** Any business stakeholder (account manager, practice lead, executive).
**Functionality:** The same governed Genie spaces and metric view that power the in-app agent are accessible as standalone Genie experiences, allowing broader audiences to ask questions about client health, SLA trends, and portfolio performance and receive consistent, Unity Catalog-governed answers; cross-client comparison is restricted to normalized benchmark views so no client's row-level data is exposed outside its tenant boundary.
**Databricks products:** AI/BI Genie (standalone natural-language access to delivery and portfolio data), Unity Catalog (row-level tenant scoping and benchmark-only cross-client comparison), Lakeflow (pipeline maintaining the gold tables and metric view Genie reads)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI installed and authenticated against the target workspace; Node.js v22+ and npm; workspace with Unity Catalog enabled, a SQL Warehouse, a Lakebase Postgres instance, and Model Serving access to a Foundation Model API endpoint for the Ask Genie agent.

**Compute:** The app and agent layer run serverless (Databricks Apps + Lakebase). The SDP pipeline and nightly job use the workspace default; no pinned Databricks Runtime is required.

```bash
# 1. Clone the repository and install app dependencies
git clone <repo-url>
cd <repo-root>/app
npm install

# 2. Generate synthetic raw data and write it to the raw data volume
python data_generation/generate_data.py

# 3. Validate that all key metrics fall within their story bands
# (runs the trigger-range checks against the generated gold tables)
python -c "import subprocess; subprocess.run(['databricks', 'sql', 'query', '--file', 'data_generation/validate.sql'])"
# or execute validate.sql directly against the SQL Warehouse

# 4. Build the Genie spaces (Delivery Manager and Portfolio/VP)
python data_generation/build_genie.py
python data_generation/build_genie_vp.py

# 5. Create the metric view
# Execute metric_view/mv_service.sql against the SQL Warehouse

# 6. Run the SDP pipeline (silver → gold → findings)
# Trigger the pipeline built from pipeline/transformations/01_silver.sql,
# 02_gold.sql, and 03_gold_findings.sql via the Databricks UI or CLI

# 7. Deploy the Databricks App (AppKit standard flow)
cd app
cp .env.example .env
# Edit .env: set DATABRICKS_HOST and any workspace-specific bindings
databricks bundle validate
databricks bundle deploy
# The app boot sequence runs Drizzle migrations and syncs Gold tables → Lakebase automatically

# 8. (Optional) Trigger the nightly Lakeflow Job manually to confirm
#    the full refresh-Gold → sync-Lakebase → regenerate-findings cycle
databricks jobs run-now --job-id <nightly-portfolio-scan-job-id>
```

**Validation:** After deploy, open the running Databricks App and confirm: (1) the Briefing screen loads with ranked findings and portfolio KPI tiles populated; (2) the payments finding shows a credit exposure and a breach-window countdown consistent with the story bands in `data_generation/validate.sql`; (3) typing a question in the Ask Genie dock returns a streamed response with a visible Thinking panel and a link to the MLflow agent-traces experiment; (4) the Deployed Resources panel in the app resolves clickable links for the Genie spaces, the SDP pipeline, and the Lakebase instance. If any metric falls outside its story band, re-run the data generation script and re-trigger the pipeline.

> **Note:** No Databricks Asset Bundles configuration (`databricks.yml`) is present in the sources for the pipeline, Genie spaces, metric view, or Lakeflow Job. Those components must be deployed manually: run the data generation and Genie build scripts, execute the SQL files against the warehouse, and trigger the pipeline through the Databricks UI or CLI. Only the Databricks App itself follows the `databricks bundle` deploy path.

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
