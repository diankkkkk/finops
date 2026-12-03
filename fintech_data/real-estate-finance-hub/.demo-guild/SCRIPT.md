# Real Estate Finance Intelligence Hub — Demo Script

## Overview

A ~5-minute walkthrough for a **real-estate / asset-management finance audience** (VP Finance, CFO, FP&A). The narrative follows one thesis across three acts — **descriptive → predictive → prescriptive** — showing how Databricks takes the finance team from dashboards that describe the past to agents that execute the fix.

The demo is framed around a fictional single-family rental REIT. All data is synthetic and modeled on a 61,000+ property portfolio across 12 US markets. The entire application runs as a **Databricks App** — a Plotly Dash front-end querying **Unity Catalog** Delta tables through a **serverless SQL warehouse**, with all AI features powered by **Claude on Databricks Foundation Model APIs** and governed data retrieval through **AI/BI Genie**.

**Numbers to have memorized:** NOI margin ~24.5% · occupancy ~95.2% · base quarterly revenue ~$46.5M / expenses ~$35.1M · cap-rate hurdle 5.5% · ~96% forecast accuracy · portfolio ~61,000+ homes across 12 markets.

---

## The Hook (30 seconds — before touching the app)

> "Every finance team at a real-estate firm has the same problem: the numbers live in a property ledger, a rent-roll system, and a stack of spreadsheets — and the BI dashboard tells you *what happened* but not *what to do about it*. When a budget breaks, you find out at month-end, after the money is gone. Today I want to show you what that workflow looks like on one governed platform, where the app doesn't just show the numbers — it explains them, tells you the fix, and an agent executes it."

**The thesis:** *Forecast models are predictive. A finance hub with agents lets you be **prescriptive**.*

---

## Act 1 — Overview, Forecast, Expenses (~1.5 min) · *Descriptive → Predictive*

### Step 1 · Open the Overview page

**What to show:** The page opens with an **executive briefing** panel at the top — a bold headline, two or three driver bullets, a `Watch:` risk line, and a `Recommended action:` line that names a specific lever, agent, or dollar amount.

**What to say:**
> "The first thing the CFO sees isn't a wall of tiles — it's a briefing. Genie pulls the grounding data from our governed data space; Claude writes the narrative. That last line — the recommended action — is the prescriptive hook. It's already telling us what to do."

**Value to emphasize:** AI/BI Genie provides governed NL-to-SQL retrieval; Foundation Model APIs (Claude) narrate the result. The combination means the briefing is grounded in real Delta data, not hallucinated.

**Demo move:** Flip the **grain selector** (Monthly / Quarterly / Annual). Watch the KPI cards, the Revenue-vs-Expenses chart, and the briefing all re-scope together in one interaction.

> "One selector re-scopes the entire page — KPIs, chart, and the AI briefing — because everything reads from the same governed Unity Catalog tables."

### Step 2 · Briefly visit Forecast and Expenses

**What to show:** The Forecast page shows a rolling NOI trajectory with a dashed forecast tail and a forecast accuracy table by category (~96% trailing accuracy). The Expenses page shows operating expense by market and category with an actual-vs-budget variance table.

**What to say:**
> "~96% forecast accuracy on a rolling 12-month NOI trajectory. And here on Expenses — notice Atlanta R&M is running hot against budget. Hold that thought; we'll come back to it."

**Value to emphasize:** Databricks SQL (serverless warehouse) powers all queries. The AI/BI Dashboard embedded on the Overview page provides the governed BI view — the same data, surfaced through Databricks' native dashboard product.

---

## Act 2 — Scenarios (~1.5 min) · *Predictive, Rapid Iteration*

### Step 3 · Open the Scenarios page

**What to show:** The Scenarios page has revenue and expense **lever sliders** on the left (annual growth rate, occupancy change, rent escalation, maintenance cost change, G&A efficiency, CapEx per property) and live projections on the right. Above the levers is the **Scenario Copilot** — a conversational planning agent.

**Demo move — natural language first:**

Type into the Scenario Copilot:
> *"What if occupancy drops 2pp and maintenance rises 10%?"*

Watch the Copilot (Claude + tools) parse the plain-English input, call the lever-application tool, and update the on-screen sliders and projections automatically.

**What to say:**
> "I didn't touch a slider. I described the scenario in plain English and the copilot translated it into lever values and reprojected the outcome. That's Claude orchestrating tools over governed data — the Scenario Copilot can also call Genie for a deeper governed data question if I ask it to."

**Demo move — dramatic stress scenario (if time):**

Manually drag: growth to ~8%, occupancy to −3pp, maintenance to +15%.

**What to show:** The **base-vs-scenario NOI forecast chart** (8-quarter trajectory) fans apart — the scenario line drops well below the base plan, with a shaded band showing the cumulative gap. Hit **Run agents** to surface the sensitivity heatmap (growth × maintenance → net income delta) and the 1,000-path Monte Carlo (P10/P50/P90 band).

**What to say:**
> "Minutes, not a week of spreadsheet work. The scenario agent reprojects NOI, runs a 1,000-path Monte Carlo, and publishes a narrative — all from the same governed data layer. And I can save this scenario, compare it against the base case, and share it."

**Value to emphasize:** Scenario math runs in-app via the Scenario Agent (a Mosaic AI / GenAI workflow). Scheduled versions of these agents run as **Lakeflow Jobs** defined in the asset bundle — the same logic, on a schedule, writing immutable run records to Delta.

---

## Act 3 — Insights → Agent Tools (~1.5 min) · *Prescriptive — The Payoff*

### Step 4 · Open the Insights page

**What to show:** At the top of the page is the **Recommended mitigations** panel — a ranked, prescriptive action list. Each item names the issue, the NOI at stake, and the agent that can execute the fix, with a one-click run button.

**What to say:**
> "This is the payoff. The app hasn't just flagged the problems — it's already ranked the three things to do and told me which agent does each. Total NOI at stake is right there."

**Demo move 1 — trigger an agent:**

Click **Draft reallocation memo** next to the Atlanta R&M budget breach. The Budget Watchdog agent runs live: it pulls actuals vs budget, flags breaches over 5%, and drafts a reallocation memo using Claude. The output appears in the session feed.

> "One click. The agent pulled the actuals, identified the breach, and drafted the memo. In production this runs every six hours as a scheduled Lakeflow Job and writes an immutable audit record to Delta."

**Demo move 2 — explain an insight:**

Click into the Atlanta R&M insight card to open the detail modal. Hit **✨ Explain this insight**. Genie retrieves the grounding data from the governed data space; Claude narrates it — the label reads "Genie + Claude."

> "Genie grounds the answer in the governed data space. Claude writes the explanation. The CFO gets a data-backed 'why' in seconds, not a manual query."

**Value to emphasize:** Every insight is connected to the agent that surfaced it. The platform moves from *describing* the problem to *executing* the fix — that's the differentiator over a BI dashboard.

### Step 5 · Briefly show Agent Tools

**What to show:** The Agent Tools page is a searchable grid of seven AI agents. The live tools (Investor Report Drafter, Board Narrative Drafter, Expense Variance Report, Acquisition Screener) route through a report-generation wizard that pulls real Delta data, computes NOI and variance attribution, drafts narrative with Claude, and produces a branded, exportable PDF.

**What to say:**
> "Here's the bench of agents doing the work. Each one is also a scheduled Lakeflow Job — the same Python and SQL logic, running on a cadence, logging every run to Delta. The Investor Reporting agent has a 14-step pipeline with a CFO approval gate before it publishes to the IR portal."

**Optional demo move:** Click **Investor Report Drafter**, select a quarter, hit **Generate report**. Watch the generation steps animate and the branded PDF preview render — management commentary drafted by Claude, financial highlights and variance attribution pulled from Unity Catalog.

---

## Bonus — Arbitrary-Grain Questions (~30 sec, if time)

Open the persistent **Finance AI** assistant (floating button, bottom-right of any page). This is Claude with four tools: SQL query, agent trigger, scenario lever application, and budget alert retrieval.

Ask something no fixed dashboard exposes:

> *"Which maintenance vendors appear across the most markets, and what's their total spend?"*

**What to say:**
> "Vendor is in the general ledger but shown on no screen. The assistant queries it live, formats the result as a table, and answers in seconds. This is self-serve analytics at arbitrary grain — no new dashboard required."

Other strong questions:
- *"What's our expense-to-revenue ratio for homes built before 2010 vs 2010 and later?"*
- *"Rank markets by revenue per square foot."*
- *"Why is Atlanta R&M over budget, and what should we do?"*

---

## Closing Line

> "Descriptive dashboards are table stakes. The differentiator is that this app is *prescriptive* — every screen ends in a recommended next step, and an agent is one click from executing it. And anything the finance team finds themselves doing repeatedly — variance analysis, scenario modeling, board narratives, investor supplementals — becomes a workflow that runs itself. That's what Databricks looks like as a finance platform."

---

## Databricks Products Demonstrated

| Product | Where it appears |
|---|---|
| **Databricks Apps** | The entire application — deployed via Databricks Asset Bundles, runs as its own service principal |
| **Data Warehousing (Databricks SQL)** | All runtime queries — serverless SQL warehouse powers every page |
| **Unity Catalog** | Governance layer — all Delta tables, the staging volume, least-privilege SP grants |
| **AI/BI Genie** | Executive briefing (Overview), Explain this insight (Insights), Scenario Copilot deep-dive |
| **AI/BI Dashboards** | Embedded Lakeview dashboard on the Overview page ("Open in Databricks") |
| **Foundation Model APIs / Mosaic AI** | Claude (all narrative generation, tool-calling agents, chat assistant) |
| **Lakeflow Jobs** | Five scheduled agent jobs (Budget Watchdog, Acquisition Screener, Report Narrator, Investor Reporting, Property Data Sync) — paused on deploy, unpaused when ready |

---

## Presenter Notes

- **"Genie + Claude" label:** if you only see "Claude" on the briefing or explain panel, the Genie space either wasn't configured or the warehouse was cold on first call. The app degrades gracefully — Claude answers from the KPI facts on the card. Verify the Genie space ID is set in the app's environment.
- **First briefing load (~7–9s):** this is the Genie round-trip. A spinner wraps it; the rest of the page renders immediately.
- **Scenario math** is a calibrated illustrative model — numbers are consistent across KPIs, heatmap, Monte Carlo, and the forecast chart because they share the same projection logic. The growth lever scales revenue only (a known simplification — don't oversell margin expansion from growth alone).
- **Agent runs in-app are ephemeral by default** — they compute and display output but do not write to the shared demo tables, so the demo data stays clean across multiple runs.
- **Re-skinning:** the entire app re-brands for any customer by editing a single block of environment variables in the app configuration — company name, persona, tagline, industry framing, notification targets — no code changes required.