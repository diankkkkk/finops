# CFO Banking FP&A Demo (Databricks App) — Script & Reference

## What this demo is (and is not)

This repo implements a **Databricks App** (FastAPI backend + React UI) that demonstrates a **modern FP&A operating model for banking & payments**, focused on:

- **Assumption accountability** (ownership, rationale, lock state, timestamps, audit trail)
- **Performance vs forecast** (P&L + KPI strip + “why” narratives)
- **Channel performance** (funnel + rule-based alerts + AI-generated recommended actions)
- **AI augmentation** via **Foundation Model API (FMAPI)** and **Databricks Genie** (in Live mode)

It also includes:
- A **Unity Catalog medallion layout** (bronze/silver/gold + metrics-style views)
- **Lakeflow Declarative Pipelines** (DLT) for medallion processing, channel alerts, and per-model forecast refresh
- **MLflow model training + registration** and **Model Serving** deployment for multiple specialty forecast models plus a supervisor-style agent model

What is **not** present (do not claim):
- No explicit integration with real bank source systems (data is seeded/synthetic).
- No formal “Metric Views” product objects (the repo uses SQL views as “metric view backings”).
- No explicit Delta Live Tables UI walkthrough assets; pipelines exist, but the demo script should not depend on opening pipeline code.
- No explicit RLS/CLS policies shown; governance is via Unity Catalog objects and grants (examples provided).

---

## Business narrative (banking FP&A pain → outcome)

### Pain (what to say)
Bank FP&A teams struggle with:
1. **No single system of record for assumptions**: assumptions live in spreadsheets across Treasury, Risk, Marketing, Product Finance, and FP&A.
2. **Slow variance visibility**: performance vs plan/forecast arrives late; by the time issues are understood, the window to act has passed.
3. **Static variance analysis**: analysts spend time assembling and reconciling rather than diagnosing drivers.
4. **Weak auditability**: hard to reconstruct *who changed what, when, and why*—especially during close, reforecast, or regulatory scrutiny.

### Outcome (what to emphasize)
This demo shows an operating model where:
- Assumptions are **governed data products** in **Unity Catalog**
- Performance is **continuously refreshed** via **Lakeflow pipelines**
- Forecasts are **model-driven** via **MLflow + Model Serving**
- AI produces **actionable narratives** with **audit logging**
- The app provides a **single cockpit** for CFO/FP&A decisioning

---

## Solution overview in Databricks products

### 1) Databricks Apps (UI + API)
- A **Databricks App** hosts the FP&A cockpit UI.
- Backend uses **Databricks SDK** to:
  - Query curated tables via **Databricks SQL Statement Execution API** (SQL Warehouse)
  - Call **Model Serving** endpoints (forecast models)
  - Call **FMAPI** for narrative generation
  - Call **Genie Conversations API** for Live “Genie chat”

### 2) Unity Catalog (governed data + audit)
- Medallion structure:
  - **Bronze**: synthetic “raw extracts” (GL/P&L, processor spend, channel acquisition, macro rates)
  - **Silver**: conformed views (typing/cleansing)
  - **Gold**: curated app-facing tables (assumptions, P&L, KPIs, channel funnel, alerts, audit logs)
  - **Metrics-style views**: views that compute Net Revenue / Net Income from line items (single source of truth)
- Audit tables:
  - **App interaction log**: append-only record of assumption create/lock/unlock
  - **AI recommendation log**: captures FMAPI calls for traceability (model, latency, persona, etc.)

> Note: The repo includes example GRANT statements, but does not ship a full security model beyond those examples.

### 3) Lakeflow Declarative Pipelines (DLT)
Included pipelines demonstrate:
- **Medallion pipeline**: streaming reads from bronze → conformed silver → aggregated gold features
- **Channel alerts pipeline**: rules-based anomaly detection producing alert rows (LLM enrichment happens at request time)
- **Per-model refresh pipelines**: re-score registered models and materialize predictions with feature lineage

### 4) MLflow + Model Serving (forecast models + agent)
- Multiple **specialty forecast models** are trained from a shared synthetic panel and registered to **Unity Catalog Model Registry**
- Each model is deployed to **Model Serving**
- A “supervisor agent” model is also registered and served (implemented as an MLflow pyfunc that calls FMAPI under the hood)

> Important: In the app’s AI surfaces, the repo primarily uses **direct FMAPI calls** and **Genie**. The supervisor agent exists as an asset and is deployed by setup, but the UI’s “AI insight” calls are implemented via FMAPI endpoints in the backend.

---

## Demo modes: “Demo” vs “Live UC” (what it means)

The UI includes a **Demo / Live UC toggle**:
- **Demo mode**: deterministic in-memory + offline fixtures; AI responses are canned/simulated in some surfaces.
- **Live UC mode**: reads from Unity Catalog via SQL Warehouse; AI calls go to FMAPI; Genie chat uses a configured Genie space.

The backend honors a request header (`X-FPA-Mode`) to force Demo behavior even if the app is configured for UC.

---

## 5-minute demo script (talk track + what to click)

### 0:00–0:30 — Hook: “FP&A as a governed operating system”
**Show:** App landing / overview area (or start on Assumptions).
**Say:**
- “This is a CFO/FP&A cockpit for a banking P&L. The key shift is: assumptions, performance, models, and AI all run on the same governed lakehouse—no exports, no reconciliation.”

**Value:** Sets up “data-first FP&A” on Databricks.

---

### 0:30–2:00 — Module 1: Assumption Workspace (accountability + governance)
**Show:** Assumptions workspace screen with category toggles (Macro, Treasury, Portfolio, Marketing, Loss).  
**Do:**
1. Click through categories quickly to show cross-functional ownership.
2. Open/hover an assumption card to show:
   - owner/team
   - rationale
   - lock state + timestamps
   - plan/forecast/current context (where present)

**Say:**
- “Every assumption is a governed record. You can see who submitted it, why, and whether it’s locked for close.”
- “This replaces the spreadsheet sprawl with a single system of record in Unity Catalog.”

**Optional (if time):** Demonstrate lock/unlock on an assumption (if enabled in your environment).
- Emphasize that the action writes to an **append-only audit log**.

**Value:** Governance + auditability + workflow readiness.

---

### 2:00–3:15 — Scenario recompute: “move an assumption, see downstream impact”
**Show:** Forecast outputs panel on the Assumptions page (KPI list).  
**Do:**
1. Adjust an assumption input (e.g., a macro or treasury driver) using the UI control.
2. Trigger recompute (the app calls a recompute API).

**Say:**
- “When an assumption changes, the forecast outputs update immediately—no spreadsheet recalculation.”
- “In Live UC mode, the app can overlay model-driven predictions by calling Model Serving endpoints; in Demo mode it uses a deterministic sensitivity approximation.”

**Value:** Faster scenarioing; connects assumptions → forecast outputs.

> Keep it honest: the repo supports both a demo-grade sensitivity matrix and model overlays; don’t claim full enterprise planning logic.

---

### 3:15–4:20 — Module 2: Performance vs Forecast (P&L + driver investigation)
**Show:** Performance screen with KPI strip and Full P&L.  
**Do:**
1. Point out KPI strip (plan vs actual vs forecast).
2. Scroll to Full P&L and hover a line item.
3. Click a drillable P&L line (e.g., interchange, COF, NCO) to jump/filter into “vs Key Assumptions” drivers.

**Say:**
- “The P&L tells you *where* the variance is. The click-through tells you *why*—by automatically filtering to the assumptions that drive that line.”
- “This is the operating-model shift: click → driver set → action, instead of hunting through 40 assumptions.”

**Value:** Faster variance decomposition; consistent driver mapping.

---

### 4:20–5:00 — Module 3: Channels (rule-based detection + AI action)
**Show:** Channels screen with funnel + alerts.  
**Do:**
1. Highlight channel funnel metrics (applications → booked → active, CPA vs plan).
2. Open an alert card/row.
3. In **Live UC mode**, trigger AI recommended action generation for an alert (the app calls FMAPI).

**Say:**
- “Detection is rules-based and auditable (Lakeflow pipeline emits which rule fired).”
- “The recommended action text is generated at request time via FMAPI—so the narrative is fresh, but the detection logic remains deterministic and governed.”

**Value:** Separation of concerns: auditable detection + AI enrichment.

---

## Optional “show me Databricks” proof points (if asked)

Use these only if the audience asks “what’s underneath?”—don’t derail the 5-minute flow.

### A) Unity Catalog lineage & single source of truth
**Show:** Catalog explorer for `{catalog}.{schema}` objects (illustrative).  
**Say:** “The app reads curated gold tables and metric-style views; the same objects can power dashboards, Genie, and notebooks.”

### B) Lakeflow pipelines
**Show:** Pipelines list filtered by name (avoid IDs).  
**Say:** “Medallion processing and alert detection are implemented as Lakeflow Declarative Pipelines; they can be scheduled and owned by different teams.”

### C) Model Serving endpoints
**Show:** Model Serving endpoint page (generic).  
**Say:** “Forecast models are registered in UC and served via Model Serving; refresh pipelines re-score and persist predictions with feature lineage.”

### D) Genie
**Show:** Genie space (generic).  
**Say:** “In Live mode, the in-app chat is backed by a Genie space over governed tables—natural language on top of UC.”

---

## Demo setup notes (for the SA running it)

### Environment expectations
To run in **Live UC mode**, you need:
- A SQL Warehouse ID configured for the app
- Unity Catalog objects created (medallion + gold tables/views)
- Appropriate grants for the app identity to read, and optionally write:
  - assumptions table (for create/lock/unlock)
  - interaction log table (for audit persistence)

The repo provides:
- An idempotent setup flow that creates UC assets and deploys models/endpoints/pipelines
- A teardown flow that removes everything it created

### What to do if Live UC is unavailable
- Switch to **Demo mode** in the UI.
- Emphasize that Demo mode is deterministic and designed to keep the narrative flowing.
- Be explicit: “Live mode uses governed UC tables + FMAPI + Genie; demo mode uses fixtures.”

---

## Key value messages to land (repeatable soundbites)

1. **Unity Catalog as the assumption ledger**  
   “Assumptions become governed data products—owned, versionable, auditable.”

2. **Lakeflow for continuous performance**  
   “Performance and features refresh on a pipeline cadence, not a monthly spreadsheet cycle.”

3. **MLflow + Model Serving for forecast recomposition**  
   “Forecasts are model-driven and operationalized—no manual re-keying.”

4. **AI with auditability**  
   “AI generates ‘why’ and ‘what to do next,’ and the system logs model, latency, and context for review.”

5. **One platform**  
   “Data, pipelines, models, and the app live together—reducing latency and governance gaps.”

---

## Guardrails (what not to say)

- Don’t call the data “fake” or “synthetic” in front of business stakeholders; say “seeded demo scenario.”
- Don’t claim this replaces a full enterprise planning suite; position it as an **operating model** and **lakehouse-native FP&A cockpit**.
- Don’t promise full workflow/approvals beyond what’s shown (the UI includes an interactive approval path concept; the authoritative audit persistence is the interaction log).

---

## Appendix: Mapping of app capabilities to Databricks products (quick reference)

| App capability | Databricks product(s) used |
|---|---|
| Hosted FP&A cockpit UI | Databricks Apps |
| Governed assumption register + curated KPIs | Unity Catalog + Delta tables/views |
| Querying curated data | Databricks SQL Warehouse + Statement Execution API |
| Audit trail for assumption changes | Delta table append log (Unity Catalog governed) |
| Medallion processing (bronze→silver→gold) | Lakeflow Declarative Pipelines (DLT) |
| Channel anomaly detection | Lakeflow pipeline (rules) + gold alerts table |
| Forecast models (NIM, NCO, spend, acquisition, rewards) | MLflow (UC registry) + Model Serving |
| Model refresh + prediction materialization | Lakeflow pipelines calling MLflow pyfunc via Spark UDF |
| AI recommended actions / narratives | Foundation Model API (FMAPI) via Model Serving |
| Natural language Q&A over governed data | Databricks Genie (Live mode) |

---

*End of SCRIPT.md*