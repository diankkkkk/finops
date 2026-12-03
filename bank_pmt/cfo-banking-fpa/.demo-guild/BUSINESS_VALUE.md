# Modern FP&A for Banking: AI-Augmented Forecast Governance on the Lakehouse

## Business Context & Customer Pain

### The Problem Finance Leaders Face Today

A credit-card P&L is one of the most analytically demanding businesses in financial services. Revenue depends on prime rates, deposit beta, funds transfer pricing (FTP), and rewards mix — all moving at different cadences. Losses are a function of borrower behavior 12–24 months after origination. The forecast that powers this P&L depends on 40–60 individual assumptions owned by 5–8 different teams (Macro/Economist, Treasury/ALCO, Portfolio/Product Finance, Marketing, and Credit Risk), updated on different schedules, and assembled manually in spreadsheets.

Three structural pain points drive the business case:

**1. No single system of record for forecast assumptions.** There is no governed change-management workflow. When the quarter closes and actuals miss the plan, no one can reconstruct which assumption was wrong, who set it, or when it changed. Regulators and audit committees increasingly require this lineage.

**2. Performance visibility lags 10–15 days post-month-end.** A spike in early delinquencies is detectable in daily payment behavior — but invisible until the month-end roll-rate report. By the time a vintage tracking 30 bps above the modeled NCO assumption routes through Risk, gets reviewed by Credit Policy, and lands as a tightening in originations, 4–10 weeks have elapsed. The vintage compounds loss exposure the entire time.

**3. Variance analysis is static and assembly-intensive.** When the report finally arrives, analysts spend days manually reconciling actuals to assumptions. Most of FP&A's time goes to assembly, not insight. Insight rarely drives action fast enough to matter.

The legacy FP&A vendor landscape (Anaplan, Oracle EPM, Workday Adaptive) is **workflow-first**: they provide planning UIs that sit on top of a separate data store, requiring data exports, adding latency, and breaking the governance chain. The spreadsheet that sits between those tools and the source transaction data is where accountability disappears.

---

## Target Persona & Audience

| Persona | Role | Primary Pain |
|---|---|---|
| CFO / Head of FP&A | Executive sponsor | No single version of truth; variance reconstruction takes weeks |
| LoB CFO (Consumer Banking, Card) | Business owner | Can't see which assumption is driving the miss in real time |
| Treasury / ALCO | Rate & funding | FTP and deposit beta assumptions live in email threads |
| Credit Risk / Chief Risk Officer | Loss modeling | NCO and CECL overlay assumptions not tied to the forecast system |
| Marketing / Performance Marketing | Acquisition | Channel CPA and new-account assumptions disconnected from P&L impact |
| FP&A Analyst | Operator | Spends 80% of time on assembly, 20% on insight |

The demo is designed to be walked through with **bank CFO, Head of FP&A, Treasury, and Credit Risk leadership** in a 10-minute executive session, with a persona toggle that lets the presenter switch between the Economist, Treasury, Product Finance, Marketing, and Risk viewpoints to show how each team interacts with the same governed data.

---

## The Demo: "Meridian FP&A" — A Modern Banking Forecast Cockpit

The demo application, named **Meridian FP&A**, is a **Databricks App** (FastAPI backend + React frontend) that demonstrates a continuous, governed, AI-augmented FP&A operating model for a credit-card line of business. It is built entirely on Databricks platform products and reads directly from Unity Catalog gold tables — no data exports, no separate planning environment.

### Demo Narrative Arc

The demo follows a credit-card P&L scenario set in a current fiscal period (illustrative example: May MTD). Net Income is tracking below plan. The demo walks three modules:

**Module 1 — Assumption Workspace:** Every assumption that drives the credit-card P&L lives in a single governed register — Macro (unemployment, GDP, CPI, DPI, HPI), Treasury (Fed path, COF, deposit beta, FTP, funding mix), Portfolio (utilization, interchange rate, rewards expense, attrition, spend per active), Marketing (new accounts by channel), and Loss (PD, LGD, roll rates, recoveries). Each card shows who submitted it, when, the rationale, the lock state, and a comparison of Plan vs. Forecast vs. Current. Moving a slider (e.g., raising the unemployment assumption by 50 bps) recomposes the entire P&L in real time — Net Income tightens, NCO lifts, Provision steps up, NIM compresses. Every change is governed by an approval pipeline (Macro → Balance → Treasury → Loss → CFO) with timestamps and an audit trail persisted to a Delta table.

**Module 2 — Performance vs. Forecast:** A Full P&L view (Interest Income, Interchange, Fee Income, Rewards contra, COF, Marketing, Operations, Fraud, NCO, Provision, Net Income) with three columns — Plan (annual budget, held fixed), Forecast (monthly FP&A refresh), and Actual (refreshed daily from the medallion pipeline). Every line item is interactive: clicking "Interchange Fees" switches to the **vs Key Assumptions** view filtered to exactly the five driver assumptions for interchange (interchange rate, spend per active, activation rate, new account volume, total acquisition). A six-month sparkline on every row answers "is this assumption above or below the locked plan, and for how long?" — decomposing the variance from the P&L in seconds rather than days.

**Module 3 — Channel Performance:** Five acquisition channels (Digital/Search/Social, Direct Mail, Paid Media, Affiliate, Branch) with funnel metrics (Applications → Booked → Active → New Account Spend), CPA actual vs. plan, and AI-generated alerts. A rules-based Lakeflow pipeline detects anomalies (conversion drop >10% WoW, CPA ratio >2×, favorable CPA <0.95×) and the app enriches each alert with an AI-generated recommended action via the Foundation Model API.

---

## Databricks Products Demonstrated

### Unity Catalog — Medallion Architecture as the Single Source of Truth

The entire demo data estate is organized in a three-layer medallion architecture under a single Unity Catalog catalog:

- **Bronze layer:** Synthetic raw extracts landing from card processor systems (daily spend/interchange), GL/P&L systems (daily actuals vs. plan), channel acquisition systems (weekly funnel), and macro rate feeds (Fed Funds, unemployment). In a production deployment these would be Auto Loader or streaming ingest jobs.
- **Silver layer:** Conformed views with typing, trimming, and light data quality cleansing. The medallion Lakeflow pipeline enforces DQ expectations (e.g., `actual_usd IS NOT NULL`, `applications >= 0`) and drops or flags failing rows.
- **Gold layer:** Application-facing curated Delta tables — the assumption register, performance vs. forecast, P&L actuals vs. plan, forecast output KPIs, key assumption bridge, channel funnel, channel alerts, waterfall bridge contributions, a canonical as-of period anchor, and append-only audit logs for assumption creates/locks/unlocks.
- **Metrics layer:** SQL views that compute P&L subtotals (Net Revenue, Operating Expenses, Risk Provision, Net Income) as a single source of truth so the UI, Genie, and any downstream dashboard always read the same number.

Unity Catalog governs all access. The app service principal is granted `MODIFY` on the assumption register and audit log tables. All other gold tables are read-only. The `{catalog}.{schema}.{table}` lineage is surfaced in the UI as clickable "asset pills" that deep-link to the Catalog Explorer — so when a CFO asks "where does this number come from?", the answer is one click.

### Lakeflow Declarative Pipelines — Continuous Data and Model Refresh

Seven Lakeflow Declarative Pipelines (DLT) are defined in the bundle:

1. **Medallion pipeline:** Streams bronze → silver → gold for all four upstream feeds. DQ expectations are enforced at the silver layer. Gold materialized views aggregate P&L by LoB × period and compute channel funnel conversion rates.
2. **Channel alerts pipeline:** Reads the gold channel funnel table, applies a rule engine (conversion WoW drop, CPA ratio thresholds), and materializes detected anomalies to a gold alerts table. Detection is rules-based (auditable); the AI-generated recommended action narrative is generated at app-request time via the Foundation Model API — the correct separation between auditable rules and generative language work.
3. **Five per-model forecast refresh pipelines:** One pipeline per specialty model (NCO/Net Income, NIM/Interest Income/COF, Acquisition/Active Accounts/Balances, Spend/Interchange/Fee Income, Rewards Expense). Each pipeline re-scores its registered MLflow model against the latest gold features and materializes predictions to a gold DLT table. This mirrors real bank org structure: Risk owns NCO, Treasury owns NIM, Marketing owns Acquisition, Card Analytics owns Spend, Loyalty owns Rewards — each team can own, schedule, and audit their pipeline independently.

All pipelines are serverless and defined declaratively in the Databricks Asset Bundle (`databricks.yml`), enabling idempotent deploy and destroy.

### MLflow + Model Serving — Five Specialty Forecast Models + Supervisor Agent

Five scikit-learn GradientBoosting multi-output regressors are trained on a synthetic 36-month credit-card panel and registered to Unity Catalog under `{catalog}.models.{model_name}`:

| Model | Inputs | Outputs |
|---|---|---|
| NCO forecast | Unemployment, GDP, COF, roll rates, balances, active accounts | NCO ($), Provision ($), Net Income ($) |
| NIM forecast | Balances, Fed Funds, COF, asset yield, FTP pool, deposit beta | Interest Income ($), COF ($), NIM (%) |
| Acquisition forecast | Marketing spend, blended CPA, conversion rate, attrition, unemployment | Active accounts, Balances ($) |
| Spend forecast | Active accounts, GDP, DPI, interchange bps, fee yield bps, balances | Purchase volume ($), Interchange ($), Other fee income ($) |
| Rewards forecast | Purchase volume, points accrual rate, partner true-up rate | Rewards expense ($) |

Each model is deployed to a Model Serving endpoint (scale-to-zero, Small workload size). When the app is in Live UC mode and a user moves a slider, the facade layer translates the assumption override into the model feature space, calls all five endpoints in parallel via `ThreadPoolExecutor`, and overlays the predictions onto the KPI rows — each row's variance commentary is stamped with the source endpoint so the UI can render a per-row deep-link to the model.

A sixth registered model is a **pyfunc-wrapped multi-agent supervisor** that orchestrates two sub-agents (VarianceExplainer and RecommendedAction) and routes user intent to the appropriate sub-agent or composes a multi-step response. It is deployed to a separate Model Serving endpoint and used by the committee chat surface.

All training runs are tracked in MLflow experiments under the caller's workspace home. Model versions are aliased (`prod`) for serving endpoint consumption. The setup script is fully idempotent: re-running bumps the MLflow version and calls `update_config` on the existing endpoint in place.

### Foundation Model API (FMAPI) — Native AI Narrative Generation

All in-app AI surfaces call `databricks-claude-sonnet-4-5` directly via the Databricks SDK's `serving_endpoints.query()` — no separate AI environment, no data movement, no prompt-injection risk from external API calls. Four distinct AI surfaces are demonstrated:

1. **AI Recommended Action per assumption:** Given a single assumption's metric, current value, plan, forecast, and rationale, the model returns a structured JSON response with `why_vs_plan`, `action`, `urgency`, and `reasoning`. The response is audited to a Delta table (`{catalog}.gold.ai_recommendation_log`) with model endpoint, latency, and persona.
2. **Diagnostic AI insight per bridge row (Column 3):** Distinct from the descriptive variance (Column 1) and prescriptive action (Column 2), this generates a root-cause separation — structural vs. behavioral, one-off vs. persistent, model-validated vs. noise — in ≤35 words.
3. **Channel alert recommended action:** Given a channel alert's rule ID, severity, and body, generates a one-sentence imperative action naming the owning stakeholder and next concrete step.
4. **Committee chat / Genie dock:** A threaded chat interface backed by either the FMAPI committee chat endpoint (Demo mode) or a live Databricks Genie space (Live UC mode). The Genie integration uses the Genie Conversations API (`start-conversation`, `create-message`, `get-message` with polling) so the in-app chat experience mirrors the Genie space with full UC permissions and data governance.

In Demo mode, all AI surfaces fall back to pre-seeded canned responses so the demo never blocks on infrastructure availability.

### Databricks Apps — Governed, Embedded Deployment

The application is deployed as a **Databricks App** (defined in `app.yml` and `databricks.yml`). The app runs as a service principal with `CAN_USE` on a Serverless SQL Warehouse. Environment variables configure the UC catalog, warehouse ID, and UC fallback behavior. The app is accessible at a workspace-managed URL with Databricks authentication — no separate identity provider, no VPN, no public cloud exposure.

A **Demo/Live UC toggle** (persisted to localStorage, sent as `X-FPA-Mode` header on every API call) lets the presenter switch between:
- **Demo mode:** In-memory fixtures, instant load, scripted AI responses — deterministic for a live demo
- **Live UC mode:** Reads from Unity Catalog gold tables via Serverless SQL Warehouse, calls FMAPI for AI narrative, scores registered MLflow models for forecast recompute

The backend honors the header per-request: the `X-FPA-Mode: demo` header forces `use_uc=False` on the config copy for that request, so the same deployed app serves both modes without redeployment.

---

## Business Value & Concrete Outcomes

### Quantified Demo Moments

The demo is structured around three concrete variance moments that resonate with banking executives:

- **Spend per active account** tracking $137 below the locked plan ($2,710 vs. $2,847 assumed) — a 4.8% miss with a **$18.5M negative NI impact**. The six-month sparkline shows this has been deteriorating for three months. Root cause: discretionary spend pulled forward in October promos, concentrated in the holiday cohort. Recommended action: reweight Q4 marketing spend to retention; defer the January acquisition wave.
- **FTP pool rate** 7 bps below the locked assumption — a **$9.2M NIM headwind** on card receivables. Root cause: competitor CD reference rate moved market beta. Structural, not transient. Recommended action: ALCO confirm hedge roll + deposit promo-tier response by Friday.
- **Branch CPA** running at 2.0× plan ($312 vs. $155) — a critical channel alert. Recommended action: pause branch kiosk pilots; redeploy to micro-market affiliates.

### Operating Model Shift

| Before (Legacy) | After (Databricks Lakehouse) |
|---|---|
| 40–60 assumptions in spreadsheets, no version history | Single governed assumption register in Unity Catalog Delta, every change timestamped and audited |
| Performance visibility 10–15 days post-month-end | Daily actuals from streaming Lakeflow pipeline; performance visible at 6 AM |
| Variance analysis: 3–5 days of manual reconciliation | Click a P&L line → bridge filters to its driver assumptions automatically; decompose in 30 seconds |
| Signal-to-action: 4–10 weeks (Risk → Credit Policy → Originations) | Vintage NCO drift surfaced in the daily dashboard with AI-recommended action; ALCO can act same day |
| No audit trail for assumption changes | Append-only `app_interaction_log` Delta table; every create/lock/unlock is a row with actor, timestamp, and payload |
| AI insights require separate environment and data export | FMAPI calls run directly against the governed UC schema; every call audited to `ai_recommendation_log` |

### Regulatory & Audit Value

The assumption register, approval pipeline, and interaction log together constitute a **governed change-management workflow** for forecast assumptions. When a regulator asks why the forecast moved between Q3 close and the Q4 reforecast, the answer is a SQL query against the Delta audit table — not a six-week reconstruction project. The CECL overlay, ALCO scenario set, and vintage NCO assumptions are all versioned, locked, and attributed to named individuals with timestamps.

---

## Where This Fits in the Sub-Industry

This demo targets **banking and payments** — specifically large and mid-tier card issuers, consumer banks with significant card portfolios, and payments-first issuers. The scenario is deliberately credit-card-centric because:

- Card P&Ls have the highest assumption density (interchange, rewards, NCO, FTP, utilization, activation, CPA) and the most cross-functional ownership
- Card issuers have the most mature data infrastructure and are most likely to already have transaction data in a lakehouse
- The regulatory environment (CECL, SR 11-7, DFAST) creates explicit demand for assumption governance and model lineage

**Customer-specific positioning:**
- **Top-25 issuers:** Lead with the vintage/NCO drift moment — loss-line governance is where their regulatory exposure is highest
- **Regional banks:** Lead with the deposit beta moment — rate-volatility forecasting failures in 2022–2024 are a fresh wound
- **Payments-first issuers:** Lead with the Channel Performance module — CPA/activation efficiency is a board-level metric
- **Banks already on Anaplan/Oracle EPM:** The close is "workflow-first vs. data-first" — Databricks works alongside those tools and replaces the spreadsheet that sits between them and Finance

The structural differentiation is that every other FP&A tool is a workflow tool sitting on top of a separate data store. This demo runs **directly on the source transaction data** in the Lakehouse — the same tables Risk runs the loss model against, the same tables Treasury runs the FTP curve against, and the same tables Genie answers natural-language questions on top of. One source of truth, fully governed by Unity Catalog, with AI narrative that is native rather than bolted on.