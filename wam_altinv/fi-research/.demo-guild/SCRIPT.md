# FI Research Intelligence Platform — Demo Script

## Overview

This is a ~5-minute walkthrough for a **fixed income quant research audience** at a large asset manager or insurance company. The narrative follows a single, coherent credit story — **Boeing as a deteriorating credit, Microsoft as the stable control** — across four capability screens, all running live on Databricks. The goal is to show how Databricks unifies siloed research workflows into one governed, AI-augmented platform and compresses the per-issuer research cycle from roughly two weeks of manual work to minutes.

---

## The Narrative Hook (30 seconds — before touching the app)

**What to say:**

> "Every quant credit team I talk to has the same problem: the data is everywhere and the workflow is nowhere. You've got Bloomberg for spreads, a shared drive for filings, a Python notebook for your factor model, and a spreadsheet for portfolio construction — and none of it talks to each other. When a credit deteriorates, you find out late, you scramble to reconstruct the story, and by the time you've got a recommendation in front of the PM, the market has already moved.
>
> Today I want to show you what that workflow looks like when it runs on a single governed platform. We're going to follow one credit — Boeing — from the first whisper of deterioration in an SEC filing all the way through a live strategy breach and an AI-generated rebalance recommendation. Everything you're about to see is live data, live agents, live models."

**Value to emphasize:** The pain is not a data problem — it's a *workflow fragmentation* problem. Databricks solves it by being the single platform for structured data, unstructured documents, ML experimentation, and agentic orchestration.

---

## Step 1 — Home Screen: Set the Stage (30 seconds)

**What to show:** Navigate to the application home page. Point out the four use-case tiles in the sidebar: Research Accelerator, Strategy Sentinel, Alternative Signal Engine, Portfolio Construction.

**What to say:**

> "This is a Databricks App — a full-stack React application deployed directly on the platform, authenticated through Unity Catalog, with no separate infrastructure to manage. The sidebar gives you the four research workflows we're going to walk through. Notice the architecture bar at the top of each screen — every chip there is a live link to the actual Databricks asset backing that screen. This is not a mock."

**Value to emphasize:** Databricks Apps means the analytics layer and the application layer share the same governance boundary. No data leaves the platform to power the UI.

---

## Step 2 — Alternative Signal Engine: Where the Signal Comes From (90 seconds)

**What to show:** Navigate to the **Alternative Signal Engine** screen. Show the Datasets tab first — point to the NLP signal extraction pipeline over real SEC EDGAR 8-K and 10-K filings and FOMC minutes. Then switch to the Genie Room tab embedded in the screen.

**What to say:**

> "Let's start with the raw material. This screen ingests real SEC EDGAR filings — 8-Ks, 10-Ks — plus Federal Reserve FOMC minutes, and runs NLP extraction to produce sentiment scores, event categorization, and cross-source agreement signals. All of that lands in Delta tables in Unity Catalog.
>
> The key insight here is the timeline. Boeing's door-plug incident shows up as a negative sentiment signal in an 8-K filing in early 2024 — roughly two quarters before the credit rating agencies put the name on CreditWatch. That's the alpha the old workflow misses.
>
> Now watch this — I can open a Genie room right here inside the application and ask a natural-language question against those signal tables."

*[Type a question such as: "Show me Boeing's management tone trend by quarter compared to Microsoft."]*

> "Genie translates that into SQL against the live Delta tables, returns the result, and I can iterate. No SQL knowledge required for the analyst. The data never left Unity Catalog."

**Value to emphasize:** AI/BI Genie embedded in a custom application. Unstructured document ingestion (SEC EDGAR, FOMC) fused with structured market data in a single governed schema. The NLP signal is *quantified* — not just a qualitative read.

---

## Step 3 — Research Accelerator: Proving the Signal Has Lift (75 seconds)

**What to show:** Navigate to the **Research Accelerator** screen. Show the experiment grid — 72 MLflow runs across configurations (universe, lookback window, signal blend, NLP on/off). Highlight the champion model card. Show the factor attribution chart and the backtest equity curve.

**What to say:**

> "Now we need to prove that NLP signal actually improves the factor model — not just in a backtest we designed to win, but across a systematic sweep. This screen shows 72 MLflow experiment runs, each varying the asset universe, lookback window, signal blend, and whether NLP is on or off. Every run is logged to MLflow, tracked in Unity Catalog, and queryable from this interface.
>
> The certified champion model — the one with NLP enabled, blended signal, 90-day lookback — achieves a Sharpe ratio of 0.978. The signal-free baseline sits materially below that. The lift is real, it's reproducible, and it's registered as a versioned model in Unity Catalog with a Champion alias.
>
> What I want you to notice is the research memory panel. Every experiment, every annotation, every decision is persisted — not in a notebook comment that gets lost, but in a queryable Delta table. When a new analyst joins the team, the institutional knowledge is still there."

**Value to emphasize:** MLflow experiment tracking at scale. Unity Catalog model registry with versioning and aliases. Persistent, queryable research memory — the antidote to institutional knowledge loss. The NLP signal delivers measurable, auditable lift.

---

## Step 4 — Strategy Sentinel: The Breach Surfaces in Real Time (75 seconds)

**What to show:** Navigate to the **Strategy Sentinel** screen. Show the strategy cards — point to the active strategy flagged in red. Click into the Boeing breach detail. Show the MAS supervisor chat panel firing the breach cascade: detect → constraint check → root-cause → evidence → recommendation.

**What to say:**

> "Fast-forward to today — our demo anchor date is June 3rd, 2026. Boeing has just crossed the IG-to-HY boundary. The active strategy running this portfolio has an IG-only constraint in its Investment Policy Statement. That constraint is now breached.
>
> The Sentinel screen runs continuous surveillance across all strategies. The moment the breach fires, a Multi-Agent Supervisor kicks off a cascade — it detects the breach, checks the IPS constraint, pulls the root-cause evidence from the filing history we just saw, and generates a maker-checker escalation memo. Watch the chat panel."

*[Show the MAS supervisor streaming its response — breach diagnosis, evidence citations from Boeing 8-K filings, recommended action.]*

> "The PM doesn't have to go find this. It comes to them, with citations, with a recommended action, and with a full audit trail. The escalation is logged to Lakebase — Databricks' managed Postgres — so the compliance team has a timestamped record of every decision."

**Value to emphasize:** Mosaic AI Multi-Agent Supervisor orchestrating a real breach workflow. Knowledge Assistant citing actual SEC filings. Lakebase for OLTP audit state alongside Delta Lake for analytics — both on the same platform. Maker-checker governance built in.

---

## Step 5 — Portfolio Construction Agent: From Breach to Rebalance (60 seconds)

**What to show:** Navigate to the **Portfolio Construction** screen. Show the PM defining a construction problem in natural language. Walk through the agent's five-step flow: Define → Constrain → Solve → Validate → Explain. Show the rebalance options radar chart and the stress test results.

**What to say:**

> "The breach has been diagnosed. Now the PM needs to act. Instead of handing this off to a quant to run an optimizer overnight, the PM types their intent in plain English — something like: 'Remove Boeing from the IG sleeve, minimize tracking error, keep duration within 0.25 years of benchmark, and stay within the IPS concentration limits.'
>
> The construction agent takes that, maps it to formal constraints, runs the optimizer against the live holdings and benchmark data in Unity Catalog, validates the output against the IPS, and explains the recommendation. The radar chart here compares three rebalance options across VaR reduction, rating quality, turnover, tracking error, and concentration. The agent recommends the option that best balances all five dimensions.
>
> The entire Define-Constrain-Solve-Validate-Explain loop runs in minutes, not overnight."

**Value to emphasize:** Agentic portfolio construction grounded in live Unity Catalog data. IPS constraints enforced programmatically. The PM stays in the loop — the agent explains its reasoning, it doesn't just hand back a weight vector.

---

## Closing: The Platform Story (30 seconds)

**What to say:**

> "What you just saw is one credit story — Boeing — told across four workflows that used to live in four different tools. The NLP signal from the filing ingestion fed the factor model. The factor model's output fed the surveillance layer. The surveillance layer triggered the construction agent. And every step — every table, every model version, every escalation — is governed by Unity Catalog, auditable, and reproducible.
>
> That's the Databricks value proposition for fixed income research: not a point solution for one of these problems, but a single platform that connects all of them. The research cycle that used to take two weeks now takes minutes — and you catch the fallen angel two quarters early instead of two days late."

**Value to emphasize:** Platform unification across Delta Lake, MLflow, Mosaic AI Agents, AI/BI Genie, Lakebase, and Databricks Apps. Governance through Unity Catalog end-to-end. Measurable business outcome: earlier signal, faster workflow, auditable decisions.

---

## Presenter Notes

| Moment | Tip |
|---|---|
| Genie demo | Have a question pre-typed; Genie cold-start can take a few seconds on first query |
| MAS cascade | The supervisor streams token-by-token — let it run; the streaming itself is a product moment |
| MLflow grid | If the audience is technical, offer to drill into a specific run's parameters and metrics |
| Architecture bar chips | Click one live — it opens the actual Unity Catalog asset or endpoint in the workspace; reinforces "this is real" |
| Backtick key | Pressing the backtick (`` ` ``) key from anywhere in the app jumps to a full-screen architecture/hyperscale slide — useful for a hard pivot to the platform story |
| Time pressure | If running short, skip Step 3 (Research Accelerator) and reference the Sharpe lift verbally; Steps 2, 4, and 5 carry the narrative |