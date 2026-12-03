# NextGen Life — Financial Close Management Platform: Demo Script

## Overview

This document is a **~5-minute SA talk track** for the NextGen Life Financial Close Management Platform demo. The demo targets a **CFO / Controller audience** at a life insurance carrier and is delivered through a **Databricks App** — a multi-persona, role-tailored front end built on top of Databricks Serverless Data Pipelines (SDP/Delta Live Tables), Mosaic AI, AI/BI Dashboards, and Genie.

> **Fictitious carrier:** NextGen Life Insurance Co. (illustrative example — $50B life carrier)
> **Demo scenario:** Day 6 of a 7-day financial close (legacy baseline: 15 days)
> **Pre-requisites before presenting:** Synthetic data generated, SDP pipeline run, Databricks App deployed and healthy

---

## The Narrative in One Sentence

> *A life insurance carrier replaced spreadsheet-based financial close with automated Databricks pipelines, an AI exception agent, and persona-specific views — compressing the close cycle from 15 days to 7 days.*

---

## Demo Script: ~5-Minute Walk-Through

---

### Step 1 — Set the Stage (60 seconds)

**What to do:** Start with the app closed. No screen sharing yet, or show a blank slide.

**What to say:**

> "Let me describe a scene that's familiar to any life insurance CFO.
>
> It's Day 9 of your 15-day close cycle. Your board package is due in 6 days. You have source systems feeding into a spreadsheet reconciliation that a senior analyst has been building since Day 1.
>
> Then your controller sends you a message: *'There's a $2.3 million reinsurance break. We need to find it, diagnose it, and fix it before we can close.'*
>
> That single break costs you 2–3 days. Your analyst spends half a day cross-referencing treaty documents and bordereaux emails. Your actuary re-runs reserves. Your board package slips.
>
> This is how most life carriers close today — 12 to 18 business days, every quarter. I'm going to show you what it looks like when you don't have to do that."

**Value to emphasize:** The status quo is painful, manual, and expensive. The audience should feel the problem before seeing the solution.

---

### Step 2 — Open the App: Persona Landing Page (30 seconds)

**What to do:** Open the Databricks App. Show the landing page with the persona selector.

**What to say:**

> "Instead of showing you notebooks and pipelines, I want to show you this the way your people actually experience it.
>
> One platform. Four roles. Each person sees exactly what they need.
>
> The CFO sees close status and can ask plain-English questions. The Controller owns the close end-to-end. The Chief Actuary gets the LDTI roll-forward. Finance Engineering monitors and triggers the pipelines.
>
> Let's start where the CFO starts — every morning of close."

**Value to emphasize:** Databricks is not just a data engineering platform — it delivers role-appropriate experiences to business users through **Databricks Apps**, all on the same underlying data and compute.

---

### Step 3 — CFO View: Close Dashboard (60 seconds)

**What to do:** Click the CFO persona. The landing view shows KPI tiles and a workstream health table. Point to the KPI tiles, then the workstream table, then click through to the embedded AI/BI Dashboard.

**What to say:**

> "Day 6. We're on track for a 7-day close. The legacy baseline was 15 days — eight days saved, every quarter, compounding.
>
> Total break exposure: $3.8 million. The AI has already resolved 40% of that automatically. Three breaks still need human judgment. The biggest is a $2.1 million reinsurance item — we'll come back to it.
>
> Every workstream, every owner, every SLA — live. Investment accrual is amber: a custodian hasn't reported on a private credit position yet. The CFO can see this at 6am before the morning standup. No analyst in the loop.
>
> And if they want to drill deeper — reinsurance variance by treaty, LDTI waterfall, day-over-day close progress — here's the full **AI/BI Dashboard**. Five pages. All live Delta data. Same data the pipeline just refreshed."

**Value to emphasize:** The CFO gets a real-time, trusted view of close status — not a stale email from an analyst. The AI/BI Dashboard is powered by Gold-layer Delta tables produced by the SDP pipeline, so it's always current.

---

### Step 4 — CFO Genie: Natural Language Queries (45 seconds)

**What to do:** Navigate to the Genie view within the CFO persona. Type one or two natural language questions. Show the response and optionally expand the generated SQL.

**Suggested questions to type:**
- *"Which workstreams are at risk of missing their day target?"*
- *"Show me the reinsurance variance by treaty."*

**What to say:**

> "This is not a BI dashboard that requires training. Plain-English questions, answered against the live Delta tables.
>
> 'Which workstreams are at risk?' — Investment accrual. The custodian hasn't confirmed a private credit position. Flagged automatically.
>
> 'Show me reinsurance variance by treaty' — there it is. One treaty with a $2.1 million net variance. Your CFO can ask this at 6am. **Genie handles the SQL. The CFO never sees it.**"

**Value to emphasize:** **AI/BI Genie** democratizes data access for finance executives. No SQL training required. The same Gold-layer tables that power the dashboard answer natural language questions — one data asset, multiple consumption surfaces.

---

### Step 5 — Controller View: AI Exception Agent (90 seconds)

**What to do:** Navigate back to the landing page, select the Controller persona, then open the Exception Agent view. Click on the largest open break in the list. Click "Investigate with AI Agent." Narrate the tool calls as they stream.

**What to say:**

> "Now let's switch to the Controller — the person who actually has to fix the $2.1 million break.
>
> Five breaks. Three open, two auto-resolved by the AI. The big one is the treaty mapping error.
>
> The Controller selects it and asks the AI agent to investigate.
>
> Watch what happens: the agent makes its first tool call — it queries the break record from the Delta table. Gets the break type, amount, reference IDs.
>
> Second call — it looks up the treaty master data. Quota share, 30% cession, mortality lines.
>
> Third call — it cross-references the claim against the reinsurer bordereaux. And here it is: our internal ledger shows the claim ceded under one treaty — Hannover Re, quota share. But the reinsurer's bordereaux reports the same claim settled under a different treaty — Munich Re, excess of loss.
>
> That's the root cause. The claim was allocated to the wrong treaty at settlement. The dollar amount matches exactly.
>
> The agent drafts the journal entry and resolution memo — ready for the Controller to review and approve. Audit trail built in: data source, model, timestamp, Delta version.
>
> **This used to take a senior analyst half a day.** Cross-referencing a treaty PDF, emailing the reinsurer, building the journal entry in Excel. The agent just did it in 60 seconds."

**Value to emphasize:** **Mosaic AI** (tool-calling agent backed by a foundation model via Model Serving) queries live Delta tables, cross-references multiple data sources, and produces a controller-ready resolution memo — all within the Databricks security perimeter. No data leaves the platform.

---

### Step 6 — Sign-Off: The Compounding Effect (30 seconds)

**What to do:** Return to the landing page or close the app. Speak directly to the audience.

**What to say:**

> "Here's the compounding effect. In the first quarter you run this, you save 8 days on the close cycle. But the real value is what your people do with those 8 days — more robust analysis, earlier board visibility, less weekend close work, lower audit cost.
>
> The question I'd ask your Controller is: *how much analyst time went into reinsurance reconciliation last quarter?* That number is your pilot ROI baseline.
>
> We're proposing a 90-day pilot starting with reinsurance reconciliation — the highest-value use case because it's where the biggest breaks live. You get the SDP pipeline, the exception agent, and the Genie room running against your own data in 90 days."

**Value to emphasize:** This is not a one-time project — it's a quarterly compounding return. The pilot is scoped, low-risk, and starts with the highest-ROI workstream.

---

## Key Metrics to Cite (Illustrative — from Demo Scenario)

| Metric | Legacy | With Databricks |
|---|---|---|
| Close cycle | 15 business days | 7 business days |
| Reinsurance reconciliation | 3 days | Hours (automated SDP pipeline) |
| LDTI / CSM calculation | 72 hours | 4 hours (parallel Spark across cohorts) |
| Exception diagnosis | 4 hours (analyst) | ~60 seconds (AI agent) |
| Auto-resolution rate | 0% | ~40% of breaks |

---

## Databricks Products Demonstrated

| Product | Where It Appears in the Demo |
|---|---|
| **Serverless Data Pipelines (Delta Live Tables)** | Bronze → Silver → Gold pipeline; break detection; workstream status |
| **Unity Catalog** | Governed Gold-layer tables; audit trail; Delta time-travel for external auditors |
| **Mosaic AI / Model Serving** | Exception agent tool-calling loop; foundation model inference within the security perimeter |
| **AI/BI Dashboard (Lakeview)** | Five-page close dashboard embedded in the CFO view |
| **AI/BI Genie** | Natural language queries against Gold-layer Delta tables in the CFO view |
| **Databricks Apps** | Multi-persona front end; role-tailored views for CFO, Controller, Actuary, Engineering |
| **Serverless Compute** | All pipelines and jobs run serverless — no cluster management |

---

## Objection Handling (Quick Reference)

| Objection | Response |
|---|---|
| "We're on SAP — can this connect?" | SDP with Auto Loader connects to SAP via JDBC, file drops, or Change Data Feed. |
| "Our actuarial system is AXIS/Prophet — can it integrate?" | Yes — AXIS outputs to flat files or Delta; ingested as a Bronze source. The Silver reconciliation logic is system-agnostic. |
| "What about our external auditors?" | Unity Catalog audit logs and Delta time-travel let you reproduce any balance at any point in time — purpose-built for external audit. |
| "We have data governance concerns." | The agent never sends data outside the Databricks security perimeter. All model calls go through Model Serving — your data stays in your environment. |
| "Why an app instead of notebooks?" | Notebooks are for engineers. The CFO doesn't need to know what a notebook is. The app gives each persona exactly the view they need — same underlying platform, different surfaces. |
| "How long does this really take to build?" | The pilot framework — reinsurance reconciliation plus exception agent — is 8–12 weeks for a named carrier. |