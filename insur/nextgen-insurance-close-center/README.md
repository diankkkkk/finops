# NextGen Life — Financial Close Management Platform

> A Databricks demo for life insurance financial close acceleration.
> **Fictitious carrier** · Q1 2026 · Built with Databricks Apps, SDP, Mosaic AI, and AI/BI

---

## What This Is

A full-stack demo showing how a $50B life insurance carrier can compress its financial close cycle from **15 days to 7 days** using Databricks. The platform replaces spreadsheet-based reconciliation with automated pipelines, an AI exception agent, and persona-specific views served through a Databricks App.

**Key metrics demonstrated:**
- Close cycle: 15 days → 7 days (53% reduction)
- Reinsurance recon: 3 days → hours
- LDTI calculation: 72 hours → 4 hours
- Exception diagnosis: 4 hours (analyst) → 60 seconds (AI agent)
- Auto-resolution rate: 40% of breaks without human intervention

---

## Architecture

```
Source Systems          Bronze (SDP)              Silver (SDP)                Gold (SDP)
──────────────          ────────────              ────────────                ──────────
FAST/CSC ──────────► bronze_policy_tx ──────► silver_reinsurance_recon ──► gold_close_summary
SAP-S4HANA ────────► bronze_gl        ──────► silver_investment_recon  ──► gold_workstream
AXIS ───────────────► bronze_actuarial ─────► silver_gl_actuarial_recon──► gold_csm_waterfall
Internal ──────────► bronze_ceded     ──────► silver_ldti_cohorts      ──► gold_reinsurance_variance
Bordereaux ────────► bronze_bordereaux─────► silver_recon_breaks       ──► gold_recon_breaks_by_type
Bloomberg ─────────► bronze_investment
```

The Streamlit app reads from Gold-layer Delta tables in `the-premiums_catalog.close_demo`.

---

## Repo Structure

```
.
├── 00_generate_synthetic_data.py   # Generates synthetic policy, reinsurance, and GL data
├── 01_dlt_bronze_ingestion.py      # SDP Bronze layer — ingests all 6 source systems
├── 02_dlt_silver_reconciliation.py # SDP Silver layer — recon logic, break detection
├── 03_dlt_gold_close_metrics.py    # SDP Gold layer — close KPIs, waterfall, variance tables
├── 04_exception_agent.py           # Mosaic AI agent — diagnoses recon breaks autonomously
├── 05_ldti_csm_rollforward.py      # LDTI ASC 944 CSM roll-forward (96 cohorts)
├── 06_close_orchestrator.py        # Orchestrates the full close pipeline
├── create_dashboard.py             # Creates the AI/BI Lakeview dashboard via SDK
├── app/
│   ├── app.py                      # Streamlit app — 5 personas, tabs, embedded dashboard
│   ├── app.yaml                    # Databricks Apps config
│   └── requirements.txt            # Python dependencies
├── branding/
│   ├── db_header.html              # Branded header for notebooks
│   └── styles.css                  # Shared CSS
├── dashboard/
│   └── close_dashboard.sql         # SQL behind the AI/BI dashboard datasets
├── genie/
│   ├── genie_context_instructions.md  # Instructions to paste into the Genie space
│   └── genie_room_setup.md            # Steps to configure the Genie room
└── DEMO_SCRIPT.md                  # Full 15-minute demo script with talking points
```

---

## Prerequisites

1. Databricks workspace with Unity Catalog enabled
2. A SQL warehouse (serverless recommended)
3. Catalog and schema: `the-premiums_catalog.close_demo` (or update constants in each file)
4. Databricks CLI configured (`databricks configure --profile premiums`)
5. Python 3.10+

---

## Setup

### 1. Generate synthetic data

```bash
databricks run 00_generate_synthetic_data.py --profile premiums
```

### 2. Run the SDP pipelines

Create three SDP (Delta Live Tables) pipelines from:
- `01_dlt_bronze_ingestion.py`
- `02_dlt_silver_reconciliation.py`
- `03_dlt_gold_close_metrics.py`

Or run the orchestrator to trigger them in sequence:

```bash
python3 06_close_orchestrator.py
```

### 3. Create the AI/BI dashboard

```bash
python3 create_dashboard.py
```

### 4. Deploy the Databricks App

```bash
databricks workspace import /Workspace/Users/<you>/life-demo/app/app.py \
  --file app/app.py --format RAW --overwrite

databricks apps deploy nextgen-life-close-center \
  --source-code-path /Workspace/Users/<you>/life-demo/app
```

### 5. Set up the Genie room

Follow `genie/genie_room_setup.md` and paste the context from `genie/genie_context_instructions.md` into the Genie space description in the Databricks UI.

---

## App Personas

| Persona | Entry | Key Screen | Highlight |
|---|---|---|---|
| CFO | Landing → CFO | Close Dashboard + Genie | Day 6 of 7 · 8 days saved · NL queries |
| Controller | Landing → Controller | Exception Agent | BRK-0047 · 60-second diagnosis |
| Chief Actuary | Landing → Chief Actuary | LDTI / CSM | 4-hr vs 72-hr LDTI · 96 cohorts |
| Finance Engineering | Landing → Finance Engineering | Pipeline Controls | Architecture · trigger runs |

---

## Demo Script

The following is the full 15-minute demo narrative for a CFO/Controller audience.

---

### CFO-facing | ~15 minutes | Databricks + Mosaic AI

> **Persona**: CFO / Controller of NextGen Life Insurance Co., a $50B life carrier
> **Narrative arc**: Day 6 of close (was Day 15) — Databricks compressed the cycle
> **Pre-requisites**: Synthetic data generated, SDP pipeline run, app deployed and healthy

---

### SECTION 1: SETTING THE STAGE (2 min)

**Open with:** Show a blank screen or whiteboard. App not visible yet.

> "Let me describe a scene that will be familiar to any life insurance CFO in this room."
>
> "It's Day 9 of your 15-day close cycle. Your board package is due in 6 days.
> You have 12 source systems — policy admin, GL, actuarial, reinsurance, custodians —
> each feeding into a spreadsheet reconciliation that one of your senior analysts
> has been building since Day 1."
>
> "And then, on Day 9, your controller sends you a Slack message:
> *'There's a $2.3 million reinsurance break. We need to find it, diagnose it, and
> fix it before we can close.'*"
>
> "That single break is going to cost you 2–3 days. Your analyst will spend half a day
> cross-referencing treaty documents and bordereaux emails. Your actuary will need to
> re-run reserves. And your board package slips."

**[Pause]**

> "This is how most life carriers close today. 12 to 18 business days. Every quarter.
> Today I'm going to show you what it looks like when you don't have to do that."

---

### SECTION 2: THE PLATFORM — PERSONAS (1 min)

**Open the app. Show the landing page.**

> "Instead of showing you notebooks and pipelines, I want to show you this the way
> your people actually experience it."

**Point to the persona selector.**

> "One platform. Five different roles. Each person sees exactly what they need.
> The CFO sees close status and can ask plain-English questions.
> The Controller owns the close end-to-end.
> The Reinsurance Analyst has an AI-powered exception workbench.
> The Chief Actuary gets the LDTI roll-forward.
> Finance Engineering monitors and triggers the pipelines."
>
> "Let's start where the CFO starts — every morning of close."

---

### SECTION 3: CFO VIEW — CLOSE DASHBOARD (2 min)

**Click "CFO" on the landing page → lands on Close Dashboard.**

> "Day 6. We're on track for a 7-day close. The legacy baseline was 15 days.
> Eight days saved. That's not a one-time saving — that's every quarter, compounding."

**Point to the KPI tiles.**

> "Total break exposure: $3.8 million. AI has already resolved 40% of that automatically.
> Three breaks still need human judgment. One is a $2.1 million reinsurance item.
> That's BRK-0047 — we'll come back to it."

**Point to the Workstream Health table.**

> "Every workstream, every owner, every SLA — live. Investment accrual confirmation
> is amber. State Street hasn't reported on a private credit position yet.
> The custodian team already has an email out. The CFO can see this at 6am
> before the morning standup. No analyst in the loop."

**Click "Open AI/BI Dashboard ↗" button.**

> "And if they want to drill deeper — reinsurance variance by treaty, LDTI waterfall,
> day-over-day close progress — here's the full Databricks AI/BI dashboard.
> Five pages. All live Delta data. Same data the pipeline just refreshed."

---

### SECTION 4: CFO GENIE — NATURAL LANGUAGE QUERIES (2 min)

**In the sidebar, click "💬 CFO Genie".**

> "Now here's what I really want to show the CFO.
> This is not a BI dashboard that requires training.
> Plain English questions, answered against the live Delta tables."

**Type question 1:**
> *"What is our projected close date based on current progress?"*

> "Day 7. On target. In the legacy world, we'd still be on Day 9 hunting the break."

**Type question 2:**
> *"Which workstreams are at risk of missing their day target?"*

> "Investment accrual — State Street hasn't confirmed a private credit position.
> The agent flagged it on Day 1. No analyst needed to find it."

**Type question 3:**
> *"Show me the reinsurance variance by treaty"*

> "There it is — NGL-QS-001 with a net variance of $2.1 million.
> Your CFO can ask this in plain English at 6am.
> Genie handles the SQL. The CFO never sees it."

---

### SECTION 5: CONTROLLER VIEW — EXCEPTION AGENT (3 min)

**Click the back arrow → select "Controller" → "🔍 Exception Agent".**

> "Now let's switch to the Controller — the person who actually has to fix BRK-0047."

**Point to the break list on the left.**

> "Five breaks. Three open, two auto-resolved by the AI.
> The big one is BRK-0047 — $2.1 million. Treaty mapping error."

**Click on BRK-0047 in the list.**

> "The Controller selects it and asks the AI agent to investigate."

**Click "Investigate with AI Agent".**

**[While the agent runs — narrate the tool calls as they stream]**

> "First call — it queries the break record. Gets the break type, amount, reference IDs."
>
> "Second call — looks up treaty NGL-QS-001. Hannover Re, 30% quota share, mortality lines."
>
> "Third call — cross-references claim CLM-BREAK-01 against the bordereaux. And here it is:
> the ceded ledger shows NGL-QS-001 — Hannover Re.
> But Munich Re's bordereaux reports the same claim under NGL-XL-002, their excess-of-loss treaty."
>
> "That's the root cause. The claim amount is $7 million gross. At 30% quota share cession
> that's $2.1 million — which is exactly the break. Allocated to the wrong treaty at settlement."

**[Agent outputs the resolution memo]**

> "The agent drafts the journal entry and resolution memo, ready for the Controller
> to review and approve. Audit trail already built in:
> data source, agent model, timestamp, Delta version."
>
> "**This used to take a senior analyst half a day.**
> Cross-referencing a treaty PDF, emailing the reinsurer, building the journal entry in Excel.
> The agent just did it in 60 seconds."

---

### SECTION 6: CHIEF ACTUARY VIEW — LDTI / CSM (2 min)

**Click back → select "Chief Actuary" → "📊 LDTI / CSM".**

> "While the reinsurance break was being investigated, the LDTI calculation
> was running in parallel."

**Point to the waterfall summary.**

> "ASC 944 CSM roll-forward. 96 cohorts — term life, whole life, UL, LTCI.
> Opening CSM, new business, unwinding through P&L, assumption changes,
> OCI rate adjustments."
>
> "Preliminary results in 4 hours from period close. Not 72 hours.
> The OCI versus P&L split is automatic — current rate drives OCI,
> locked-in rate drives P&L. No actuary manually splitting a spreadsheet."

**Point to the flagged cohorts section.**

> "These are the cohorts with assumption changes over $500K.
> Your Chief Actuary gets this list on Day 2, not Day 8.
> They have time to review and confirm before the board package deadline."

---

### SECTION 7: FINANCE ENGINEERING — PIPELINE CONTROLS (1 min)

**Click back → select "Finance Engineering" → "⚙️ Pipeline Controls".**

> "Finally, here's what the engineering team sees."

**Point to the architecture diagram.**

> "Six source systems — FAST, SAP, AXIS, ceded ledger, bordereaux, Bloomberg —
> flowing through a Serverless Data Pipelines (SDP) pipeline: Bronze ingestion, Silver reconciliation,
> Gold close metrics. This is the architecture we just saw in action."
>
> "The breaks table is surfaced automatically in the Silver layer.
> No custom ETL. No scheduled notebooks that fail silently.
> If State Street drops a file at 2am, the pipeline picks it up and the CFO sees
> the updated break status at 6am."

**Point to the trigger buttons.**

> "And the Controller or Finance Engineer can trigger any pipeline from here —
> SDP pipeline, LDTI roll-forward, close orchestrator, batch exception agent.
> All on serverless compute. All with full audit trail in Delta."

---

### SECTION 8: SIGN-OFF (1 min)

> "Here's the compounding effect.
> In the first quarter you run this, you save 9 days on the close cycle.
> But the real value is what your people do with those 9 days —
> more robust analysis, earlier board visibility,
> less weekend close work, lower audit cost."

**[Final beat]**

> "We're proposing a 90-day pilot starting with reinsurance reconciliation —
> the highest-value use case because it's where the biggest breaks live.
> You get the SDP pipeline, the exception agent, and the Genie room
> running against your own data in 90 days."
>
> "The question I'd ask your Controller is:
> *how much analyst time went into reinsurance recon last quarter?*
> That number is your pilot ROI baseline."

---

### Objection Handling

| Objection | Response |
|---|---|
| "We're on SAP — can this connect?" | SDP with Auto Loader connects to SAP via JDBC, S3/ADLS file drops, or Change Data Feed. We've done it with several carriers. |
| "Our actuarial system is AXIS/Prophet — can it integrate?" | Yes — AXIS outputs to flat files or Delta; we ingest them as bronze source. The silver logic is system-agnostic. |
| "What about our external auditors?" | Unity Catalog audit logs and Delta time-travel are specifically designed for external audit. You can reproduce any balance at any point in time. |
| "We have data governance concerns" | The agent never sends data outside the Databricks security perimeter. All model calls go through Model Serving — your data stays in your VPC. |
| "How long does this really take to build?" | The pilot framework — reinsurance recon + exception agent — is 8–12 weeks for a named carrier. We've done the schema mapping for the common treaty structures already. |
| "Why an app instead of notebooks?" | Notebooks are for engineers. The CFO doesn't need to know what a notebook is. The app gives each persona exactly the view they need — the same underlying platform, different surfaces. |

---

## Dependencies

```
streamlit>=1.35.0
plotly>=5.22.0
pandas>=2.0.0
openai>=1.30.0
databricks-sdk>=0.28.0
```

---

*Demo prepared by Databricks Field Engineering · NextGen Life Insurance Co. (fictitious carrier) · Q1 2026*
# nextgen-life-close-center
# nextgen-life-close-center

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
