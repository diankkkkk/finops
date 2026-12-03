# Research & Demand Intelligence — Demo Script

## Overview

**Demo:** Investment Research & Demand Intelligence
**Audience:** Research, coverage, and asset-management leadership; CDO/VP Data; sales leadership and relationship managers
**Duration:** ~5 minutes
**Format:** Live walkthrough of a running Databricks App

---

## The One-Line Pitch

> "This is the research and coverage desk's cockpit — see where client demand is and where it's going, find the next cross-sell, and get a first-draft research note in one click, all on data the firm already has, governed end to end."

---

## The Problem (Set the Stage — 30 seconds)

Before opening the app, frame the pain:

> "Research, coverage, and asset-management teams sit on a goldmine — their firm's own executed client flow. What clients actually trade, where, and how much. But in practice, almost nobody turns that into forward signal.
>
> Demand shifts go unnoticed. Nobody is watching the firm's flow by asset class in near-real time, so rotations — say, into Rates and out of Equities — are spotted late. Cross-sell whitespace is invisible. No one systematically compares a client to its peers to see which products it *should* be trading but isn't. And research notes take hours — turning a 10-K into a house-style, citation-grounded first draft is manual, slow, and inconsistent.
>
> What we built is a single workspace that solves all three of those problems, on data the firm already has."

---

## Step 1 — The Landing Page (30 seconds)

**What to show:** The animated landing screen — the architecture flow diagram and the "Enter workspace" button.

> "When the analyst opens the app, they land here. This is a Databricks App — React frontend, FastAPI backend, SSO-gated to workspace users. No separate login, no data movement.
>
> The architecture diagram tells the whole story in one frame: the firm's governed data in Unity Catalog flows through Databricks AI — AI Functions, Vector Search, Foundation Model APIs, AI/BI Genie — and out the other side as market research. Governed end to end. Let's go in."

**Click:** "Enter workspace."

---

## Step 2 — Market Pulse & Priority Alert (30 seconds)

**What to show:** The Market Pulse band at the top, then the priority alert banner.

> "The first thing the analyst sees is the Market Pulse band — live KPI tiles with sparklines. S&P, rates, VIX, net client flow, RFQ volume. In production this streams continuously through Lakeflow Declarative Pipelines and Structured Streaming into Delta tables in Unity Catalog. The same governed layer that powers everything else.
>
> But more importantly — there's already an alert waiting. This is the 'ready before you log in' moment. A serverless Lakeflow job ran this morning, aggregated overnight trade flow, checked covenant materiality, and drafted this alert before the analyst touched their keyboard."

**Point to the alert:** Covenant headroom compressed, consecutive net-sell sessions in client flow, client exposure flagged, draft note ready.

> "This is the proactive signal. The firm's own flow data, combined with SEC filing analysis, surfacing a risk the analyst needs to act on today."

---

## Step 3 — Demand Intelligence (60 seconds)

**What to show:** The Demand Intelligence section — the asset-class demand bars, then the forecast chart.

**Click:** "Demand Intelligence" in the section nav.

> "This is the primary centerpiece. Executed client flow — the firm's own trade data — turned into a demand picture by asset class. Traded notional, trade count, and trend versus the prior window. You can see at a glance where demand is rotating."

**Point to the trend arrows on the bars.**

> "But the real story is the forward curve."

**Point to the Demand Forecast panel.**

> "This is `ai_forecast` — a Databricks AI Function called in governed SQL over the executed-flow Delta tables. It returns a daily forward demand curve with a lo/hi confidence band. No separate modeling pipeline. No Python notebook. Just a SQL function over the lakehouse. The analyst can switch asset classes with one click and see where demand is heading."

**Click a different asset class tab to show the chart updating.**

> "Below that, flow concentration by venue and region, and by client segment — who is driving demand and where it clears."

---

## Step 4 — Opportunities / Cross-Sell (45 seconds)

**What to show:** The Opportunities section — the ranked whitespace table, then a client detail panel.

**Click:** "Opportunities" in the section nav.

> "The downstream payoff. Every client is scored against its peers using `ai_query` — a Databricks AI Function running over the client flow and revenue tables in Unity Catalog. It compares each client's products against peer penetration, scores propensity, and drafts the recommendation and rationale as governed SQL."

**Point to the ranked table — propensity scores, estimated opportunity.**

> "Ranked by propensity score. The top client has a high propensity score and a meaningful estimated annual opportunity. Click them."

**Click the top client row.**

> "The detail panel shows the recommendation, the rationale, peer penetration — what percentage of comparable clients in this segment already trade this product — and the whitespace. One click."

**Click "Draft outreach."**

> "A model-routed outreach note, generated live through Databricks Model Serving. Grounded in the actual trading behavior. The coverage rep gets a first draft in seconds, not hours."

---

## Step 5 — Coverage & Filings (45 seconds)

**What to show:** The Coverage & Filings section — the covered list, then a company deep-dive.

**Click:** "Coverage & Filings" in the section nav.

> "The external augmentation layer. Real SEC 10-K and 10-Q filings, downloaded from EDGAR, parsed and chunked, indexed in Databricks Vector Search with embeddings. Every covered name is scored with AI Functions — `ai_query` and `ai_analyze_sentiment` running as governed SQL across the full universe."

**Point to the AI signal badges on the covered list.**

> "Management tone, guidance direction, filing sentiment — derived from the actual filing text, not a vendor feed."

**Click the flagged company at the top of the list.**

> "The deep-dive. An AI summary grounded in the filing findings, with inline citations — click any citation chip to expand the source paragraph. Client flow overlay. Materiality flags. And one click to get a first-draft research note."

**Click "Draft research note."**

> "The note is pre-generated by a scheduled job — it's already there, instantly. Or the analyst can regenerate it live with any model. The model is a swappable component — we'll come back to that."

---

## Step 6 — Research Agent (Genie) (30 seconds)

**What to show:** The Research Agent chat panel.

**Click:** "Ask the Research Agent" launcher.

> "Ask anything in plain English. AI/BI Genie translates the question into governed SQL over the demand and flow data and returns the answer with the exact query it ran. No SQL skills required, no waiting on a data team."

**Type or click a suggested question:** *"Which client segment drives the most Rates flow?"*

> "The answer comes back with the generated SQL — fully transparent and auditable. Every answer respects the same governance, lineage, and permissions as the rest of the platform."

---

## Step 7 — Brief Studio (30 seconds)

**What to show:** The Brief Studio section.

**Click:** "Brief Studio" in the section nav.

> "The Brief Studio promotes the one-off demand brief into a managed library. Pick a model, add context — say, 'focus on EM FX and rates demand into quarter-end' — and generate."

**Click a suggested brief template to pre-fill the form, then click "Generate."**

> "The brief is generated live, grounded on the same demand picture and forward forecast we just saw. And then — this is the governance story — it's written as markdown to a Unity Catalog Volume and recorded in a `brief_library` table. It's a governed artifact. The desk can revisit it, the lineage is tracked, and it's auditable."

**Point to the volume path shown in the brief view.**

---

## Step 8 — Governance (30 seconds)

**What to show:** The Governance section — the side-by-side entitled vs. governed view.

**Click:** "Governance" in the section nav (or navigate to it).

> "This is the credibility beat for the CDO. The same account table, read two ways. The research desk — entitled — sees the full client book, real names, all regions. An un-entitled business-side principal sees PII masked to a stable pseudonym and only the rows their desk is permitted."

**Point to the row count difference and the masked names.**

> "The full book has around 160 accounts. The business-side view shows around 41 — the row-filter effect. And the names are masked. This is enforced by Unity Catalog column-mask and row-filter functions applied to the account table. Not in the app. Not in a middleware layer. In the governance layer. The app issues one query; the masking and the row reduction happen inside Unity Catalog."

---

## Step 9 — Model Agnosticism (15 seconds)

**What to show:** The model selector in the top bar.

> "One last thing. Every generative surface in this workspace — notes, briefs, outreach — routes through Databricks Model Serving and the AI Gateway. The model is a swappable component. This selector lists only the endpoints that are live and ready in this workspace."

**Click the model selector to show the dropdown.**

> "Claude, GPT, Llama — swap the model without changing the app. One governed interface, unified auth, rate limits, and usage tracking. The firm is never locked to a single provider."

---

## Closing (15 seconds)

> "So what did we just see? The firm's own executed client flow — data it already has — turned into a demand picture, a forward forecast, ranked cross-sell whitespace, citation-grounded research notes, and a governed brief library. All on Databricks. All governed by Unity Catalog. All in one workspace the analyst opens in the morning and finds already populated.
>
> The research desk's cockpit. Where demand is, where it's going, and what to do about it."

---

## Key Value Points to Reinforce Throughout

| Moment | Value to Emphasize |
|---|---|
| Priority alert | "Ready before you log in" — proactive, not reactive |
| `ai_forecast` curve | AI Functions in SQL — no separate modeling pipeline |
| Cross-sell scorecard | The firm's own flow data as a commercial signal |
| Citation chips | Every AI claim is grounded and traceable |
| Brief Studio + Volume path | Governed artifacts — not just outputs, but auditable records |
| Governance side-by-side | Enforced in Unity Catalog, not in the app |
| Model selector | Model-agnostic — no vendor lock-in |

---

## Fallback / If Something Doesn't Load

- The priority alert and draft notes are pre-computed by a scheduled job — they load instantly even if the model endpoint is slow.
- The demand summary and forecast charts query the serverless warehouse directly — if a chart is slow, narrate what it will show while it loads.
- The Terminal view (toggle in the top bar) provides the same data in a Bloomberg-style monospace layout — useful as a visual contrast or if the Intelligence view has a rendering issue.
- Suggested Genie questions are pre-seeded in the chat panel — click one rather than typing to avoid latency on a first query.