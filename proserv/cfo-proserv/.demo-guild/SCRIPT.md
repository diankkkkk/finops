# CFO Operations Platform Demo Script

## Overview

This is a **~5-minute walkthrough** for a Solutions Architect to present the CFO Operations Platform demo to a professional-services CFO or finance leader. The demo showcases how Databricks unifies operational and analytical financial data into a single AI-powered control center, replacing fragmented spreadsheets and manual reporting with real-time insights and natural-language exploration.

---

## Pre-Demo Setup

1. **Open the deployed Databricks App** in your browser (the URL printed at the end of `./deploy.sh`).
2. **Verify the landing page loads** with three persona tiles (Finance Director, Senior Partner, Talent Leader) and the Executive Summary section showing Key Insights and Action Areas.
3. **Have the AI/BI dashboards ready** in separate tabs (Finance Dashboard and Admin Dashboard) — you'll reference them during the walkthrough but won't need to click through every tile.
4. **Confirm the Genie space is accessible** (you won't demo it directly, but the chat UI queries it behind the scenes).

---

## Demo Flow

### 1. **Opening: The CFO's Pain** (30 seconds)

**What to show:** The landing page with the persona selector and Executive Summary.

**What to say:**

> "Imagine you're the CFO of a global professional-services firm — 25,000 employees, 2,500 partners, $20B in annual revenue. Your financial data lives in SAP, Workday, Salesforce, and Concur. Every month-end close is a scramble: your team exports CSVs, reconciles them in Excel, and emails static PDFs to leadership. By the time the reports land, the numbers are already stale. You can't drill into *why* DSO spiked in EMEA or *which* practice is burning bench cost — you just see the aggregate and hope someone remembers to follow up.
>
> This demo shows how Databricks replaces that fragmented workflow with a unified, AI-powered control center. All your operational and analytical data — timecards, expenses, receivables, P&L — flows into a single lakehouse. AI/BI dashboards give you live KPIs, and a natural-language chat interface lets you ask follow-up questions without waiting for IT to build a new report."

**Value to emphasize:** Databricks eliminates the manual reconciliation tax and gives finance leaders **real-time visibility** into the business, not month-old snapshots.

---

### 2. **Persona-Driven Insights** (1 minute)

**What to show:** Click through the three persona tiles (Finance Director, Senior Partner, Talent Leader) and watch the Key Insights and Action Areas update.

**What to say:**

> "The platform is role-aware. Each persona sees insights tailored to their responsibilities. Let's start with the **Finance Director** — Sarah's view.
>
> [Click the Finance Director tile.]
>
> Her Key Insights surface the metrics she cares about: Days Sales Outstanding is 34.2 days, trending down 0.7 days month-over-month — that's good. Invoice receivables are $2.1B, up 2.3% — she needs to watch that. The system isn't just showing numbers; it's interpreting them. 'DSO improved by 2% — collections accelerated in EMEA' — that's a narrative, not a raw metric.
>
> Below, the Action Areas highlight what needs attention: 'Accelerate Collections in Asia Pacific' — DSO there is 38 days, above the firmwide average. Each tile is clickable; we'll come back to that in a moment.
>
> [Click the Senior Partner tile.]
>
> Now we're in Priya's view — the Senior Partner responsible for firmwide P&L. Her insights focus on revenue, margins, and partner productivity. 'Accrued revenue is $20.1B annualized, 0.81% above forecast' — she's on track. 'Project gross margins expanded 7.75 percentage points quarter-over-quarter' — that's a win. The Action Areas call out 'Stabilize Expense Growth' — expenses are 9% over budget, concentrated in a few offices.
>
> [Click the Talent Leader tile.]
>
> Michael's view is all about people: utilization rates, bench cost, low-utilization headcount. 'Firmwide utilization is 66.5%, down 0.3pp month-over-month' — not alarming, but worth monitoring. 'Bench cost is $3.84M, up 132.7% month-over-month' — that's a red flag. The Action Areas suggest 'Redeploy Underutilized Talent' — 1,473 employees are below 50% utilization."

**Value to emphasize:** The platform **adapts to the user**. A finance director doesn't see HR metrics, and a talent leader doesn't see receivables aging. Each persona gets a curated view of what matters to them, powered by the same unified data layer.

---

### 3. **AI-Powered Drill-Down** (1.5 minutes)

**What to show:** Click an Action Area tile (e.g., "Accelerate Collections in Asia Pacific") to open the chat modal with a pre-generated root-cause analysis.

**What to say:**

> "Let's drill into one of these Action Areas. [Click 'Accelerate Collections in Asia Pacific.']
>
> The system opens a chat modal with a **pre-computed root-cause analysis**. This isn't a canned template — it's a Claude-powered agent that queried the Genie space overnight, pulled the relevant data, and synthesized a narrative. Here's what it found:
>
> [Read a few highlights from the response, e.g., 'Sydney's DSO is 42.1 days, 8 days above firmwide... driven by three clients with $47M in overdue invoices...']
>
> Notice the structure: it starts with the headline finding, shows a table of the top contributors, and ends with a recommended action. The table is real data from the lakehouse — not a screenshot, not a static export. If the underlying data changes, this analysis updates on the next refresh.
>
> Now, let's ask a follow-up question. [Type in the chat: 'Which clients in Sydney have the highest overdue balances?']
>
> [Wait for the response.]
>
> The agent goes back to the Genie space, runs a new query, and returns a ranked list. This is the power of **natural-language exploration** — you don't need to know SQL, you don't need to wait for a BI team to build a report. You just ask."

**Value to emphasize:** The chat interface is **grounded in real data**. Every number in the response comes from a SQL query against the lakehouse. The agent refuses to fabricate — if the data isn't there, it says so. This eliminates the "hallucination" risk that makes CFOs nervous about AI.

---

### 4. **Live Dashboards** (1 minute)

**What to show:** Switch to the Finance Dashboard tab (or click the "Finance Deep-Dive" nav link if you're demoing in the app).

**What to say:**

> "The chat interface is great for ad-hoc questions, but sometimes you want a structured view. That's where the **AI/BI dashboards** come in. This is the Finance Dashboard — it's a Lakeview dashboard embedded in the app.
>
> [Point to a few tiles: Enterprise Revenues, Days Sales Outstanding, Invoice Receivables.]
>
> These tiles update in real time as new data flows into the lakehouse. The DSO tile shows 34.2 days — the same number we saw in the Executive Summary. That's not a coincidence; both surfaces query the same gold tables. There's no reconciliation gap.
>
> The dashboard also supports **filter-down**. [Click a region filter, e.g., 'EMEA'.] Now every tile re-computes for EMEA only. You can slice by region, office, practice area, industry, or client — whatever dimension you need.
>
> [Switch to the Admin Dashboard tab.]
>
> The Admin Dashboard is Priya's view: accrued revenues, partner headcount, revenue per partner, expenses. Same real-time data, same filter-down capability. If she wants to see Technology practice performance in the Americas, she just sets the filters and the entire dashboard updates."

**Value to emphasize:** The dashboards are **interactive and composable**. You're not locked into a pre-built report; you can explore the data from any angle. And because it's all powered by the lakehouse, there's no ETL lag — the dashboards reflect the latest data as soon as it lands.

---

### 5. **AI Cost & Governance** (1 minute)

**What to show:** Click the "AI Cost & Governance" tab in the app.

**What to say:**

> "One more capability: **AI cost attribution**. Professional-services firms are embedding AI into client deliverables — think GenAI-powered research, document generation, code assistants. But most firms can't answer the question: *How much are we spending on AI, and which clients should we bill for it?*
>
> This tab solves that. [Point to the top-level metrics: Total AI Spend, Recoverable vs. Absorbed, Top Clients by AI Cost.]
>
> The platform ingests usage logs from the AI Gateway and billing tables, then attributes every API call to a client, engagement, practice, and cost center. You can see that Client A consumed $47K in AI costs last month — $32K recoverable (billed back), $15K absorbed (internal tooling). The breakdown shows which models they used, which engagements drove the spend, and whether the cost was passed through or eaten by the firm.
>
> [Scroll to the 'AI Cost by Practice' section.]
>
> You can also see which practices are the heaviest AI users. Technology practice spent $180K last month, mostly on code-generation models. Strategy & Consulting spent $95K, mostly on research and document synthesis. This visibility lets you set budgets, negotiate client contracts, and decide where to invest in AI tooling."

**Value to emphasize:** AI cost attribution is a **net-new capability** that most firms don't have. Databricks makes it possible because the AI Gateway logs every request, and the lakehouse unifies those logs with your financial data. You're not guessing which clients drove your OpenAI bill — you know, down to the engagement and task.

---

### 6. **Closing: The Databricks Value** (30 seconds)

**What to say:**

> "So, what did we just see? A unified control center that replaces fragmented spreadsheets and static PDFs with real-time insights and natural-language exploration. The platform is built on three Databricks products:
>
> 1. **Lakehouse** — all your operational and analytical data in one place, no ETL tax.
> 2. **AI/BI Dashboards** — interactive, filter-down KPIs that update in real time.
> 3. **Genie** — a natural-language interface to your data, powered by Claude and grounded in SQL.
>
> The result: your finance team spends less time reconciling spreadsheets and more time driving the business. Your CFO gets answers in seconds, not days. And your AI costs are visible and attributable, so you can bill clients accurately and manage your own spend.
>
> This isn't a vision — it's running today. The demo you just saw is a Databricks App deployed in your workspace, querying real Unity Catalog tables, with no custom infrastructure. If you want to stand this up in your environment, we can walk through the deployment guide after this call."

**Value to emphasize:** This is a **production-ready solution**, not a prototype. The bundle deploys in ~5 minutes, the data pipeline runs on a schedule, and the app scales to thousands of users. Databricks handles the infrastructure — you just bring your data.

---

## Key Talking Points (Memorize These)

- **Unified data layer:** All your financial data — SAP, Workday, Salesforce, Concur — flows into a single lakehouse. No more reconciling CSVs.
- **Real-time insights:** Dashboards and chat responses reflect the latest data, not month-old snapshots.
- **Natural-language exploration:** Ask follow-up questions in plain English. The agent queries the lakehouse and returns grounded answers.
- **Role-aware:** Each persona sees insights tailored to their responsibilities. No clutter, no irrelevant metrics.
- **AI cost attribution:** Track GenAI spend by client, engagement, practice, and cost center. Bill accurately, manage budgets.
- **Production-ready:** This isn't a demo-ware mockup. It's a Databricks App you can deploy in your workspace today.

---

## Common Objections & Responses

**"Our data is too messy for this to work."**
> "The bundle includes a customer-mapping notebook that profiles your schema and maps it to the demo's structure. It handles different column names, missing fields, and multi-catalog sources. You don't need perfect data — you just need the core entities: employees, timecards, expenses, invoices, projects."

**"We already have Power BI / Tableau. Why do we need this?"**
> "Those tools are great for static dashboards, but they don't give you natural-language exploration or real-time drill-down. This platform combines dashboards with a chat interface, so your CFO can ask 'Why did DSO spike in EMEA?' and get an answer in 30 seconds — no BI team required."

**"How do we trust the AI's answers?"**
> "Every response is grounded in SQL queries against your lakehouse. The agent shows you the data it used — tables, row counts, query logic. If the data isn't there, it says so. It never fabricates. You can audit every answer."

**"What about data security?"**
> "The app runs in your Databricks workspace, governed by Unity Catalog. Row-level security, column masking, and audit logs all apply. The AI Gateway logs every request, so you have full visibility into who asked what and which data they accessed."

---

## Post-Demo Next Steps

1. **Share the enablement assets:** Pitch deck, demo script, and recorded walkthrough (links in `enablement/README.md`).
2. **Offer a deployment walkthrough:** "Let's schedule 30 minutes to deploy this in your workspace. I'll walk you through the customer-mapping step so it points at your real data."
3. **Highlight the AI cost tab:** "If you're embedding GenAI in client deliverables, this is the only platform that gives you end-to-end cost attribution. Let's talk about how you'd integrate your AI Gateway logs."

---

## Tips for a Smooth Demo

- **Practice the persona-switching flow** so you can narrate it without fumbling. The transitions should feel natural.
- **Pre-load the chat modal** with a good Action Area (e.g., "Accelerate Collections in Asia Pacific") so the root-cause analysis is already visible when you click.
- **Have a backup question ready** in case the live chat query times out. Example: "Which offices have the highest DSO?" or "Show me bench cost by practice area."
- **Don't over-explain the tech.** The CFO doesn't care about Spark or Delta Lake — they care about faster closes and better visibility. Lead with the business value, then mention the platform if they ask.

---

**End of Script.** This walkthrough is designed to fit in a 5-minute slot during a broader Databricks pitch or as a standalone demo for a finance leader. Adjust the pacing based on your audience — if they're technical, you can go deeper on the Genie agent or the data pipeline; if they're business-focused, stay on the insights and outcomes.