# Global Risk Cockpit — Business Value Reference

## Executive Summary

The **Global Risk Cockpit** is a BarraOne-style, enterprise-grade risk management platform built entirely on Databricks. It consolidates market risk, liquidity, interest rate risk in the banking book (IRRBB), operational risk, capital adequacy, and regulatory compliance into a single, AI-augmented cockpit — eliminating the fragmented spreadsheets, siloed risk systems, and manual aggregation workflows that define the status quo at most large financial institutions.

The demo targets **Wealth & Asset Management and Alternative Investment** firms as well as large bank holding companies with Global Banking & Markets (GBM) desks. It is equally compelling for any institution that manages multi-fund portfolios, runs a trading book, or faces Basel III / FRTB / CCAR regulatory obligations.

---

## The Customer Pain

Large financial institutions — asset managers, bank treasury functions, and capital markets desks — face a common set of structural problems in risk management:

**Fragmentation across risk pillars.** Market risk, liquidity risk, IRRBB, operational risk, and capital planning each live in separate systems, maintained by separate teams, with separate data pipelines. The Chief Risk Officer has no single view of the institution's aggregate risk posture. Producing a cross-risk summary for the board requires days of manual consolidation.

**Stale, batch-oriented data.** Risk reports are typically produced overnight or end-of-day. Intraday limit breaches, emerging macro signals, and real-time P&L moves are invisible until the next morning's pack. Traders and portfolio managers make decisions without knowing their current VaR utilization.

**Regulatory reporting as a manual, error-prone process.** FR 2052a, OSFI LAR, CCAR, and FRTB submissions require reconciling hundreds of line items across source systems. Late submissions, validation errors, and manual overrides are routine. The "247 line items reconciled" story in this demo is a direct reflection of what treasury teams live through every day.

**No closed-loop between risk signals and action.** Even when a risk signal is identified — a sovereign downgrade, a curve steepener, a KRI breach — the path from signal to remediation recommendation to trade execution is entirely manual. Risk managers write emails; portfolio managers run their own spreadsheet scenarios; nothing is connected.

**AI/ML capabilities locked in research, not production.** Monte Carlo stress testing, CCAR projection models, and operational risk classification exist as one-off Python scripts or vendor black boxes. They are not governed, versioned, auditable, or integrated into the daily workflow.

---

## Target Personas and Their Needs

The demo is explicitly designed to speak to eight distinct personas, each with a dedicated page and a tailored narrative:

| Persona | Primary Pain | What the Demo Shows |
|---|---|---|
| **Portfolio Manager** | No fast, pre-trade risk visibility | What-If Analyzer: model trade impact on VaR, TE, and factor exposures before execution |
| **Head of Market Risk (FRTB-aligned)** | DV01/CS01 sensitivity views scattered across systems | Positions page with DV01/CS01 columns; ES 97.5% (FRTB IMA metric); Campisi FI attribution |
| **Risk Manager** | Manual VaR backtesting; limit monitoring in spreadsheets | Basel III-compliant backtesting with traffic-light zones; animated limit utilization bars |
| **CIO / Investment Committee** | No cross-fund executive summary | IC Dashboard: all funds side-by-side, risk budget utilization, health scorecards |
| **Treasurer / ALM Officer** | LCR/NSFR monitoring in Excel; FR 2052a submission is manual | Liquidity page with live LCR/NSFR/HQLA; Regulatory page with submission lifecycle banner |
| **Op Risk Officer** | Basel 7 loss event classification is manual and slow | Op Risk page with AI-powered incident triage using Vector Search and AI Functions |
| **CFO / Capital Planner** | CCAR projections are a once-a-year exercise, not a live tool | CCAR page with 9-quarter forward projections; MLflow-tracked re-run with SR 11-7 audit link |
| **CRO** | No unified cross-risk view; no AI-generated remediation | CRO Cockpit: six risk pillars in one screen; AI recommendations with closed-loop What-If integration |

---

## The Demo Narrative

### Act 1: The CRO's Morning

The demo opens on the **CRO Cockpit** — a single page that aggregates signals from all six risk pillars (Market, Liquidity, IRRBB, Capital, Op Risk, Compliance) into a prioritized feed. This morning, there are three critical signals:

- The Fed hawkish pivot risk has pushed the GBM Rates book's aggregate DV01 to 72% of limit, with an estimated −$2.4M impact on a +50bp parallel shift.
- The Mexico sovereign outlook has been revised negative by S&P, exposing $52.5M in the LatAm Credit book.
- The IRRBB Parallel Up +200bp scenario breaches the Basel 15% outlier test, with ΔEVE at −31.5% of Tier 1 capital.

Each signal has two or three AI-generated remediation recommendations — produced by a large language model served via Databricks Model Serving. The market-risk recommendations include a **"Send to What-If →"** button that pre-loads the proposed trade basket into the What-If Analyzer. The CRO can go from signal to simulated trade impact in under 60 seconds, without leaving the application.

### Act 2: The Portfolio Manager's Trade Decision

The **Head of Market Risk** switches to the GBM Global Rates Book. The Positions page shows DV01 and CS01 columns — the institutional bond-trader convention — alongside par-unit quantities. The Stress Tests page defaults to the 2008 GFC scenario and labels the tail metric as **Expected Shortfall (ES, 97.5%)**, the FRTB IMA regulatory metric, not the generic CVaR label used for equity funds.

The PM wants to reduce duration risk before the FOMC meeting. They open the **What-If Analyzer**, enter a $50M sell of the 30Y Treasury and a $50M buy of the 5Y Treasury, and click **Run Analysis**. In under a second, the results panel shows the before/after VaR, tracking error, and factor exposure shift — all computed against the live Delta Lake position data.

### Act 3: The Treasurer's Regulatory Deadline

The **Treasurer** opens the **Regulatory Liquidity Report** page. A sticky banner at the top shows today's FR 2052a submission lifecycle: 234 of 247 line items reconciled, two validation errors on the agency MBS line, 18 hours to the T+2 deadline. The 10-day track record shows one late submission in the past two weeks.

The **Liquidity** page shows the LCR at 131.7% (above the 100% Basel minimum), NSFR at 118.4%, and the HQLA composition donut broken into Level 1, Level 2A, and Level 2B buckets. The cash flow ladder shows the contractual maturity profile out to 5y+.

The **IRRBB** page shows the six Basel-prescribed shock scenarios. The Parallel Up +200bp scenario has a red badge — ΔEVE breaches the 15% Tier 1 outlier threshold. The 12-month NII projection chart shows the forward trajectory under each scenario.

### Act 4: The CFO's CCAR Re-Run

The **CFO** opens the **CCAR Capital Plan** page. The trough summary cards show CET1 at 10.5% under Baseline (PASS), 9.2% under Adverse (PASS), and 7.9% under Severely Adverse (BUFFER HIT — within 1.6pp of the GSIB threshold). The 9-quarter CET1 trajectory chart shows all three scenarios against the 4.5% minimum and 7.0% minimum+CCB reference lines.

The CFO clicks **Re-run CCAR**. The application calls the `CCARProjectionModel` pyfunc registered in the Unity Catalog Model Registry. The run is logged to an MLflow Experiment with params, per-scenario trough metrics, and a 162-cell projection artifact. The result panel shows the run ID and a one-click link to the MLflow run — the SR 11-7 validator drill-down path.

### Act 5: The Op Risk Officer's AI Triage

The **Op Risk Officer** opens the **Op Risk** page. A new incident has arrived: a junior trader circumvented the pre-trade position limit check using an off-system pricing sheet. The AI Triage panel — backed by Databricks Vector Search and AI Functions — classifies the incident as **Internal Fraud / Major** in one SQL call, extracts the root cause and recovery estimate from the narrative, and returns the three most semantically similar historical events from the loss event database. No Python, no separate microservice, no model deployment.

### Act 6: The Risk Genie

Throughout the demo, the **Risk Genie** chat drawer is available in the top-right corner. It is backed by a multi-space Databricks Genie AI/BI architecture: five domain-specific Genie spaces (Market, Liquidity, Capital, Op Risk, and a Wide fallback) with a router that selects the correct space based on the question. A large language model formats the Genie SQL results into natural-language answers.

The Genie is stateful — every conversation is persisted to a Databricks Lakebase (managed Postgres) instance, with per-user isolation and full audit trail including the SQL used to answer each question. Conversations survive page refreshes and fund switches.

Example questions the Genie answers with grounded SQL:

- *"Which IRRBB scenario has the worst ΔEVE % of CET1?"* → routes to the Liquidity space, queries `irrbb_eve_sensitivity` joined to `irrbb_scenarios`
- *"Top 5 CS01 issuers in the LatAm Credit book"* → routes to the Market space, queries `positions` grouped by `issuer`
- *"What is our current CET1 ratio and buffer headroom?"* → routes to the Capital space, queries `capital_stack`
- *"Show the lineage of the Fed hawkish pivot signal"* → routes to the Market space, queries the `risk_signal_lineage_v` view

---

## Databricks Products Demonstrated

### Data Platform
- **Delta Lake / Unity Catalog** — all risk data (positions, VaR history, fund metrics, banking book, regulatory tables) stored as Delta tables in a governed Unity Catalog schema. Column-level lineage is available on every gold table produced by the pipeline.
- **Databricks SQL / Serverless Warehouses** — the application backend queries Delta Lake via the SQL Statement Execution API. A keep-alive background task prevents warehouse cold starts during demos.
- **Lakebase (Managed Postgres)** — chat conversation history is persisted to a Lakebase instance with OAuth-bound service principal authentication. This is the demo's "Lakebase in production" story.

### Data Engineering
- **Lakeflow Declarative Pipelines (DLT)** — the ETF ingestion pipeline runs Bronze → Silver → Gold with Auto Loader, `@dlt.expect` data quality declarations, and Unity Catalog governance. The liquidity pipeline ingests CSV/JSONL drops from three simulated source systems (treasury mainframe, ALM platform, payment system feeds) and produces `gold_liquidity_daily` and `gold_intraday_peaks_daily`. The "T+1 → real-time" demo moment is a single config-line change from `TRIGGERED` to `CONTINUOUS`.
- **Databricks Asset Bundles (DAB)** — the entire demo infrastructure (app, pipelines, jobs, data generation) is defined as code in a bundle YAML. Setup is a single shell script; teardown is equally automated.
- **Serverless Jobs** — data seeding, model registration, and provisioning scripts run as serverless Spark Python tasks with explicit dependency ordering.

### AI and Machine Learning
- **MLflow** — the Monte Carlo risk model and CCAR projection model are logged to MLflow Experiments with full parameter and metric tracking. Both are registered in the Unity Catalog Model Registry. The CCAR re-run produces a new versioned model run with a one-click SR 11-7 audit link.
- **Databricks Model Serving** — two custom pyfunc endpoints are deployed: a Monte Carlo stress-testing endpoint (EWMA-calibrated, 10,000-path simulation) and a Risk Engine endpoint (live Yahoo Finance price data, real VaR/TE/beta/factor decomposition). Both are scale-to-zero with keep-alive pings to eliminate cold-start latency during demos.
- **Mosaic AI Vector Search** — the operational risk AI triage feature uses a DELTA_SYNC Vector Search index over the loss event table, embedding incident descriptions with a foundation embedding model. Semantic similarity search returns historically analogous events without keyword overlap.
- **AI Functions** — the op risk classification notebook demonstrates `ai_classify()` for Basel 7 event type and severity, and `ai_extract()` for structured field extraction from narrative text — all in native SQL, no Python required.
- **Foundation Model APIs / Llama 3.3 70B** — the Risk Genie uses a large language model for response formatting and as a multi-fund fallback when Genie SQL is insufficient. A keep-alive task holds the model warm between demo interactions.

### AI/BI and Conversational Analytics
- **Databricks Genie AI/BI** — five domain-specific Genie spaces with curated table sets, sample questions, and detailed routing instructions. The multi-Genie router selects the correct space per question, with a regression test suite (`eval_genie_router.py`) covering 30+ single-turn and multi-turn cases including known routing traps (IRRBB-with-CET1-yardstick, CCAR-vs-credit-loss, intraday-vs-FR2052a).

### Application Platform
- **Databricks Apps** — the entire application (React SPA + FastAPI backend) is deployed as a Databricks App with serverless compute, M2M OAuth authentication, and Lakebase resource binding. No external hosting, no separate auth layer.

---

## Concrete Business Outcomes

| Outcome | Current State | With Global Risk Cockpit on Databricks |
|---|---|---|
| Cross-risk CRO summary | 2–3 days of manual aggregation | Real-time, always-on, AI-prioritized signal feed |
| Pre-trade risk impact | PM runs spreadsheet scenario, waits for risk team | What-If result in <1 second against live position data |
| FR 2052a submission | Manual reconciliation, frequent late filings | Automated line-item reconciliation with live deadline countdown |
| CCAR re-run | Annual exercise, weeks of model prep | On-demand re-run in minutes, MLflow-tracked, SR 11-7 auditable |
| Op risk incident triage | 30 minutes per event, manual Basel classification | AI classification + semantic historical match in one SQL query |
| Risk Genie Q&A | Risk analyst writes SQL, waits for data team | Natural language → grounded SQL → formatted answer in seconds |
| Model governance | Risk models in spreadsheets or vendor black boxes | All models versioned, registered, and auditable in Unity Catalog |

---

## Where This Fits in the Sub-Industry

For **Wealth & Asset Management and Alternative Investment** firms, the Global Risk Cockpit addresses the core tension between investment agility and risk governance. Portfolio managers need fast, pre-trade risk visibility; risk managers need independent oversight with audit-ready reporting; CIOs need cross-fund executive summaries without waiting for the weekly risk pack.

For firms with **Global Banking & Markets** desks, the demo speaks directly to FRTB implementation — Expected Shortfall (ES 97.5%), DV01/CS01 sensitivity views, Campisi fixed-income attribution, and multi-currency rates book management. The Scotia GBM fund personas are explicitly designed for this audience.

For **bank holding companies** with treasury and ALM functions, the banking-book pages (Liquidity, IRRBB, Regulatory, Capital, CCAR) demonstrate that Databricks can serve as the single platform for both trading-book and banking-book risk — eliminating the architectural divide between the two that most institutions maintain today.

The platform's architecture — Delta Lake as the single source of truth, Lakeflow for real-time ingestion, MLflow for model governance, Genie for natural-language analytics, and Databricks Apps for deployment — represents the full Databricks Data Intelligence Platform applied to the most demanding regulatory and analytical workloads in financial services.