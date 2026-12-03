# Real-Time Agentic Claims Call Centre Console
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: call-centre demo.

| Overview |  |
|---|---|
| What it is | A live insurance claims call-centre operator console built entirely on Databricks. As a scripted call replays utterance by utterance, five specialist AI agents enrich each turn with intent, sentiment, fraud/vulnerability signals, and RAG-grounded coverage answers; a rules-based NBA orchestrator with six compliance guardrails surfaces cited next-best-action cards to the handler in real time. The same enriched stream lands in Delta for supervisor dashboards and Genie analytics, demonstrating one governed platform at two latencies. |
| Intended audience | Teams pursuing Real-time agent assist; Fraud and vulnerability detection, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Mosaic AI / GenAI, Vector Search, Model Serving, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards). |
| Time to deploy | About 2 hours for the demo (including data generation, the pipeline run, Vector Search index build, and bundle deploy); 3 to 6 months to a production deployment. |
| Built with | Mosaic AI / GenAI, Vector Search, Model Serving, Data Warehousing (Databricks SQL), AI/BI Genie, AI/BI Dashboards |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

A claims call centre console demands sub-second reads, real-time agent orchestration, retrieval over policy documents, and a governed audit trail, all in one place. Stitching together a separate vector store, a standalone LLM gateway, a streaming broker, and a BI tool creates data-contract risk and compliance blind spots at every seam. Databricks eliminates those seams: Lakeflow pipelines move raw utterance data through bronze-to-gold medallion layers; a Vector Search index over the policy-wording corpus powers retrieval-augmented coverage reasoning; Mosaic AI Model Serving hosts the scoring and embedding models; Lakebase provides low-latency operational reads for the live console; a Multi-Agent Supervisor orchestrates specialist agents and a next-best-action engine; AI/BI Genie and AI/BI Dashboards give supervisors natural-language and visual analytics over the same governed tables; and a Databricks App ties the operator-facing front end to the same Unity Catalog data layer. One platform, one lineage graph, one access-control boundary.

**The problem this solves:**

Claims handlers today work across disconnected systems: a CRM for customer history, a separate policy-wording repository, manual escalation checklists, and post-call analytics that arrive too late to influence the conversation. The result is inconsistent handling, missed vulnerability signals, compliance gaps that surface only in retrospect, and next-best actions that depend entirely on individual handler knowledge. This solution replaces that fragmented workflow with a real-time agentic console that surfaces Customer 360 context before the handler speaks, flags vulnerability and fraud signals as they emerge in the transcript, and delivers cited, guardrail-checked next-best-action cards during the call, while simultaneously writing a complete decision audit trail for supervisors and compliance teams.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Handlers manually cross-reference policy documents and customer history mid-call, relying on memory and experience to identify coverage entitlements or risk signals. | A Multi-Agent Supervisor processes each utterance in real time, retrieves relevant policy clauses via Vector Search, and surfaces a cited, confidence-scored next-best-action card directly on the handler console. |
| Vulnerability and fraud indicators are identified inconsistently, with no systematic guardrails to distinguish financial hardship from suspicious behaviour or to suppress inappropriate product pitches during service failures. | Specialist agents score every customer turn for vulnerability, fraud, sentiment, and context, and a rules-based guardrail layer enforces compliance constraints, logs every advisory and dismissal, and exempts risk prompts from volume caps so critical signals always reach the handler. |
| Post-call analytics are available only after the interaction ends, leaving supervisors unable to monitor live calls or query outcomes in natural language without waiting for overnight batch processing. | Delta tables updated during the call feed both an AI/BI Genie space for natural-language supervisor queries and AI/BI Dashboards for compliance and CX reporting, making call outcomes queryable within seconds of completion. |

## 2. Solution Components
The solution assembles five integrated capabilities on Databricks, covering the full arc from live call assistance through post-call compliance and analytics.

| Capability | Purpose | Databricks products |
|---|---|---|
| Real-time agent assist | Enrich each utterance with intent, sentiment, and policy-grounded guidance as the call progresses | Model Serving, Vector Search, Agent Bricks, Databricks Apps |
| Fraud and vulnerability detection | Score every turn for fraud signals and customer vulnerability, applying guardrails before any action surfaces to the handler | Model Serving, Agent Bricks, Unity Catalog |
| Consumer Duty compliance | Log every guardrail firing, advisory, and handler decision into a tamper-evident audit trail for regulatory evidence | Lakeflow, Unity Catalog, Databricks Apps |
| Next-best-action recommendations | Rank candidate actions by confidence and context, suppress inappropriate suggestions, and surface a single cited action card per turn | Agent Bricks, Model Serving, Vector Search, Unity Catalog |
| Call centre analytics | Give supervisors and compliance teams natural-language and visual access to call outcomes, card effectiveness, and guardrail history | Genie, Lakeflow, Unity Catalog |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind_with_review @ MED.)*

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
| Synthetic customer and policy data (demo-only) | Customer 360 profiles, policy records, claims history, prior interaction history | Generated once by a data-generation script; loaded into Delta tables via a deployment script | Static for the demo; regenerate and redeploy to update |
| Synthetic call transcripts (demo-only) | Scripted utterances across four home-insurance call scenarios, including customer and handler turns | Pre-generated JSON loaded into Delta bronze tables via a deployment script | Static for the demo; four scenarios, fixed utterance set |
| Synthetic product catalog (demo-only) | Eight insurance add-on products with eligibility rules and propensity inputs | Loaded from a JSON file into Delta via a deployment script | Static; edit the source file and redeploy to change products |
| RAG corpus: policy wordings and claims playbooks (demo-only) | Coverage clauses, entitlement rules, vulnerability and fraud handling guidance | Ingested and chunked by a RAG deployment script; indexed into a Vector Search index | Static; rerun the RAG deployment script after corpus edits |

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
### Module 1 — Real-Time Agent Assist

**Purpose:** Surface contextual guidance to a call handler at the moment each customer utterance is processed. **Primary persona:** Claims handler.

**Functionality:** As a call progresses utterance by utterance, a set of specialist agents analyses intent, coverage entitlement, and customer sentiment, then presents the handler with a cited action card showing the relevant policy clause and a confidence score. The handler can accept or dismiss each card, and every decision is logged to the audit trail.

**Databricks products:** Model Serving (foundation model inference for per-utterance classification and coverage reasoning), Vector Search (retrieval over the policy-wording and claims-playbook corpus), Lakebase (low-latency serving of live call state to the console), Databricks Apps (operator console front end)

---

### Module 2 — Fraud and Vulnerability Detection

**Purpose:** Identify signals of customer vulnerability or potential claim fraud in real time and route them to the handler before any other action is taken. **Primary persona:** Claims handler and compliance officer.

**Functionality:** Dedicated risk agents score each customer turn for vulnerability indicators (such as disclosed financial hardship) and fraud signals (such as pressure tactics or inconsistent account details) independently, ensuring the two conditions are never conflated; when a threshold is crossed, a risk prompt is surfaced immediately and is exempt from the standard card-budget cap so it always reaches the handler. In the demo, a scenario involving a customer disclosing job loss and a separate scenario involving a suspicious high-value theft illustrate how the same surface-level language pressure is correctly routed to opposite risk categories.

**Databricks products:** Model Serving (Haiku-class model for per-utterance risk classification), Lakeflow pipelines (writing enriched utterance records to Delta for downstream audit), Databricks Apps (risk flag display in the console)

---

### Module 3 — Consumer Duty Compliance Monitoring

**Purpose:** Produce a verifiable, queryable audit record of every guardrail firing and handler decision to support regulatory obligations. **Primary persona:** Compliance officer and call centre supervisor.

**Functionality:** Every NBA decision passes through a set of guardrails (covering confidence, vulnerability advisory, context appropriateness, channel fit, and card fatigue) before reaching the handler; each firing is written as a structured trace record to Delta, making it possible to query which guardrails fired, on which calls, and what the handler did in response. A Lakeview dashboard exposes a compliance view over these records, and a Genie space allows natural-language interrogation of the same data (for example, confirming how many product suggestions were shown alongside a vulnerability warning).

**Databricks products:** Lakeflow pipelines (bronze-to-gold medallion processing of decision traces), Genie (natural-language analytics over compliance views), Lakeview dashboard (structured compliance reporting), Databricks Apps (guardrail audit panel within the console)

---

### Module 4 — Next-Best-Action Recommendation Engine

**Purpose:** Rank and filter candidate handler actions at each turn using a multi-agent orchestration pattern with rule-based guardrails. **Primary persona:** Claims handler.

**Functionality:** A supervisor-style NBA orchestrator collects scored candidates from all specialist agents, applies a weighted ranking, runs the full guardrail stack, and emits a single action card per turn together with a reasoning trace that shows which candidates were considered, what scores they carried, and which guardrails fired or suppressed them. The handler can inspect this trace via a "Why?" view, making the AI's reasoning transparent and contestable.

**Databricks products:** Model Serving (Sonnet-class model for coverage and entitlement reasoning; Haiku-class models for intent, sentiment, and propensity signals), Vector Search (retrieval-augmented grounding of coverage answers against policy clauses and product eligibility rules), Lakebase (sub-second read path for Customer 360 and prior interaction history used in propensity scoring), Databricks Apps (NBA card panel and reasoning trace UI)

---

### Module 5 — Customer 360 and Interaction History

**Purpose:** Present a unified view of the customer's policies, open claims, and prior interactions to the handler before the first word is spoken. **Primary persona:** Claims handler.

**Functionality:** At call start, the console populates a Customer 360 panel drawn from structured profile data, policy records, claims history, and prior interaction logs, giving the handler immediate context that would otherwise require manual lookup across multiple systems. Propensity scoring for product recommendations is grounded in this history, so a relevant prior service event can surface a contextually appropriate suggestion even if the handler has never seen that record.

**Databricks products:** Lakebase (low-latency serving of Customer 360 profile and interaction history), Lakeflow pipelines (silver and gold layer preparation of customer and claims data), Databricks Apps (Customer 360 panel in the console)

---

### Module 6 — Call Centre Analytics and Supervisor Reporting

**Purpose:** Give supervisors and analysts a structured and conversational view of call outcomes, card effectiveness, sentiment trends, and guardrail behaviour across all calls. **Primary persona:** Call centre supervisor and business analyst.

**Functionality:** Gold-layer analytics views aggregate utterance-level data into call-level and population-level metrics; a multi-tab Lakeview dashboard covers operational overview, compliance guardrail activity, and manager-level KPIs, while a Genie space over the same views allows supervisors to ask free-text questions and receive answers with the underlying SQL exposed. Because the same Delta tables that drive the console also feed these analytics layers, supervisor queries reflect call data within seconds of a turn completing.

**Databricks products:** Lakeflow pipelines (gold analytics view construction from enriched utterance and decision data), Lakeview dashboard (operational, compliance, and manager reporting tabs), Genie (natural-language analytics for ad-hoc supervisor queries)

---

### Module 7 — AI-Assisted Transcript and Policy Q&A

**Purpose:** Let handlers and supervisors ask natural-language questions about policy coverage and receive cited, grounded answers during or after a call. **Primary persona:** Claims handler and supervisor.

**Functionality:** An assistant interface embedded in the console accepts free-text coverage questions and returns answers grounded in the policy-wording corpus, with the source clause and applicable limit cited in the response; the same retrieval capability underpins the coverage agent that drives NBA cards, so the grounding corpus is consistent between automated and on-demand use. A separate capability uses AI SQL functions to convert call audio into searchable transcripts, enabling post-call review and quality assurance workflows.

**Databricks products:** Model Serving (Sonnet-class model for Q&A generation), Vector Search (index over policy wordings and claims playbooks for retrieval-augmented answers), AI Functions (ai_transcribe for audio-to-transcript conversion via SQL), Databricks Apps (ask-the-assistant panel in the console)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI v0.200+ authenticated against the target workspace (`databricks auth login`); a Unity Catalog-enabled workspace with a SQL warehouse and Vector Search enabled; Python 3.10+ with dependencies from `requirements.txt`; a Databricks App-capable workspace; `.env` populated from `.env.example` (catalog, warehouse ID, workspace host, user).

**Compute:** Serverless compute for all jobs and pipelines. The Databricks App runs on managed app compute. Note: classic compute is not required and is not available in a serverless-only workspace; the streaming pipeline uses `availableNow` trigger semantics accordingly.

```bash
# 0. Authenticate and configure
databricks auth login --profile <your-profile>
cp .env.example .env
# Edit .env: set catalog, warehouse_id, workspace host, and user

# 1. (Optional) Regenerate synthetic data -- committed outputs are already present
python3 scripts/generate_synthetic_data.py

# 2. Build the data foundation
python3 scripts/01_deploy_data.py          # Create schemas, tables, and load synthetic data

# 3. Build the RAG retrieval layer
python3 scripts/02_deploy_rag.py           # Embed policy-wording and claims-playbook corpus; provision Vector Search indexes

# 4. Run the agentic pipeline over all four call scenarios
python3 scripts/03_run_pipeline.py --fast  # Specialist agents + NBA decision engine across all calls; populates Bronze -> Silver -> Gold

# 5. Build analytics and Genie layer
python3 scripts/04_deploy_analytics.py     # Gold views and Genie space

# 6. (Optional) AI Functions showcase
python3 scripts/07_ai_functions_demo.py    # Demonstrates ai_* SQL functions over the corpus

# 7. (Optional) Audio transcription showcase
python3 scripts/10_ai_transcribe.py        # ai_transcribe: call audio to transcript via SQL

# 8. Deploy Lakeview dashboards
python3 scripts/09_persona_dashboard.py    # Builds Overview, Compliance, and Manager Lakeview dashboards

# 9. (Optional) Lakebase serving layer
python3 scripts/05b_lakebase_direct.py     # Provisions Lakebase tables for low-latency OLTP reads

# 10. Deploy the Databricks App
# Option A -- Asset Bundle (recommended):
databricks bundle deploy -t dev \
  --var="catalog=<catalog>,warehouse_id=<warehouse-id>,dash_id=<dashboard-id>"

# Option B -- manual:
cp app/app.yaml.example app/app.yaml      # Fill in catalog, warehouse_id, dashboard_id
databricks apps deploy
```

**Validation:** After deployment, run the health-check script to assert correctness across all four scenarios:

```bash
python3 scripts/03_run_pipeline.py --fast && python3 scripts/check_demo_health.py
```

Exit code 0 confirms: Scenario 1 produces no product cards (context guardrail active), Scenario 2 surfaces a high-confidence product card, Scenario 3 produces a vulnerability-warned product card, Scenario 4 produces fraud signals with no vulnerability false positive, and every card cites a policy clause. Run this check after any threshold or data change before presenting.

**Note on components not deployable via Asset Bundle:** The Lakeview dashboards (built by the dashboard deployment script), the Vector Search indexes (provisioned by the RAG deployment script), the Genie space (created by the analytics deployment script), and the optional Lakebase serving layer (provisioned by the Lakebase script) are all deployed via their respective Python scripts rather than the Asset Bundle. The bundle manages only the Databricks App resource and its configuration variables.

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
