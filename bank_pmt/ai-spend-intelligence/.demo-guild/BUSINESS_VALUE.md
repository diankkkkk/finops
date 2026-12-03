# AI Spend Intelligence — Business Value Reference

## Executive Summary

AI Spend Intelligence is a **CFO-grade AI cost governance cockpit** built as a **Databricks App**, purpose-built for financial services institutions that are crossing the threshold where AI/LLM expenditure has become a material operating expense line. The demo shows how Databricks unifies governed data, natural-language analytics, and generative AI actions into a single, production-deployable surface — and how that surface can serve multiple executive personas from one shared data model.

---

## The Customer Pain

### AI spend has outgrown the spreadsheet

Banks and insurers are deploying AI at scale across fraud detection, claims triage, AML screening, research copilots, and engineering automation. The result is a new and fast-growing opex category that:

- **Has no natural home in the chart of accounts.** It sits inside Technology, or is scattered across cost centres, invisible to the CFO until the quarter-end reconciliation.
- **Crosses organisational boundaries.** A shared AI platform serves Retail Banking, Payments, Claims, and Operations simultaneously. Without a chargeback mechanism, every LOB P&L understates its true AI cost.
- **Carries provider concentration risk.** A single frontier-model provider may handle 80–90% of a mission-critical initiative's inference traffic. That dependency is invisible until a provider outage or pricing change forces a scramble.
- **Grows faster than any other opex category.** In the demo narrative, AI Platform spend grows at roughly 5× the rate of total opex — making it the fastest-moving line the CFO has to manage.
- **Lacks the governance infrastructure of traditional IT spend.** Budgets exist at the group level but not at the LOB or cost-centre level; attribution is inconsistent; and there is no systematic link between AI spend and the workforce cost it is displacing.

### The gap the demo closes

Finance teams today answer "how much are we spending on AI?" with a combination of cloud billing exports, manual tagging, and tribal knowledge. They cannot answer "which line of business owns it, which provider carries the risk, whether it is inside plan, and what it is buying us" — at least not without days of work. AI Spend Intelligence answers all four questions in a single governed cockpit, updated continuously from Unity Catalog.

---

## Target Personas and Audience

The demo is explicitly multi-persona. The application ships with four pre-configured persona lenses, each reframing the same underlying data model:

| Persona | Primary concern | Key sections |
|---|---|---|
| **CFO / Office of the CFO** | AI as a % of opex and revenue; budget vs. actual; reallocation; forecast | Executive Summary, AI as % of Opex, Spend Controls, Reallocation, Forecast |
| **Chief AI Officer / Head of AI Platform** | Provider mix; model roster; surface usage; frontier vs. open-weight; concentration | Model Providers, Provider Risk, Gateway Telemetry |
| **Head of AI FinOps & Governance** | Budgets at risk; governance coverage; attribution quality; chargeback accuracy | Spend Controls, Reallocation, Executive Summary |
| **LOB Leader** (e.g. Head of Retail Banking) | This unit's AI spend; run-vs-change value; ROI; chargeback received | Value Lens, Reallocation, Spend Controls |

The demo narrative positions the **app as the CAIO/FinOps/engineering-director surface** (drill-down, scenario planning, the full data model) and **Databricks AI/BI Genie as the executive consumption layer** — the CFO asks questions in natural language; the CAIO uses the app to investigate and act. Both surfaces share one Unity Catalog source of truth.

---

## Where This Fits in Banking & Payments

This demo sits at the intersection of two converging trends in financial services:

1. **AI industrialisation.** Tier-1 banks are moving from AI pilots to AI at scale. The cost of running frontier models across fraud, AML, underwriting, and customer service is now large enough to require the same governance infrastructure as any other material opex category — budgets, chargebacks, variance analysis, and board-level reporting.

2. **FinOps for AI.** The discipline of cloud FinOps (unit economics, showback/chargeback, rightsizing) is being extended to AI/LLM spend. Banks with mature cloud FinOps practices are the natural early adopters; banks without them are being forced to build the capability as AI spend grows.

Within the banking and payments sub-industry, the demo is relevant to:
- **Retail and commercial banks** managing AI spend across multiple lines of business and shared service functions.
- **Payments processors** with high-volume, latency-sensitive AI workloads (AML, fraud) where provider concentration is a regulatory and operational risk.
- **Insurance carriers** (P&C and life) where claims automation is the dominant AI use case and the chargeback from a shared claims function to the underwriting LOB is a live accounting question.

---

## The Demo Narrative

The demo tells a single coherent story across nine sections, structured around the CFO's natural sequence of questions:

### 1. See it — AI as a new expense line

The opening view shows group opex stacked by category over a six-month period. The AI Platform bar is highlighted in amber and is visibly the fastest-growing category — growing at roughly 5× the rate of total opex. A companion chart shows AI as a percentage of total opex trending upward month-over-month. The hook: *"AI Platform has stopped being a rounding error inside Technology and now stands on its own as an expense line."*

Six KPI tiles anchor the executive summary: actual vs. budget spend, AI as % of opex, AI as % of revenue, frontier vs. open-weight split, governance coverage, and budgets at risk. A seventh tile — added in response to internal review feedback — shows **AI spend as a percentage of workforce cost**, with the directional narrative that as token spend rises, headcount runs below plan and people cost is avoided.

### 2. Understand it — Model Providers and Genie

The cockpit section shows the same spend broken down two ways: by model provider (Anthropic, OpenAI, Google, open-weight, fine-tuned) and by Databricks platform surface (AI Gateway, AI Functions, Vector Search, Genie/AI-BI, Agents & MCP). The provider mix is overlaid with **live proportions from the Databricks system tables** (`system.ai_gateway.external_model_spend`, `system.billing.usage`, `system.serving.endpoint_usage`) — so the chart reflects real gateway traffic, not just synthetic assumptions.

An embedded **Databricks AI/BI Genie** space sits on top of the cockpit. Pre-seeded questions — *"Which cost centres drive the most AI spend before reallocation?", "Where are we spending on frontier models that open-weight could cover?", "Which LOBs and cost centres are about to overrun their AI budget?"* — stream answers token-by-token with visible thought-process steps (status → SQL → result → narrative), demonstrating Genie's ability to reason over governed Unity Catalog tables in natural language. The sidebar navigation item for Genie opens the full Genie space in the workspace (a new tab), positioning Databricks AI/BI as the executive consumption layer.

### 3. Control it — Spend Controls

A budget performance view shows all LOBs and cost centres sorted by utilisation, with colour-coded badges (over budget / at risk / on track) and a progress bar scaled to 120% of budget so overruns are visually obvious. For any entity at or over budget, a **"Nudge owner"** action drafts a Claude-generated email via the workspace AI Gateway — with tone selector (professional / friendly / urgent / concise) and AI Rewrite — flagged explicitly as a recommendation for human review, never an automatic change.

### 4. Charge it back — Reallocation

A material share of group AI spend is booked to cost centres (Claims, Finance, Operations, Technology, HR, Others) that carry no revenue. The reallocation section pushes each cost centre's AI spend out to the five revenue-earning LOBs using the allocation drivers Finance already uses for shared-service chargeback (claim volume, transaction volume, headcount, seat count, revenue share). A stacked bar chart shows each LOB's net AI spend after chargeback; a table shows the allocation basis and largest recipient for each cost centre. The narrative: *"Until it is reallocated, every LOB P&L understates what AI actually costs it."*

### 5. Value it — Run vs. Change the Bank

The Value Lens section splits each LOB's net AI spend (post-reallocation) into **run-the-bank** (BAU operating cost, measured against opex) and **change-the-bank** (investment, measured against revenue). A scatter plot positions each LOB on these two axes; a draggable threshold recolours points live. The 2×2 summary cells show group-level run and change totals with the correct denominators — opex for run, revenue for change.

### 6. Workforce Leverage — the CFO's new KPI

Added in response to internal review feedback, the Workforce Leverage section joins AI spend to a Workday-style headcount dataset (budget, forecast, actual FTE, fully-loaded cost per FTE). The core narrative: as AI/token spend rises, headcount runs below plan and the people cost of that gap is avoided. The section shows the trend line (AI spend up, headcount below plan), the monthly people cost avoided, and a per-entity table showing AI spend as a percentage of workforce cost. This is the KPI the CFO can take to the board: *"We spent $X more on AI and avoided $Y of workforce cost."*

### 7. Manage risk — Provider Concentration

The Provider Risk section surfaces single-provider dependencies by initiative — for example, a fraud detection copilot routing 91% of its calls through one frontier provider, with the business exposure quantified (deposits monitored, transactions per day, trading revenue). A **"Set fallbacks"** action drafts a Claude email to the relevant owner recommending provider diversification.

### 8. Plan ahead — Forecast & Scenario

Sliders for usage growth, IT budget percentage, and revenue growth update ceiling lines live, showing projected AI spend against budget under different scenarios.

---

## Databricks Products Demonstrated

| Product | Role in the demo |
|---|---|
| **Databricks Apps** | The entire cockpit is a serverless Databricks App (Flask + React), deployed and managed via Databricks Asset Bundles. No separate hosting infrastructure. |
| **Unity Catalog** | Governed schema containing synthetic typed tables (AI spend, headcount, opex, provider mix, surface mix, concentration risk, reallocation) and live views over system tables. Single source of truth for both the app and the Genie space. |
| **Databricks AI/BI Genie** | Natural-language query layer over the governed tables. Pre-seeded with trusted queries and instructions. Streamed token-by-token via the Genie Conversation API. Positioned as the executive consumption surface. |
| **AI Gateway** (system tables) | Live provider mix and model roster overlaid on synthetic totals from `system.ai_gateway.external_model_spend`. |
| **Model Serving** (system tables) | Live telemetry (request counts, active endpoints) from `system.serving.endpoint_usage`. |
| **Databricks SQL / Statement Execution API** | All governed data is queried via a serverless SQL warehouse through the Statement Execution API. |
| **Foundation Model APIs / AI Gateway** | Claude-generated action emails (Nudge owner, Set fallbacks) drafted via the workspace AI Gateway, demonstrating the AI Gateway as an internal LLM routing layer. |
| **Databricks Asset Bundles** | Full infrastructure-as-code deployment: the app, the Unity Catalog schema, and setup/teardown jobs are all bundle-managed. |

---

## Concrete Business Outcomes

The demo is designed to make the following outcomes tangible and measurable for a financial services audience:

1. **AI spend becomes a governed opex line.** The CFO can see AI spend against budget, broken down by LOB and cost centre, with the same rigour as any other expense category — without waiting for a quarterly reconciliation.

2. **Chargeback is automated.** Cost-centre AI spend is reallocated to revenue-earning LOBs using existing Finance allocation drivers. LOB P&Ls reflect true AI cost. The reallocation is transparent and auditable in Unity Catalog.

3. **Budget overruns are caught early.** The spend controls view surfaces entities approaching or exceeding budget in real time, with one-click action to notify the budget owner.

4. **Provider concentration risk is quantified.** Single-provider dependencies are surfaced by initiative, with business exposure quantified, before a provider outage or pricing change forces a reactive response.

5. **The workforce leverage story is told at CFO altitude.** The headcount vs. AI spend KPI gives the CFO a defensible, board-ready narrative: token spend is rising, headcount is running below plan, and the people cost avoided is measurable.

6. **Executives can ask questions in natural language.** The Genie space answers "which cost centres are over budget?" or "where are we spending on frontier models that open-weight could cover?" without requiring a data analyst to write SQL.

7. **The platform is the product.** Every capability shown — governed tables, natural-language analytics, generative AI actions, serverless deployment — runs on Databricks. There is no separate BI tool, no separate LLM vendor integration, no separate app hosting platform.

---

## Deployment and Reusability

The demo is fully deployable via **Databricks Asset Bundles** (`databricks.yml` + `resources/*.yml`). A setup job seeds the Unity Catalog schema with synthetic-but-realistic data; a teardown job drops everything cleanly. The Genie space is provisioned by an idempotent script. The app falls back gracefully to a synthetic backend if the Unity Catalog warehouse is unreachable, so it can be demonstrated without a live Databricks connection.

The data model uses `{catalog}.{schema}` placeholder notation throughout, making it straightforward to deploy into any target workspace by overriding the `catalog` and `schema` bundle variables. The synthetic data is seeded from a pure-Python canonical model with no external dependencies, so the demo is self-contained and reproducible.