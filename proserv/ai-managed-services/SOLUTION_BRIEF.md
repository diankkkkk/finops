# Service Delivery Intelligence: Solution Brief

*Managed Services Intelligence · Databricks Data Intelligence Platform*

This brief is for customer-facing conversations. The build details, asset IDs and full click-path are in `README.md`. All figures come from the demo's generated data and are illustrative.

---

## 1. Business Context & Use Case

A managed-services provider (MSP) runs IT and operations for many clients at once, each under its own MSA and SOW. Revenue depends on two things:
- **Hitting contracted SLAs.** A miss costs service credits and puts renewals at risk.
- **Delivering at the planned cost.** Fixed-fee work and senior-talent overuse quietly erode margin.

The signals that predict trouble are spread across systems that never meet: ITSM tickets (ServiceNow), the contact centre (Zendesk), staffing (Workday), and CRM and contracts (Salesforce). By the time a monthly service review spots a problem, the credits are already owed.

**The use case:** one governed cockpit that does three things.
1. **Scans the whole portfolio overnight** and ranks the findings that matter this morning.
2. **Explains why** a metric is moving, in plain language, down to the root cause.
3. **Acts on it.** It drafts remediation, escalations and client briefings that respect each MSA, and writes the approved decision back to the operational record.

**The demo scenario:** A managed-services provider runs 31 clients across four practices. After an ISO 20022 payments migration, payments incidents at three Financial-Services clients have been bouncing between queues for five weeks while volume stayed flat. About **$620K in SLA credits** are in play, and Meridian Trust's P2 SLA crosses its MSA floor in **~11 days**.

---

## 2. Customer Pain Points

### Late escalation
Problems surface in monthly service reviews or when a client complains, weeks after they start. In the demo, the payments backlog escalated for **5 consecutive weeks** before anyone connected it to an SLA breach clock.

### Symptoms visible, causes not
Dashboards show that backlog is up and first-contact resolution is down, but not *why*. The cause in the demo is mis-triage at intake: there is no skill tag for ISO 20022 failures, so tickets get **~2.9 handoffs** per incident against a **~1.5** cohort norm. Finding that means joining routing history, analyst skills and contract targets by hand.

### Manual cross-client comparison
Delivery managers can't easily compare a client against its peers without breaking tenant boundaries. So structural problems, and the clients who have already solved them, stay invisible. In the demo, **Sterling Mutual** runs the same tooling at **1.23 handoffs** with a two-stage intake design.

### Insight that stops at the dashboard
Even when the cause is found, the response (remediation tasks, an escalation, a client briefing) is assembled in email and spreadsheets. It is checked against the MSA from memory, and nothing records what was decided or why.

### Hidden commercial erosion
At the portfolio level, margin leaks without anyone noticing:
- scope creep on fixed-fee work (**~$2.0M/yr**);
- senior architects concentrated on a few accounts (**38%** on the top 3);
- renewal risk building up (**$14.3M ARR**).

These trends sit in finance and PSA systems that delivery leaders don't see.

---

## 3. Target Audience

| Persona | What they own | What they get from the cockpit |
|---|---|---|
| **Service Delivery Director / Delivery Manager** (hero: Ian Murphy) | SLA attainment, escalations and client health across a book of clients | The morning briefing of ranked findings, "Ask Genie" root-cause investigation, and approved remediation written back to the record |
| **VP of Delivery / COO** | Portfolio margin, NRR, renewal risk, talent pyramid | The Executive Briefing, Practices & Verticals and QBR views, plus the Portfolio Genie space for margin, ARR at risk and scope creep |
| **Client / Account Executive** | Renewals and the client relationship | Client briefings and escalation drafts grounded in the same numbers as delivery |
| **Workforce / Resource Manager** | Staffing, skills, shift coverage | Coverage-gap and analyst-concentration findings, for example 0 of 18 payments specialists on the 14:00–22:00 UTC window, or two analysts above 94% utilization at Ridgeway Health |
| **IT / Data leadership** (technical buyer) | Platform, governance, cost of ownership | One governed platform from ingestion to app, with tenant-scoped access in Unity Catalog and no separate BI, chatbot or app-hosting stack |

---

## 4. Business Value & Concrete Outcomes

### Conversational analytics: ask why, get the root cause
**Ask Genie** is built into the app. It routes each question to the right specialist:
- the **Delivery** Genie space for client operations;
- the **Portfolio** Genie space for margin and renewals;
- the finding and remediation tools for contract constraints.

"Why is payments backlog rising?" returns the answer in four parts:
- **What:** volume is flat (−8%), and handoffs per incident have nearly doubled.
- **Why:** ~70% of the handoff growth is mis-triage at intake.
- **So what:** ~$620K in credits, and Meridian Trust breaches its floor in ~11 days.
- **What now:** Sterling Mutual is the benchmark to copy.

Every step is visible in the Thinking panel and traced in MLflow.

### Proactive insights: the scan runs before anyone asks
A nightly Lakeflow job refreshes the pipeline and runs detection rules across all 31 clients. Ian starts the day with three ranked findings, each carrying its evidence, the dollar exposure and the breach clock. He doesn't have to go hunting.

### Closing the loop: from insight to action
Genie drafts three remediation paths ranked by impact against effort, each annotated with the client's MSA/SOW constraint, plus an escalation and a client briefing. It then **stops for approval**. When Ian approves, the decision, the tasks and the escalation are written atomically to Lakebase, and the cockpit updates live. Rejected options are kept with the reasoning.

### Quantified impact (demo scenario)

| Outcome | Value |
|---|---|
| SLA credits protected (28-day exposure, 3 clients) | **~$620K** |
| Annualized risk reduced after remediation | **~$1.2M** |
| Time from signal to root cause | Weeks (monthly review) → **minutes** (one question) |
| Handoffs per incident, target after fix | **2.9 → ~1.2–1.5** (benchmark client / cohort norm) |
| Fixed-fee scope-creep leak surfaced | **~$2.0M / yr** |
| ARR at renewal risk made visible | **$14.3M** across 5 accounts |

---

## 5. Sub-Industry Fit: Managed Services / IT Services (MSP)

The pattern fits any provider that delivers ongoing, SLA-bound services to many clients from shared teams: IT and infrastructure managed services, BPO and contact-centre outsourcing, application management, and managed security (MSSP). It is especially strong where clients sit in **regulated verticals** like Financial Services or Healthcare, because there contract terms are strict and SLA misses carry real credits.

Here's why it fits:
- **Multi-tenant by nature.** Many clients share analysts and tooling, but data must stay tenant-scoped. Unity Catalog makes that enforceable rather than a convention.
- **Contract-driven economics.** SLAs, credits, handoff ceilings and fixed-fee scopes are all structured data, so they can be checked automatically.
- **Operational, not just analytical.** The team has to *do* something every morning. An app that writes back is worth more than a report.

---

## 6. Demo Narrative

**Frame:** Tuesday morning. The overnight portfolio scan has flagged that the payments backlog is escalating into its fifth week. Ian opens the Service Delivery Intelligence cockpit. The whole demo takes 6–8 minutes.

### Act 1: The morning briefing (landing page, 1 min)
The briefing shows three ranked findings and the portfolio KPI tiles (SLA attainment, open backlog, FCR against the cohort, cost to serve). The payments finding sits on top with ~$620K in credit exposure and Meridian's 11-day breach clock.

> *"This is a Databricks App, hosted on Databricks with OAuth and Unity Catalog built in. The queue, approvals and decision log live in Lakebase, kept in sync with the Gold tables the SDP pipeline builds from your ServiceNow, Zendesk, staffing and CRM feeds."*

### Act 2: Ask why, in the app (Genie, 2 min)
Ian types *"Why is payments backlog rising?"* Genie routes the question to the Delivery space and streams the investigation:
- volume is flat and handoffs have nearly doubled;
- mis-triage drives ~70% of the growth;
- the pattern is structural against the cohort;
- Sterling Mutual is the counter-example.

> *"This is Genie, built into the app. It routes each question to the right specialist, and you can watch every step. Every read is tenant-scoped through Unity Catalog. Cross-client comparison uses normalized benchmark views only."*

> *"Same Gold tables, same metrics: Genie One for anyone who just wants to ask, the app for the team that runs the business."*

### Act 3: Act on it, with approval (2 min)
Ian asks *"What should I change this week?"* Genie drafts three paths, each checked against the MSA and SOW, plus a Meridian escalation and a client briefing:
- **A:** re-point triage and add a skill tag (do now);
- **B:** a shared 14:00–22:00 UTC specialist pod (in parallel);
- **C:** standardize Sterling's two-stage intake (Q4).

Ian approves A + B. The decision, escalation and tasks are written to Lakebase, the KPI tiles update, and the finding flips to "in remediation".

> *"This is what separates an app from a chatbot: it can act. The approval is a hard stop in the agent's tool chain, and every decision is audited. Humans in the loop, by design."*

### Optional Act 4: The VP view (Portfolio, 1–2 min)
Switch persona to the Delivery VP. The Executive Briefing shows:
- blended margin at **28.1%**, down 183 bps;
- **$14.3M** ARR at renewal risk;
- NRR at 105.2%;
- **38%** of senior architects on the top-3 accounts.

Ask Genie *"How much has effort grown on Northstar and what is it leaking?"* to drill into fixed-fee scope creep.

### Closing
> *"No single system held the answer. It was in the join across ITSM, the contact centre, staffing, SLAs, margin and CRM, for all 31 clients at once. Lakeflow ingests everything, SDP shapes it, and on top you get AI/BI, Genie and a full operational app with Lakebase, all under one Unity Catalog permission model."*

---

## 7. Where This Fits in Managed Services

### SLA economics and service credits
MSP revenue is protected by SLAs and eroded by credits. The cockpit turns each client's contract terms (SLA targets, FCR and dwell targets, handoff ceilings) into live checks. For every client it shows **credits exposed** and **days to breach**, so effort goes where the money is.

### Multi-tenant benchmarking without breaking tenancy
The most useful question an MSP can ask is "who has already solved this?" Normalized cohort benchmark views let a delivery manager compare a client against peers, and find a Sterling Mutual, without seeing any other client's row-level data. Unity Catalog enforces the boundary.

### Triage and handoffs as a leading indicator
Handoffs per incident and mis-triage rate move weeks before SLA attainment does. Tracking them per client and per category against the cohort catches a routing problem while it is still cheap to fix.

### Staffing and shift coverage
Coverage gaps (no specialists on a shift window) and analyst concentration (a few people above 94% utilization) are early signs of both SLA misses and attrition. Joining staffing data to incident flow makes these visible as findings, not anecdotes.

### Fixed-fee margin and scope creep
On fixed-fee engagements, extra effort is pure margin loss. Comparing delivered effort and cost against the engagement baseline, account by account, puts a dollar figure on scope creep (**~$2.0M/yr** in the demo) and gives the VP evidence for a change-order conversation.

### Renewal risk and client concentration
Delivery health drives renewals. Rolling up client health, ARR and NRR by practice shows the commercial risk early (**$14.3M** ARR across 5 accounts). Senior-talent concentration on a few accounts shows dependency risk, both for those accounts and for everyone else.

### From insight to governed action
Most analytics stops at the chart. Here the agent drafts remediation that respects each MSA, waits for human approval, and writes the decision back with a full audit trail. The next scan, the next QBR and the next renewal conversation all start from what was actually decided.

---

## 8. Databricks Products in the Story

| Capability | Product |
|---|---|
| Ingest ITSM, contact-centre, staffing and CRM data | Lakeflow Connect |
| Shape raw feeds into governed Gold tables and findings | Lakeflow Spark Declarative Pipelines |
| One definition of every KPI | Unity Catalog Metric Views (`mv_service`) |
| Nightly portfolio scan | Lakeflow Jobs |
| Natural-language analytics for each persona | AI/BI Genie (Delivery and Portfolio spaces), Genie One |
| In-app agent that investigates, drafts and acts | Ask Genie agent on Model Serving, traced with MLflow |
| Operational state and write-back | Lakebase (serverless Postgres) |
| The cockpit itself | Databricks Apps |
| Tenant-scoped access, lineage and audit | Unity Catalog |
