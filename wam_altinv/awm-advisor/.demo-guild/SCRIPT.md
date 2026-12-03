# AWM Advisor Intelligence — Demo Script

> **FINS Demo Guild Reference** | Sub-industry: Wealth & Asset Management / Alternative Investments | Persona: Solutions Architect
>
> *Meridian Wealth Partners is a fictional firm. All client names are synthetic; issuer/ticker names are public market reference data. No real customer data or PII appears in this demo.*

---

## Overview

**What this demo shows:** A wealth advisor's entire morning — structured portfolio data, unstructured SEC filings, AI-generated alerts, IPS compliance monitoring, and client communications — unified in a single governed Databricks App.

**Core value proposition:** Replace five siloed systems with one platform. One data layer. One governance framework. Every answer traceable, auditable, and compliant.

**Total runtime:** ~5 minutes | **Screens:** 5 primary + 1 closing | **Audience:** AWM leadership, technology decision-makers

---

## Databricks Products on Display

| Product | Where It Appears |
|---|---|
| **Databricks Apps** | The entire application runtime |
| **Unity Catalog** | Governed gold tables backing every dashboard widget |
| **SQL Warehouses (Serverless)** | Live query execution for all analytics |
| **AI/BI Genie** | Embedded natural-language SQL on the Advisor Chat screen |
| **Agent Bricks (Supervisor Agent)** | Multi-agent orchestration cascade; floating Portfolio Assistant chat |
| **Agent Bricks (Knowledge Assistant)** | Semantic RAG over SEC filings, earnings transcripts, and signals |
| **Vector Search** | Indexes backing the Knowledge Assistant |
| **Model Serving** | Streaming endpoint powering the Portfolio Assistant |
| **MLflow** | Trace and telemetry for every agent invocation |
| **Lakebase (PostgreSQL)** | Persistent CRUD storage (audit trail, approvals) |
| **Databricks Asset Bundles** | Deployment and resource management |

---

## Pre-Demo Checklist

- [ ] App is running and accessible at your deployment URL
- [ ] Default advisor is loaded (the app auto-selects a default advisor on load)
- [ ] Active Alerts feed shows at least one credit/earnings alert and one positive alert
- [ ] Morning Briefing Bell shows a badge count (sections loaded)
- [ ] Agent Orchestration page has a pre-selected signal (navigated from an alert)
- [ ] Advisor Chat page is ready with prompt chips visible

---

## The 5-Minute Talk Track

---

### Beat 0 — Frame the Problem (~30 seconds)
**Screen:** Land on the Portfolio Intelligence dashboard. Do not click anything yet.

**What to say:**

> "Before I show you anything — think about what a wealth advisor's morning actually looks like today. They open four or five systems. They read a stack of overnight alerts. They scan a spreadsheet someone built in Excel three years ago. And by the time they actually talk to a client, it's 10 AM and half their morning is gone.
>
> What you're about to see is what that morning looks like when all of that — structured portfolio data, unstructured filings, AI-generated alerts, client IPS targets — lives in one governed platform. One application. One source of truth."

**Value to emphasize:** The pain is real and universal. This isn't a demo of features — it's a demo of time reclaimed.

---

### Beat 1 — Portfolio Intelligence Dashboard (~60 seconds)
**Screen:** Portfolio Intelligence (home screen)

**What to show:**
1. Point to the four KPI stat cards across the top row — Total AUM, Performance vs. Benchmark, Allocation Drift, Clients at Risk
2. Click the Asset Allocation donut — call out the Private Credit slice specifically
3. Gesture across the Top Holdings table — pause on any name showing a negative YTD return
4. Slowly walk through the Active Alerts feed — name each alert type

**What to say:**

> "This is the advisor's first ten seconds. Total AUM. Performance versus benchmark. How many assets are above their drift threshold. How many clients need review. Every number here is live — pulled directly from governed data in Unity Catalog. Not a snapshot someone emailed. Not a report that ran last night.
>
> *(on the donut)* Look at the asset allocation. Equity-heavy, as expected. Fixed income. Alternatives. And that private credit slice — small number, but watch what happens when I cross-reference it with what the AI has already read in the filings.
>
> *(on the alerts)* This is where it gets interesting. The AI has already read the filings. It caught an earnings miss from a 10-Q. It flagged a credit event from an 8-K. It detected a guidance raise from an earnings call transcript. And it surfaced an IPS drift breach from the portfolio data. Structured and unstructured data — working together, automatically, before the advisor touched their keyboard."

**Databricks callout:**

> "Every metric here has full lineage. Your compliance team can trace exactly which data source, which calculation, which timestamp produced that performance number. That's governance built in, not bolted on — Unity Catalog at work."

---

### Beat 2 — Document Intelligence (~75 seconds)
**Screen:** Click an alert from the Active Alerts feed to navigate to Document Intelligence for that holding

**What to show:**
1. Point to the alert banner at the top of the right panel — signal type, exposure amount, source document
2. Click "View Analysis" to expand the rationale
3. Scroll to the Key Metrics delta table — slow down on any KPI flagged as "alert" (red ⚠)
4. Point to the document list in the left panel — call out the variety of document types
5. Point to the Management Tone section — highlight the sentiment badge and the section-level bars

**What to say:**

> "I clicked directly into that alert. And this is where I want you to pay attention — because what you're about to see is not a summary someone wrote. The AI read the documents.
>
> *(on the alert banner)* First thing the advisor sees — a plain-language synthesis. The exposure amount. The source document. And when I expand it, the full rationale — grounded in the actual filing language. That's not AI hallucinating. That's AI with a citation.
>
> *(on the KPI table)* Now look at the delta column. These numbers were extracted from the filing automatically. The advisor didn't build this table. They didn't ask for it. It was waiting for them.
>
> *(on the document list)* Look at the sources on the left. A 10-K. An earnings transcript. An 8-K. A covenant compliance report. Fundamentally different document types — public filings, internal compliance certificates. One pipeline. One platform. All of it governed, all of it searchable.
>
> *(on management tone)* And this is the piece no spreadsheet can give you. Management tone analysis from the earnings call transcript. The system flagged the tone as deteriorating quarter over quarter. The advisor didn't listen to that call. The AI did. And it told them: the tone shifted. That's a signal. Act before your client calls you asking why you didn't."

**Databricks callout:**

> "Every inference is grounded. Source citation right there — exact filing, exact date. Your legal and compliance teams can pull that document and find the exact paragraph. That's the difference between AI you can trust and AI you have to babysit."

---

### Beat 3 — Multi-Agent Orchestration (~90 seconds)
**Screen:** Navigate to Agent Orchestration (either via "Draft Comms" button on an alert, or directly from the sidebar)

**What to show:**
1. Point to the proactive alert banner at the top — the pulsing indicator, the signal type, the affected holding
2. Walk through the three-agent cascade timeline — Agent 1, Agent 2, Agent 3 — expanding each detail panel
3. Click through the affected client tabs — show that each client has a personalized draft
4. Show the draft communication — point out the markdown-rendered email, the Edit/Preview toggle
5. Point to the "Approve & Send" button

**What to say:**

> "Now the advisor knows there's a problem. But this advisor manages over a hundred holdings across multiple clients. The question isn't just 'what's wrong with this position.' It's 'who else is exposed, and what do I do about it — right now, at scale.' That's where the agents take over.
>
> And I want to be really clear about what you're looking at — because this is NOT a chatbot. A chatbot waits for you to ask a question. What we built here is fundamentally different.
>
> *(walk through each agent)* Agent 1 — the Research Agent — was already monitoring filings overnight. It flagged the deteriorating signal before anyone on the desk opened their laptop. Nobody asked it to pull that. It was watching.
>
> Agent 2 — the Portfolio Construction Agent — didn't wait for a prompt. The moment Agent 1 flagged the risk, it automatically cross-referenced every client account in the book and found the affected clients.
>
> Agent 3 — the Client Personalization Agent — took that output and drafted hyper-personalized outreach for each client. In the advisor's tone. Referencing their specific allocation relative to their IPS target. Not a generic template. A real draft, ready to send.
>
> *(on the approve button)* Three agents. Three discrete jobs. Running in sequence, autonomously, before the advisor touched their keyboard. The advisor's only job at this point is the one thing AI can't do — make the judgment call. Approve and send, or adjust the message. That's the difference between a chatbot and an agentic workflow."

**Databricks callout:**

> "This cascade runs on Agent Bricks — Databricks' native agent framework. The Supervisor Agent routes between a Genie SQL sub-agent for quantitative portfolio data and a Knowledge Assistant sub-agent for qualitative filing intelligence. Every tool call, every LLM hop, every routing decision is captured in MLflow traces. Full observability. Full auditability."

---

### Beat 4 — Advisor Chat (~60 seconds)
**Screen:** Navigate to Advisor Chat

**What to show:**
1. Point to the chat interface — the conversation history panel on the left, the main chat area
2. Click one of the pre-built prompt chips (e.g., "Which BDC names have the most stressed covenants?" or "Top portfolio risks across all asset classes right now")
3. Watch the response stream in — point out the trace status indicator showing which agent is working
4. Point to the Export PDF button in the header once a response is visible
5. Optionally type a free-form follow-up question

**What to say:**

> "We've shown you the proactive side — agents running autonomously, catching risk before the advisor even knows to ask. But the advisor is also in control whenever they want to be.
>
> *(click a chip)* Watch what happens when the advisor just... asks a question. Plain English. No SQL. No analyst request. No waiting until Monday's report.
>
> *(as response streams)* The answer comes back structured, quantitative, and grounded in the actual data. And it doesn't stop at the numbers — there's qualitative evidence pulled from earnings call transcripts, analyst commentary, management language shifts. The whole picture, in one response.
>
> *(point to Export PDF)* And critically — there's an Export PDF button right there. The advisor can take this straight into a client meeting or a compliance review. No reformatting. No copy-paste."

**Databricks callout:**

> "This isn't a wrapper around a public LLM. This is AI/BI Genie sitting on top of the firm's own governed data in Unity Catalog, combined with a Knowledge Assistant doing semantic retrieval over filings and transcripts — all routed through a Supervisor Agent. The model never leaves your environment. Your client data, your position data, your filing data — none of it touches a public API. And because Databricks is model-agnostic, the firm isn't locked in. Run this on one model today, switch to a fine-tuned internal model next year. The platform supports it."

---

### Beat 5 — Closing (~30 seconds)
**Screen:** No click — stand at the Advisor Chat screen or navigate back to the dashboard

**What to say:**

> "We started this morning talking about what AI could mean for wealth management at institutional scale. What you've seen today isn't a prototype. This is production-ready, running on the same Lakehouse architecture the firm already uses for data.
>
> The question isn't whether this is possible — you just watched it. The question is where you want to start."

**Final Databricks callout:**

> "What you just watched across every screen — the dashboard, the document intelligence, the agent cascade, the client communication drafts, and the chat — that's all one platform. One data layer. One governance framework. Unity Catalog ensuring every answer is traceable, auditable, and compliant. That's the Databricks Data Intelligence Platform."

---

## Bonus: Morning Briefing Bell (30-second add-on)

*Use this if you have extra time or want to show the proactive intelligence angle.*

**Screen:** Click the bell icon in the top-right corner of any screen

**What to say:**

> "One more thing — that bell in the corner. Every morning, before the advisor opens the app, an AI pipeline has already read the overnight filings, cross-referenced the portfolio, and generated a structured briefing. Action items. Credit events. Earnings highlights. Recommended actions. Severity-coded so the advisor knows exactly where to start. This is what it looks like when AI works for you before you even ask."

---

## Bonus: Tech Stack Page (60-second add-on for technical audiences)

**Screen:** Navigate to Tech Stack in the sidebar

**What to say:**

> "For the technical folks in the room — every card on this page is a live deep-link into the Databricks workspace assets powering what you just saw. Lakeflow Jobs for the nightly data pipeline. Agent Bricks for the Supervisor and Knowledge Assistant agents. MLflow for end-to-end trace telemetry on every agent invocation. AI/BI Genie for the natural-language SQL interface. Unity Catalog lineage tracing any column from bronze ingestion through gold tables and into the app. This isn't a demo environment — these are the actual workspace assets."

---

## Common Questions & Answers

| Question | Answer |
|---|---|
| **"Is the data real?"** | All client names are synthetic. Issuer and ticker names are public market reference data. The data model mirrors a real AWM book — the patterns and relationships are authentic, the entities are not. |
| **"How fresh is the data?"** | Market data and signals refresh daily (weekdays). Financials, SEC filings, and earnings transcripts refresh monthly. IPS drift is computed live on every query. |
| **"What model is powering the chat?"** | The app is model-agnostic by design. The Supervisor Agent routes between Genie (SQL) and the Knowledge Assistant (RAG). The floating Portfolio Assistant streams from a Model Serving endpoint. The specific model is configurable — the platform is not locked to any provider. |
| **"How does governance work?"** | Unity Catalog governs all data. Every query is parameterized and runs through a SQL Warehouse with row-level access controls. The app uses Databricks App resource bindings — it never holds credentials directly. |
| **"Can this connect to our existing data?"** | Yes. The app reads from pre-computed gold tables in Unity Catalog. Any data that can land in Unity Catalog — from any source — can power this experience. |
| **"What about hallucination?"** | Every AI-generated insight is grounded with a source citation — document name, filing date, exact passage. The Knowledge Assistant uses Vector Search over chunked filings, not free-form generation. Compliance teams can audit every inference. |
| **"How long does deployment take?"** | The app deploys via Databricks Asset Bundles (`databricks bundle deploy`). The data pipeline, Genie space, and Agent Bricks components are provisioned separately but follow standard Databricks workspace workflows. |

---

## Navigation Reference

| Screen | What It Shows | Key Demo Moment |
|---|---|---|
| **Portfolio Intelligence** | AUM / performance / drift KPIs, asset allocation donut, performance chart, top holdings, active alerts | The advisor's morning at a glance; structured + unstructured alerts side by side |
| **Drift Analysis** | IPS drift at advisor → client → account granularity; dollar rebalance-to-band and rebalance-to-target | Compliance monitoring at scale; heatmap by asset class × risk profile |
| **Document Intelligence** | Per-holding KPI deltas from filings, covenant health gauge, management tone analysis, source citations | The "AI read the documents" moment; grounded citations |
| **Agent Orchestration** | Three-agent cascade (Research → Portfolio Construction → Client Personalization); editable draft communications | The "not a chatbot" moment; agentic workflow vs. reactive chat |
| **Advisor Chat** | Embedded AI/BI Genie + Knowledge Assistant via Supervisor Agent; conversation history; PDF export | Natural language over governed data; model-agnostic architecture |
| **Tech Stack** | Deep-links to Lakeflow Jobs, Agent Bricks, MLflow Traces, Genie Space, Unity Catalog Lineage | Technical credibility; everything is real workspace assets |