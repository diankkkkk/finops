# NextGen Insurance Close Center — Business Value Reference

## Executive Summary

This demo shows how a life insurance carrier can compress its quarterly financial close cycle from **15 business days to 7 business days** by replacing spreadsheet-based reconciliation with an automated, AI-augmented platform built entirely on Databricks. The platform ingests data from six source systems, runs declarative reconciliation pipelines, surfaces breaks automatically, and deploys a Mosaic AI agent that diagnoses root causes in seconds rather than hours — all served through a persona-specific Databricks App.

---

## Business Context & Customer Pain

### The Problem: The 15-Day Close

Life insurance carriers operate some of the most complex financial close processes in financial services. A mid-to-large carrier typically reconciles data across a dozen or more source systems every quarter: policy administration, general ledger, actuarial reserving engines, reinsurance ceded ledgers, reinsurer bordereaux, and custodian investment feeds. The reconciliation logic that ties these systems together is almost universally maintained in spreadsheets — built by senior analysts, version-controlled by email, and understood by very few people.

The consequences are predictable and recurring:

- **Close cycles of 12–18 business days** per quarter, driven by sequential, manual reconciliation steps
- **Reinsurance breaks discovered late** — often on Day 8 or 9 — because no automated system surfaces them earlier; a single $2M+ treaty mapping error can cost 2–3 additional days while analysts cross-reference treaty PDFs, bordereaux emails, and settlement records
- **LDTI / ASC 944 CSM roll-forward calculations** running sequentially in actuarial systems over 72 hours or more, delaying preliminary reserve results until Day 6–8 of close
- **No real-time visibility** for the CFO or Controller — close status lives in analyst inboxes and status-update meetings, not in a live dashboard
- **Audit risk** from spreadsheet-based processes with no version control, no lineage, and no reproducible audit trail

The demo narrative crystallises this pain in a single scene: it is Day 9 of a 15-day close, the board package is due in 6 days, and the Controller has just sent a message about a $2.3 million reinsurance break that nobody has diagnosed yet.

### Sub-Industry Fit

This demo is purpose-built for **life insurance** carriers, with specific relevance to:

- **Life & annuity carriers** subject to LDTI (ASC 944-40) or IFRS 17 reporting obligations, where CSM roll-forward calculations are a quarterly bottleneck
- **Carriers with significant reinsurance programs** (quota share, excess-of-loss, catastrophe) where bordereaux reconciliation is a known source of close delay
- **Carriers running multi-system architectures** — policy admin (e.g., FAST/CSC), GL (e.g., SAP), actuarial engines (e.g., AXIS, Prophet), and custodian feeds (e.g., Bloomberg, State Street, BNY Mellon) — where no single system owns the reconciliation

The demo is also relevant to **P&C carriers** and **reinsurers** with analogous close complexity, though the LDTI narrative is specific to US life carriers.

---

## Target Persona & Audience

The demo is designed for a **CFO / Controller audience** at a life insurance carrier, with secondary relevance to Chief Actuaries and Finance Engineering leaders. The demo script explicitly walks through four distinct personas:

| Persona | Role in the Demo | Key Pain Addressed |
|---|---|---|
| **CFO** | Sees close status, KPIs, and asks plain-English questions via AI/BI Genie | No real-time visibility; board package risk |
| **Controller** | Investigates and resolves reconciliation breaks using the AI exception agent | Manual break diagnosis consuming days of analyst time |
| **Chief Actuary** | Reviews the LDTI CSM roll-forward waterfall and flagged cohorts | 72-hour sequential actuarial calculation; late preliminary results |
| **Finance Engineering** | Monitors pipeline health and triggers runs from a control panel | Fragile scheduled notebooks; no orchestration visibility |

The demo is positioned as a **CFO-level conversation** — the opening narrative, the KPI framing (days saved, break exposure, AI resolution rate), and the Genie natural-language interface are all designed to resonate with a finance executive, not a data engineer.

---

## Demo Narrative

The demo is set on **Day 6 of a 7-day close cycle** — a carrier that has already deployed the platform and is in the middle of a live quarter-end. The contrast with the legacy 15-day baseline is woven throughout.

**Act 1 — CFO View:** The CFO opens the Databricks App and sees a live close dashboard: Day 6 of 7, on track, $3.8M total break exposure, 40% already auto-resolved by AI. Three breaks still require human judgment. The CFO can ask plain-English questions — *"Which workstreams are at risk?"*, *"Show me reinsurance variance by treaty"* — and receive answers directly from live Delta tables via AI/BI Genie, without writing SQL or waiting for an analyst.

**Act 2 — Controller View:** The Controller selects the largest open break — a $2.1M reinsurance discrepancy — and clicks "Investigate with AI Agent." The Mosaic AI exception agent executes a sequence of tool calls: it queries the break record from a Delta table, looks up the treaty master data, cross-references the internal ceded ledger against the reinsurer's bordereaux, identifies a treaty mapping error (the claim was settled under the wrong treaty by the reinsurer's system), and drafts a resolution memo with a specific journal entry ready for Controller sign-off. The entire process takes approximately 60 seconds. The legacy equivalent — a senior analyst manually cross-referencing treaty documents, emailing the reinsurer, and building the journal entry in Excel — takes half a day or more.

**Act 3 — Chief Actuary View:** While the reinsurance break was being investigated, the LDTI CSM roll-forward was running in parallel across 96 cohorts on serverless Spark. Preliminary results are available in 4 hours from period close, versus 72 hours in the legacy sequential actuarial run. The OCI versus P&L split is computed automatically based on locked-in versus current discount rates. Cohorts with material assumption changes (above a configurable threshold) are flagged automatically for actuary review on Day 2, not Day 8.

**Act 4 — Finance Engineering View:** The engineering team sees the full pipeline architecture — six source systems flowing through Bronze ingestion, Silver reconciliation, and Gold close metrics layers — and can trigger any pipeline or job directly from the app. If a custodian drops a file at 2am, the pipeline picks it up automatically and the CFO sees the updated break status at 6am.

---

## Databricks Products Demonstrated

### Delta Live Tables (Serverless Data Pipelines)
The reconciliation logic is implemented as a three-layer Delta Live Tables pipeline:

- **Bronze layer** — streaming ingestion from six simulated source systems (policy admin, GL, actuarial, ceded ledger, bordereaux, investment/custodian feeds) with declarative data quality expectations (`@dlt.expect_or_drop`) that enforce schema and business rules at ingestion time
- **Silver layer** — declarative reconciliation logic joining ceded claims against bordereaux, internal accruals against custodian amounts, and GL reserve balances against actuarial outputs; breaks are classified by type (treaty mismatch, timing difference, rounding, amount mismatch) and flagged with an auto-resolvable indicator
- **Gold layer** — aggregated close KPIs, workstream health with RAG indicators, CSM waterfall by product, and reinsurance variance by treaty; these tables feed both the AI/BI dashboard and the Genie room

The pipeline runs on serverless compute with Photon enabled. The demo explicitly contrasts this with "scheduled notebooks that fail silently" — the legacy pattern at most carriers.

### Mosaic AI — AI Agent (Exception Agent)
The exception agent is the centrepiece of the Controller demo. It is implemented as a tool-calling agent using the Databricks Model Serving endpoint (Claude Sonnet, accessed via the OpenAI-compatible API). The agent has four tools:

1. **Break query tool** — fetches break details from the reconciliation breaks Delta table
2. **Treaty lookup tool** — retrieves treaty master data (reinsurer, type, cession percentage, lines of business)
3. **Bordereaux cross-reference tool** — joins the internal ceded ledger against the reinsurer bordereaux and surfaces discrepancies
4. **Resolution memo drafting tool** — generates a structured resolution memo with a specific journal entry, effective date, and approval routing, ready for Controller sign-off

The agent runs entirely within the Databricks security perimeter — no data leaves the workspace. All model calls go through Model Serving. The audit trail (data source, model version, timestamp, Delta table version) is automatically captured.

The demo quantifies the impact: **exception diagnosis time reduced from ~4 hours (senior analyst) to ~60 seconds (AI agent)**, with 40% of breaks auto-resolved without human intervention.

### AI/BI — Genie (Natural Language Analytics)
The CFO persona uses AI/BI Genie to ask plain-English questions against the Gold-layer Delta tables. Example queries demonstrated:

- *"What is our projected close date based on current progress?"*
- *"Which workstreams are at risk of missing their day target?"*
- *"Show me the reinsurance variance by treaty"*

Genie generates and executes the SQL, returns results, and optionally surfaces the generated query for technically curious audiences. The positioning is explicit: the CFO never needs to know what SQL is.

### AI/BI — Lakeview Dashboard
A five-page AI/BI dashboard is programmatically created via the Databricks SDK (`lakeview.create` / `lakeview.publish`). Pages cover:

1. Close overview (KPI tiles, close cycle comparison bar chart, AI vs. human resolution donut)
2. Workstream health (table with RAG status, day variance, blockers)
3. Reconciliation breaks (bar charts by domain, break detail table with root cause summaries)
4. LDTI / CSM waterfall (opening/closing CSM by product, cohort count)
5. Reinsurance variance by treaty (net variance bar chart, treaty-level detail table)

All datasets are live Delta queries — the dashboard reflects the latest pipeline run.

### Databricks Apps
The entire demo is delivered through a **Streamlit-based Databricks App** — not notebooks. This is a deliberate positioning choice: the demo script explicitly addresses the objection *"Why an app instead of notebooks?"* with the answer that notebooks are for engineers, and the CFO should never need to know what a notebook is.

The app implements persona-based routing (CFO, Controller, Reinsurance Analyst, Chief Actuary, Finance Engineering), with each persona seeing a tailored view of the same underlying platform. The app connects to Databricks via the SDK, executes SQL against the Gold-layer tables via the Statement Execution API, calls the Mosaic AI agent via Model Serving, and embeds the AI/BI dashboard and Genie room via iframe. Authentication works with both PAT tokens (local development) and OAuth (Databricks Apps runtime).

### Unity Catalog
All data assets are managed in Unity Catalog. The demo explicitly addresses the external auditor objection: Unity Catalog audit logs and Delta time-travel allow any balance to be reproduced at any point in time — a direct response to the audit and governance requirements of a regulated insurer. The setup automation handles catalog creation, schema grants, and service principal permissions declaratively.

### Databricks Asset Bundles
The full solution is deployable via Databricks Asset Bundles (`databricks.yml`), with separate `dev` and `prod` targets. The bundle declares the DLT pipeline, orchestrator job, synthetic data job, app, and schema as managed resources. An environment setup job handles catalog initialisation, data generation, service principal grants, and app environment variable synchronisation — making the demo fully reproducible from a clean workspace.

---

## Quantified Business Value

The demo leads with concrete, defensible metrics:

| Metric | Before | After | Improvement |
|---|---|---|---|
| Financial close cycle | 15 business days | 7 business days | **53% reduction** |
| Reinsurance reconciliation | 3 days | Hours (automated) | ~90% reduction |
| LDTI CSM calculation | 72 hours | 4 hours | **94% reduction** |
| Exception diagnosis (per break) | ~4 hours (analyst) | ~60 seconds (AI agent) | **99% reduction** |
| Auto-resolution rate | 0% | ~40% of breaks | New capability |

The demo script frames the compounding value explicitly: these savings recur every quarter. Eight days saved per close cycle equals 32 analyst-days per year — before accounting for the downstream benefits of earlier board visibility, reduced audit cost, and lower weekend close work.

The recommended pilot entry point is **reinsurance reconciliation** — positioned as the highest-value use case because it is where the largest breaks occur and where analyst time is most concentrated. The pilot ROI baseline question posed to the Controller: *"How much analyst time went into reinsurance recon last quarter?"*

---

## Competitive & Architectural Positioning

The demo directly addresses the most common objections from life insurance prospects:

- **"We're on SAP"** — DLT Auto Loader connects via JDBC, file drops (S3/ADLS), or Change Data Feed; the silver reconciliation logic is system-agnostic
- **"Our actuarial system is AXIS/Prophet"** — AXIS outputs to flat files or Delta; the bronze ingestion layer handles both; the silver logic does not depend on the actuarial system's internal model
- **"What about external auditors?"** — Unity Catalog audit logs and Delta time-travel are the answer; any balance is reproducible at any Delta table version
- **"Data governance concerns"** — the agent never sends data outside the Databricks security perimeter; all model calls go through Model Serving within the customer's VPC
- **"How long does this take to build?"** — the pilot framework (reinsurance recon + exception agent) is positioned as 8–12 weeks for a named carrier, with treaty structure schema mapping already done

The architecture is explicitly **not** a point solution for one reconciliation domain. The Bronze → Silver → Gold pattern is designed to extend to any new source system or reconciliation type without rebuilding the pipeline — a key differentiator versus carrier-specific ETL tools or actuarial vendor add-ons.

---

## Where This Fits in the FINS Demo Portfolio

This demo occupies the **financial close acceleration** use case within life insurance — a use case that sits at the intersection of Finance Operations, Regulatory Reporting, and AI/ML. It is most relevant to:

- **Life & annuity carriers** with LDTI or IFRS 17 obligations
- **Carriers evaluating Databricks for finance workloads** beyond traditional actuarial modelling
- **Carriers with existing Databricks investments** in data engineering or ML who want to extend the platform into the finance close process

It complements (rather than overlaps with) demos focused on underwriting, claims, or customer analytics. The CFO and Controller audience targeted here is typically not reached by data science or ML-focused demos — making this a distinct entry point for Databricks in the insurance finance function.

---

*Demo: nextgen-insurance-close-center · Sub-industry: Life Insurance · Submitter: Databricks Field Engineering · Fictitious carrier: NextGen Life Insurance Co. (illustrative example)*