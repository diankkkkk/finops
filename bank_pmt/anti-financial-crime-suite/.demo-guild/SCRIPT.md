# AFC Suite (Anti‑Financial‑Crime) — Demo Script (5 minutes)

This script is a reusable talk track for presenting the **AFC Suite** Databricks demo as an end‑to‑end banking/payments anti‑financial‑crime workflow. It is grounded in the repo’s shipped capabilities: **Databricks Apps**, **Unity Catalog**, **Lakebase (Postgres)**, **Structured Streaming**, **Model Serving**, **MLflow Tracing**, **Genie**, and **AI/BI Dashboards**.

> Guardrails for this script:
> - Use placeholders like `{catalog}.{schema}` when referencing data assets.
> - Do **not** mention workspace paths, file names, endpoint names, or specific app instance names.
> - If a capability depends on optional setup (e.g., Genie space creation, Delta Sharing), call that out plainly.

---

## 0) One‑sentence positioning (10 seconds)

**What to say:**  
“This is an end‑to‑end anti‑financial‑crime workflow built entirely on Databricks—one governed platform that takes a single suspicious actor from onboarding, through screening and monitoring, into investigation, regulatory filing, and auditability—without stitching together disconnected tools.”

**Value to emphasize:**  
- A single platform for **data + AI + governance + audit**  
- **Operational workflow** backed by real governed tables and traceability

---

## 1) Start at the narrative timeline (30–45 seconds)

**What to show:**  
Open the main Databricks App and land on the **narrative timeline** / module navigation (the app is a single shell that mounts multiple scenes).

**What to say:**  
“The demo is organized as a timeline so we can walk one continuous story. Each scene is a workflow screen, but every screen is backed by governed data and deep‑links to underlying Databricks assets—tables, models, traces, dashboards.”

**Value to emphasize:**  
- Not a “mock UI”: it’s a Databricks App backed by **Unity Catalog** and platform services  
- The story is cohesive: onboarding → screening → monitoring → investigation → filing → oversight

---

## 2) Onboarding & KYC (60–75 seconds)

**What to show (high level):**
- The **Onboarding & KYC** scene with side‑by‑side “customer journey” and “operations view”
- A higher‑risk journey that includes a **verification call transcription** and structured extraction

**What to say:**  
“Here we onboard customers across increasing complexity—personal, business, and non‑profit. The operations view shows a deterministic control checklist: capture identity, parse documents, screen parties, assess ownership, calibrate diligence depth using a risk signal, and record outcomes.”

Then:  
“For higher‑risk onboarding, a verification call is transcribed and structured in‑flight. The key point is that the workflow is agentic where it should be, but still governed: outcomes are written to governed tables and the decision process is traceable.”

**Databricks products to name (only what’s present):**
- **Databricks Apps** for the workflow UI/API
- **Model Serving** for LLM reasoning and transcription (the repo provisions a transcription endpoint and uses a served model for reasoning)
- **Unity Catalog** for governed onboarding outputs and reference/list data
- **Lakebase (Postgres)** for app state in live conversational flows (the repo uses Lakebase for stateful app patterns)

**Value to emphasize:**  
- Risk‑based onboarding: diligence depth is calibrated by a **Risk Engine** signal (the KYC module reads risk; it does not compute it)
- Evidence capture + structured outputs enable downstream monitoring/investigation without rework

**What not to claim:**  
- Don’t claim external case management integrations; the repo focuses on Databricks-native workflow and governed tables.

---

## 3) Screening (Payment Network) — real‑time payments (45–60 seconds)

**What to show:**  
The **Screening** scene with a live payment flow visualization (geographic corridors, clean vs flagged).

**What to say:**  
“This is real‑time payment screening. A streaming job generates payment messages and lands them into a Lakebase-backed operational store for low-latency reads. Screening checks run against sanctions/PEP/watchlist/adverse media signals and produce governed screening events.”

**Databricks products to name:**
- **Structured Streaming** for continuous payment message generation/processing
- **Lakebase (Postgres)** as the low-latency operational store for the live payment stream
- **Unity Catalog** for governed screening outputs and reference/list tables

**Value to emphasize:**  
- Real-time operational UX backed by streaming + Lakebase  
- Screening results are **append-only events** in the governed model (separating machine results from human dispositions)

**Plain limitation to mention (if asked):**  
- The repo includes setup steps for the payment Lakebase project that are not fully “one-command” in the same way as other seeded scenes; it’s documented as a separate setup flow.

---

## 4) Monitoring — alert queue with regulatory urgency (45–60 seconds)

**What to show:**  
The **Monitoring** scene:
- Alert queue ordered by **regulatory urgency / SAR clock**
- Open a case showing the “smoking gun” pattern (round‑trip loop across related accounts)

**What to say:**  
“Monitoring prioritizes work by regulatory urgency—alerts carry a countdown clock rather than a generic ‘age.’ When we open a case, we can see the suspicious pattern: related accounts moving value in a tight loop, inconsistent with the customer’s profile.”

**Databricks products to name:**
- **Unity Catalog** tables for alerts, detections, dispositions, and typologies
- A monitoring model is present in the repo (described as an XGBoost classifier with explainability artifacts stored separately)

**Value to emphasize:**  
- Operational triage aligned to compliance deadlines  
- Model outputs are pinned with versions and feature snapshots for auditability

---

## 5) Investigations — EDD case file + “Ask the data” (60–75 seconds)

**What to show:**  
The **Investigations** scene:
- Worklist/backlog
- Open an EDD case file that consolidates multiple workstreams (ownership, link analysis, adverse media, transaction patterns, etc.)
- If available in the environment: the in-app **Genie** panel (“Ask the Ledger” / “Ask the Data”)

**What to say:**  
“This is where we collapse multiple investigative workstreams into one case file—ownership, network link analysis, adverse media, transaction behavior, and supporting evidence—then produce a recommended disposition with residual risk.”

Then:  
“And for ad-hoc questions, the app can proxy a Genie space so investigators can ask natural-language questions over governed investigation data. If the Genie space isn’t configured in a workspace, the rest of the investigation workflow still runs—Genie is an optional enhancement.”

**Databricks products to name:**
- **Genie** (optional, workspace-specific setup)
- **Unity Catalog** for governed investigation tables and evidence references
- **MLflow Tracing** (feeds the Agent Ledger; see next step)

**Value to emphasize:**  
- Faster EDD assembly: one platform, one governed data model  
- Natural-language access to governed data (when Genie is configured)

---

## 6) Disclosure / Regulatory filing — SAR workflow + (optional) sharing (45–60 seconds)

**What to show:**  
The **Disclosure / SAR filing** scene:
- SAR assembled and moved through statuses (draft → review → filed)
- 30‑day clock alignment with investigation

**What to say:**  
“Once disposition requires filing, the SAR workflow is tracked as a governed operational record with lifecycle timestamps. The key is timeliness and defensibility: the filing is linked back to the case disposition and evidence chain.”

**Optional (only if enabled in the workspace):**  
“If the environment allows it, the demo can also publish regulator-facing artifacts via governed sharing. If sharing isn’t enabled by admin grants, the filing workflow still works; only the external share step is skipped.”

**Databricks products to name:**
- **Unity Catalog** for SAR and regulatory submission records
- **Delta Sharing** is referenced in setup as optional and admin-dependent (do not imply it always runs)

**Value to emphasize:**  
- End-to-end traceability from detection → investigation → filing  
- Governance and access control matter (tipping-off constraints are explicitly modeled as schema-level access concerns)

---

## 7) Always‑on: Risk Engine (30–45 seconds)

**What to show:**  
The **Risk Engine** view (residual risk breakdown by factor/category).

**What to say:**  
“This is the risk-based spine: one risk signal per customer calibrates controls across onboarding, screening, monitoring, and investigation. The methodology is config-driven and versioned, and every score pins the versions used so it’s reproducible.”

**Databricks products to name:**
- **Model Serving** for online scoring (the repo includes a serving model contract)
- **Unity Catalog** for risk profiles and effective-dated reference configuration
- **Lakehouse Monitoring** is present as a native monitoring resource for the risk engine (not a custom metrics table)

**Value to emphasize:**  
- Risk-based, explainable, reproducible scoring  
- Monitoring is native (Lakehouse Monitoring), not hand-rolled

---

## 8) Always‑on: Agent Ledger — auditability of AI decisions (60 seconds)

**What to show:**  
The **Agent Ledger** UI:
- Decision ledger list (agent recommendation vs human decision)
- Open a run into the **trace inspector** (graph + step-by-step tool calls and evidence quotes)

**What to say:**  
“This is the audit layer for agentic workflows. Every automated decision is logged into a governed decision ledger. You can see the agent’s recommendation, whether a human reviewed or overrode it, and drill into a trace inspector that shows the decision graph and the evidence each step relied on.”

**Databricks products to name:**
- **MLflow Tracing** as the source of spans
- **Unity Catalog** tables for the ledger outputs
- **Lakebase (Postgres)** synced tables used by the ledger app for operational reads
- **Genie** proxying is supported in the ledger app (space must be configured)

**Value to emphasize:**  
- “Trust and audit” for AI: traceability, provenance, and human override capture  
- Separation of machine outputs vs human dispositions is modeled explicitly in the contracts

---

## 9) Close with Insights (30 seconds)

**What to show:**  
The embedded **AI/BI dashboard** for operations/executive/audit views.

**What to say:**  
“Finally, leadership gets role-based oversight: queue health, SAR timeliness, detection effectiveness, and operational KPIs—powered by governed snapshot metrics.”

**Databricks products to name:**
- **AI/BI Dashboards** (Lakeview dashboard embedded in the app)
- **Unity Catalog** as the governed dataset source

**Value to emphasize:**  
- Operational + executive visibility from the same governed platform  
- Metrics are reproducible snapshots, not ad-hoc spreadsheets

---

## Suggested 5‑minute pacing (quick reference)

1. Timeline + “single story” framing — 0:00–0:30  
2. Onboarding & KYC (incl. transcription) — 0:30–1:45  
3. Screening (streaming + Lakebase) — 1:45–2:30  
4. Monitoring (SAR clock + loop pattern) — 2:30–3:15  
5. Investigations (EDD + optional Genie) — 3:15–4:15  
6. Filing + optional sharing — 4:15–4:45  
7. Agent Ledger + Insights close — 4:45–5:00  

---

## Demo “proof points” to call out (when challenged)

- **Governed data model** is contract-driven and generates DDL + ERD; schema evolution is additive and fails loud on breaking drift.  
- **Unity Catalog** is the system of record for tables, views, constraints, and PII masking (PII columns are explicitly tagged in contracts).  
- **Lakebase** is used where low-latency operational state is needed (live apps, payment stream store, ledger projections).  
- **MLflow Tracing → Agent Ledger** provides step-level provenance and auditability for agentic workflows.  
- **Genie** integration exists but requires workspace-specific space creation; if not configured, the core workflow still demonstrates end-to-end AFC.

---

## What this repo does *not* claim (say plainly if asked)

- It does not present a generic integration to third-party case management systems; the workflow is demonstrated within Databricks Apps and governed tables.  
- Some environment-dependent capabilities (notably **Delta Sharing** creation and **Genie space** provisioning) require admin-level grants or one-time setup; the demo is designed to run without them, with those steps skipped or disabled.