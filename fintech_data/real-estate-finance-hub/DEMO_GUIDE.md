---
gdoc_id: 1y1iifRjV7q92BNd2dK85nhjSAt9qxJ6xWffGEZlJTew
gdoc_url: https://docs.google.com/document/d/1y1iifRjV7q92BNd2dK85nhjSAt9qxJ6xWffGEZlJTew/edit
---
# Vantage Finance Intelligence Hub — Demo & Prep Guide

> **One-liner:** A finance command center for Vantage Residential Trust that doesn't
> just *show* the numbers — it *explains* them and *tells you what to do next*,
> with AI agents standing by to execute the fix.

**Persona:** Jordan Avery, VP Finance, Vantage.
**Portfolio:** 61,000+ single-family rental homes · 12 US markets.
**Live URL:** `https://real-estate-finance-hub-<workspace-org-id>.<region>.databricksapps.com/` (set after your deploy)

---

## The storyline (tell it in this order)

**Thesis:** *Forecast models are predictive. A financial hub with agents lets you be
**prescriptive**.* The app walks the finance team from descriptive dashboards →
predictive forecasts/scenarios → **prescriptive mitigation**, where agents don't
just say what to do — they do it.

**Second thesis (say this out loud):** the hub is an **aggregator, interpreter, and
formatter**. Everything you used to do by hand across the earlier tabs — pulling the
data, reading the charts, drafting the memo, building the report — the **agentic
workflows now automate and centralize for you**. And **anything you find yourself
doing repeatedly can become its own agentic workflow** — even with nuances, the
agent can incorporate them.

| Act | Question it answers | Mode | Where in the app |
|---|---|---|---|
| **1. Dashboards, graphs, charts** | "What happened?" | Descriptive | Overview, Forecast, Expenses |
| **2. Scenario planning, rapid iteration** | "What *could* happen?" | Predictive | Scenarios |
| **3. Prescriptive mitigation — agents** | "What should we *do*, and who does it?" | **Prescriptive** | Insights → Agent Tools |

The thread that ties them together: **every screen ends in a recommended next
step**, and the agents are the hands that carry it out.

**Payoff line:** *"Forecasts told us what might happen. The hub now tells us what to
do about it — and an agent does it. Anything you do here repeatedly becomes a
workflow that runs itself."*

---

## What powers it (architecture)

- **LLM:** Claude Sonnet 4.6 on **Databricks Foundation Model serving**
  (`databricks-claude-sonnet-4-6`), called from `utils/llm.py`. Auth = the app's
  service principal. No external API key.
- **Genie:** the governed **Vantage Genie space** (`GENIE_SPACE_ID`) does NL→SQL data
  retrieval; Claude narrates the result. Used in three places (below).
- **Agents:** 7 Python/SQL workflows (`agents/`) that log runs to
  `agent_run_history` and write back to Delta.
- **Data:** Delta tables in Unity Catalog under `real_estate_finance_hub.finance`.
- **Dashboard embed:** an AI/BI **Lakeview** dashboard (not Genie).
- **App framework:** Plotly Dash, deployed as a Databricks App.

**Where Genie actually runs** (look for the "Genie + Claude" label to confirm it
answered within its deadline; otherwise it falls back to Claude alone):
1. Insights → **Explain this insight**
2. Overview → **Executive briefing**
3. Scenarios → Copilot's **`ask_genie`** tool (governed deep-dive)

**Key numbers to have memorized:**
NOI margin 24.5% · occupancy 95.2% · base quarterly revenue $46.5M / expenses
$35.1M · cap-rate hurdle 5.5% · forecast accuracy ~96% · portfolio display
scale ×80.

> **Terminology — two different "Genies":**
> - **Databricks Genie** = the conversational analytics product (NL→SQL over
>   governed data). It *powers parts of this app's runtime*.
> - **Genie Code** = the **next version of Databricks Assistant** — an agentic AI
>   *coding* assistant. It's the class of tool that *builds* apps like this one.
> Keep these straight; they're often conflated because both say "Genie."

---

## Agent architecture (the three layers)

Everything "agentic" in the app falls into three layers, over a shared
model + data foundation.

### Layer A — the 7 workflow agents (`agents/`)
Each is a `BaseAgent` subclass running a multi-step Python+SQL pipeline that logs
an immutable run record to `real_estate_finance_hub.finance.agent_run_history`. In-app
they run synchronously via `trigger_agent()`; in production the heavy steps are
**Databricks Jobs running the `notebooks/`** (defined in `databricks.yml`).

| Agent | What it does | Trigger |
|---|---|---|
| `property_data_sync` | the property ERP + the rent-roll system → Delta, reconcile ledger | **Job:** nightly 2 AM |
| `budget_watchdog` | Actuals vs budget, flag >5%, draft reallocation memo | **Job:** every 6h |
| `acquisition_screener` | MLS scan vs 5.5% cap-rate hurdle, rank top 20, memo | **Job:** Mon 7 AM |
| `report_narrator` | Top-3 variances → board narrative → distribute | **Job:** Mon 8 AM |
| `investor_reporting_agent` | Full IR supplemental, CFO approval gate | **Job:** quarterly, day 3 @ 9 AM |
| `anomaly_detector` | z-score + isolation forest on the txn feed | In-app / on-demand |
| `scenario_agent` | Reproject NOI + Monte Carlo + narrative | In-app, on lever change |

### Layer B — conversational tool-using agents (Claude orchestrates)
- **Chat popup** (`chat_panel.py`): Claude + 4 tools — `query_financials` (SQL),
  `trigger_agent`, `apply_scenario_levers`, `get_budget_alerts`.
- **Scenario Copilot** (`scenario_copilot.py`): Claude + 3 tools —
  `apply_scenario_levers`, `query_financials`, `ask_genie`.

### Layer C — Genie-grounded narrators
Genie fetches the data, Claude writes the prose:
- **Insights → Explain this insight**
- **Overview → Executive briefing**

### Foundation
Claude Sonnet 4.6 (Databricks FM serving `databricks-claude-sonnet-4-6`) · the Vantage
Genie space · all I/O through `utils/db.py` against the SQL warehouse.

---

## Could Genie Code have built this?

**Genie Code = the next version of Databricks Assistant** (an agentic AI coding
assistant). **Yes — that's exactly the class of tool that builds and extends an
app like this**: scaffolding the Dash app, writing the 7 agents, wiring the
callbacks, the CSS, `app.yaml`/`databricks.yml`, and deploying. This app was in
fact built and iterated by an AI coding assistant (Claude Code).

Contrast with **Databricks Genie** (the analytics product): it generates *SQL and
answers*, not full-stack software — it can't produce the app, the agents, or the
deploy. **Genie powers parts of the runtime; Genie Code is what writes the app.**
Two roles, two products.

---

## Asset map (where everything lives)

One data layer is the source of truth; Genie, the dashboard, the agents, and the
app are all independent consumers on top of it.

| Asset | Location |
|---|---|
| **Dev source** | this repo (`real-estate-finance-hub/`) |
| **Workspace copy** (sync target) | `/Workspace/Users/<you>/real-estate-finance-hub` |
| **Running app** | Databricks App `real-estate-finance-hub` (runs as its own service principal) |
| **Workspace** | your target workspace (`https://<workspace>.cloud.databricks.com`) |
| **Data** | Unity Catalog → catalog **`real_estate_finance_hub`**, schema **`finance`** (all tables, incl. `agent_run_history`, `budget_variance_log`, `narrative_log`) |
| **SQL warehouse** | your serverless SQL warehouse id (`RFH_WAREHOUSE_ID`) |
| **LLM** | serving endpoint `databricks-claude-sonnet-4-6` |
| **Genie space** | your Genie space id (`RFH_GENIE_SPACE_ID`, optional) |
| **Lakeview dashboard** (embed) | id printed by `setup/02_build_dashboard.py` (`RFH_DASHBOARD_ID`) |
| **Scheduled agent jobs + app def** | `databricks.yml` (bundle `real-estate-finance-hub`) |
| **Agent job logic** | `notebooks/` (property_sync, budget_watchdog, acquisition_screener, report_narrator, investor_reporting, anomaly, scenario) |
| **Runtime config** | `config.py` + env vars in `app.yaml` |

---

## Tab-by-tab guide

### 1. Overview  (Act 1 + a prescriptive hook)
**Purpose:** the birds-eye financial picture.

**What to show / things to know:**
- **Executive briefing** (top, coral border) — *Genie grounds the data, Claude
  writes it.* Renders as: **bold headline → driver bullets → `Watch:` →
  `Recommended action:`**. The recommended-action line is the prescriptive hook —
  it names a lever, agent, or dollar amount. Takes ~7-9s on load (Genie round-trip);
  **Refresh** re-runs it.
- **Grain selector** (Monthly / Quarterly / Annual) — re-scopes the KPI cards,
  the secondary metrics, the Revenue-vs-Expenses chart, **and** the briefing,
  all together. Changing grain rewrites the briefing for that period.
- KPI cards (revenue, expenses, net income, forecast accuracy), Revenue vs
  Expenses line (with forecast tail), Expense breakdown donut.
- "Open in Databricks" → the live Lakeview dashboard.

**Talking point:** "It opens by telling me the story and the one thing to do
about it — not just a wall of tiles."

---

### 2. Forecast  (Act 1)
**Purpose:** rolling 12-month NOI trajectory + forecast accuracy.
**Things to know:** NOI actuals + dashed forecast tail; accuracy table by
category (green ≥97%, gold ≥93%, coral below). Headline: ~96% trailing accuracy,
"Prophet + agents" ensemble.

---

### 3. Expenses  (Act 1)
**Purpose:** where the money goes. Expense by market & category, KPIs, category
breakdown. Use it to set up a budget-breach story that you then resolve in Insights.

---

### 4. Scenarios  (Act 2 — the rapid-iteration act)
**Purpose:** model "what if" and reproject NOI instantly.

**What to show:**
- **Levers** (left) — drag them, or use the **Scenario Copilot** (plain English:
  *"what if occupancy drops 2pp and maintenance rises 10%?"*). Copilot =
  Claude + `query_financials` (fast SQL) + `ask_genie` (governed deep-dive).
- **Live projections** (right) — projected revenue/expenses/net-income impact
  update on every lever change.
- **Base vs projected NOI forecast** (line chart) — baseline plan vs the active
  scenario over 8 quarters; the shaded band is the cumulative difference. Lines
  **overlap when no levers are changed** and **fan apart** as you change them.
- **Sensitivity heatmap** + **Monte Carlo** (1,000 paths, P10/P50/P90) when you
  hit **Run agents**.

**KEY LEVERS (what actually moves the forecast — calibrated to real Vantage economics):**

| Lever | Impact | Effect on chart |
|---|---|---|
| **Annual growth rate** | **Dominant** (12% ≈ +$5.6M rev/qtr) | changes the *slope* → lines fan apart over time |
| **Occupancy change** | 2pp ≈ ±$1.0M rev | shifts the revenue line up/down |
| **Rent escalation** | 3% ≈ +$1.1M rev | shifts the line up |
| **Maintenance cost** | 10% ≈ +$1.8M exp | main expense lever, pushes NOI down |
| G&A efficiency | minor (~$0.4M/10%) | small |
| Capex / property | minor | small |

**Demo moves that look dramatic & realistic:**
- *Stress:* growth **8%**, occupancy **−3pp**, maintenance **+15%** → scenario
  line drops well below base and fans downward (~$4M+ gap by Q8).
- *Upside:* growth **16%**, rent **+6%** → strong upward fan.

**Heads-up / honest caveat:** growth currently scales *revenue only*, so NOI
margin expands as you raise growth (a known simplification — can be changed if
asked). Don't oversell margin expansion from the growth lever alone.

---

### 5. Insights  (Act 3 — prescriptive)
**Purpose:** AI surfaces the issues **and recommends the fix.**

**What to show:**
- **Recommended mitigations** (top panel, NEW) — the prescriptive headline.
  Turns the raw insights into a ranked action list, each tied to the **agent that
  can execute it**, with a one-click run button:
  - Budget breach → *Reallocate budget…* → **Budget Watchdog** drafts the memo
  - Anomaly → *Investigate…* → **Anomaly Detector** runs triage
  - If breaches exist → *Re-baseline forecast & brief the board* → **Report Narrator**
  - Shows total NOI at stake (sum of overages).
- **Insight feed** — filter pills (All / Budget / Anomaly / Narrative); each card
  is **clickable**.
- **Detail modal** — description, key facts, a tailored chart, and an **agent
  connection** panel: **Re-run agent** + **✨ Explain this insight** (Genie grounds
  the data, Claude narrates → "Genie + Claude · grounded in the Vantage space").

**Talking point:** "It doesn't just flag the problem — it tells me the fix and
gives me the button to make an agent do it."

---

### 6. Agent Tools  (Act 3 — the execution layer)
**Purpose:** the catalog of AI agents that *do the work*.
**Things to know:** searchable/filterable tool grid. Live tools route through the
**Report Drafter** → branded, exportable **PDF** (Investor supplemental, Board
narrative, Expense variance, Acquisition memo). Scenario Planner links to the
Scenarios tab. Other tiles are design prototypes (clearly labeled).

**The 7 agents:**
| Agent | What it does | Cadence |
|---|---|---|
| Property data sync | the property ERP+the rent-roll system → Delta, reconcile ledger | Nightly |
| Scenario agent | Lever/NL → reproject + Monte Carlo + narrative | On lever change |
| Anomaly detector | z-score + isolation forest on the txn feed | Continuous |
| Budget watchdog | actuals vs budget, flag >5%, draft reallocation | Every 6h |
| Report narrator | top-3 variances → board narrative → distribute | Weekly + on demand |
| Acquisition screener | MLS scan vs 5.5% cap-rate hurdle, rank top 20 | Weekly |
| Investor reporting | full IR supplemental w/ CFO approval gate | Quarterly |

---

### Secondary tabs
History (agent run log), Alerts, Properties. Integrations & Settings are
placeholders.

### The persistent assistant (bottom-right ✨)
"Vantage Finance AI" popup — **Claude Sonnet 4.6 + tools**: `query_financials`
(SQL), `trigger_agent`, `apply_scenario_levers`, `get_budget_alerts`. This one
runs SQL directly (fast), *not* Genie. Renders markdown (tables, callouts).

---

## Suggested demo script (~7 min)

1. **Overview (1 min)** — "It opens with a briefing, not a wall of tiles." Read
   the headline + **Recommended action**. Flip the **grain** to Quarterly; watch
   the KPIs, chart, and briefing all re-scope.
2. **Forecast / Expenses (1 min)** — ~96% forecast accuracy; point at a category
   running hot to tee up the problem.
3. **Scenarios (2 min)** — type a plain-English what-if into the Copilot, or drag
   **growth + occupancy + maintenance**. Watch NOI reproject and the base-vs-
   scenario lines fan apart. Hit **Run agents** for the Monte Carlo band.
   "Minutes, not a week of spreadsheet work."
4. **Insights (2 min)** — the payoff. Start at **Recommended mitigations**: "it's
   already told me the three things to do and which agent does each." Click
   **Draft reallocation memo** → Budget Watchdog runs. Open an insight →
   **Explain this insight** (Genie + Claude) for the grounded why.
5. **Agent Tools (1 min)** — "and here's the bench of agents doing the work" —
   generate a board narrative or investor PDF to close.

**Closing line:** "Descriptive dashboards are table stakes. The differentiator is
that this app is *prescriptive* — every screen ends in a recommended next step,
and an agent is one click from executing it."

---

## Questions to ask the AI

**Where:** the persistent **✨ Vantage Finance AI** popup (bottom-right, on every tab),
and the **Scenario Copilot** on the Scenarios tab. The popup is Claude Sonnet 4.6
with tools — it can **query data (SQL), trigger agents, run scenarios, and pull
budget alerts**, then format the answer (tables, callouts) in markdown.

### Commonly asked (the built-in suggestion chips)
- "What is the Q3 NOI forecast?"
- "Which markets are over budget?"
- "What if occupancy drops 2pp and maintenance rises 10%?"
- "Run the acquisition screener for Atlanta"
- "Generate this week's board narrative"
- "Show me the latest anomaly alerts"

### Arbitrary-grain / "we don't have a dashboard for that" questions
These hit dimensions the fixed dashboards never expose (vendor, vintage, sq ft,
bedrooms, per-home) — the strongest proof of self-serve granularity:
- **"Which maintenance vendors appear across the most markets, and what's their total spend?"** — `vendor` exists in the GL but is shown on no screen. *(best wow-factor)*
- **"What's our expense-to-revenue ratio for homes built before 2010 versus 2010 and later?"** — a vintage-cohort cut.
- **"Rank markets by revenue per square foot."** — an unusual denominator (`sq_ft`).
- "Average rent by number of bedrooms."
- "What share of total expenses comes from the top 10 highest-spend properties?"

### Scenario / planning (natural language → levers)
- "What if we push rent escalation to 6% but occupancy slips 1.5pp?"
- "Model a downside: growth 8%, maintenance +15%, occupancy −3pp."
- "Which lever recovers the most NOI from here?"

### Diagnose & act (prescriptive — leads into agents)
- "Why is Atlanta R&M over budget, and what should we do?"
- "Draft a reallocation memo for the worst budget breach." *(triggers Budget Watchdog)*
- "Summarize the top 3 variances for the board." *(triggers Report Narrator)*

### What it *can't* answer (yet — needs the data-enrichment phase)
Cohorts like **"homes turned this quarter / sold last quarter,"** **same-store**, and
**region** rollups need the `property_events` table + cohort/region columns. Don't
demo these until that phase lands.

---

## Gotchas / FAQ
- **"Genie + Claude" vs "Claude" label:** if you only ever see "Claude," Genie
  didn't answer in time (cold warehouse) or the **app service principal lacks
  access to the Genie space** — verify that grant.
- **First briefing is slow (~8s):** that's the Genie round-trip; it's wrapped in
  a spinner and won't block the rest of the page.
- **Charts:** all set `responsive:True` so they re-fit on tab switches (fixed a
  prior layout-on-navigation issue).
- **Scenario math** is a calibrated illustrative model, not a month-by-month
  re-forecast; numbers are consistent across KPIs, heatmap, Monte Carlo, and the
  chart because they share `ScenarioAgent._project`.
