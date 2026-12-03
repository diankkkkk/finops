# AI-Managed Services: Service Delivery Intelligence — 10-Minute Demo Script

## Overview

This is a **~10-minute walkthrough** of the **Service Delivery Intelligence** cockpit — a **Databricks App** that gives a managed-services delivery team a single governed surface to scan a portfolio of clients overnight, investigate root causes in plain language, prove them against peers, and act on findings with a full audit trail. The demo uses a fictional managed-services provider with fully synthetic data for 31 clients across four practices.

It extends the 5-minute script with three things the short version skips: **proving the root cause against peer benchmarks**, the **VP / commercial view**, and a **close with a clear next step**.

The narrative arc is: *scattered operational signals → a ranked morning finding → a root cause in one question → a governed, approved action.*

---

## The Story in One Sentence

> A managed-services provider is five weeks into an escalating payments backlog across three financial-services clients — roughly **$620K in SLA credits** at risk and one client **~11 days from breaching its MSA floor** — and the delivery director needs to find the root cause and act on it before the morning is over.

---

## Run of Show

| Time | Segment | Screen | Databricks pieces |
|---|---|---|---|
| 0:00–1:00 | Opening — set the scene | Briefing (landing page) | Databricks Apps |
| 1:00–2:30 | Act 1 — The morning briefing | Briefing → finding drawer | Lakeflow Jobs, SDP, Lakebase, Metric View |
| 2:30–5:00 | Act 2 — Ask why, in the app | Ask Genie dock | Genie agent, Delivery Genie space, MLflow |
| 5:00–6:15 | Act 3 — Prove it against peers | Client Benchmarking → client profile | Unity Catalog, gold benchmark tables |
| 6:15–8:30 | Act 4 — Act on it, with approval | Ask Genie dock → Briefing → Investigations | Genie agent, Lakebase write-back, MLflow |
| 8:30–9:30 | Act 5 — The VP view | Persona toggle → Executive Briefing | Portfolio Genie space |
| 9:30–10:00 | Close — the Databricks story and next step | Briefing / Platform page | All of the above |

---

## Demo Script

### Opening — Set the Scene (1 minute)

**What to show:** The **Briefing** page (the app's landing page). Don't click anything yet.

**What to say:**

> "If you run managed services, your margin lives in the gap between the SLAs you've contracted and what it actually costs to deliver them. The signals that predict trouble — ticket routing, first-contact resolution, staffing, contract terms — sit in four different systems that never get joined until the monthly service review. By then the credits are owed and the renewal conversation is already harder.
>
> Meet Ian. He's a Service Delivery Director: SLA attainment, escalations and margin across 31 clients and four practices. It's Tuesday morning, and an overnight scan has already flagged something.
>
> In the next ten minutes I'll show you how Ian goes from that flag to a root cause, proves it against his peers, and gets an approved fix into the operational record — without opening a ticket or a spreadsheet."

**Value to emphasize:** Name the pain (credits owed before anyone sees the signal) and set the agenda before showing anything.

---

### Act 1 — The Morning Briefing (1.5 minutes)

**What to show:** The **Briefing** page.

Point out:
- The **three ranked findings**, with the payments escalation in the #1 slot
- The **portfolio KPI tiles**: SLA attainment ▼, open backlog ▲, first-contact resolution below the cohort, cost-to-serve
- On the payments finding: the computed **credit exposure (~$620K)** and the **breach clock (~11 days for Meridian Trust)**

Open the payments finding to show the **finding drawer** (Finding / Remediation / Activity tabs) — the evidence behind the card.

**What to say:**

> "Ian doesn't start with a blank dashboard. He starts with three ranked findings — and the top one has a dollar figure and a deadline on it: about $620K in SLA credits in play, and Meridian Trust roughly 11 days from its MSA floor.
>
> None of this was typed in. A nightly **Lakeflow Job** refreshes a **Spark Declarative Pipeline** over the raw feeds — ITSM incidents, contact-centre interactions, staffing, contracts — runs the detection rules across all 31 clients, and syncs the findings into **Lakebase**, our serverless Postgres, so the app can read and write them. Every KPI on these tiles is defined once in a **Unity Catalog Metric View**, so the app and Genie can never disagree on what 'first-contact resolution' means."

**Value to emphasize:** Proactive, not reactive. The platform did the work before Ian arrived, and every number has one governed definition.

---

### Act 2 — Ask Why, In the App (2.5 minutes)

**What to show:** Open the floating **Ask Genie** dock (bottom-right).

Type:
> *"Why is payments backlog rising?"*

While the **Thinking panel** streams, point out:
- The agent routing the question to the **Delivery Genie space** (client operations data)
- **Volume is flat** — about −8% vs the pre-migration baseline
- **Handoffs per incident** at ~2.9 for the affected clients vs a ~1.5 cohort norm
- The root cause: **mis-triage at intake** — tier-1 has no skill tag for ISO 20022 / settlement-file failures, so tickets bounce to generalists; ~70% of the handoff growth traces to this one path
- The **Genie result card** in the reply — chart, table, and the SQL it ran

Click **View trace** on the answer to show the MLflow span tree (optional — skip if short on time).

**What to say:**

> "Ian asks one question in plain English. Watch the Thinking panel — this isn't a black box. The agent picks the right specialist, the Delivery Genie space, and you can see every query it runs.
>
> And here's the twist: volume is flat. This isn't a demand problem — it's a routing problem. Payments tickets are being handed off nearly twice as often as the cohort, because tier-1 has no skill tag for ISO 20022 settlement failures. About 70% of the growth traces to that single intake path.
>
> That answer needed a join across ticket routing history, analyst skills and SLA terms for 31 clients. That's a day of analyst work. Ian got it in one question — and every step is traced in **MLflow**, so you can audit exactly how the agent reached it."

**Value to emphasize:** Root cause in minutes, not weeks — and explainable, not just fast.

---

### Act 3 — Prove It Against Peers (1.25 minutes)

**What to show:** Navigate to **Client Benchmarking**. Compare **Meridian Trust** with **Sterling Mutual** (the benchmark client). Optionally open **Clients → Meridian Trust** to show its scorecard against contract targets.

Point out:
- **Sterling Mutual** runs the same tooling at **~1.2 handoffs per incident** and **~75% FCR**, using a **two-stage intake** design
- **Meridian Trust** FCR at ~63% vs a ~72% cohort — a ~9-point gap

**What to say:**

> "Before Ian acts, he wants to know: is this structural, and has anyone already solved it? This view compares clients against normalized cohort benchmarks. Sterling Mutual — same tooling — runs at about 1.2 handoffs per incident because it uses a two-stage intake. So the fix isn't hypothetical; it's already working in Ian's own portfolio.
>
> And this is where governance matters: **Unity Catalog** scopes every read to the tenant. Ian compares against normalized benchmark views — he never sees another client's tickets."

**Value to emphasize:** A proven, portable fix — found without breaking any client's data boundary.

---

### Act 4 — Act on It, With Approval (2.25 minutes)

**What to show:** Back in the **Ask Genie** dock. Type (or click the suggested-next chip):
> *"What should I change this week?"*

Watch the agent draft:
- **Three ranked remediation paths**, each annotated with the relevant MSA/SOW constraint:
  - **A:** Re-point triage and add the ISO 20022 skill tag — do now
  - **B:** Shared specialist coverage for the 14:00–22:00 UTC gap window — in parallel
  - **C:** Standardize Sterling Mutual's two-stage intake — Q4
- A **Meridian escalation draft** (the client closest to its MSA floor)
- A **customer briefing draft** for the affected clients

The agent **stops and waits for approval**. Ian approves **Path A + Path B**.

Then show:
- The agent's write-back: decision logged with Ian's reasoning, escalation raised, remediation tasks created, briefing marked ready
- Back on the **Briefing** page: the KPI tiles tick and the finding flips from **open** to **in remediation**
- **Investigations**: the thread is saved against the finding and can be resumed

**What to say:**

> "This is what separates an app from a chatbot — it can **act**. The agent has drafted three paths ranked by impact against effort, each checked against the client's MSA and SOW, plus the escalation and the client briefing Ian would otherwise write in email.
>
> And it stops. The 'wait for approval' is a hard stop in the agent's tool chain, not a UI nicety. Ian approves A and B — and the agent writes the decision, the escalation and the tasks to **Lakebase** in one atomic step. The cockpit updates live, and the reasoning is kept, including for the path he didn't pick.
>
> Next morning's scan, next month's service review, the next QBR — they all start from what was actually decided, not from what someone remembers from email."

**Value to emphasize:** From insight to governed action in one session, with a human in the loop and a full audit trail.

---

### Act 5 — The VP View (1 minute)

**What to show:** Switch persona to **Delivery VP** with the persona toggle. Open **Executive Briefing**.

Point out:
- Blended margin at **~28%**, down **~183 bps** vs Q1
- **~$14.3M ARR at renewal risk** across 5 accounts
- NRR at **~105%**, down ~4 pts
- Senior architects concentrated on the top 3 accounts (**~38%**, utilization ~92%)

Ask Genie (from the dock):
> *"How much has effort grown on fixed-fee work and what is it leaking?"*

**What to say:**

> "Same platform, same governed data, different lens. Ian's VP doesn't care about handoffs — she cares about margin and renewals. The **Portfolio Genie space** answers commercial questions on the same Gold tables: here, about $2M a year leaking through scope creep on fixed-fee work. One permission model, two personas, no second BI stack."

**Value to emphasize:** One platform serves operations and the executive team from the same source of truth.

---

### Close — The Databricks Story and Next Step (30 seconds)

**What to show:** Return to the **Briefing** page (or the **Platform** page for a technical audience).

**What to say:**

> "No single system held this answer. It was in the join across ITSM, the contact centre, staffing, SLAs and contracts — for all 31 clients at once.
>
> **Lakeflow** ingests and shapes it into governed Gold tables. **Genie** gives every persona a plain-English front door. The **Genie agent**, **Lakebase** and **Databricks Apps** turn that into a cockpit that can investigate, draft and act — all under one **Unity Catalog** permission model.
>
> In this scenario that's about $620K in credits protected now and roughly $1.2M in annualized risk reduced.
>
> The next step I'd suggest: pick one practice and one quarter of your own ITSM and contract data, and we run this same morning briefing on it. Can we find 30 minutes next week to scope the data sources and an owner on your side?"

**Value to emphasize:** End on a concrete, small next step — not just the platform recap.

---

## Products Showcased at a Glance

| Product | Role in the Demo |
|---|---|
| **Lakeflow Connect** | Ingests ITSM, contact-centre, staffing and CRM feeds (talk track) |
| **Lakeflow Spark Declarative Pipelines** | Builds Silver → Gold tables, detection signals, findings and remediation paths (built) |
| **Lakeflow Jobs** | Orchestrates the nightly portfolio scan (built, paused in demo mode) |
| **Unity Catalog Metric View** | Defines every KPI once — FCR, handoffs, backlog, SLA breaches, credits (built) |
| **AI/BI Genie** | Two governed NL spaces — Delivery and Portfolio (built) |
| **Ask Genie agent** | In-app agent on **Model Serving** that routes questions, drafts remediation and gates writes on approval (built) |
| **Lakebase** | Serverless Postgres for the finding queue, tasks, escalations, briefings and decision log (built) |
| **Databricks Apps** | Hosts the cockpit — React + Node, OAuth, no separate hosting (built) |
| **MLflow Tracing** | Every agent turn traced; thumbs up/down written as human assessments (built) |
| **Unity Catalog** | Tenant-scoped reads, benchmark-only cross-client comparison, lineage (talk track) |

---

## Key Talking Points by Audience

| Audience | Emphasis |
|---|---|
| **Service Delivery Director** | Ranked findings every morning; root cause in one question; escalation and briefing drafted for you |
| **VP of Delivery / COO** | Margin, ARR at risk, NRR and scope creep on the same governed data; decisions recorded, not lost in email |
| **IT / Data Leadership** | One platform from ingestion to operational app; tenant isolation in Unity Catalog; no separate BI, chatbot or hosting stack |
| **AI / ML team** | Transparent Thinking panel; MLflow tracing; hard approval gate before any write; human feedback captured on traces |

---

## Common Questions & Answers

**"Is this real data?"**
No. All 31 clients and their operational data are synthetic, generated by a script. Every number in the demo is computed by the pipeline from that raw data — nothing is hard-coded in the Gold tables.

**"Can the agent change things without me?"**
No. Approval is a hard stop in the agent's tool chain. It only writes to Lakebase after an explicit approval, and the decision is logged with the approver's reasoning.

**"How do you stop one client's data leaking into another's view?"**
Unity Catalog scopes reads to the tenant. Cross-client comparison uses normalized benchmark views only, so a delivery manager sees cohort medians, not another client's tickets.

**"Can this connect to our ServiceNow / Zendesk / Workday / Salesforce?"**
In this demo those feeds are simulated as files in a Unity Catalog Volume. In production, Lakeflow Connect handles ingestion; the pipeline, Genie spaces and app stay the same.

**"How do you know the AI's answer is right?"**
The agent's numbers come from Genie queries over governed Gold tables — you can see the SQL in the result card. Every turn is traced in MLflow, and reviewers can rate answers, which is written back as a human assessment on the trace.

---

## Presenter Checklist

- [ ] Run the full flow once on the day — the agent drafts live, so timings vary.
- [ ] Reset the demo state so the payments finding is **open** (not already "in remediation" from a previous run).
- [ ] Confirm the persona toggle and the **Executive Briefing** page load for Act 5.
- [ ] Keep the Okta session warm; open the app in a tab before the call.
- [ ] If the agent is slow, narrate the Thinking panel — don't wait in silence.
- [ ] Say "about" for every number: values are recomputed when the data is regenerated and move slightly within their story bands.
