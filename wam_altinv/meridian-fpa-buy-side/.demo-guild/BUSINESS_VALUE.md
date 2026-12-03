# Meridian FP&A Command Center (Buy-Side) — Business Value

## Business context (WAM / Alternatives manager)

Buy-side asset managers—especially those with meaningful alternatives exposure—operate under a structural squeeze:

- **Fee pressure and mix shift** (active → passive, pricing compression, performance-fee volatility) make revenue less predictable.
- **Operating costs are rising** (data, cloud, market data, research, compliance), and many of those costs are shared services that are hard to attribute.
- The board’s simplest efficiency lever is the **expense ratio** (operating expense ÷ AUM, expressed in **basis points**), but explaining *why it moved* and *what to do about it* is often slow and contested.

In this sub-industry (`wam_altinv`), the CFO organization must defend unit economics by **fund/strategy**, justify technology and research investment, and produce credible reforecasts and board narratives—often on tight timelines.

## Customer pain (what breaks today)

### 1) Variance analysis is slow, manual, and hard to trust
Typical workflows rely on GL exports into spreadsheets and planning tools, followed by manual reconciliation and narrative drafting. The result is:

- **Long cycle times** (weeks) to go from “variance detected” → “root cause” → “board-ready explanation”
- **Inconsistent definitions** of KPIs across teams and tools
- **Low auditability**: it’s difficult to prove where a number came from and what assumptions drove it

### 2) Unit economics are contested
Allocating shared costs down to funds/strategies is notoriously difficult. Without transparent allocation logic and reconciliation:

- Strategy heads dispute allocations
- FP&A spends time defending math instead of driving decisions
- “Cost-to-serve” and contribution margin are not consistently measurable

### 3) Forecasts go stale immediately
Forecasts are often published as static artifacts. When actuals change (or assumptions shift), the organization repeats the cycle—rebuilding spreadsheets and rewriting commentary.

### 4) Board and Investor Day prep is a fire drill
High-stakes moments (board packets, Investor Day) require reconciling segments, stress-testing scenarios, and drafting narrative—usually across multiple systems and versions.

## Target persona / audience

**Primary persona:** VP of FP&A / Office of the CFO (board-facing owner of expense ratio narrative and reforecast)

**Secondary stakeholders:**
- CFO / Controller (governance, auditability, sign-off)
- Strategy and fund leaders (unit economics transparency)
- Finance transformation / data leaders (platform consolidation, operating model modernization)

## What this demo delivers (business outcomes)

This solution demonstrates a “next-generation FP&A operating loop” on Databricks that compresses the variance-to-decision cycle and makes it auditable:

### Outcome A — Faster variance-to-action (minutes, not weeks)
- A CFO landing experience surfaces the **headline KPIs** and what needs attention.
- Drill-downs explain *why* a line moved using governed data and consistent KPI logic.
- AI-generated narratives are **grounded in the underlying numbers** (not free-form storytelling).

**Concrete outcome:** FP&A can move from “the expense ratio ticked up” to “here are the drivers, quantified in bps, with recommended actions” in a single workflow.

### Outcome B — Defensible unit economics by fund/strategy
- Costs are allocated to funds using explicit drivers and **reconcile back to the GL**.
- Contribution margin and cost-to-serve are computed consistently and can be inspected.

**Concrete outcome:** strategy profitability discussions become data-driven and repeatable, reducing disputes and accelerating decisions on pricing, product mix, and cost actions.

### Outcome C — Continuous reforecast with uncertainty
- Forecasting is executed directly in Databricks SQL using **`ai_forecast()`**, producing forward projections with **confidence intervals**.
- The reforecast is treated as a living artifact that can be refreshed as new actuals arrive.

**Concrete outcome:** the CFO can walk into the board meeting with a credible, continuously updated outlook rather than a stale monthly forecast.

### Outcome D — Board/Investor Day readiness with governed sign-off
- Investor Day preparation is modeled as a staged workflow that assembles targets, scenarios, and narrative into a board-ready document.
- Sign-off is captured and attributed to the signed-in user (human-in-the-loop control).

**Concrete outcome:** reduces the operational burden and risk of high-stakes narrative preparation, while improving traceability.

### Outcome E — “Autonomous finance” preview with human control
The demo includes an “agentic” layer where an FP&A agent can propose actions and draft commentary, but **a human approves** decisions and the decision is recorded as a governed event.

> Note: The repo includes integration points for a Mosaic AI supervisor/agent endpoint, but the exact agent implementation details depend on workspace configuration. Where an endpoint is not configured, the demo still runs using governed SQL tools and precomputed outputs.

## Demo narrative (how the story lands)

The demo is framed as **board prep in 48 hours** for a buy-side CFO organization:

1. **Command Center:** “What changed and what matters today?”  
   A morning view with KPIs, an executive briefing, and a digest of items requiring attention.

2. **Financials:** “Did the number move, and why?”  
   A live P&L with drill-down into key lines (e.g., compensation, technology/cloud), showing subcomponents and governed driver assumptions.

3. **Forecast & Scenarios:** “What’s the reforecast and the downside?”  
   A continuous reforecast powered by `ai_forecast()` plus scenario comparisons and a board brief.

4. **Investor Day Studio:** “Can we assemble a board-ready package and route it for sign-off?”  
   A staged workflow that reconciles, models targets, drafts narrative, assembles the document, and captures approval.

5. **Ask Meridian:** “Answer off-script board questions safely.”  
   AI/BI Genie provides natural-language Q&A over governed assets and shows the generated SQL.

6. **Autonomous Finance:** “Can an agent run the next cycle—with me in control?”  
   A proposal queue and decision log demonstrating human-in-the-loop governance.

## Why Databricks (product-based value)

This demo is intentionally built to show “only-on-Databricks” FP&A value by combining multiple platform capabilities on one governed substrate:

- **Unity Catalog**: governed tables/views/functions, lineage, and consistent access control for humans and AI
- **Delta Lake**: reliable, auditable storage for synthetic FP&A facts and dimensions
- **Databricks SQL (Serverless warehouse)**: fast, scalable query layer for the app and semantic KPIs
- **AI Functions (`ai_query`)**: grounded narrative generation directly in SQL (precomputed for demo responsiveness)
- **`ai_forecast()`**: in-SQL forecasting with prediction intervals for continuous reforecasting
- **AI/BI Genie**: natural-language analytics over governed assets with visible SQL
- **Databricks Apps**: secure, workspace-authenticated application surface for CFO workflows

## Concrete business value (what a buyer should believe)

- **Cycle-time reduction:** compress variance analysis and board narrative drafting from multi-week manual processes to near-real-time, repeatable workflows.
- **Improved governance and auditability:** one definition of KPIs, traceable calculations, and attributable approvals—aligned to finance control expectations.
- **Better decision quality:** quantified drivers (bps framing), scenario comparisons, and forecast uncertainty bands support more defensible board commitments.
- **Lower reconciliation tax:** allocations and KPIs reconcile to the ledger, reducing disputes and rework.
- **Platform consolidation:** analytics, forecasting, narrative generation, and app experiences run on the same governed data foundation.

## What is *not* claimed / not present in the repo

To keep this reference reusable and accurate:

- The dataset is **synthetic** and deterministic; no external ingestion pipelines are included (Lakeflow is referenced as framing, but ingestion pipelines are not implemented here).
- The demo includes hooks for an agent/supervisor endpoint, but **agent behavior depends on workspace setup**; the repo does not guarantee a fully configured production-grade agent runtime out of the box.
- The document export is implemented as a **browser print-to-PDF** experience (not a dedicated server-side PDF generation pipeline).

## Where this fits in the sub-industry (wam_altinv)

For alternatives-heavy managers, the CFO’s credibility hinges on:

- explaining expense ratio movement in **bps**
- defending investment in research and technology as value-generating (not uncontrolled spend)
- proving unit economics by strategy/fund
- producing board and Investor Day narratives that are consistent, timely, and auditable

This demo positions Databricks as the platform that turns FP&A from a periodic reporting function into a **continuous, governed decision system**—with AI assistance that is explainable and controlled.