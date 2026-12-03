# AI-Managed Services: Service Delivery Intelligence — Business Value

## Executive Summary

Managed-services providers (MSPs) run IT and operations for dozens of clients simultaneously, each under its own Master Service Agreement (MSA) and Statement of Work (SOW). Revenue depends on two things: hitting contracted SLAs and delivering at planned cost. The signals that predict trouble are scattered across systems that never talk to each other — ITSM ticketing, contact-centre platforms, workforce management, and CRM/contract systems. By the time a monthly service review surfaces a problem, the credits are already owed and the renewal conversation is already damaged.

This demo shows how the Databricks Data Intelligence Platform closes that gap: a single governed cockpit that scans the entire client portfolio overnight, explains root causes in plain language, and acts on findings — drafting remediation, escalations, and client briefings that respect each MSA, then writing the approved decision back to the operational record.

---

## Business Context and Customer Pain

### The Managed-Services Economics Problem

An MSP's margin lives in the gap between contracted SLA performance and actual delivery cost. Both sides of that equation erode quietly:

- **SLA credits accumulate before anyone notices.** Incident queues, routing patterns, and first-contact resolution rates move weeks before SLA attainment crosses a contractual floor. By the time a delivery manager sees the breach in a monthly review, the credits are owed and the client relationship is already strained.
- **Root causes hide in the join across systems.** A rising backlog looks like a volume problem on a dashboard. The real cause — mis-triage at intake, a missing skill tag, a shift-coverage gap — only appears when ITSM routing history, analyst skill data, and contact-centre interactions are joined together across all clients at once.
- **Cross-client comparison is operationally impossible.** Delivery managers can't easily benchmark one client against its peers without breaking tenant data boundaries. So structural problems — and the clients who have already solved them — stay invisible.
- **Insight stops at the chart.** Even when a cause is found, the response (remediation tasks, an escalation, a client briefing) is assembled in email and spreadsheets, checked against the MSA from memory, and nothing records what was decided or why.
- **Commercial erosion is silent.** Scope creep on fixed-fee work, senior-talent concentration on a few accounts, and building renewal risk sit in finance and PSA systems that delivery leaders don't see until a QBR.

### The Demo Scenario

The demo follows Ian Murphy, a Service Delivery Director who owns SLA attainment, escalations, and margin across a portfolio of 31 clients in four practices. After an ISO 20022 payments migration, payments incidents at three Financial-Services clients have been bouncing between queues for five consecutive weeks while volume stayed flat. Approximately **$620K in SLA service credits** are in play, and one client's P2 SLA is approaching its MSA floor with roughly **11 days** remaining.

Ian opens the Service Delivery Intelligence cockpit on Tuesday morning. The overnight portfolio scan has already surfaced the finding. He asks one question — *"Why is payments backlog rising?"* — and the platform traces the answer end to end: volume is flat, handoffs per incident have nearly doubled (approximately **2.9** versus a cohort norm of approximately **1.5**), and roughly **70%** of that growth traces to a single mis-triage path at intake where tier-1 has no skill tag for ISO 20022 settlement-file failures. A benchmark client running the same tooling resolves incidents at approximately **1.2 handoffs** using a two-stage intake design.

The agent drafts three ranked remediation paths, each checked against the clients' MSAs and SOWs, plus an escalation and a customer briefing. Ian approves two paths. The agent writes the decision, the escalation, and the remediation tasks back to the operational record. The cockpit's KPI tiles update live. The loop is closed.

---

## Target Audience

| Persona | What They Own | What the Cockpit Delivers |
|---|---|---|
| **Service Delivery Director / Delivery Manager** (primary hero) | SLA attainment, escalations, client health across a book of clients | Morning briefing of ranked findings, conversational root-cause investigation, approved remediation written back to the record |
| **VP of Delivery / COO** | Portfolio margin, NRR, renewal risk, talent pyramid | Executive Briefing, Practices & Verticals, and QBR views; Portfolio Genie space for margin, ARR at risk, and scope creep |
| **Client / Account Executive** | Renewals and the client relationship | Client briefings and escalation drafts grounded in the same operational numbers as delivery |
| **Workforce / Resource Manager** | Staffing, skills, shift coverage | Coverage-gap and analyst-concentration findings surfaced as ranked items, not anecdotes |
| **IT / Data Leadership (technical buyer)** | Platform, governance, cost of ownership | One governed platform from ingestion to operational app, with tenant-scoped access enforced by Unity Catalog and no separate BI, chatbot, or app-hosting stack |

---

## Business Value and Concrete Outcomes

### From Weekly Review to Morning Briefing

A nightly Lakeflow job refreshes the data pipeline and runs detection rules across all clients. The delivery manager starts the day with ranked findings, each carrying its evidence, the dollar exposure, and the breach clock. The shift is from reactive (monthly review surfaces a five-week-old problem) to proactive (the scan runs before anyone asks).

### Conversational Root-Cause Analysis

The in-app AI assistant routes each question to the right specialist:

- A **Delivery Genie space** for client operations, handoff patterns, SLA exposure, and cohort benchmarks
- A **Portfolio Genie space** for margin, ARR at risk, NRR trends, and scope creep
- Finding and remediation tools that carry each client's MSA and SOW constraints

A single question — *"Why is payments backlog rising?"* — returns a four-part answer: what changed (handoffs, not volume), why (mis-triage at intake), what it costs ($620K in credits, 11-day breach window), and what to copy (the benchmark client's two-stage intake). Every reasoning step is visible in a Thinking panel and traced in MLflow.

### Closing the Loop: From Insight to Governed Action

The agent drafts remediation paths ranked by impact against effort, each annotated with the relevant MSA/SOW constraint. It then **stops for human approval** — a hard stop in the agent's tool chain, not a UI nicety. When the delivery manager approves, the decision, tasks, and escalation are written atomically to Lakebase, and the cockpit re-renders live. Rejected recommendations are kept with the reasoning so future guidance can account for them.

### Quantified Impact (Illustrative, Based on Demo Scenario)

| Outcome | Value |
|---|---|
| SLA credits protected (28-day exposure, affected clients) | ~$620K |
| Annualized risk reduced after remediation | ~$1.2M |
| Time from signal to root cause | Weeks (monthly review) → minutes (one question) |
| Handoffs per incident, target after fix | ~2.9 → ~1.2–1.5 (benchmark / cohort norm) |
| Fixed-fee scope-creep leak surfaced (VP view) | ~$2.0M / year |
| ARR at renewal risk made visible (VP view) | ~$14.3M across 5 accounts |

---

## Demo Narrative

**Frame:** Tuesday morning. The overnight portfolio scan has flagged that the payments backlog is escalating into its fifth week. The delivery manager opens the Service Delivery Intelligence cockpit. The full demo runs in approximately 6–8 minutes.

### Act 1 — The Morning Briefing (1 minute)

The briefing screen shows three ranked findings and portfolio KPI tiles: SLA attainment trending down, open backlog trending up, first-contact resolution below the cohort, and cost-to-serve. The payments finding sits at the top with the computed credit exposure and the breach clock.

> *"This is a Databricks App — full-stack, hosted on Databricks, with OAuth and Unity Catalog governance built in. The operational state the delivery manager works against — the queue, approvals, the decision log — lives in Lakebase, a serverless Postgres database kept in sync with the Gold tables the Lakeflow Spark Declarative Pipeline produces from the ITSM, contact-centre, staffing, and CRM feeds."*

### Act 2 — Ask Why, In the App (2 minutes)

In the assistant dock, the delivery manager types *"Why is payments backlog rising?"* The investigation thread streams: volume is flat, handoffs per incident have nearly doubled, mis-triage drives approximately 70% of the growth, the pattern is structural against the cohort, and a benchmark client is the portable counter-example.

> *"This is AI/BI Genie, built into the app. It routes each question to the right specialist — the Delivery Genie space for client operations, the Portfolio Genie space for margin and renewals — and you can watch every step in the Thinking panel and in MLflow. Every read is tenant-scoped through Unity Catalog: no client's row-level data crosses a tenant boundary; cross-client comparison uses normalized benchmark views only."*

> *"Same Gold tables, same metrics — Genie One for anyone who just wants to ask, the app for the team that operates the business."*

### Act 3 — Act on It, With Approval (2 minutes)

The delivery manager asks *"What should I change this week?"* The agent drafts three remediation paths, each checked against the MSA and SOW, plus an escalation and a customer briefing:

- **Path A:** Re-point triage and add a skill tag for ISO 20022 failures — do now
- **Path B:** A shared specialist pod covering the uncovered shift window — in parallel
- **Path C:** Standardize the benchmark client's two-stage intake design — Q4

The agent stops for approval. The delivery manager approves Paths A and B. The decision, escalation, and tasks are written to Lakebase. KPI tiles update. The finding flips to "in remediation."

> *"This is what separates an app from a chatbot — it can act. The approval is a hard stop in the agent's tool chain. On commit it writes audit rows to Lakebase and the cockpit re-renders. Rejected recommendations are kept with the reasoning. Humans in the loop, by design."*

### Optional Act 4 — The VP View (1–2 minutes)

Switch persona to the Delivery VP. The Executive Briefing shows blended margin down approximately 183 basis points, approximately $14.3M ARR at renewal risk, NRR at approximately 105%, and approximately 38% of senior architects concentrated on the top three accounts. Ask the Portfolio Genie space about fixed-fee scope creep to surface the approximately $2.0M annual leak.

### Closing

> *"No single system held the answer. It was in the join across ITSM, the contact centre, staffing, SLAs, margin, and CRM, for all 31 clients at once. Lakeflow Connect ingests from every source, the Lakeflow Spark Declarative Pipeline shapes it into Gold, and from there the acting layer is wide open: Genie and Genie One for the ask-anything crowd, a Genie agent plus Lakebase plus a Databricks App when the team needs to operate the business — all under one Unity Catalog permission model. Ingest everything; then build whatever you need on top."*

---

## Where This Fits in the Sub-Industry

### Managed Services / IT Services (MSP)

The pattern fits any provider that delivers ongoing, SLA-bound services to many clients from shared teams: IT and infrastructure managed services, BPO and contact-centre outsourcing, application management, and managed security. It is especially strong where clients sit in regulated verticals such as Financial Services or Healthcare, because contract terms are strict and SLA misses carry real credits.

**Why the pattern fits:**

- **Multi-tenant by nature.** Many clients share analysts and tooling, but data must stay tenant-scoped. Unity Catalog makes that enforceable rather than a convention.
- **Contract-driven economics.** SLAs, credits, handoff ceilings, and fixed-fee scopes are all structured data, so they can be checked automatically against every incident.
- **Operational, not just analytical.** The delivery team has to *do* something every morning. An app that writes back to the operational record is worth more than a report.
- **Benchmarking without breaking tenancy.** The most useful question an MSP can ask is "who has already solved this?" Normalized cohort benchmark views let a delivery manager compare a client against peers and find a portable counter-example without seeing any other client's row-level data.
- **Triage and handoffs as a leading indicator.** Handoffs per incident and mis-triage rate move weeks before SLA attainment does. Tracking them per client and per category against the cohort catches a routing problem while it is still cheap to fix.
- **From insight to governed action.** Most analytics stops at the chart. Here the agent drafts remediation that respects each MSA, waits for human approval, and writes the decision back with a full audit trail. The next scan, the next QBR, and the next renewal conversation all start from what was actually decided.

---

## Databricks Products in the Story

| Capability | Product | Role in the Demo |
|---|---|---|
| Ingest ITSM, contact-centre, staffing, and CRM data | **Lakeflow Connect** | Talk track — pulls feeds from source systems with no custom plumbing so the wave is visible the morning it peaks |
| Shape raw feeds into governed Gold tables and findings | **Lakeflow Spark Declarative Pipelines** | Built — silver → gold → detection signals → findings → remediation paths |
| One definition of every KPI | **Unity Catalog Metric Views** | Built — a single governed metric view defines incident count, handoffs per incident, FCR rate, SLA breaches, credits, and more; Genie and the app read the same numbers |
| Nightly portfolio scan | **Lakeflow Jobs** | Built — refresh pipeline → freeze AI narratives → sync Lakebase; paused in demo mode |
| Natural-language analytics for each persona | **AI/BI Genie** | Built — two governed spaces (Delivery and Portfolio); also talk track for Genie One |
| In-app agent that investigates, drafts, and acts | **Model Serving (Foundation Model API) + MLflow Tracing** | Built — the Ask Genie agent routes questions across Genie spaces and finding/remediation tools, with every turn traced |
| Operational state and write-back | **Lakebase** | Built — serverless Postgres behind the cockpit; the live finding queue, remediation tasks, escalation log, and decision audit trail |
| The cockpit itself | **Databricks Apps** | Built — full-stack React + Node application hosted on Databricks with OAuth and resource bindings |
| Tenant-scoped access, lineage, and audit | **Unity Catalog** | Talk track — one permission model across all client tenants plus a shared portfolio schema; tenant-scoped reads, benchmark-only cross-client comparison, full audit lineage |
| No-code front door for everyone outside the delivery team | **Genie One** | Talk track — same governed data, ask in natural language |
| How the cockpit itself was built and iterated | **Databricks Code** | Talk track — the full pipeline, Genie agents, and app built and iterated in Databricks |