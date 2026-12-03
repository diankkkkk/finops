# Middle-Office Trade Reconciliation — Demo Script

## Overview

This is a ~5-minute walkthrough for a Solution Architect presenting the **Middle-Office Trade Reconciliation** demo to an alternative investment / wealth and asset management audience. The demo is a fully deployed **Databricks App** (FastAPI + React) backed by a **Lakeflow streaming pipeline**, a **Lakehouse//RT (Real-Time) warehouse**, **Genie**, and **Lakebase**. All data is synthetic and self-contained — nothing is downloaded or called outside Databricks.

---

## The Pain (Set the Stage — 30 seconds)

**What to say:**

> "Middle-office reconciliation is one of the most operationally intensive processes in a multi-manager or alternative investment platform. Every trade booked during the day has to be affirmed against eight external feeds — settlement agents, custodians, nostro cash statements, NYFIX confirmations, regulatory repositories, and more. Today, most firms do this in batch: they run a reconciliation job overnight, and the ops team arrives in the morning to a spreadsheet of breaks. By then, settlement deadlines are hours away, and the cost of a failed settlement — in penalties, in capital tied up, in regulatory exposure — is real.
>
> The question we're answering today is: what if reconciliation happened continuously, in real time, as each feed arrived? And what if the ops team had an AI-assisted interface to triage, investigate, and remediate breaks — all from a single pane of glass, built entirely on Databricks?"

---

## Step 1: The Live Dashboard — Real-Time Reconciliation in Motion (60 seconds)

**What to show:** Open the Databricks App. The header shows a live clock advancing in real time. The KPI strip at the top is updating.

**What to say:**

> "What you're looking at is a live reconciliation dashboard. The clock in the header is the actual trading-day clock — trades are streaming in right now, and each one is being reconciled against eight external feeds as those feeds arrive. This isn't a batch job that ran last night. This is continuous.
>
> The KPI strip at the top gives us the headline: total trades booked so far today, how many are fully reconciled, how many have open breaks, how many of those breaks are high-severity, and the total notional at risk. That last number — breaking notional — is the one that gets a CFO's attention. Right now we can see exactly how much capital is sitting behind unresolved discrepancies."

**Value to emphasize:** *Real-time visibility replaces overnight batch. The ops team knows about breaks as they happen, not the next morning.*

---

## Step 2: The Pod Distribution and Anomaly Chart — Risk Concentration at a Glance (45 seconds)

**What to show:** Point to the pod-risk distribution panel (beeswarm-style dot chart) and the 3-sigma control chart below it.

**What to say:**

> "This platform manages roughly 140 strategy pods — think of each pod as a portfolio manager's book within the multi-manager structure. The dot chart shows the break-rate distribution across all pods. Most pods cluster around the mean — that's normal noise. The red dots on the right are statistical outliers: pods whose break rate has exceeded the three-sigma threshold. Those are the ones that need attention today, and we can click into any of them to filter the entire dashboard to just that pod's trades.
>
> Below that is a 60-day control chart of the book's daily settlement failure rate. The red spikes are days where the failure rate exceeded the three-sigma band — statistically anomalous days. This is the kind of signal that used to require a quant analyst to build in a separate tool. Here it's computed continuously from the pipeline's output and surfaced directly in the ops interface."

**Value to emphasize:** *Statistical anomaly detection over streaming data, surfaced operationally — not in a separate analytics tool.*

---

## Step 3: The Trade Blotter — Drill Into a Break (60 seconds)

**What to show:** Click on a trade in the blotter that has a BREAK status. The detail panel expands below.

**What to say:**

> "The blotter shows every trade booked today, with its current reconciliation status. I'll click into one of the breaks. The detail panel shows us the eight reconciliation domains — internal front-to-back, NYFIX confirmation, settlement, custodian position, nostro cash, margin and collateral, valuation and P&L, and regulatory reporting. Each domain is a separate stream-stream join running in the Lakeflow pipeline. Green means the feed has arrived and matched. Red means a discrepancy was detected.
>
> For this trade, we can see the field-level diff: what our system recorded versus what the counterparty or agent sent back. The root cause code is already classified — quantity mismatch, price break, whatever it is — because the pipeline is doing that classification in real time as each check resolves."

**Value to emphasize:** *Eight independent reconciliation checks per trade, resolved continuously as feeds arrive. No manual triage to figure out which domain broke.*

---

## Step 4: AI-Assisted Next-Best-Action (60 seconds)

**What to show:** In the break detail panel, click the "Next Best Action" button for the failing domain. Watch the text stream in token by token.

**What to say:**

> "Now here's where it gets interesting for the ops team. Rather than having an analyst look up the break playbook, cross-reference the counterparty, and draft an outreach — we can ask the platform. I'll click 'Next Best Action' on this break.
>
> The response is streaming in right now — you can see it rendering token by token, which means the first guidance appears in under a second rather than waiting for the full response. The model has been grounded on the live trade data: the actual field values, the break description, the root cause code, and the remediation playbook for this reason code. It's not a generic answer — it's specific to this trade, this counterparty, this discrepancy.
>
> The ops team can edit the suggested note, then click to mark the break remediated. That event streams through the pipeline, and within seconds the trade's status updates across the dashboard."

**Value to emphasize:** *AI grounded on live operational data, not a generic chatbot. The remediation round-trip goes through the same streaming pipeline — it's not a side-channel write.*

---

## Step 5: Genie — Natural Language Q&A Over the Recon Data (45 seconds)

**What to show:** Open the Genie panel embedded in the app (the chat interface in the side panel).

**What to say:**

> "The ops team isn't always going to want to click through a UI. Sometimes they want to ask a question. The Genie panel here is connected directly to the live reconciliation tables — the same tables the dashboard reads. I can ask something like 'Which pods have the highest break rate in the settlement domain today?' or 'How many high-severity breaks are still open as of right now?' and Genie will write and execute the SQL against the live data.
>
> This is Databricks Genie, embedded inside the app. The tables it covers are the streaming reconciliation output, the break detail, the settlement readiness data, and the historical failure-rate series. The descriptions on those tables carry the business rules — what 'today' means in ET time, how to join breaks to remediations — so Genie generates correct SQL without the user needing to know the schema."

**Value to emphasize:** *Genie embedded in an operational app, grounded on live streaming data with business-rule-aware table descriptions.*

---

## Step 6: The Architecture — One Platform, End to End (45 seconds)

**What to show:** Navigate to the header links — the pipeline link opens the Lakeflow pipeline DAG in the Databricks workspace.

**What to say:**

> "Let me show you what's running underneath. This is the Lakeflow pipeline — eight independent stream-stream joins, one per reconciliation domain, all running continuously on serverless compute. The book stream leads; each feed stream joins against it within a 30-minute settlement window. As each join resolves, the result lands in the reconciliation results table, which the serving view reads in real time.
>
> The app's reads go through a Lakehouse Real-Time warehouse — this is the new Lakehouse//RT capability that answers queries in well under a second. That's what makes the dashboard feel live rather than laggy. Writes — remediations, AI function calls, Genie — go through a standard serverless SQL warehouse.
>
> The whole thing is deployed as a Databricks Asset Bundle: one command, one workspace, fifteen minutes from a clean clone to a fully running demo. The pipeline, the jobs, the app, the Genie space, the warehouse — all declarative, all version-controlled."

**Value to emphasize:** *Unified platform: streaming ingestion, real-time serving, AI, natural language — no stitching together separate tools. Deployed and operated as a single bundle.*

---

## Closing (30 seconds)

**What to say:**

> "What we've shown today is a middle-office reconciliation platform that moves from overnight batch to continuous real-time — with AI-assisted triage built in, not bolted on. The ops team sees breaks as they happen, gets guided remediation actions grounded on live data, and can ask natural language questions against the same tables the dashboard reads. And it all runs on a single Databricks platform, deployed in minutes.
>
> The question for your team is: what would it mean to know about a settlement break at 10am instead of 8am the next day? That's the conversation we'd like to have."

---

## Quick Reference: Key Databricks Products Demonstrated

| Capability | Product |
|---|---|
| Continuous feed reconciliation | **Lakeflow Pipelines** (streaming, serverless, Photon) |
| Sub-second dashboard reads | **Lakehouse//RT (Real-Time) warehouse** |
| Operational app | **Databricks Apps** (FastAPI + React) |
| AI next-best-action (streaming) | **Foundation Model APIs** via Model Serving |
| Natural language Q&A | **Genie** (embedded in app) |
| Case workflow state | **Lakebase** (managed Postgres) |
| Declarative deployment | **Databricks Asset Bundles** |
| Data governance | **Unity Catalog** |

---

## Presenter Notes

- **Live vs. EOD toggle:** The app supports two views — a live streaming view (trades trickle in as the day progresses) and a frozen end-of-day snapshot (complete, instant). For a demo where you want a full book visible immediately, use the EOD view; for a demo emphasizing real-time streaming, use the live view. The toggle is in the app header.
- **Pod filter:** Clicking any pod in the distribution chart filters the KPI strip, blotter, anomaly chart, and readiness rail to that pod's trades. This is a strong "reactive dashboard" moment.
- **Remediation round-trip:** If you mark a break remediated during the demo, the status update propagates through the pipeline and the trade flips from BREAK to REMEDIATED in the blotter within seconds. This is a compelling live moment if timing allows.
- **Genie questions that work well:** "How many trades have open breaks in the settlement domain?", "Which counterparty has the most high-severity breaks today?", "What is the total notional behind open breaks right now?"
- **If the pipeline is warming up:** After a deploy or restart, the pipeline's stream-stream joins take ~5 minutes to restore state. The as-of time in the header will pause and then catch up. This is expected behavior, not a bug.