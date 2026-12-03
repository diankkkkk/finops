# Credit Trader Platform — Demo Script

## Overview

This document is a ~5-minute SA talk track for the **Credit Trader Platform** demo. The application is a **Databricks App** that surfaces an AI-powered RFQ (Request for Quote) intelligence agent for a credit trading desk covering investment-grade and high-yield corporate bonds plus CDS. It is designed to show how Databricks unifies low-latency operational data, generative AI, and a production-grade application runtime in a single platform.

---

## Architecture at a Glance

| Layer | Databricks Product | Role |
|---|---|---|
| Application runtime | **Databricks Apps** | Hosts the full-stack web app (FastAPI backend + React frontend) with built-in auth and service-principal identity |
| Operational database | **Lakebase (managed PostgreSQL)** | Sub-10 ms query latency for live RFQ, trade, and client data; auto-scaling compute units |
| AI / LLM | **Foundation Model API** (Claude Sonnet) | Morning briefings, inline citations, and interactive desk Q&A |
| Deployment & lifecycle | **Databricks Asset Bundles (DABs)** | One-command idempotent setup and teardown of the entire demo environment |
| Data seeding | **Databricks Jobs (Serverless Notebook)** | Generates and loads ~4,000 synthetic credit RFQs, trades, clients, dealers, and securities |

---

## Demo Script — ~5-Minute Walkthrough

### Step 1 — Set the Scene (30 seconds)

**What to say:**

> "Credit trading desks live and die by speed and information quality. A trader handling hundreds of RFQs a day needs to know instantly: what's my win rate, where am I losing, which clients are going quiet, and what should I be pricing differently? Today I'll show you how Databricks brings all of that together in a single, AI-powered application — built entirely on the platform, deployed in minutes."

**Value to emphasize:** The pain is fragmented tooling — Bloomberg for prices, spreadsheets for P&L, email for client intel. This demo shows a unified, real-time alternative.

---

### Step 2 — Open the App and Show the Persona Switcher (45 seconds)

**What to show:** The application header with the persona toggle (Head of Credit / Credit Trader / Credit Sales).

**What to say:**

> "The app is running as a **Databricks App** — that means it inherits workspace authentication automatically. No separate identity management, no API key rotation. The app is scoped to the user's role. Let me start as the **Head of Credit** — a desk-wide view."

> "Notice the KPI tiles at the top: win rate, total P&L, average spread, volume, active RFQs, hit ratio — all computed live from **Lakebase**, our managed PostgreSQL service. Lakebase gives us the sub-10-millisecond query latency you need for an operational trading application, while staying fully inside the Databricks platform. Click any tile and you get a 30-day trend, plus breakdowns by sector, venue, and rating bucket."

**Value to emphasize:** Lakebase closes the gap between the analytical lakehouse and the operational database — one platform, one governance model, no data copies.

*[Click a KPI tile to open the drill-down drawer. Point out the 30-day trend line and the sector/venue/rating breakdowns.]*

---

### Step 3 — Walk the RFQ Grid and Detail Drawer (60 seconds)

**What to show:** The RFQ grid in the main panel; click one row to open the detail drawer.

**What to say:**

> "Below the tiles is the live RFQ blotter — roughly 4,000 synthetic credit RFQs across IG and HY corporates and CDS, spanning multiple venues: Tradeweb, MarketAxess, Bloomberg, and voice. Each row shows the quoted spread, a **vs-market** column that compares this quote to the desk's own average for comparable credits, and a P&L estimate."

> "Click any row and you get the full trade detail: counterparty, fills, execution spread, realized P&L. And at the bottom of the drawer — the **agent reasoning trace**. This is the chain of tool calls the AI made to produce the briefing: it queried the RFQ table, joined to trades, computed slippage, then called the Foundation Model to synthesize the narrative. In production you'd wire this to MLflow Tracing for full observability."

**Value to emphasize:** Transparency of AI reasoning is critical in regulated environments. The trace panel shows exactly what data the model saw — auditable, explainable.

---

### Step 4 — AI Insights Panel: Briefing and Chat (90 seconds)

**What to show:** The right-hand AI Insights panel — the morning briefing section, then the chat input.

**What to say:**

> "On the right rail is the **AI Insights panel**, powered by the **Foundation Model API** — in this case Claude Sonnet, accessed through a shared workspace serving endpoint. No separate API keys, no external calls leaving the security perimeter."

> "The morning briefing is pre-generated and persona-aware. As Head of Credit I see a desk-wide summary: IG flow is steady, HY win rates are slipping in Energy, and there's a recommendation to tighten axes 3–5 bps on Canadian Energy 5-year paper. Notice the numbered citation chips in the briefing text — click one and it scrolls to the source RFQ or trade that grounded that claim. This is **retrieval-augmented generation with inline citations**, built directly on top of Lakebase data."

*[Click a citation chip to demonstrate the scroll-and-highlight behavior.]*

> "Now let me switch to **Credit Trader** persona."

*[Switch persona.]*

> "The briefing changes — now it's scoped to this trader's book. PIMCO has been active in CAD Financials overnight, we won two, lost one to a tighter competitor. The AI is suggesting we revisit our axe on a specific bond."

> "And the chat is live. Let me ask something data-grounded."

*[Type a question such as: "What's my hit ratio this week and where am I losing?"]*

> "The assistant has access to a real-time desk snapshot — RFQ counts, win/loss breakdown, top clients by notional, venue performance — all pulled from Lakebase at query time. The answer is grounded in actual data, not hallucinated."

**Value to emphasize:** The Foundation Model API makes it trivial to embed enterprise-grade LLMs in any application. The model never leaves the workspace; data governance and access controls apply end-to-end.

---

### Step 5 — Active Alerts and Charts (45 seconds)

**What to show:** The Alerts panel (top of right rail); the two chart panels in the main area.

**What to say:**

> "Above the briefing is the **Active Alerts** panel. These are rule-based signals computed live from Lakebase: a large pending RFQ that needs a response, a Tier 1 client that's gone quiet for 14 days, an RFQ that's 5 bps wide of market. Each alert is expandable — click it and you see the full context: notional, counterparty, suggested action."

> "The chart panels are also persona-aware. As Head of Credit I see top traders by daily P&L broken out by venue, and top axes by inventory sold — with a 'Show me' button that opens a drawer of AI-generated axe-tightening recommendations. Switch to Credit Trader and the left chart becomes dealer P&L for my book, and the right chart becomes my net position by axe — long/short exposure with suggested hedge actions."

**Value to emphasize:** Persona-scoped views mean one application serves multiple roles without separate deployments. All data access is controlled at the query layer.

---

### Step 6 — Close: Platform Story (30 seconds)

**What to say:**

> "Everything you've seen — the app, the database, the AI — is deployed with a single command using **Databricks Asset Bundles**. Setup creates the Lakebase project, deploys the app, attaches the database resource, seeds the data, and grants the app's service principal the right permissions. Teardown removes everything cleanly. No orphaned resources, no manual steps."

> "This is the Databricks platform story for financial services: **Lakebase** for operational data at trading latency, **Foundation Model API** for governed AI, and **Databricks Apps** for production application hosting — all under one security perimeter, one governance model, and one deployment framework."

**Value to emphasize:** Time-to-production. A demo that would take weeks to wire together across separate vendors is a single `make setup` on Databricks.

---

## Key Talking Points Summary

| Capability | Product | Proof Point in Demo |
|---|---|---|
| Low-latency operational queries | Lakebase (managed PostgreSQL) | Live KPI tiles, RFQ grid, alert signals — all sub-second |
| Governed generative AI | Foundation Model API | Persona-aware briefings with inline citations; live desk Q&A |
| Production app hosting | Databricks Apps | Full-stack app with workspace SSO, no external infra |
| Automated deployment | Databricks Asset Bundles | One-command idempotent setup and teardown |
| AI transparency | Agent trace panel | Step-by-step reasoning chain visible in the UI |
| Role-based data scoping | Persona filter + query layer | Head of Credit vs. Trader vs. Sales see different data cuts |

---

## Demo Tips

- **If Lakebase latency is a question:** Point out the connection pool and OAuth token auto-refresh — the app maintains a warm pool against the Lakebase endpoint; cold-start latency is a one-time cost at app startup.
- **If the Foundation Model API is a question:** The serving endpoint is a shared workspace resource — referenced, not created per-demo. It supports multiple models; the UI model selector (Claude / OpenAI / Genie) routes to different endpoints, all within the workspace.
- **If the data is a question:** All data is synthetic — ~4,000 RFQs, 250 securities, 40 clients, 18 dealers — generated deterministically and seeded via a serverless notebook job. The schema mirrors a real credit desk's operational tables.
- **If setup time is a question:** The idempotent setup script handles Lakebase provisioning, bundle deployment, resource attachment, and data seeding end-to-end. A clean environment is ready in under 10 minutes.