# Credit Trader Platform — Business Value

## Executive Summary

The Credit Trader Platform is a **Databricks Apps** demo that puts an AI-powered RFQ (Request for Quote) intelligence agent directly in the hands of a credit trading desk. It demonstrates how Databricks can serve as the unified platform for low-latency transactional data, generative AI, and a production-grade financial application — all within a single, governed environment. The demo is purpose-built for the **banking and capital markets** sub-industry, targeting fixed-income and credit desks that trade investment-grade (IG) and high-yield (HY) corporate bonds and credit default swaps (CDS).

---

## The Customer Pain

Credit trading desks operate in a high-velocity, data-dense environment where milliseconds and basis points matter. Yet the intelligence layer supporting traders, desk heads, and sales coverage is often fragmented:

- **RFQ data lives in siloed systems.** Win/loss analytics, spread history, client activity, and dealer competition are spread across execution venues (Tradeweb, MarketAxess, Bloomberg, voice) and internal databases with no unified view.
- **Insight generation is manual and slow.** Morning briefings are assembled by hand; traders must context-switch between blotters, spreadsheets, and chat to understand their book, their clients, and their competitive position.
- **AI is disconnected from live data.** Generative AI tools available to desks today cannot query the desk's own RFQ history in real time, so answers are generic rather than grounded in actual flow.
- **Persona-specific context is absent.** A head of credit, a credit trader, and a credit sales person need fundamentally different views of the same underlying data — most tools serve one or none of these roles well.
- **Operational overhead is high.** Deploying and maintaining a custom trading intelligence application typically requires separate infrastructure for the database, the application server, the AI layer, and the frontend — each with its own auth, scaling, and lifecycle management.

---

## Target Personas and Audience

The demo is designed to resonate with three distinct roles on a credit desk, each of which can be selected interactively within the application:

| Persona | Role | Primary Concern |
|---|---|---|
| **Head of Credit** | Desk-wide P&L and strategy | Win rates, trader performance, axe inventory, HY vs. IG flow balance |
| **Credit Trader** | Individual book management | Net position, narrow losses, spread execution quality, pending RFQs |
| **Credit Sales** | Client coverage | Quiet Tier 1 accounts, client RFQ patterns, follow-up opportunities |

The **economic buyer** for this solution is typically a Head of Fixed Income Technology, Chief Data Officer, or Head of Electronic Trading at a Tier 1 or Tier 2 bank. The **champion** is often a quantitative developer or desk strategist who has already built point solutions and recognizes the cost of maintaining them outside a unified platform.

---

## The Demo Narrative

The application opens as a **terminal-style trading dashboard** — dark-themed, data-dense, and immediately familiar to anyone who has worked on a credit desk. The persona selector in the header lets the presenter switch roles in real time, showing how the same underlying data surfaces differently for each audience.

### Morning Briefing with Cited Sources

The right rail of the dashboard displays an **AI-generated morning briefing** tailored to the active persona. For the Head of Credit, the briefing might read: *"IG flow steady, HY win-rate slipping in Energy — recommend tightening axes 3–5 bps on Canadian Energy 5Y."* Each claim in the briefing is backed by inline citation chips (e.g., `[1]`, `[2]`) that, when clicked, scroll to the sourcing panel and highlight the specific RFQ or trade that grounded the assertion. This demonstrates **grounded, traceable AI** — not hallucination, but inference from the desk's own data.

### Live RFQ Grid with Contextual Intelligence

The main panel shows a live RFQ blotter — security name, side, notional, quoted spread, vs-market spread, rating bucket, sector, venue, status, and P&L — all queryable and filterable. Clicking any row opens a **detail drawer** showing the full quote, counterparty information, execution fills, and an **agent reasoning trace** that exposes the step-by-step tool calls the AI made to produce its analysis (fetch metrics → SQL on RFQ history → SQL on trades → LLM synthesis). This trace panel is a direct demonstration of **AI observability** on Databricks.

### Persona-Scoped KPI Tiles with Drill-Down

Six KPI tiles at the top of the main panel — Win Rate, Total P&L, Avg Spread, Total Volume, Active RFQs, Hit Ratio — update when the persona changes. Each tile is clickable and opens a **drill-down drawer** with a 30-day trend line and breakdowns by sector, venue, and rating bucket. This shows how a single data model can power both summary and exploratory analytics without a separate BI tool.

### Intelligent Alerts

A dedicated **Active Alerts panel** surfaces actionable, persona-specific signals:
- *Head of Credit*: pending large tickets, Tier 1 losses, underperforming traders, quotes wide of market
- *Credit Trader*: narrow losses (missed by ≤1.5 bps), concentration risk, vs-market outliers
- *Credit Sales*: Tier 1 accounts gone quiet, passed RFQs worth following up

Each alert is expandable to show the full context — bond, notional, spread, suggested action — grounding the AI recommendation in specific data rows.

### Charts Tailored by Role

The charts section adapts to the active persona:
- **Head of Credit**: Top Traders by Daily P&L (stacked by venue) + Top Axes by Inventory Sold (with a "Show Me" drawer for tightening recommendations)
- **Credit Trader**: Top Dealers by Daily P&L + Net Position by Axe (with a "Show Me" drawer for hedge suggestions)
- **Credit Sales**: Time-to-Close trend + Spread vs. Market scatter

Clicking a venue legend chip opens a **venue KPI popover** with hit ratio, win rate, average spread, P&L, top dealer, and top sector for that venue — a micro-analytics experience embedded directly in the chart.

### Conversational AI Chat

The AI Insights panel includes a **chat interface** backed by the Databricks Foundation Model API. The chat is grounded in both the morning briefing and a live desk snapshot (RFQ counts, win/loss by sector, top clients by notional) injected as system context. Suggested prompts are persona-aware. The model selector in the panel header allows switching between available foundation models, illustrating Databricks' model-agnostic approach.

---

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Databricks Apps** | Hosts the full-stack application (FastAPI backend + React frontend) as a managed, serverless web application with built-in OAuth and service principal auth |
| **Lakebase (Managed PostgreSQL)** | Provides the low-latency transactional database for RFQ, trade, client, dealer, and briefing data; connection pooling with auto-refreshing OAuth tokens ensures sub-second query response |
| **Foundation Model API** | Powers the morning briefing generation and the conversational chat assistant; the demo references a Claude Sonnet model as an illustrative example of a pre-provisioned shared endpoint |
| **Databricks Asset Bundles (DABs)** | Manages the full infrastructure-as-code lifecycle: app registration, seed data job, environment variables, and resource bindings — all declarative and version-controlled |
| **Databricks SDK** | Handles dual-mode authentication (CLI profile for local dev, service principal for Apps runtime) and Lakebase credential generation |
| **Unity Catalog** | An alternative data path (Delta tables) is scaffolded for environments where Lakebase is not yet available, demonstrating UC as the governance layer for financial data |

---

## Concrete Business Outcomes

1. **Faster morning preparation.** AI-generated, cited briefings replace 30–60 minutes of manual data assembly with an instant, grounded summary at desk open.

2. **Higher win rates through real-time pricing intelligence.** The vs-market spread column, narrow-loss alerts, and axe tightening recommendations give traders actionable signals to reprice before losing the next RFQ.

3. **Reduced client attrition.** The "quiet Tier 1" alert and client activity patterns give sales coverage a systematic way to identify and act on at-risk relationships before they go dark.

4. **Improved desk-head oversight.** Trader-level P&L breakdowns, hit rate trends, and underperformance alerts give the head of credit a real-time view of desk health without requiring manual reporting.

5. **Lower total cost of ownership.** A single Databricks workspace hosts the database, the application, the AI layer, and the data pipeline — eliminating the operational overhead of stitching together separate vendors for each.

6. **Auditability and trust.** Citation chips and agent trace panels make AI recommendations explainable and auditable — a prerequisite for adoption in regulated financial environments.

---

## Where This Fits in the Sub-Industry

This demo addresses the **electronic market-making and RFQ workflow** segment of capital markets technology — a space where banks are actively investing to improve hit rates, reduce manual effort, and extract more value from their execution data. It is directly relevant to:

- **Fixed Income Electronic Trading** modernization programs at Tier 1 and Tier 2 banks
- **FICC (Fixed Income, Currencies, and Commodities)** desk technology initiatives
- **AI/ML in trading** proof-of-concept evaluations where the question is not "can AI help?" but "can we trust it and deploy it safely?"
- **Data platform consolidation** efforts where banks are evaluating whether a single lakehouse platform can replace a patchwork of specialized databases, BI tools, and AI services

The demo is intentionally modeled after the workflow of a Canadian bank's credit desk (with a realistic mix of Canadian and US issuers, Canadian pension and insurance clients, and Canadian dealer names as illustrative examples), making it particularly resonant for RBC, TD, BMO, Scotiabank, CIBC, and similar institutions — while remaining general enough to adapt to any credit trading context.

---

## Setup and Repeatability

The demo is fully reproducible from zero with two commands (`make setup` / `make teardown`), using idempotent scripts that create or destroy the Lakebase project, deploy the application bundle, attach resources, and seed approximately 4,000 synthetic RFQs. There are no manual pre-steps and no shared state between demo runs. This makes it suitable for repeated field use, customer workshops, and conference demonstrations.