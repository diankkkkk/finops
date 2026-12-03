# CRO Risk Cockpit (Global Risk Cockpit) — Databricks Demo Script

> **Demo name in repo:** Global Risk Cockpit (CRO Risk Cockpit experience)  
> **Sub-industry:** WAM / Alternative Investments (institutional multi-fund + bank treasury views)  
> **Primary value:** A unified, executive-ready risk cockpit that combines **governed lakehouse analytics**, **real-time dashboards**, **GenAI/BI Q&A**, **ML-driven stress testing**, and **operational workflows**—all on Databricks.

---

## 1) Narrative (what pain this solves)

### Pain (typical CRO / Head of Risk reality)
- Risk data is fragmented across **market risk**, **liquidity/ALM**, **capital/CCAR**, **operational risk**, and **regulatory reporting**.
- Teams spend time reconciling numbers instead of acting:
  - “Which number is correct?” (multiple spreadsheets, multiple systems)
  - “Can I drill from a top-of-house signal to the positions and dollars impacted?”
  - “Can I prove lineage and governance for regulators and internal audit?”
- Stress testing and “what-if” analysis are slow and disconnected from execution.

### Outcome (what the demo shows)
- A single Databricks-powered cockpit where:
  - **Delta Lake + Unity Catalog** provide governed, queryable risk data products.
  - **Lakeflow Pipelines** operationalize ingestion and quality checks (e.g., liquidity).
  - **Databricks Model Serving + MLflow** power Monte Carlo stress testing and a risk engine.
  - **Databricks Genie** enables natural-language, SQL-grounded answers with auditability.
  - **Vector Search + AI Functions** accelerate operational risk triage (where configured).
  - The CRO gets **cross-risk prioritization + recommended actions**, with a closed loop into **What-If** simulation.

> Note: The repo includes a rich set of pages and APIs. It does **not** claim integration to external OMS/EMS, real bank core systems, or proprietary vendor risk models (e.g., BarraOne). Where live data exists, it is limited to public market data sources used for ETF risk calculations and news.

---

## 2) What’s in the solution (Databricks products mapped to capabilities)

### Data + Governance
- **Delta Lake on Unity Catalog**: curated tables for positions, fund metrics, VaR history, limits/breaches, risk signals, banking-book liquidity/IRRBB, capital/CCAR, op risk, regulatory liquidity reporting, and more.
- **Materialized / pre-aggregated views** (implemented as views in SQL in this repo) to keep common dashboard/chat queries fast.

### Pipelines (Lakeflow)
- **Lakeflow Declarative Pipelines (DLT)** for a liquidity ingestion pattern:
  - Auto Loader-style ingestion from governed storage locations (Unity Catalog Volumes)
  - Bronze/Silver/Gold layers
  - Data quality expectations (`expect`, `expect_or_drop`, `expect_or_fail`)
- **Scheduled job** to run an ETF ingestion pipeline daily (triggered pipeline + job orchestration).

### ML + Serving
- **MLflow** for experiment tracking and model registration.
- **Unity Catalog Model Registry** for governed model lifecycle.
- **Databricks Model Serving** for:
  - A Monte Carlo stress testing model (pyfunc)
  - A “risk engine” model that computes ETF risk metrics from public price history (pyfunc)

### GenAI / BI
- **Databricks Genie** spaces for domain-specific Q&A (market, liquidity/ALM, capital, op risk, plus a wide fallback).
- A **router** that selects the best Genie space for the question (with an evaluation harness included in the repo).

### Operational persistence
- **Databricks Lakebase (Postgres)** used to persist chat conversations/messages for continuity and audit trail.

### App Experience
- **Databricks Apps** hosts:
  - A React single-page application (frontend)
  - A FastAPI backend that serves the UI and `/api/*` endpoints
  - Per-request fallback to mock data if the SQL warehouse is unavailable (demo resilience)

---

## 3) Pre-demo checklist (what must be ready)

### Required
- A deployed **Databricks App** (server + UI).
- Seeded **Unity Catalog** data products (synthetic + ETF-derived).
- A reachable **SQL Warehouse** for Statement Execution API queries.
- **Model Serving** endpoints available for stress testing and ETF risk engine.
- **Genie spaces** configured and permissioned for the app runtime identity.
- **Lakebase** connectivity configured for chat persistence.

### Optional (only if you want to show Op Risk AI triage)
- **Vector Search endpoint + index** created and online.
- Change Data Feed enabled on the op loss events table (required for DELTA_SYNC indexing).

> The repo includes automated setup/teardown scripts and provisioning utilities. This document avoids workspace paths and names; use your environment’s placeholders.

---

## 4) 5-minute demo script / talk track (SA-ready)

### Timebox overview
1. **0:00–0:45** — Set the stage: unified cross-risk cockpit on Databricks  
2. **0:45–2:00** — Market risk: positions → VaR → stress testing (Model Serving + MLflow)  
3. **2:00–3:00** — CRO Cockpit: cross-risk signals + recommendations → closed-loop What-If  
4. **3:00–4:15** — Liquidity/IRRBB + regulatory reporting: Lakeflow + governed reporting  
5. **4:15–5:00** — Risk Genie: natural language Q&A with governance + persistence (Lakebase)

---

### 0:00–0:45 — Opening: “One platform, multiple risk pillars”
**What to show**
- The app landing/overview screen with fund selection and headline KPIs.

**What to say**
- “This is a unified risk cockpit built on Databricks—think of it as an institutional risk platform that spans trading-book and banking-book views.”
- “The key point: the dashboards, the AI assistant, and the ML stress testing all run on the same governed lakehouse data products.”

**Value to emphasize**
- Single source of truth with governance (Unity Catalog)
- Faster time-to-answer for executives and risk managers

---

### 0:45–2:00 — Market risk flow: positions → VaR → stress testing
**What to show**
1. Navigate to a **positions** view and highlight:
   - Position-level metrics (market value, P&L, VaR contribution)
   - For fixed income books, show **DV01/CS01** sensitivity columns (if using an FI fund)
2. Navigate to **stress tests** and run a pre-canned scenario.

**What to say**
- “Positions and risk metrics are stored as Delta tables governed by Unity Catalog. We can slice risk by sector, issuer, rating, currency—without exporting to spreadsheets.”
- “Now I’ll run a stress scenario. This calls a Monte Carlo model deployed via Databricks Model Serving.”
- “The results include distribution statistics (VaR/ES) and a provenance panel so we can see whether the result came from the live serving endpoint.”

**Value to emphasize**
- **Databricks Model Serving** for low-latency scenario analytics
- **MLflow** provenance for model governance and audit readiness
- Scales to institutional workloads; endpoints can scale-to-zero and resume

> Note: The app includes keep-alive logic to reduce cold-start latency for the SQL warehouse and the formatting model used in chat.

---

### 2:00–3:00 — CRO Cockpit: cross-risk signals + recommendations → What-If
**What to show**
- The **CRO cockpit** page:
  - Cross-risk signal feed (market, liquidity, IRRBB, op risk, capital, compliance)
  - Expand a signal to show **AI-generated remediation recommendations**
  - Use the “send to What-If” style flow (market-signal recommendations) to pre-load a trade basket and run analysis.

**What to say**
- “This is the top-of-house view: signals are precomputed and grounded in portfolio exposure—so we’re not just generating generic alerts.”
- “For each signal, we attach recommended actions with confidence and estimated impact recovery.”
- “The key is closed-loop: recommendation → simulation in What-If → decision support.”

**Value to emphasize**
- Cross-risk prioritization for CRO-level decisioning
- Actionability: recommendations are tied to measurable impact and can be simulated immediately
- Demonstrates how GenAI can be embedded into governed workflows (not a chatbot in isolation)

---

### 3:00–4:15 — Liquidity / IRRBB / Regulatory reporting: Lakeflow + quality gates
**What to show**
1. Navigate to **Liquidity** (banking-book scope):
   - LCR/NSFR KPIs, HQLA composition, cashflow ladder, intraday peaks
2. Navigate to **IRRBB**:
   - Basel scenarios, ΔEVE and NII projections
3. Navigate to **Regulatory** reporting:
   - Submission lifecycle banner and reconciliation status

**What to say**
- “These are banking-book metrics—separate from fund-level trading-book views.”
- “The liquidity dataset can be produced by a Lakeflow pipeline using a Bronze/Silver/Gold pattern with explicit data quality expectations.”
- “For regulatory reporting, we track submission status and reconciliation progress—this is the operational layer that typically lives in email and spreadsheets.”

**Value to emphasize**
- **Lakeflow Declarative Pipelines** operationalize ingestion + validation
- Data quality is measurable and visible (expectations)
- Governance and lineage are inherent when tables are in Unity Catalog

> Note: The repo provisions a liquidity pipeline that ingests simulated source drops from governed storage locations and produces gold tables used by the app.

---

### 4:15–5:00 — Risk Genie: natural language Q&A with audit trail + persistence
**What to show**
- Open the **chat drawer** (“Risk Genie” experience).
- Ask 1–2 questions:
  - A market question (e.g., “Top CS01 issuers” or “Which positions are affected by a named signal?”)
  - A banking-book question (e.g., “What is current LCR?”)
- Refresh the page or switch funds and show conversation continuity.

**What to say**
- “This is Databricks Genie providing SQL-grounded answers. The assistant is routed to the right domain space—market vs liquidity vs capital vs op risk.”
- “When the question is about a risk signal, it uses a curated lineage view so the answer includes the affected tickers and exposure metrics.”
- “Chat history is persisted in Lakebase Postgres for continuity and audit trail, scoped by user identity.”

**Value to emphasize**
- Genie = governed, SQL-based answers (not hallucinated dashboards)
- Domain routing improves accuracy and reduces prompt complexity
- Persistent, auditable conversations support risk governance

---

## 5) What not to claim (important guardrails)

- No evidence in the repo of:
  - Direct integration to proprietary risk vendors (e.g., BarraOne APIs)
  - Real OMS/EMS execution connectivity
  - Automated regulatory filing submission to regulators (the demo models the lifecycle/status)
  - A full agentic framework deployment (there is recommendation logic and routing, but do not position it as a full autonomous trading agent)

---

## 6) Suggested demo Q&A prompts (safe, high-signal)

Use these as examples; adapt to your selected fund/book.

### Market risk
- “Show top contributors to VaR for the selected fund.”
- “Which issuers have the largest CS01 exposure?”
- “Show the lineage of a named macro signal and which positions it impacts.”

### Liquidity / ALM
- “What is the current LCR and NSFR for the bank?”
- “Which IRRBB scenario has the worst ΔEVE % of CET1?”
- “Show the cashflow ladder by maturity bucket.”

### Capital / CCAR
- “What is current CET1 ratio and buffer headroom?”
- “What is the CET1 trough under Severely Adverse?”

### Op Risk (if Vector Search is enabled)
- “Find similar historical loss events to this incident description.”
- “Which Basel event type has the highest losses over the last year?”

---

## 7) Implementation notes for SAs (operational tips)

- **Cold starts:** first call to Model Serving or a serverless SQL warehouse may take time; the app includes keep-alive logic to reduce this.
- **Resilience:** the backend supports per-request fallback to mock data if SQL queries fail—useful for live demos.
- **Genie instructions:** the repo’s provisioning script configures spaces and tables, but the detailed instruction text is intended to be pasted manually in the Genie UI (per repo notes).
- **Teardown:** destructive teardown scripts exist; only run in isolated demo workspaces.

---

## 8) Placeholder conventions (for reuse)

When you need to reference objects in commands or documentation, use:
- `{catalog}.{schema}` for Unity Catalog locations
- `{warehouse_id}` for SQL Warehouse
- `{app_url}` for the Databricks App URL
- `{model_name}` / `{serving_endpoint}` for Model Serving resources
- `{vector_search_endpoint}` / `{vector_search_index}` for Vector Search resources

This repo contains environment-variable driven defaults, but this script intentionally avoids hardcoding any specific names or IDs.