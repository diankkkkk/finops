# Managed Services Intelligence — Service Delivery Cockpit

## The Story

| | |
|---|---|
| **Company** | A managed-services provider (MSP) running IT & operations for 31 clients across four practices |
| **Hero** | Ian Murphy, Service Delivery Director (non-technical) — owns SLA attainment, escalations, and margin across the book of business |
| **Problem** | Since the ISO 20022 migration, payments incidents at three Financial-Services clients have been bouncing between queues — escalating for **5 weeks** while volume stayed flat. **~$620K in SLA service credits** are in play, and Meridian Trust's P2 attainment crosses its MSA floor in **~11 days** |
| **Investigation** | Ian asks the cockpit *"Why is payments backlog rising?"* — **Genie** correlates ticket trends, customer health and service benchmarks across 6 operational domains and isolates the accounts, regions and issue pattern driving the spike |
| **Root cause** | Payments incidents are **mis-triaged at intake** — tier-1 has no skill tag for settlement-file / ISO 20022 failures, so they bounce to generalists and get handed off **~2.9×** per incident vs a **~1.5** cohort norm. ~70% of the handoff growth traces to this one path |
| **Impact** | Ian draws escalations, a customer briefing and ranked remediation tasks; after he approves, the agent **writes back** to the operational record and closes the loop. **$1.2M annualized risk reduced** |

### Demo Assets — names & IDs

| Asset | Name | ID |
|---|---|---|
| **Catalog · Schema** | `solution_builder` · `demo_managed_services_incident_cockpit_d849bb` | — |
| **Raw data volume** | `raw_data` | `/Volumes/solution_builder/demo_managed_services_incident_cockpit_d849bb/raw_data` |
| **SQL Warehouse** | — | `a94beda3aab06fa4` |
| **SDP Pipeline** | `Service Delivery Intelligence Pipeline_d849bb` | `28f9ca86-89e6-4f33-a1a3-0e85a0fe1bce` |
| **Lakeflow Job** | `Nightly Portfolio Scan_d849bb` (paused) | `621988092962906` |
| **Metric View** | `mv_service` | `solution_builder.demo_managed_services_incident_cockpit_d849bb.mv_service` |
| **Genie Space** | `Service Ops (Delivery Manager)_d849bb` | `01f1c1a9e0b31a7888c53840fdab5089` |
| **Genie Space** | `Portfolio Commercial (Delivery VP)_d849bb` | `01f1cbf6eda01ef6af9f8ea98adacc7d` |
| **Ask Genie agent** | in-app agent in `dbgen-sdi-d849bb` (`app/server/agent/serviceops.ts`) on Model Serving `databricks-gpt-5-4`, traced in MLflow | — |
| **Lakebase** | project `dbdemos-asset-generator-6` · database `dbgen_sdi_d849bb` · schema `app` | `ea37610e-b53c-4c7f-8ab9-cea49abe7a2c` |
| **Databricks App** | `dbgen-sdi-d849bb` (deployed · Running) | Service principal `f215a8c2-04c4-49a9-806f-8dfc5533e855`. Shown under Compute → Apps and in the Deployed Resources panel |
| **Workspace folder** | pipeline sources | `/Workspace/Users/${workspace.current_user.userName}/vantage_service_ops_d849bb` |

> **Key tables:** `gold_incident_daily`, `gold_client_scorecard`, `gold_practice_rollup`, `gold_findings`, `gold_remediation_paths`, `gold_handoff_weekly`, `gold_cohort_benchmark`, `gold_sla_exposure`, plus silver sources. The full table catalog is in [Deployed Assets — Quick Reference](#deployed-assets--quick-reference). For clickable links, use the app's **Deployed Resources** panel.

---

## Overview

Ian opens the **Service Delivery Intelligence** cockpit on Tuesday morning. An overnight portfolio scan has already surfaced three findings across 31 clients and four practices. The headline one is escalating into its 4th week: **payments incident backlog is rising at three clients while first-contact resolution falls** — and roughly **$620K in SLA service credits** are in play, with Meridian Trust's P2 SLA crossing its floor in about 11 days.

He asks one question: *"Why is payments backlog rising?"*

He asks **Genie**, right in the app. It routes the question to the right **Genie** specialist — delivery data or portfolio data — to trace it. Volume is flat; what changed is **handoffs per incident** (~2.9 vs a ~1.5 cohort norm). It isolates the root cause (mis-triage at intake with no ISO 20022 skill tag), confirms the pattern is structural against the cohort benchmark, and finds that **Sterling Mutual** — same tooling, different intake design — runs at ~1.2 handoffs. Then it drafts **three remediation paths ranked by impact vs effort**, each checked against the clients' MSAs and SOWs, plus a Meridian escalation and a customer briefing.

Ian reviews, approves path **A this week + B in parallel** → the agent **writes the decision, the escalation and the remediation tasks back to the operational record** in Lakebase. The cockpit's KPI tiles and queue flip live. Loop closed.

**Duration:** 6–8 minutes

---

## Key Numbers

All values are **computed** by the pipeline from generated raw data (nothing is seeded in gold). The generator only *biases* behaviour (a mis-triage wave after the ISO 20022 migration, a two-stage intake at the benchmark client, scope creep on fixed-fee work); every number below is derived by SQL. Values move slightly between regenerations — `data_generation/validate.sql` checks each one stays inside its story band (the trigger range), shown in brackets.

| Metric | Current computed value | Story band |
|--------|-------|-----|
| Portfolio | 31 clients · 4 practices | — |
| Affected clients (computed signal) | Meridian Trust, Halstead Capital, Northwind Federal CU | 2–4 |
| Payments handoffs / incident (28d) | **2.9** affected vs **1.5** cohort | gap 1.0–2.5 |
| Escalation | **5** consecutive weeks above the alert line | 3–6 |
| Payments volume vs pre-migration baseline | **−8%** (flat — routing, not demand) | ±15% |
| Share of handoff growth from mis-triage | **69%** | 55–90% |
| First-contact resolution | **62.7%** vs cohort **71.9%** (−9.2 pts) | −4 to −15 |
| SLA service credits (28d, affected) | **$619K** | $400–900K |
| Meridian Trust P2 breach window | **11 days** to its 80% MSA floor (5 breaches left) | 5–21 |
| Benchmark client (computed) | Sterling Mutual — **1.23** handoffs, 75.3% FCR | ≤85% of cohort |
| Ridgeway Health concentration | 2 analysts >94% util, CSAT −0.7 | ≤ −0.3 |
| VP: blended margin | **28.1%**, −183 bps vs Q1 | −100 to −300 bps |
| VP: ARR at renewal risk | **$14.3M** across 5 accounts, +$2.6M vs last quarter | $10–20M |
| VP: NRR | 105.2%, −4.2 pts (HLS steepest) | −1 to −8 |
| VP: senior architects on top-3 accounts | **38%**, utilization 92.5% | 33–45% |
| VP: fixed-fee scope-creep leak | **$2.0M** / yr | $1–4M |

---

## Demo Walkthrough

**Frame:** Tuesday morning. The overnight portfolio scan pinged Ian — payments backlog is escalating into its 4th week. He opens the Service Delivery Intelligence cockpit.

### Act 1 — The morning briefing (1 min)
Open the cockpit. The **briefing** screen shows three ranked findings, portfolio KPI tiles (SLA attainment ▼, open backlog ▲, FCR ▼ vs cohort, cost-to-serve), and the escalating payments finding at the top with the computed credit exposure (~$620K) and Meridian's breach clock (~11 days).

> *"This is a **Databricks App** — full-stack, hosted on Databricks, OAuth and Unity Catalog governance built in. The operational state Ian works against — the queue, approvals, the decision log — lives in **Lakebase**, serverless Postgres kept in sync with the Gold tables the **SDP pipeline** produces from **Lakeflow Connect** feeds (ServiceNow, Zendesk, the staffing and CRM systems)."*

### Act 2 — Ask why, in the app (2 min)
In the assistant dock, type **`Why is payments backlog rising?`** The investigation thread streams: volume is flat, **handoffs/incident** tripled; it ranks likely root causes and confirms the pattern is **structural** against the cohort, surfacing Sterling Mutual as the portable counter-example.

> *"This is **Genie**, built into the app. It routes each question to the right specialist — the Delivery Genie space for client operations, the Portfolio Genie space for margin and renewals, and the finding and remediation tools that carry the MSA/SOW constraints — and you can watch every step in the Thinking panel and in MLflow. Every read is tenant-scoped through **Unity Catalog**: no client's row-level data crosses a tenant boundary; cross-client comparison uses normalized benchmark views only."*

> *"Same Gold tables, same metrics — **Genie One** for anyone who just wants to ask, the app for the team that operates the business."*

### Act 3 — Act on it, with approval (2 min)
Click **`What should I change this week?`** The agent drafts **three remediation paths** (A: re-point triage + skill tag, do-now; B: shared 14:00–22:00 UTC specialist pod, in parallel; C: standardize Sterling's two-stage triage, Q4), each annotated with MSA/SOW constraints — plus a **Meridian escalation** and a **customer briefing**. Agent **stops for approval**.

Ian approves **A + B** → the write tool commits atomically to Lakebase: decision logged, escalation raised, remediation tasks created, briefing marked ready. **KPI tiles tick, the finding flips to "in remediation," the thread is saved and resumable.**

> *"This is what separates an app from a chatbot — it can **act**. The 'wait for approval' is a hard stop in the agent's tool chain, not a UI nicety. On commit it writes refund-grade audit rows to Lakebase and the cockpit re-renders. Rejected recommendations are kept with Ian's reasoning so future guidance can take them into account. **Humans-in-the-loop, by design.**"*

### Closing
> No single system held the answer — it was in the join across ITSM, the contact centre, staffing, SLA, margin and CRM, for all 31 clients at once. **Lakeflow Connect** ingests from every source, **SDP** shapes it into Gold, and from there the acting layer is wide open: **Genie / Genie One** for the ask-anything crowd, **Genie agents + Lakebase + Databricks App** when the team needs to operate the business — all under one **Unity Catalog** permission model. **Ingest everything; then build whatever you need on top.**

---

## Products Showcased

"Build" = a resource we provision. "Talk track" = a platform capability we mention live but don't build per-demo.

| Product | Mode | What it does in this demo |
|---------|------|---------------------------|
| **Lakeflow Connect** | Talk track | Pulls ServiceNow/Zendesk incidents, contact-centre interactions, staffing, SLA, margin and CRM feeds for all 31 clients — no custom plumbing, so the wave is visible the morning it peaks |
| **SDP Pipeline** | Build | Turns those raw feeds into the Gold tables (incidents, handoffs, SLA, client health, benchmarks) that Genie and the app read |
| **AI/BI Genie** | Build | Two governed NL spaces (Delivery and Portfolio) — trace the spike to mis-triage, compare against the cohort benchmark |
| **Genie agent (Ask Genie)** | Build | The brain in the app's dock — routes Ian's questions across the two Genie spaces and the finding tools, drafts ranked remediations, escalations and briefings, and gates the write on approval. Built on **Model Serving** (Foundation Model API) with **MLflow Tracing** |
| **Lakebase** | Build | Serverless Postgres behind the cockpit — the live finding queue, remediation tasks, escalation and decision log the agent writes back to |
| **Databricks Apps** | Build | Hosts the Service Delivery Intelligence cockpit — AppKit (React + Node), OAuth + resource bindings, no separate hosting |
| **Lakeflow Jobs** | Build | Orchestrates the nightly portfolio scan — refresh Gold → sync Lakebase → regenerate the morning briefing findings |
| **Genie One** | Talk track | The no-code front door for everyone outside the delivery team — same governed data, ask in natural language |
| **Genie Code** | Talk track | How this whole cockpit — pipeline, Genie agents, app — gets built and iterated on in Databricks |
| **Unity Catalog** | Talk track | One permission model across 31 client tenants + a shared portfolio schema — tenant-scoped reads, benchmark-only cross-client comparison, full audit lineage |

---

## Deployed Assets — Quick Reference

The source of truth is **`resources.json`** → `created_resources`, which the build updates on every deploy. The app reads the same IDs from `app/.env` and `app/config/app.json`. For clickable links, open the app's **Deployed Resources** panel, which builds them against the correct workspace.

### Core platform

| Asset | Name | ID / location | Built from |
|---|---|---|---|
| Catalog · Schema | `solution_builder` · `demo_managed_services_incident_cockpit_d849bb` | — | — |
| Raw data volume | `raw_data` | `/Volumes/solution_builder/demo_managed_services_incident_cockpit_d849bb/raw_data/` (incidents, incident_activity, clients, interactions, analysts, … as parquet) | `data_generation/generate_data.py` |
| SQL Warehouse | — | `a94beda3aab06fa4` | — |
| SDP Pipeline | `Service Delivery Intelligence Pipeline_d849bb` | `28f9ca86-89e6-4f33-a1a3-0e85a0fe1bce` | `pipeline/transformations/01_silver.sql`, `02_gold.sql`, `03_gold_findings.sql` |
| Lakeflow Job (nightly portfolio scan, paused) | `Nightly Portfolio Scan_d849bb` | `621988092962906` | refresh Gold → sync Lakebase → regenerate findings |
| Metric View | `mv_service` | `solution_builder.demo_managed_services_incident_cockpit_d849bb.mv_service` | `metric_view/mv_service.sql` |
| Genie Space | `Service Ops (Delivery Manager)_d849bb` | `01f1c1a9e0b31a7888c53840fdab5089` | `data_generation/build_genie.py` |
| Genie Space | `Portfolio Commercial (Delivery VP)_d849bb` | `01f1cbf6eda01ef6af9f8ea98adacc7d` | `data_generation/build_genie_vp.py` |
| Ask Genie agent | in-app (`dbgen-sdi-d849bb`) | Model Serving `databricks-gpt-5-4` · MLflow agent-traces experiment | `app/server/agent/serviceops.ts`, `specifications/05-agent-bricks.md` |
| Lakebase (Postgres) | project `dbdemos-asset-generator-6` · database `dbgen_sdi_d849bb` · schema `app` | project `ea37610e-b53c-4c7f-8ab9-cea49abe7a2c` | `app/server/db/schema.ts` |
| Databricks App | `dbgen-sdi-d849bb` (deployed · Running) | SP `f215a8c2-04c4-49a9-806f-8dfc5533e855` | `app/` |
| Workspace folder | — | `/Workspace/Users/${workspace.current_user.userName}/vantage_service_ops_d849bb` | — |

> **Retired:** the Multi-Agent Supervisor `Service Delivery Assistant_d849bb` (endpoint `mas-bc7b3e7f-endpoint`) was deleted on 2026-11-05. Its routing now lives in the Ask Genie agent (see `resources.json` → `retired_resources`).

### Live mode — phase 2 (parked)

This demo runs in **demo mode** only. A separate, stopped live stack (`*_live_d849bb`) exists for phase 2 and cannot affect the demo. Status, safeguards and the resume checklist are in `specifications/14-live-mode-phase2.md`.

### Unity Catalog tables (schema `demo_managed_services_incident_cockpit_d849bb`)

| Layer | Table | What it holds |
|---|---|---|
| Silver | `silver_incidents` | One row per incident: client, practice (vertical), domain, category, queue, priority, handoffs, FCR, MTTR, SLA breach, credits, mistriage flag |
| Silver | `silver_incident_routing` | Hop-by-hop routing/activity per incident (queue dwell, handoffs) |
| Silver | `silver_interactions` | Contact-centre interactions (calls, chats, CSAT) |
| Silver | `silver_analysts` | Analyst roster, skill tags and seniority (junior / mid / senior) |
| Silver | `silver_contract` | Per-client MSA/SOW terms: SLA, FCR and dwell targets, handoff ceiling, ARR |
| Silver | `silver_engagement` | Engagements: revenue, delivered cost, margin target, fixed-fee flag, scope creep |
| Silver | `silver_client_manager` | Client → owning delivery manager |
| Gold | `gold_incident_daily` | Canonical daily grain (client × practice × domain × category × region × priority); source for `mv_service` and the VP vertical trends |
| Gold | `gold_handoff_weekly` | Payments handoffs/incident per week, affected clients vs cohort median |
| Gold | `gold_client_scorecard` | Per-client trailing-30-day snapshot vs contract targets, plus health status and credits exposed |
| Gold | `gold_cohort_benchmark` | Normalized cohort medians for cross-client comparison |
| Gold | `gold_practice_rollup` | Per-vertical revenue, blended margin vs target, ARR at risk, talent pyramid (VP briefing) |
| Gold | `gold_sla_exposure` | Open SLAs at risk, breach window and credit exposure |
| Gold | `gold_signal_handoff_divergence` · `gold_signal_concentration` · `gold_signal_benchmark` | Detection signals that feed the findings |
| Gold | `gold_findings_facts` · `gold_findings` | Ranked morning-briefing findings with evidence |
| Gold | `gold_remediation_paths` | Remediation options per finding (impact, effort, confidence, MSA constraint) |
| Metric view | `mv_service` | Governed KPIs: incident_count, handoffs_per_incident, fcr_rate, avg_mttr_hours, open_backlog, sla_breaches, credits_usd, mistriage_rate. Dimensions: date, client_name, practice, domain, category, region, priority |

### Lakebase tables (schema `app`)

| Group | Table | Purpose |
|---|---|---|
| Chat state | `conversations` · `messages` · `feedback` · `conversation_findings` | Assistant chat history, thumbs up/down, and which Ask Genie chats touched which finding (drives the Investigations page) |
| Delta mirror | `client_scorecard` · `findings` · `remediation_paths` | Copies of the Gold tables, synced at boot, that the app reads and writes |
| Write surface | `remediation_tasks` · `escalations` · `customer_briefings` · `reports` | What the agent writes on approval (escalations and briefings are per affected client); plus the append-only `findings.decision_log`, and `client_action_drafts` (which chat holds a prepared, not-yet-approved escalation or briefing) |

---

## Data & Agent Flow (with asset names)

The platform view lives in the **Architecture** tab (`architecture.md`). The flow below traces the same path asset by asset.

```mermaid
flowchart LR
  subgraph SRC["Sources (Lakeflow Connect — talk track)"]
    S1[ServiceNow · ITSM incidents]
    S2[Zendesk · contact centre]
    S3[Workday · staffing]
    S4[Salesforce · CRM / MSA]
  end

  subgraph UC["Unity Catalog · solution_builder.demo_managed_services_incident_cockpit_d849bb"]
    VOL[("Volume raw_data<br/>incidents · incident_activity · clients<br/>interactions · analysts · contracts · engagements")]
    subgraph PIPE["SDP Pipeline · Service Delivery Intelligence Pipeline_d849bb"]
      SIL["01_silver.sql<br/>silver_incidents · silver_incident_routing<br/>silver_interactions · silver_analysts<br/>silver_contract · silver_engagement · silver_client_manager"]
      GOLD["02_gold.sql<br/>gold_incident_daily · gold_handoff_weekly<br/>gold_client_scorecard · gold_cohort_benchmark<br/>gold_practice_rollup · gold_sla_exposure"]
      FIND["03_gold_findings.sql<br/>gold_signal_* · gold_findings_facts<br/>gold_findings · gold_remediation_paths"]
    end
    MV{{"Metric View · mv_service<br/>FCR · handoffs · backlog · SLA · credits<br/>by date · client · practice · domain"}}
  end

  JOB(["Lakeflow Job · Nightly Portfolio Scan_d849bb<br/>refresh pipeline → freeze narratives → sync Lakebase (paused)"])

  subgraph CONSUME["Consumption"]
    GENIE["Genie Space · Delivery<br/>Service Ops (Delivery Manager)_d849bb"]
    GENIEVP["Genie Space · Portfolio<br/>Portfolio Commercial (Delivery VP)_d849bb"]
  end

  subgraph APPBOX["Databricks App · dbgen-sdi-d849bb (React + Express)"]
    UI["Delivery Manager & Delivery VP pages<br/>Briefing · Clients · Benchmarking · Investigations<br/>Executive Briefing · Practices & Verticals · QBR"]
    AG["Ask Genie agent (in-app, Model Serving + MLflow)<br/>routes to Genie spaces + finding / remediation tools"]
  end

  LB[("Lakebase · dbgen_sdi_d849bb · schema app<br/>findings · client_scorecard · remediation_paths<br/>remediation_tasks · escalations · reports · chat")]

  S1 & S2 & S3 & S4 --> VOL
  VOL --> SIL --> GOLD --> FIND
  GOLD --> MV
  JOB -. triggers .-> PIPE
  JOB -. sync .-> LB
  MV --> GENIE
  GOLD --> GENIE
  FIND --> GENIE
  GOLD -- "charts · /api/charts/*" --> UI
  FIND -- "boot sync" --> LB
  LB <--> UI
  UI --> AG
  GOLD --> GENIEVP
  AG -- "query_data · delivery" --> GENIE
  AG -- "query_data · portfolio" --> GENIEVP
  AG -- "approved write-back" --> LB
```

**Reading the flow**
1. **Ingest:** client systems land as parquet in the `raw_data` volume. In production this would be Lakeflow Connect.
2. **Transform:** pipeline `Service Delivery Intelligence Pipeline_d849bb` builds silver tables (`01_silver.sql`), then the gold KPI tables (`02_gold.sql`), then the detection signals, findings and remediation paths (`03_gold_findings.sql`).
3. **Govern:** metric view `mv_service` defines every KPI once. Genie and the app read the same numbers.
4. **Orchestrate:** the nightly job `Nightly Portfolio Scan_d849bb` (paused in demo mode) refreshes the pipeline, freezes the AI narratives and syncs Lakebase.
5. **Consume:** the app's pages read gold tables for charts and Lakebase for the live finding queue. All AI questions go to the floating Ask Genie chat: the Ask Genie agent routes each question to the Delivery or Portfolio Genie space (`query_data`, shown as a result card with a chart, table and SQL) or to the finding and remediation tools, which carry the MSA/SOW constraints.
6. **Act:** when a remediation is approved, the agent writes tasks, escalations and the decision log back to Lakebase.
