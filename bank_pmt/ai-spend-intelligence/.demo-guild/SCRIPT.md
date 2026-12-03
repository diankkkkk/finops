# AI Spend Intelligence — Demo Script

## Overview

**AI Spend Intelligence** is a Databricks App that turns raw AI/LLM consumption data into a CFO-grade spend cockpit for financial services. It demonstrates how Databricks unifies governed data, AI-powered analytics, and natural-language querying into a single, production-ready application — deployed on the Databricks platform end-to-end.

**Primary persona:** Chief AI Officer / Head of AI Platform (drill-down, scenario planning, provider governance), with a persona switcher to reframe the same data for the CFO, Head of AI FinOps, or a Line-of-Business leader.

**Core Databricks products on show:**
- **Unity Catalog** — governed medallion tables as the single source of truth for AI spend
- **Databricks Apps** — the full-stack application runtime (Flask + React, serverless)
- **Genie / AI-BI** — natural-language querying over the governed data model, embedded and linked
- **AI Gateway / Model Serving** — live provider/surface telemetry overlay; Claude-drafted action emails
- **Databricks Asset Bundles** — one-command deploy of the app, schema, and setup jobs
- **SQL Warehouses (Serverless)** — Statement Execution API powering every dashboard query

---

## Demo Script (~5 Minutes)

### Opening Hook — Set the Scene (30 seconds)

> *"Every bank in this room is now running AI at scale — but ask the CFO how much they're spending on it, which providers, which lines of business, and whether it's inside budget, and you'll get a spreadsheet and a shrug. AI spend has become a real opex line, and it has no owner. That's the problem this demo solves."*

**What to show:** The live app, fully loaded. Point to the sticky top bar — the Databricks logo, the tagline *"Optimize AI investment. Maximize business value."*, and the persona selector in the top-right corner.

**Value to land:** Databricks isn't just a data platform — it's the place where governed data, AI inference, and business intelligence converge into a production application a CFO can actually use.

---

### Step 1 — The Executive Summary: AI as a Real Opex Line (60 seconds)

> *"The first thing a CFO or Chief AI Officer needs is a single number they can defend in a board meeting. Here it is."*

**What to show:**
1. The **KPI tile row** at the top — point to: total AI spend vs. budget, AI as % of opex, AI as % of revenue, frontier vs. open-weight split, governance coverage, and budgets at risk.
2. Highlight the **"AI Spend vs. Workforce Cost"** tile — the seventh KPI. Say:

> *"This is the one that gets the CFO's attention. As token spend goes up, headcount is running below plan. That's not a coincidence — it's the substitution effect. We can now quantify it."*

3. Click one of the **Key Insight cards** — watch it open the Genie drawer pre-seeded with that question.

**Value to land:** Unity Catalog is the governed spine. Every number here traces back to a named table, a named LOB, a named cost centre. This is not a dashboard built on a data warehouse export — it's live, governed, and auditable.

---

### Step 2 — Persona Switcher: One Data Model, Four Audiences (30 seconds)

> *"The same data model serves four different people. Watch what happens when I switch from the Chief AI Officer view to the CFO."*

**What to show:**
1. Click the **persona dropdown** (top-right). Switch from Chief AI Officer to CFO.
2. Watch the **KPI order resequence** and the **Key Insights reframe** — the CFO sees budget variance and opex ratios first; the CAIO sees provider mix and frontier concentration first.
3. Switch to **Head of AI FinOps** — governance coverage and budgets at risk move to the top.

**Value to land:** This is a single API call, a single governed payload. The persona layer is pure presentation — no separate data pipelines, no separate dashboards. Databricks Apps + Unity Catalog make this trivially maintainable.

---

### Step 3 — Spend Controls & the "Nudge Owner" Action (60 seconds)

> *"Knowing you're over budget is table stakes. The question is: what do you do about it? Watch this."*

**What to show:**
1. Navigate to **Spend Controls** in the left sidebar.
2. Point to the **budget utilization bars** — color-coded red (over), amber (at risk), green (on track). Call out a specific entity that is over budget (illustrative example: Retail Banking at ~111% utilization).
3. Click **"Nudge owner"** on an over-budget row.
4. The **email modal** opens — a Claude-drafted internal email, generated via the workspace AI Gateway, with a tone selector (professional / friendly / urgent / concise) and an **AI Rewrite** button.
5. Click **AI Rewrite** once to show a distinctly different version.

> *"This is Claude running through the Databricks AI Gateway — the same governed endpoint the bank's own AI applications use. The email is a flag for human review, never an automatic action. The audit trail lives in Unity Catalog."*

**Value to land:** Databricks AI Gateway provides a single, governed, rate-limited, auditable entry point to frontier models. The action email pattern shows how AI augments the human workflow without replacing it.

---

### Step 4 — Genie: Natural Language Over Governed Data (60 seconds)

> *"Now let's show what happens when the CFO doesn't want to click through a dashboard — they just want to ask a question."*

**What to show:**
1. Navigate to the **Genie** section in the sidebar (or click the "AI Assistant" button at the bottom of the sidebar).
2. The Genie drawer opens. Point to the **pre-seeded question chips** — these are the anchor questions the CFO's office actually asks:
   - *"Which cost centres drive the most AI spend before reallocation?"*
   - *"Where are we spending on frontier models that open-weight could cover?"*
   - *"Which LOBs and cost centres are about to overrun their AI budget?"*
3. Click one chip. Watch the **streaming thought process**: status → tool selection → SQL generation → query result → token-by-token answer → suggested follow-up questions.
4. Point to the **SQL disclosure** — expand it to show the actual query Genie wrote against the governed tables.

> *"Genie is querying the same Unity Catalog tables that power every chart on this dashboard. There's one source of truth. The CFO's natural-language answer and the FinOps team's drill-down chart are derived from identical governed data."*

5. Ask a follow-up from the suggested questions to show **conversation continuity**.

**Value to land:** Genie + Unity Catalog = the governed AI-BI layer. No shadow data, no hallucinated numbers — every answer is grounded in a SQL query against a catalogued, lineage-tracked table.

---

### Step 5 — Live Data Overlay: System Tables as the Ground Truth (30 seconds)

> *"One more thing — the provider and surface mix you're seeing isn't just synthetic. It's grounded in live telemetry from the Databricks system tables."*

**What to show:**
1. Navigate to **Model Providers** in the sidebar.
2. Point to the **"By model provider" / "By platform surface" toggle** on the spend cockpit chart.
3. Scroll down to the **Gateway telemetry panel** — show the live request count, active endpoint count, and model roster pulled from the system tables (`system.ai_gateway` and `system.serving`).
4. Toggle to **"By platform surface"** — AI Gateway, AI Functions, Vector Search, Genie/AI-BI, Agents & MCP.

> *"The absolute dollar figures are governed synthetic data — realistic, CFO-grade numbers. But the provider mix and the surface breakdown are live, pulled from the Databricks system tables at query time. This is the hybrid architecture: governed totals, live proportions, one app."*

**Value to land:** Databricks system tables give you AI observability out of the box. No custom instrumentation — the platform already knows what models are being called, at what volume, through which surface.

---

### Closing — The Platform Story (30 seconds)

> *"What you've just seen is not a BI tool bolted onto a data warehouse. It's a Databricks App — deployed from a single Asset Bundle, backed by Unity Catalog, powered by a serverless SQL warehouse, with Genie for natural-language querying and the AI Gateway for action generation. The CFO gets a governed cockpit. The Chief AI Officer gets provider and surface visibility. The FinOps lead gets budget controls and chargeback. And the whole thing is deployed, versioned, and torn down with one command.*

> *That's the Databricks platform story for financial services AI governance."*

**What to show (optional, if time allows):**
- The **Reallocation section** — show how cost-centre AI spend is pushed out to revenue-earning lines of business using the same chargeback drivers Finance already uses (claim volume, transaction volume, headcount).
- The **Workforce Leverage section** — the AI spend vs. headcount trend: token spend up, FTE below plan, people cost avoided.

---

## Key Talking Points by Audience

| Persona | Lead with |
|---|---|
| **CFO** | AI as % of opex/revenue KPIs; budget vs. actual; reallocation to LOBs; workforce leverage |
| **Chief AI Officer** | Provider mix (frontier vs. open-weight); surface breakdown; concentration risk; Genie for ad-hoc analysis |
| **Head of AI FinOps** | Governance coverage (68%); budgets at risk; spend controls; "Nudge owner" action emails |
| **LOB Leader** | This unit's direct + allocated AI spend; run-the-bank vs. change-the-bank value lens; ROI |

---

## Objection Handling

**"The numbers look synthetic."**
> Correct — the absolute dollar figures are governed synthetic data seeded into Unity Catalog, calibrated to be realistic for a mid-size financial services group. The provider mix and surface breakdown are live from the Databricks system tables. In a customer deployment, the synthetic seed is replaced by the customer's actual AI Gateway spend data — the schema, the app, and the Genie space are identical.

**"We already have a BI tool for this."**
> This isn't a BI report. It's a governed application with persona-aware reframing, client-side filter recompute, streaming AI answers, and AI-generated action emails — all deployed from a single Asset Bundle and backed by Unity Catalog lineage. A BI tool can show you the number; this shows you the number and helps you act on it.

**"How does this connect to Genie One / Databricks One?"**
> The Genie space that powers the in-app assistant is the same space you'd wire into Databricks One for the executive consumption layer. The app is the CAIO/FinOps surface for drill-down and scenario planning; Databricks One is the executive surface for natural-language dossiers and scheduled readouts. One data model, two consumption layers — that's the roadmap direction documented in the review feedback for this demo.