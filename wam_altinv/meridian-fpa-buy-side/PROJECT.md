# PROJECT.md — Meridian FP&A Command Center

> A live, deployable **Databricks App** demoing a next-generation FP&A workflow for a
> buy-side asset manager's CFO org — **Expense Management & Unit Economics**. It must feel
> like a real product, tell one clean story, and show both what Databricks ships *today*
> and the *art of the possible* with agentic + ML capabilities.

---

## 1. Problem Statement

Buy-side asset managers are caught in a structural squeeze: **revenue is compressing**
(fee compression, secular flows from active to passive) while the **cost to run data,
AI, and technology rises**. The board's lever is the **expense ratio — operating expense
as a percentage of AUM**, measured in basis points (bps).

Costs sprawl across three domains — investment management, distribution, and operations —
and are notoriously hard to **allocate down to individual funds and strategies**, so true
**unit economics** (cost-to-serve and contribution margin per fund/strategy) are opaque.
Today FP&A runs on Workday/Oracle/SAP general-ledger feeds exported into Excel/Anaplan;
**budget-vs-actual variance analysis is a 2–3 week manual close**, and forecasts are stale
the moment they're published.

The demo shows how Databricks collapses that fire drill into a continuous, governed,
AI-assisted workflow — and previews an autonomous FP&A agent that runs the next cycle
largely on its own, with a human always in the loop.

## 2. Customer & Personas

- **Customer (fictional):** **Meridian Capital**, a **$180B AUM** buy-side asset manager.
- **Primary persona:** **Dana Ruiz, VP of FP&A**, reporting to the CFO. Dana owns the
  expense ratio narrative to the board, the reforecast, and cost-action recommendations.
- **Stakeholders in the story:** the **CFO** (Dana's boss, presents to the board), the
  **board** (squeezing the expense ratio), and **strategy/fund heads** (whose cost
  allocations Dana must defend).

All data is **synthetic** — realistic and internally consistent, with **no real customer
data or PII**. Data realism is a first-class deliverable, not set dressing.

## 3. The Narrative Arc

**The tension:** The board meets in **48 hours**. The expense ratio **ticked up this
quarter**, and Dana has to explain *why*, defend the number by fund/strategy, and commit
to a credible reforecast — without a three-week manual fire drill.

The demo walks the viewer through four beats:

1. **"The number moved."** — the headline expense ratio is up vs. plan and vs. prior quarter.
2. **"Here's exactly why — by driver and by fund."** — a waterfall decomposition and
   AI-generated, glass-box variance narratives trace the move to real drivers.
3. **"Here's the live reforecast and the scenario I'd take to the board."** — a continuous
   `ai_forecast()`-based reforecast with confidence intervals, plus a board scenario.
4. **"Here's the agent doing the next cycle largely on its own."** — an autonomous FP&A
   agent monitors, proposes cost actions, drafts commentary, and simulates scenarios —
   with Dana reviewing and approving anything material.

## 4. Framework Anchor — EY / FP&A Trends 2025

The demo is organized around the **Three Roles of AI in FP&A** and framed against the
**FP&A AI Maturity Model** (Level 1 Basic/manual-Excel → Level 5 Leading/autonomous-agentic).

| Role of AI | What it means | Where it shows up in Meridian |
|---|---|---|
| **Productivity Enhancement** | Smart data integration, report/narrative generation, budget seeding | Variance Intelligence narratives, budget seeding, Lakeflow ingestion story |
| **Insight Generation** | AI-driven data exploration, virtual finance assistant | Ask Meridian (Genie), driver/anomaly detection in Unit Economics & TCO |
| **Decision Support & Simulation** | ML forecasting, scenario simulation | Continuous Reforecast + the agent's autonomous scenario management |

**Positioning message:** *"Most FP&A teams sit at Level 2 (Excel, fragmented data).
Databricks gets you to Level 4 today — and here's Level 5, the art of the possible."*

## 5. Feature List (mapped to the arc)

A single **"Meridian FP&A Command Center"** portal (nav shell matching the FundOps demo),
with these views:

1. **Expense Ratio Cockpit** *(Beat 1 — "the number")*. Headline expense ratio vs. plan vs.
   prior quarter, trend line, **QoQ waterfall** of the move, and a live "reforecast" tile.
   Basis-point framing throughout.
2. **Unit Economics Explorer** *(Beat 2)*. Cost-to-serve and margin **by fund, strategy,
   and asset class** — allocations made transparent. Contribution margin by strategy;
   flags which strategies are margin-dilutive.
3. **Variance Intelligence** *(Beat 2)*. Budget vs. actual by cost category (data,
   technology/cloud, research, comp, distribution, ops). **AI-generated narratives that
   explain WHY** — glass box: click to see the driver query + the numbers behind it.
4. **Technology & Cloud TCO Lens** *(Beat 2)*. Total cost of ownership across vendors, data
   subscriptions, and cloud platforms — unified and sliced to fund/strategy.
5. **Continuous Reforecast (ML) + Budget Seeding** *(Beat 3)*. Living forecast via
   **`ai_forecast()`**, re-runnable as AUM assumptions change; forecast vs. plan with
   confidence intervals. Budget-seeding action pre-populates ~70–80% of next period's
   expense budget from history + drivers + live forecast.
6. **Ask Meridian (Genie)** *(cross-cutting Insight Generation)*. Embedded **AI/BI Genie**
   natural-language panel over governed tables/charts, with visible generated SQL.
7. **Autonomous Finance — the FP&A Agent** *(Beat 4 — Level 5 art of the possible)*.
   Structured around the **Four Visionary Capabilities**:
   - **Agentic AI** — goal-oriented agent monitors the numbers, proposes concrete cost
     actions (e.g. "consolidate 3 overlapping data vendors → est. 4bps of expense ratio"),
     drafts board variance commentary.
   - **Self-Learning Forecasts** — reforecast retrains as new actuals arrive, auto-flags
     drift from plan.
   - **Autonomous Scenario Management** — agent detects a real shift (AUM outflow or
     compute-cost spike), auto-simulates downstream expense-ratio impact, surfaces
     recommended responses.
   - **Responsible AI** — explainable, traceable, with an explicit "review & approve"
     control: the agent proposes, the human decides.

## 6. Databricks Building Blocks

- **Lakehouse + Delta + Unity Catalog** — a `meridian_fpa` schema with GL, fund accounting,
  headcount/HR, and technology/cloud-cost tables; UC for lineage and time-travel auditability.
- **Lakeflow** — ingestion framing for GL / fund admin / HR / cloud-billing sources.
- **Databricks SQL (serverless warehouse)** — the app's query layer; semantic views + UC
  functions for reusable KPIs.
- **`ai_forecast()`** — table-valued SQL forecast for the continuous reforecast
  (Pro/Serverless SQL required).
- **AI Functions (`ai_query`, `ai_gen`)** — inline LLM calls in SQL for variance narratives
  and board-commentary drafting.
- **AI/BI Genie space** — NL querying with a curated context file (synonyms, explicit
  joins, sample SQL, KPI definitions, benchmark question set).
- **Mosaic AI / Agent Bricks + MLflow** — build and govern the autonomous FP&A agent;
  track models/prompts.
- **Databricks Apps** — serverless hosting; OAuth auth; framework matched to the FundOps
  portal.

## 7. Non-Negotiable Constraints

1. **Runtime target: a real Databricks App**, backed by real UC tables (synthetic data),
   a real Genie space, real `ai_forecast()` SQL, and real AI Functions / Mosaic AI agent
   endpoints. **No faked backends.**
2. **Stylistic match** to the sibling FundOps portal
   (`the sibling Fund Ops demo`). Inspect it, detect its
   framework/layout/color tokens/typography/card+chart styling, and produce
   `DESIGN_SYSTEM.md`.
3. **Synthetic data only** — realistic, internally consistent, no real customer/PII data.
4. **Governance is part of the story ("Responsible AI")** — UC lineage; glass-box AI (every
   answer shows the data it used, SQL/tool calls, assumptions, confidence/uncertainty);
   human-in-the-loop (AI proposes, human reviews and approves anything material).

**Key realism rule:** the drivers must actually tie out — the cloud/compute-cost spike
traces to a research-team headcount bump, allocations reconcile to the GL — so every AI
narrative the demo shows is **literally true of the data**.

## 8. Success Criteria

- A **deployed, reachable Databricks App** on the target workspace, matching the FundOps
  look and feel closely enough that they read as siblings.
- All seven views **advance the single narrative arc**; no view is a dead end.
- **Data ties out**: allocations reconcile to the GL to the cent; the QoQ expense-ratio
  waterfall sums to the actual move; the compute spike is traceable to the research
  headcount bump.
- **`ai_forecast()` runs live** and returns a forecast with confidence intervals.
- **Genie benchmark**: a ≥20-question set with a passing grade recorded (aim 20/20).
- **Glass box everywhere**: every AI output exposes its underlying SQL/driver query and
  states assumptions + confidence.
- **A tight 5-question demo script** ("board-prep expense-ratio sign-off") with a full
  click-through walkthrough and talk track.

## 9. Deliverables

- Deployed Databricks App (source in repo) + `databricks.yml` / bundle for one-command deploy.
- `PROJECT.md`, `PLAN.md`, `DESIGN_SYSTEM.md`, `GENIE_CONTEXT.md`, `DATA_MODEL.md`,
  `DEMO_SCRIPT.md`.
- Data generator, SQL/semantic-layer definitions, Genie benchmark set + grades, agent
  definition.
- A short `README.md` with setup, deploy, and "how to run the demo" steps.

## 10. Target Environment

- **Workspace:** `<your-workspace-host>` (set via your CLI profile)
- **Design reference (sibling demo):** buy-side Fund Ops demo in the fins-demo gallery
- **Catalog/schema:** `<catalog>.<schema>` (bundle variables — default `wam_altinv.meridian_fpa_buy_side`).
