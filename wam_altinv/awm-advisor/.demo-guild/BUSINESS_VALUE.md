# AWM Advisor Intelligence — Business Value Reference

## Executive Summary

AWM Advisor Intelligence is a production-ready, full-stack **Databricks App** that consolidates a wealth advisor's entire morning workflow into a single governed platform. Instead of toggling between five siloed systems — a portfolio management tool, a research terminal, a compliance spreadsheet, a document repository, and a client communication tool — the advisor opens one application and finds everything waiting: live portfolio data, AI-generated alerts grounded in SEC filings and earnings transcripts, IPS drift analysis, agentic client communication drafts, and a natural-language interface over the firm's own governed data. The demo is branded for the fictional firm **Meridian Wealth Partners**; all client names are synthetic and all issuer/ticker names are public market reference data.

---

## Sub-Industry Context: Wealth & Asset Management / Alternative Investments

Alternative and private market investments — Business Development Companies (BDCs), private credit, private equity, infrastructure — are structurally harder to monitor than public equities. Covenant health, PIK income ratios, NAV trajectories, and non-accrual rates live in 200-page SEC filings, earnings call transcripts, and confidential information memoranda. No Bloomberg terminal surfaces them automatically. No spreadsheet reconciles them against a client's Investment Policy Statement in real time. The advisor who catches a deteriorating BDC covenant before their client calls asking why they didn't is the advisor who retains the relationship.

This demo targets that exact gap: the intersection of **alternative investment monitoring** and **AI-powered document intelligence** at institutional scale.

---

## The Customer Pain

A wealth advisor managing a multi-billion-dollar book across 20+ clients and 100+ holdings faces a structural information problem every morning:

- **Structured data is siloed.** Portfolio positions, IPS targets, performance vs. benchmark, and allocation drift live in separate systems with no unified view.
- **Unstructured data is unread.** SEC filings, earnings call transcripts, and covenant compliance reports are voluminous, arrive asynchronously, and require analyst hours to synthesize — hours most advisory teams don't have.
- **The gap between signal and action is manual.** Even when an analyst flags a risk, translating it into a client-specific communication, cross-referencing every exposed account, and drafting personalized outreach is a multi-step, multi-hour workflow.
- **Compliance and auditability are afterthoughts.** AI tools that summarize documents without citations create legal and regulatory exposure. Advisors need answers they can defend.

The result: by the time an advisor has assembled the full picture, it's mid-morning, client calls have already started, and the window for proactive outreach has closed.

---

## Target Persona

**Primary:** Senior wealth advisor or managing director at a large private bank, RIA, or family office managing a UHNW/HNW book with meaningful alternatives exposure (private credit, BDCs, private equity).

**Secondary:** Chief Investment Officer or Head of Portfolio Construction responsible for IPS compliance monitoring across a team of advisors.

**Tertiary:** Technology and data leadership evaluating Databricks as the platform for a unified wealth intelligence capability — replacing point solutions with a governed Lakehouse architecture.

---

## The Demo Narrative

The demo follows a single advisor's morning across five screens, each revealing a deeper layer of the platform's capability:

**The advisor arrives at their desk.** The Portfolio Intelligence dashboard is already populated: total AUM, performance vs. benchmark, allocation drift count, and clients at risk — all live from Unity Catalog, all traceable to their source. The asset allocation donut shows a 2.1% private credit slice. The Active Alerts feed has already read the overnight filings.

**An alert catches the eye.** FS KKR Capital Corp — Private Credit Health — flagged from the Q1 2026 10-K. The advisor clicks through to Document Intelligence. A plain-language synthesis is waiting: PIK/NII ratio of 33.1%, meaning nearly a third of net investment income is non-cash. The key metrics delta table shows leverage up 147% quarter-over-quarter, interest coverage at zero, free cash flow down 47%. The management tone analysis — drawn from the earnings call transcript — shows a shift from constructive language in Q3 to acknowledgment of NAV declines, missed NII guidance, and dividend cuts in Q4. Every inference is grounded with a citation to the exact filing and page.

**The question shifts from "what's wrong" to "who's exposed."** The Agent Orchestration screen shows a three-agent cascade that ran autonomously before the advisor touched their keyboard: a Research Agent that flagged the deteriorating credit signal at 6:47 AM, a Portfolio Construction Agent that cross-referenced every client account and found four with FSK exposure, and a Client Personalization Agent that drafted hyper-personalized outreach for each — in the advisor's tone, referencing each client's specific allocation relative to their IPS target. The advisor's only job is the judgment call: approve and send, or adjust.

**The advisor wants to go deeper.** The Advisor Chat interface accepts a plain-English question — "Across my book, which BDC names have flagged credit stress in latest filings?" — and returns a structured, quantitative answer grounded in the firm's own data: TCPC at 73.7% depreciation to NAV, FSK at 33% PIK reliance, GBDC with rising non-accruals. The response can be exported to PDF for a client meeting or compliance review in one click.

**The closing frame.** Everything the advisor just experienced — the dashboard, the document intelligence, the agent cascade, the client communication drafts, the chat — runs on one data layer, one governance framework, one platform.

---

## Databricks Products Demonstrated

### Databricks Apps
The entire solution is deployed as a **Databricks App** using the Databricks Asset Bundle (`databricks.yml`). The app is a full-stack React/TypeScript frontend with an Express/Node backend, deployed and managed through the Databricks platform. Resource bindings — SQL Warehouse, Unity Catalog Volume, Genie Space, Model Serving endpoint, Lakebase — are declared in the bundle configuration and injected at runtime. No credentials are hardcoded; authentication flows through the Databricks SDK.

### Unity Catalog
All portfolio data — positions, IPS targets, performance timeseries, BDC covenant metrics, AI-generated signals, SEC filing chunks, earnings transcript chunks — lives in a Unity Catalog schema. Pre-computed gold tables serve every dashboard widget. Every answer the AI produces is traceable to a specific table, column, and timestamp. The Tech Stack page deep-links directly into Unity Catalog lineage so compliance teams can audit the full data provenance from bronze ingestion through gold serving tables into the application.

### Databricks SQL / SQL Warehouses
Every dashboard widget is backed by a parameterized SQL query executed against a serverless SQL Warehouse via the AppKit Analytics plugin. Queries cover portfolio summary KPIs, asset allocation, performance vs. benchmark timeseries, IPS drift at account and asset-class granularity, top holdings, active alerts, company fundamentals, management tone analysis, and morning briefing content. The `useAnalyticsQuery` hook in the frontend handles parameterization, caching, and type safety through auto-generated TypeScript types.

### AI/BI Genie
The Advisor Chat screen embeds a **Genie Space** configured over the full portfolio dataset. The Genie Space is pre-trained on wealth management domain terminology — IPS, drift, rebalance, BDC covenant terms — so it correctly interprets advisor questions without disambiguation. The floating Portfolio Assistant chat widget routes through the same Genie Space (via the multi-agent supervisor) from any screen in the application.

### Mosaic AI / Agent Bricks
The multi-agent architecture is the centerpiece of the Agent Orchestration screen:

- A **Mosaic AI Supervisor Agent** (deployed via Agent Bricks) routes questions to two specialized sub-agents and combines their outputs.
- A **Knowledge Assistant sub-agent** performs semantic RAG over three Vector Search indexes: AI-generated signals, SEC filing chunks, and earnings transcript chunks. This is what enables grounded, citation-backed answers about covenant health, management tone shifts, and material disclosures.
- A **Genie Space sub-agent** handles quantitative questions — IPS drift, AUM, P&L, fundamentals, BDC covenant metrics, earnings beat/miss — by generating and executing SQL against the governed dataset.
- The supervisor routes qualitative questions (management tone, filing disclosures, credit signals) to the Knowledge Assistant, quantitative questions to Genie, and combined questions (exposure to names with active credit warnings, draft client communication) to both in sequence.

The serving endpoint for the supervisor is consumed by the Express backend's chat route, which streams responses as Server-Sent Events to the frontend.

### Vector Search
Three Vector Search indexes back the Knowledge Assistant:
- A signals index over AI-generated alerts (news, filings, transcripts, BDC XBRL)
- A SEC filings index over chunked 10-K, 10-Q, 8-K, and 424B filings, section-labeled
- An earnings transcripts index over chunked call transcripts, segmented by prepared remarks and Q&A

These indexes are what enable the Document Intelligence screen to surface grounded citations — not summaries, but exact passages from exact filings with document name and date.

### MLflow
The Tech Stack page deep-links into **MLflow Experiments** for end-to-end trace and usage telemetry covering every agent invocation, tool call, and LLM hop. This is the auditability layer: compliance and risk teams can inspect exactly what the model was asked, what tools it called, what data it retrieved, and what it returned.

### Lakeflow Jobs
The nightly research, portfolio monitoring, and personalization cascade — the pipeline that generates morning briefings, refreshes AI signals, re-syncs Vector Search indexes, and produces client communication drafts — runs as **Lakeflow Jobs**. The Tech Stack page deep-links into job run history. The setup and teardown of demo data are also managed as bundle jobs.

### Lakebase (PostgreSQL)
The application uses **Lakebase** (Databricks-managed PostgreSQL) for transactional CRUD operations — demonstrated through an audit trail and todo-style interaction pattern. The Lakebase connection is declared as a bundle resource and injected at runtime; the backend creates its own schema on startup.

### Databricks Asset Bundles (DABs)
The full deployment lifecycle — app definition, resource bindings, setup/teardown jobs, environment targeting (dev/prod) — is managed through a **Databricks Asset Bundle**. The bundle declares all resource dependencies (SQL Warehouse, Volume, Genie Space, serving endpoint, Lakebase branch/database) as typed variables, enabling repeatable deployment across environments without hardcoded credentials or workspace-specific configuration.

---

## Concrete Business Outcomes

| Outcome | How the Demo Shows It |
|---|---|
| **Advisor morning prep time reduced from ~2 hours to minutes** | The dashboard, alerts, document intelligence, and draft communications are all pre-populated before the advisor opens the application |
| **Zero analyst hours to synthesize a 200-page SEC filing** | Document Intelligence extracts KPI deltas, covenant health, and management tone automatically, with citations |
| **Client communication drafts generated at scale** | Three-agent cascade produces personalized outreach for every exposed client before the advisor asks |
| **Full auditability for every AI inference** | Every alert, every synthesis, every chat answer cites the exact document, filing date, and data source |
| **IPS compliance monitoring across the entire book** | Drift Analysis shows every account, every asset class, every dollar to band and dollar to target in one view |
| **Model and vendor agnosticism** | The platform supports Claude today; a fine-tuned internal model or specialized financial LLM tomorrow — no lock-in |
| **One governance framework for structured and unstructured data** | Unity Catalog lineage covers the full path from bronze ingestion through gold tables, Vector Search indexes, and AI-generated outputs |

---

## What This Demo Does Not Cover

The following components exist in the demo environment but are provisioned outside the Asset Bundle and are documented as manual deployment steps:

- The Genie Space (not yet a DAB resource type)
- The Agent Bricks Supervisor Agent and Knowledge Assistant (created through Agent Bricks UI)
- The Vector Search endpoint and indexes
- The upstream bronze/silver/gold data pipeline and daily/monthly refresh jobs
- The Lakebase project/branch/database provisioning
- The AI/BI Lakeview dashboard (a separate workspace asset referenced by ID)

The demo data is seeded by an idempotent SQL setup script that builds all app-facing gold tables directly, so the application renders correctly without the full upstream pipeline in place.

---

## Where This Fits in the Competitive Landscape

Wealth management technology vendors offer point solutions: a portfolio management system, a document management system, a compliance tool, a CRM. None of them share a data layer. None of them can answer "which of my clients are exposed to this BDC covenant breach, and what should I say to each of them?" in a single workflow.

Databricks' differentiation is the **Lakehouse as the unifying layer**: structured portfolio data and unstructured document data governed together, AI that cites its sources, agents that run autonomously on a schedule rather than waiting to be prompted, and a deployment model that keeps client data inside the firm's own environment — never touching a public API, never used to train an external model.

For wealth management firms evaluating AI infrastructure, this demo answers the question that matters most: not "can AI read a filing?" but "can AI read a filing, match it to my clients' positions, draft the right communication for each client, and give my compliance team a full audit trail?" The answer, demonstrated live, is yes.