# CFO / Controller AI Workbench — Demo Script

## FINS Demo Guild | Banking & Payments | GL-to-Risk Reconciliation

---

## Overview for the SA

**What this demo shows:** A Databricks App that automates GL-to-Risk reconciliation for a bank's CFO office. Breaks between the General Ledger and the Risk system inflate Risk-Weighted Assets (RWA) and trap regulatory capital (CET1). The app surfaces those breaks, quantifies the capital impact, and drives each one to resolution through an **agentic maker-checker workflow** — AI investigates, a human approves, the fix is applied at source, and the break auto-resolves on the next detection run.

**Databricks products on stage:**
- **Databricks Apps** — the entire workbench runs as a custom app, deployed and governed on the platform
- **Unity Catalog** — immutable golden-source reference data (FX rates, counterparty master, risk-weight config, collateral register) and position snapshots; the source of truth the AI reasons over
- **Lakebase (Managed Postgres)** — mutable workflow state: break lifecycle, maker-checker transitions, AI proposals, audit log
- **Foundation Model APIs** — agentic tool-calling investigation loop (Claude Sonnet, illustrative example) and embedding model for Vector Search grounding
- **Vector Search** — semantic retrieval over a resolved-break knowledge base to ground AI proposals in prior resolutions
- **SQL Warehouse** — powers all Unity Catalog reads and the detection SQL that derives breaks from golden config vs. risk positions
- **Databricks Asset Bundles (DABs)** — reproducible, parameterised app deployment across environments

**Personas (use the "Acting as" selector in the app header):**
- **S. Chen** — Finance Analyst (`analyst`): triages, investigates, triggers AI, proposes fixes
- **L. Brennan / T. Okonkwo** — Lead Controllers (`lead`): approve, apply, verify, close; maker-checker enforced (approver must differ from the analyst who worked the break)

**All data is fully synthetic.**

---

## Demo Script (~5 minutes)

---

### Step 1 — Set the Scene (30 seconds)

**What to show:** The **Overview tab** — executive summary KPIs and trend charts.

**What to say:**

> "Imagine you're the CFO office at a mid-size bank. Every night, your reconciliation batch compares the General Ledger — the finance source of truth — against the Risk system that feeds your regulatory capital reports. When those two systems disagree, you have a *break*. Breaks aren't just data quality issues — they inflate Risk-Weighted Assets and trap CET1 capital that could otherwise be deployed.
>
> What you're looking at is the Agentic Controller Workbench, running as a **Databricks App**. The headline numbers here — total RWA excess, capital trapped, number of open breaks by severity — are derived live by comparing risk positions against golden-source config tables in **Unity Catalog**: the authoritative FX rates, counterparty master, risk-weight config, and collateral register. The trend chart shows how the break population has evolved over the past six months. This is the CFO's morning view."

**Value to emphasise:** Governed data in Unity Catalog is the single source of truth — breaks are *derived* by comparing the Risk system against it, not manually flagged.

---

### Step 2 — The Break Population (45 seconds)

**What to show:** Navigate to the **Breaks tab**. Point to the filterable table showing break types, severities, RWA excess, and SLA status.

**What to say:**

> "The Breaks tab is the controller's worklist. We have six break types — collateral gaps, FX mismatches, misclassifications, CRM ineligibility, maturity mismatches, and LEI mapping gaps. Each one has a concrete regulatory consequence: a collateral gap means the Risk system is applying a 100% risk weight to an asset the GL shows as secured at 35%. A misclassification might mean a sovereign exposure is being treated as corporate. These aren't abstract — they have a direct, calculable impact on RWA and CET1.
>
> Notice the severity tiers and SLA countdown. The detection logic runs as SQL against Unity Catalog — it's deterministic, reproducible, and auditable. Every break gets a stable identifier derived from the asset and break type, so workflow state and AI proposals survive across detection runs."

**Value to emphasise:** Breaks are quantified in pounds of RWA excess. The controller sees exactly what's at stake before touching anything.

---

### Step 3 — Drill Into a Break & Trigger the AI (90 seconds)

**What to show:** Click into a **Critical MISCLASSIFICATION** break (for example, a corporate exposure being treated as Past Due at 150% risk weight instead of 100%). Show the break detail panel. Make sure you are **acting as S. Chen (analyst)**. Click **"Triage"** to move the break to Investigating, then click **"Ask AI to Investigate"**.

**What to say:**

> "Let's work a break. I'll act as S. Chen, our Finance Analyst. I triage the break — that moves it into the Investigating state in our maker-checker finite-state machine, persisted in **Lakebase**, our managed Postgres service on Databricks.
>
> Now I ask the AI to investigate. Watch what happens: the Foundation Model API — we're using Claude Sonnet here — runs a **tool-calling loop** over evidence tables in Unity Catalog. It checks the counterparty master for the correct exposure class, the risk-weight config for the regulatory weight, payment history for any past-due signals, and the resolved-break knowledge base via **Vector Search** to find semantically similar breaks that were resolved before. It's not hallucinating — every claim it makes is grounded in governed data.
>
> The proposal comes back with: the root cause, the specific regulatory reference — say, CRR Article 112 — the proposed corrective action, the expected RWA recovery in pounds, a confidence score, and the matched prior resolutions it drew on. This is the AI doing the investigative legwork that would otherwise take a controller 30–45 minutes per break."

**Value to emphasise:** The AI is grounded in Unity Catalog data and Vector Search — not a black box. Every piece of evidence it checked is cited. The human hasn't approved anything yet.

---

### Step 4 — Maker-Checker Approval (45 seconds)

**What to show:** Switch the "Acting as" selector to **L. Brennan (Lead Controller)**. Show the **Approval Assistant** panel — the AI advisor gives the approver a recommendation (approve / hold / reject) with reasoning. Click **Approve**, then **Apply Fix**.

**What to say:**

> "Here's where governance comes in. The analyst proposed the fix — but the irreversible action, approval and application, must come from a different person. I switch to L. Brennan, our Lead Controller. The system enforces maker-checker: the approver cannot be the same person who worked the break.
>
> The AI advisor gives L. Brennan a second opinion — it reviews the proposal, checks similar resolved breaks, and recommends approve, hold, or reject with its reasoning. L. Brennan reviews, agrees, and approves. Then clicks Apply Fix.
>
> What happens next is the key moment: the fix is written directly to the source Risk position in Unity Catalog — the canonical table — and the detection job re-runs. Because the underlying mismatch is now gone, the break **auto-resolves** on the next detection pass. The RWA excess disappears. The capital is released. And every state transition — who did what, when, with what AI evidence — is persisted in Lakebase as an immutable audit trail."

**Value to emphasise:** Human decision on every irreversible action. AI accelerates investigation; governance is enforced by the platform. Capital release is real and visible.

---

### Step 5 — Capital Impact & Close the Loop (30 seconds)

**What to show:** Navigate to the **Capital Impact tab**. Show the RWA released counter updating. Optionally show the **Uploads tab** to illustrate the golden-source correction flow (uploading a corrected FX rate or collateral register file that re-runs detection).

**What to say:**

> "The Capital Impact tab shows the aggregate effect of resolved breaks — RWA released, CET1 freed, broken down by break type. This is the number the CFO cares about.
>
> The Uploads tab shows the other resolution path: for breaks that require an upstream data fix — say, a stale FX rate or a collateral register update — a controller can upload a corrected config file. The app validates it, commits it to the golden-source table in Unity Catalog, and re-runs detection. Breaks that depended on the stale data auto-resolve. The golden source is always in Unity Catalog; the app never bypasses it."

**Value to emphasise:** The loop is closed end-to-end on the platform. Data quality, AI investigation, human governance, and capital reporting are unified — not stitched together across separate tools.

---

### Step 6 — The Platform Story (30 seconds)

**What to say (no specific screen required — can stay on Capital Impact or return to Overview):**

> "Let me zoom out. What makes this possible on Databricks specifically:
>
> **Unity Catalog** is the governed data layer — immutable facts, fine-grained access control, the AI can only read what the service principal is granted. **Lakebase** gives us a managed Postgres for mutable workflow state without leaving the platform. **Foundation Model APIs** and **Vector Search** are the AI layer — no external API keys, no data leaving the governance boundary. **Databricks Apps** means the entire workbench — React frontend, FastAPI backend, AI, data — is deployed, secured, and governed as a single unit. And **Databricks Asset Bundles** make it reproducible: one command deploys the full stack to any workspace.
>
> For a CFO office, that means: governed data, auditable AI, enforced maker-checker, and a full audit trail — all in one place. That's the story."

---

## Key Value Points (Quick Reference)

| Moment | Value |
|---|---|
| Overview KPIs | Governed data as source of truth; breaks quantified in £ RWA |
| Break table | Regulatory context per break type; SLA accountability |
| AI investigation | Agentic tool-calling grounded in Unity Catalog + Vector Search; evidence-cited |
| Maker-checker FSM | Human decision on every irreversible action; platform-enforced separation of duties |
| Apply Fix + auto-resolve | Closes the loop at source; capital release is real and measurable |
| Uploads / golden source | Config corrections flow through Unity Catalog; detection re-runs automatically |
| Platform summary | Unity Catalog + Lakebase + FMA + Vector Search + Apps + DABs = governed, auditable, end-to-end |

---

## Reset Between Demos

The app includes a **Reset Demo** function (accessible from the header) that reverses all applied fixes, clears workflow state, and re-runs detection — returning every break to Open. Use this before each new audience.