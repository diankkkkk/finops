# FI Research Intelligence Platform — Business Value

## Executive Summary

The **FI Research Intelligence Platform** is a full-stack, AI-augmented Databricks application purpose-built for fixed income quant research teams at large asset managers. It demonstrates how Databricks unifies the fragmented, tool-sprawling workflows that define institutional credit research — SEC filing ingestion, spread analysis, factor-model experimentation, portfolio construction, and continuous strategy surveillance — into a single governed, auditable platform. The headline outcome: a per-issuer research cycle that previously consumed roughly two weeks of manual effort is compressed to minutes, and the NLP-augmented factor model surfaces credit deterioration signals approximately two quarters before a formal rating-migration event would trigger a forced sale.

---

## Customer Pain

Fixed income quant teams at large asset managers operate across a patchwork of disconnected systems: Bloomberg terminals for spread data, shared drives or email chains for SEC filings, bespoke Python scripts for factor models, spreadsheets for portfolio construction, and manual monitoring processes for strategy compliance. This fragmentation creates compounding problems:

- **Slow research cycles.** Assembling a single issuer brief — pulling filings, extracting sentiment, running factor attribution, checking IPS constraints — takes analysts days to weeks of manual handoffs and re-work.
- **Missed early-warning signals.** Unstructured data (8-K filings, FOMC minutes, earnings call tone) sits unread or is processed too slowly to influence positioning before a credit event materializes.
- **Institutional knowledge loss.** Research findings live in analyst notebooks and email threads rather than a queryable, versioned system. When analysts rotate, the signal history goes with them.
- **Governance gaps.** Model experiments are not tracked, champion models are not registered, and strategy constraint breaches are detected reactively — often after a forced sale has already damaged performance.
- **Operational risk at rebalance.** Portfolio construction is a manual, iterative process with no systematic link between the research signal, the optimizer, and the IPS constraint set.

---

## Target Persona and Audience

| Role | How the platform serves them |
|---|---|
| **Quantitative Researcher** | Runs and tracks factor-model experiments in MLflow; queries research memory across 70+ runs; certifies a champion model to Unity Catalog |
| **Credit Analyst** | Extracts NLP sentiment from real SEC EDGAR filings and FOMC minutes; queries the Genie space in natural language; receives AI-generated issuer briefs |
| **Portfolio Manager** | Defines a construction problem in natural language; receives IPS-constrained rebalance options with stress-test attribution and compliance validation |
| **Risk / Compliance Officer** | Monitors continuous strategy surveillance; receives maker-checker escalation memos when a constraint breach is detected; audits the full reasoning chain |
| **Head of Quant / CIO** | Sees the consolidated intelligence platform as a competitive differentiator: faster alpha discovery, fewer compliance surprises, and a governed model lineage |

The demo is positioned for **Wealth & Asset Management / Alternative Investments** (`wam_altinv`) accounts — specifically large asset managers with active fixed income strategies, internal quant teams, and existing data governance requirements.

---

## Demo Narrative: The Boeing Fallen-Angel Arc

The entire platform is anchored to a single, coherent credit story that runs across all four use-case screens. **Boeing (BA)** is the deteriorating credit; **Microsoft (MSFT)** is the stable control. The timeline:

| Phase | Period | Signal |
|---|---|---|
| Door-plug manufacturing incident | Early 2024 | First negative sentiment signal appears in 8-K filings — NLP model flags it; traditional spread monitors do not |
| CreditWatch Negative placement | Mid-2025 | Spread widening accelerates; factor model attribution shifts; watchlist alert fires |
| IG → HY downgrade (demo "today") | June 2026 (illustrative demo anchor date) | Boeing crosses the investment-grade boundary; an active IG-only strategy breaches its mandate constraint; the MAS supervisor fires a maker-checker escalation |

This arc is not hypothetical — it is built from real SEC EDGAR filings, real FRED credit-spread data, and real FOMC minutes, supplemented by synthetic forward-looking documents that extend the story to the demo anchor date. The 48 Delta tables in Unity Catalog, validated by 105 automated story-check assertions, ensure every number on screen is internally consistent and traceable to source.

---

## The Four Use-Case Screens

### 1. Research Accelerator
**Pain addressed:** Research findings are ephemeral — no versioning, no queryable history, no reproducibility.

The Research Accelerator demonstrates **MLflow experiment tracking and Unity Catalog model governance** at quant-research scale. A 72-run hyperparameter sweep across signal configurations (universe, lookback window, NLP on/off, blending method) is logged to an MLflow experiment. Each run captures Sharpe ratio, maximum drawdown, turnover, and information ratio. The certified champion configuration — NLP-augmented, IG-plus-HY universe, 90-day lookback, blended signal — achieves a Sharpe of **0.978** versus the signal-free baseline, and is registered to Unity Catalog with a `@Champion` alias and certification tags.

The **research memory** layer (backed by Delta tables) makes every experiment queryable: an analyst can ask "show me all runs where NLP was on and Sharpe exceeded 0.85" without leaving the platform. This is persistent, governed institutional knowledge — not a notebook that disappears when the analyst leaves.

**Databricks products:** MLflow Tracking, MLflow Model Registry (Unity Catalog), Databricks SQL, Delta Lake, AI/BI Genie (embedded query interface)

---

### 2. Strategy Sentinel
**Pain addressed:** Strategy constraint breaches are detected reactively, after the damage is done, with no automated root-cause or escalation workflow.

The Strategy Sentinel demonstrates **continuous, AI-augmented strategy surveillance** using a Multi-Agent Supervisor (MAS) built on Mosaic AI Agent Bricks. At the demo anchor date, Boeing's downgrade causes an active IG-only strategy to breach its mandate. The MAS supervisor runs a structured cascade:

1. **Detect** — identifies the breach against the IPS constraint set
2. **Constrain** — quantifies the magnitude and affected positions
3. **Root-cause** — traces the breach to the Boeing credit event using filing evidence
4. **Evidence** — surfaces supporting citations from SEC filings via the Knowledge Assistant
5. **Recommend** — proposes remediation options with risk attribution
6. **Escalate** — generates a maker-checker escalation memo routed to the appropriate approver

The Knowledge Assistant (backed by real EDGAR and FOMC documents in a Unity Catalog Volume) provides grounded, citation-level evidence — not hallucinated summaries. The escalation state is persisted in **Lakebase** (managed Postgres), enabling a full audit trail.

**Databricks products:** Mosaic AI Agent Bricks (Multi-Agent Supervisor, Knowledge Assistant), Model Serving, Lakebase, Databricks SQL, Delta Lake, Databricks Apps

---

### 3. Alternative Signal Engine
**Pain addressed:** Unstructured data (filings, central bank communications) is processed too slowly and too manually to generate actionable alpha signals before a credit event.

The Alternative Signal Engine demonstrates **NLP signal extraction from real unstructured documents** fused with structured market data in a factor model. Real SEC EDGAR 8-K and 10-K filings for 28 issuers, plus FOMC minutes, are ingested into Unity Catalog Volumes, processed through an NLP pipeline that extracts sentiment, categorizes events, and computes cross-source agreement scores, and then joined to spread and fundamental data in Delta tables.

The quantified result: the NLP-augmented factor model flags Boeing's credit deterioration approximately **two quarters before** the formal IG→HY downgrade — a window in which an active manager could reduce exposure, hedge, or exit before the forced-sale dynamic that follows a fallen-angel event.

An embedded **AI/BI Genie** space (scoped to the alternative-signal tables) lets analysts explore the signal data in natural language: "Which issuers had the largest negative sentiment shift in the last two quarters?" The screen also surfaces factor-model lift by sector and rating bucket, ablation analysis (NLP-on vs. NLP-off), and the backtest equity curve.

**Databricks products:** Unity Catalog (Volumes for document storage), Delta Lake, Databricks SQL, MLflow, Model Serving, AI/BI Genie, Databricks Apps

---

### 4. Portfolio Construction Agent
**Pain addressed:** Portfolio construction is a manual, iterative process disconnected from the research signal and the IPS constraint set, creating operational risk and slow response to market events.

The Portfolio Construction Agent demonstrates **agentic, IPS-constrained portfolio optimization** driven by natural language. A portfolio manager describes a construction problem in plain English — "reduce Boeing exposure while staying within IG-only and duration constraints" — and the agent runs a structured five-step workflow:

1. **Define** — parses the PM's intent into a formal optimization problem
2. **Constrain** — loads the active IPS constraint set from the governed data layer
3. **Solve** — runs the optimizer across candidate rebalance options
4. **Validate** — stress-tests each option against macro scenarios (rate shock, spread widening)
5. **Explain** — generates a plain-language recommendation with factor attribution and a compliance sign-off

The output is a set of ranked rebalance options with radar-chart comparisons across VaR reduction, rating quality, turnover, tracking error, and concentration — all traceable to the underlying Delta tables.

**Databricks products:** Mosaic AI Agent Bricks, Databricks SQL, Delta Lake, MLflow (factor model scoring), Lakebase (construction state), Databricks Apps

---

## Business Value and Concrete Outcomes

| Metric | Before (status quo) | After (Databricks platform) |
|---|---|---|
| Per-issuer research cycle | ~2 weeks (manual filing review, spreadsheet assembly, ad-hoc factor runs) | Minutes (automated NLP pipeline, queryable research memory, agent-generated briefs) |
| Early-warning lead time | Reactive — breach detected at or after downgrade | ~2 quarters early — NLP signal flags deterioration before spread widening is visible |
| Experiment governance | Ephemeral notebooks, no versioning | 72-run MLflow sweep, certified champion model in Unity Catalog with full lineage |
| Constraint breach response | Manual monitoring, email escalation, no audit trail | Automated MAS cascade with citation-grounded evidence, maker-checker workflow, Lakebase audit log |
| Portfolio construction | Manual, iterative, disconnected from research signal | Agentic, IPS-constrained, stress-tested, explainable — in a single governed workflow |
| Data governance | Siloed tools, no single source of truth | 48 Delta tables in Unity Catalog, 105 automated story-check assertions, full lineage |

---

## Where This Fits in the Sub-Industry

Fixed income at large asset managers is undergoing a structural shift: the combination of rate volatility, tightening credit spreads, and the proliferation of fallen-angel risk (investment-grade issuers migrating to high-yield) is forcing quant teams to process more data, faster, with tighter governance. At the same time, regulatory pressure on model risk management and investment policy compliance is increasing.

The FI Research Intelligence Platform addresses the intersection of these pressures:

- **Alpha generation** — NLP signals from unstructured filings provide an information edge over teams relying solely on structured market data
- **Risk management** — continuous surveillance with automated escalation reduces the operational risk of mandate breaches
- **Model governance** — MLflow + Unity Catalog model registry provides the audit trail required by model risk management frameworks
- **Operational efficiency** — agentic workflows replace manual handoffs, reducing the headcount cost of the research cycle

This positions Databricks not as a data warehouse replacement but as the **unified intelligence layer** for the fixed income investment process — from raw filing ingestion through signal extraction, factor modeling, portfolio construction, and compliance monitoring — all on a single governed platform.

---

## Databricks Products Featured

| Product | Role in the demo |
|---|---|
| **Unity Catalog** | Single governance layer for all Delta tables, UC Volumes (documents), and the registered factor model |
| **Delta Lake** | 48 tables across bronze/silver/gold layers; idempotent, versioned, queryable |
| **Databricks SQL** | Query engine for all app screens; parameterized SQL queries served via SQL Warehouse |
| **AI/BI Genie** | Natural-language data exploration embedded in the Research Accelerator and Alternative Signal Engine screens |
| **AI/BI Dashboards (Lakeview)** | Consolidated four-screen credit intelligence dashboard |
| **MLflow** | 72-run experiment tracking, model registration, `@Champion` alias, certification tags |
| **Model Serving** | Hosts the certified AltSig factor model for scoring; hosts the MAS supervisor and Knowledge Assistant agents |
| **Mosaic AI Agent Bricks** | Multi-Agent Supervisor (breach cascade + escalation); Knowledge Assistant (filing-grounded evidence retrieval) |
| **Lakebase** | Managed Postgres for OLTP state: saved experiments, escalation maker-checker workflow, audit log |
| **Databricks Apps** | Full-stack React/TypeScript application (AppKit) deployed and governed on the Databricks platform |
| **Databricks Asset Bundles (DABs)** | Infrastructure-as-code deployment of the UC schema, ML jobs, model-serving endpoint, and the app |

---

## Contact

**Michael Harrington** · michael.harrington@databricks.com · FINS Demo Guild