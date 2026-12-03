# Actuarial Valuation & Experience Study — Demo Script

## Overview

**Demo:** Actuarial Valuation & Experience Study
**Sub-industry:** Insurance (Life & Annuity, Long-Term Care)
**Primary audience:** Chief actuary, valuation and financial reporting actuaries, actuarial modernization leads
**Approximate runtime:** 5 minutes
**Format:** Live walkthrough of the Databricks Actuarial App (a Databricks App), with optional detours into the underlying Databricks Jobs, Unity Catalog, AI/BI dashboards, Genie, and the Mosaic AI agent surfaces

---

## The Story in One Sentence

> *Databricks takes a variable annuity block from raw projection files to a reviewed, approved reserve — and lets any actuary interrogate the results in natural language — without a single spreadsheet or manual hand-off.*

---

## Pain Points to Establish Before You Start

Before opening the app, spend 30–60 seconds grounding the audience in the problem. Adapt to what you know about the prospect:

1. **Close is slow and manual.** Projection output lands as flat files. Someone has to notice they arrived, load them, re-run aggregations, and rebuild reserve exhibits — every month-end, every year-end.
2. **Questions queue behind the valuation team.** "Which product drove the reserve change?" or "What's the worst scenario for our GMWB block?" becomes a ticket to the one actuary who knows where the files live.
3. **Management adjustments live in email.** Top-side adjustments to modeled payoffs, and changes to LTC incidence assumptions, are agreed outside any system, so the audit trail is reconstructed after the fact.

*"What we're going to show you is how Databricks addresses all three of those problems in a single, governed platform — and we'll do it in about five minutes."*

---

## Demo Script

### Step 1 — The Automated Valuation Pipeline (≈ 60 seconds)

**What to show:** Navigate to the Databricks Workflows UI and open the VA Valuation job. Point to the DAG view showing the task graph.

**What to say:**

> "Let's start with the close process. This is the VA Valuation job, running on serverless compute. It's triggered automatically when new projection files land in a Unity Catalog volume — no one has to kick it off manually.
>
> The job loads the in-force block — roughly 9,500 contracts — along with 1,000 real-world economic scenarios and the monthly rider payoff files. That's about 3.4 billion projected payoff cells, roughly 17 gigabytes of raw output. Databricks processes all of it in a single run: it loads the data, computes seriatim present values for every policy and every scenario, and then branches — if it's month 12, it produces the full year-end reserve exhibits; otherwise it produces the monthly reserve report. No manual steps, no spreadsheet stitching.
>
> The key value here is **speed and repeatability**. The same pipeline runs every month-end, every year-end, with full lineage tracked in Unity Catalog."

**Value to emphasize:** Elimination of manual close steps; serverless scalability for large stochastic workloads; Unity Catalog governance and lineage.

---

### Step 2 — Analytics: The Reserve Dashboard (≈ 60 seconds)

**What to show:** Switch to the Actuarial App. Click **Variable Annuity Valuation → Analytics** in the left sidebar. The embedded AI/BI dashboard loads.

**What to say:**

> "Once the job completes, results are immediately available here in the app — no export, no refresh button. This is an AI/BI dashboard embedded directly in a Databricks App, querying the governed tables that the valuation job just wrote.
>
> You can see the in-force block broken down by product type, asset class, and fund — total fund value, GMWB base, policy count, guarantee amounts. There's a scenarios page showing the full distribution of the 1,000 real-world paths, and a reserve page showing CTE-75, CTE-90, and CTE-95 by product.
>
> Crucially, every viewer is seeing the same governed data. There's no 'my version of the spreadsheet' problem."

**Value to emphasize:** Real-time visibility into reserve results; AI/BI dashboards as a governed, shareable layer over Unity Catalog tables; no per-user table grants needed because the dashboard uses embedded credentials.

*Optional detour (30 seconds):* Switch to the LTC Incidence dashboard to show the same pattern for the experience study — incidence rates by age, gender, elimination period, and actual-to-expected ratios by calendar year.

---

### Step 3 — Data Assistant: Natural-Language Queries over Governed Data (≈ 60 seconds)

**What to show:** Click **Variable Annuity Valuation → Data Assistant** in the sidebar. This opens the Genie space for the VA tables in a new tab (or you can show the in-app chat interface).

**What to say:**

> "Now here's where it gets interesting for the actuaries who aren't in the valuation team but still need answers. Instead of filing a request, they can just ask.
>
> Let me type: *'What are the similarities among the worst scenarios for GMWB policies?'*
>
> Genie translates that into SQL against the governed present-value and scenario tables, runs it on the SQL warehouse, and returns the answer — with the query it used, so the actuary can verify the logic. No one had to write that query. No one had to know which table to look in.
>
> The same capability exists for the LTC experience study — actuaries can ask about incidence rates by elimination period, credibility by age and gender, or actual-to-expected ratios, all in plain English."

**Value to emphasize:** Genie democratizes access to complex actuarial data without requiring SQL expertise or valuation team involvement; answers are grounded in governed Unity Catalog tables.

---

### Step 4 — Augmented Actuary: Multi-Agent Reasoning Across Data and Documents (≈ 60 seconds)

**What to show:** Click **Variable Annuity Valuation → Augmented Actuary Experience** in the sidebar.

**What to say:**

> "The Data Assistant is great for data questions. But actuaries also need to cross-reference their results against guidelines and industry practice. That's what the Augmented Actuary experience does.
>
> This is a multi-agent supervisor built with Mosaic AI. It combines two tools: the Genie space over the VA tables, and a Knowledge Assistant that has indexed the VA valuation guidelines and industry research papers — the actuarial guideline documents, practice notes, and academic references.
>
> Let me ask: *'How many economic scenarios are used to calculate rider payoff, and is that sufficient for VA valuation?'*
>
> The supervisor decides which tool to call. It queries the data to get the scenario count, then consults the guideline documents to assess whether that count meets regulatory and industry standards, and synthesizes a single answer. The actuary gets a response that's grounded in both their own data and the relevant professional guidance — in seconds, not days.
>
> For a live demo, I'd recommend opening the Databricks Playground link on this page — it shows you the full agent reasoning trace, which is compelling to watch."

**Value to emphasize:** Mosaic AI multi-agent framework combining structured data (Genie) and unstructured documents (Knowledge Assistant); answers are traceable and auditable; dramatically reduces the time actuaries spend cross-referencing guidelines.

---

### Step 5 — Approval: Governed Assumption Changes with Audit Trail (≈ 60 seconds)

**What to show:** Click **Variable Annuity Valuation → Approval** in the sidebar.

**What to say:**

> "The last piece is the approval workflow. Today, management adjustments to modeled payoffs — and changes to LTC incidence assumptions — happen in email threads and spreadsheets. There's no system of record.
>
> Here, the reviewer sees the modeled payoffs by product type. They can enter a per-product adjustment, add a comment explaining the rationale, and approve or reject. Every action is captured in the review log with the user's name, timestamp, and comment. No more reconstructing the audit trail at year-end.
>
> The LTC version of this page is equally powerful — it shows the existing incidence assumption, the actual experience, and lets the actuary propose new base incidence rates, selection factors, morbidity improvement, and marital status adjustments, all with the same approve/reject/comment workflow and change log."

**Value to emphasize:** Databricks Apps as a governed workflow layer; complete audit trail for actuarial assumption changes; replaces email and spreadsheet-based approval processes.

---

### Closing (≈ 30 seconds)

**What to say:**

> "So what you've seen in five minutes is the full actuarial workflow on Databricks: automated close with a serverless job triggered by file arrival, governed reserve results in an AI/BI dashboard, natural-language data access through Genie, multi-agent reasoning that combines data and documents through Mosaic AI, and a governed approval workflow with a full audit trail — all in a single platform, all backed by Unity Catalog.
>
> The same pattern works for any stochastic valuation workload — life reserves, pension, P&C — and the LTC experience study shows it applies equally to assumption setting. The question for your team is: which of these three pain points is costing you the most time today?"

---

## Key Databricks Products Referenced

| Product | Role in Demo |
|---|---|
| **Databricks Workflows** (serverless jobs) | Automated VA valuation pipeline triggered by file arrival in a Unity Catalog volume |
| **Unity Catalog** | Governed storage for all in-force, scenario, payoff, and reserve tables; volume storage for raw files and documents |
| **AI/BI Dashboards** | Embedded reserve and experience study analytics in the app |
| **Genie** | Natural-language data assistant over VA and LTC governed tables |
| **Mosaic AI — Knowledge Assistants** | Indexes actuarial guideline PDFs and industry research documents |
| **Mosaic AI — Multi-Agent Supervisor** | Orchestrates Genie + Knowledge Assistant to answer questions spanning data and documents |
| **Databricks Apps** | Hosts the actuarial web application (Flask-based) with its own service principal and governed access |
| **Databricks Asset Bundles** | Packages and deploys the entire demo (jobs, dashboards, app, agents) as a single deployable unit |

---

## Tips for Live Delivery

- **Pre-warm the app** before the demo — the first load after a cold start can take a few seconds.
- **Use the Playground link** on the Augmented Actuary page for the agent demo if you want to show the full reasoning trace; it is more visually compelling than the in-app chat for a live audience.
- **The LTC section** is a strong closer for audiences focused on experience studies or assumption governance rather than stochastic valuation. You can swap Steps 2–5 to the LTC track if that is more relevant.
- **If asked about the data:** all data is synthetic. The VA block is the publicly available Gan & Valdez (2017) synthetic dataset; the LTC data is synthetic experience study data. Neither contains real policyholder information.
- **If asked about the pipeline runtime:** the demo runs the valuation job as part of setup; you are showing pre-computed results. The job itself processes ~17 GB of projection output on serverless compute.
- **The approval pages** do not write to a database in the current demo implementation — state is held in the app session. Flag this if asked; it is a demo simplification, not a product limitation.