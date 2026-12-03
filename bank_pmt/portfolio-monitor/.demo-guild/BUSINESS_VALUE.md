# PE Portfolio Monitor — Databricks Demo Business Value

## Business Context & Customer Pain

### The Problem: Quarterly Reporting Packages Are a Manual Bottleneck

A mid-market private equity credit firm monitors a portfolio of companies across multiple funds. Every quarter, each portfolio company delivers a reporting package: PDF financial statements, covenant compliance certificates, and management letters. Today, the firm's workflow looks like this:

- **Analysts manually re-key KPIs from PDFs into spreadsheets.** A single quarter's worth of packages across the full portfolio consumes roughly two analyst-days of effort — and the numbers are stale by the time they land in any system.
- **Covenant breaches are discovered weeks late.** A leverage ratio trending toward its threshold is invisible until the quarterly review meeting. By the time the breach is flagged, the cure window may already be closing.
- **Position data disagrees across systems.** Fund accounting, order management, market data, and portfolio reporting platforms each maintain their own copy of positions and prices. Reconciling them is a standing weekly task with no single source of truth.
- **Two legacy data warehouses hold historical fund performance and client account data** that no one has migrated. LP questions about historical performance require a DBA and a multi-day turnaround.

The cumulative effect: the firm's data team spends most of its time on data assembly rather than analysis, the investment team lacks the early-warning signals that would let them act before a covenant breach becomes a default, and the firm cannot answer the question "which companies are trending toward breach and what does management say about it?" without a week of manual work.

### Target Persona and Audience

This demo is built for a **mid-market PE credit firm** evaluating Databricks as a unified data and AI platform. The primary audience spans:

- **Portfolio monitoring analysts and credit officers** who live in quarterly reporting packages and covenant compliance tables
- **Quantitative analysts** who need a governed, scalable foundation for credit risk modeling and factor attribution
- **Heads of data and technology** who own the consolidation of legacy data warehouses and the firm's AI strategy
- **Investment committee members** who need a single, trusted view of portfolio health before IC meetings

Within the broader financial services landscape, this demo sits at the intersection of **private equity portfolio monitoring**, **credit risk management**, and **document intelligence** — a combination that is increasingly relevant as PE firms scale their portfolios and face growing LP and regulatory pressure for faster, more transparent reporting.

---

## The Demo Narrative: From Manual Assembly to Continuous Intelligence

The demo tells a single coherent story: a PE credit firm replaces a fragmented, manual quarterly reporting process with a continuous, AI-powered portfolio intelligence platform — built entirely on Databricks, deployed as a single Asset Bundle, and surfaced through a custom application that the investment team uses every day.

### Act 1 — Data Foundation: One Pipeline, Eight Source Systems

The demo opens by showing how data from eight source systems — fund accounting, market data, order management, securities master, portfolio reporting, CRM, sales enablement, and quarterly PDF packages — flows through a **Lakeflow Declarative Pipeline** into a medallion lakehouse architecture.

**Bronze** ingests raw data via Auto Loader streaming tables, including 210 synthetic quarterly PDF packages stored in Unity Catalog Volumes. **Silver** applies SCD Type 2 history tracking, cross-source enrichment (GoldenSource securities master as the canonical join hub), and data quality expectations. **Gold** produces consumption-ready materialized views: portfolio health scorecard, covenant compliance, fund performance, position intelligence, and management commentary themes.

The legacy data warehouse problem is addressed without a rip-and-replace: **Lakehouse Federation** connects two legacy PostgreSQL instances (representing the firm's Oracle data warehouses) as foreign catalogs, enabling cross-catalog SQL queries that join live gold tables against historical fund performance and client account data. The migration path is phased — query both systems today, migrate table by table over time.

**Business outcome demonstrated:** The firm's data team moves from maintaining eight separate data pipelines to a single governed lakehouse. Historical LP questions that previously required a DBA are answered in seconds via a federated SQL query.

### Act 2 — Governance: Trust the Numbers

Before analytics can drive decisions, the investment team needs to trust the data. The demo shows **Unity Catalog** providing end-to-end lineage from source PDF to gold table KPI — an analyst can trace any covenant headroom figure back to the specific compliance certificate it was extracted from, the pipeline that processed it, and the confidence score assigned by the AI extraction model.

**Column masking** is demonstrated live: client account records containing sensitive identifiers are masked for non-privileged users via declarative `SET MASK` functions, with a toggle in the application that fires `ALTER TABLE ... SET MASK / UNSET MASK` in real time. This is governance as a product feature, not a compliance checkbox.

**SQL Alerts** are configured on the gold layer: a covenant breach alert fires within the hour that new data lands, a headroom warning fires when any maintenance covenant falls below a configurable threshold, and an extraction confidence alert routes low-confidence AI extractions to human review. The platform brings the breach to the analyst — the analyst does not go looking for it.

### Act 3 — Document Intelligence: 210 PDFs Parsed Automatically

This is the demo's primary "new capability" moment. The firm's quarterly reporting packages — financial statements, compliance certificates, management letters, and credit agreements — are ingested as PDFs into Unity Catalog Volumes. The **AI Enrichment Pipeline** uses `ai_parse_document`, `ai_classify`, and `ai_extract` to automatically:

1. Parse each PDF into structured text
2. Classify the document type (financial statement, compliance certificate, management letter, credit agreement)
3. Extract specific KPIs: total debt, EBITDA, revenue, covenant test values, headroom, cure right provisions

Each extraction carries a confidence score. Low-confidence extractions trigger a SQL Alert that routes the document to human review. High-confidence extractions flow directly into the gold covenant compliance table.

The **Document Intelligence tab** in the application shows the UC Volume browser, an inline PDF viewer, and an AI Extractions panel side by side — source document and extracted KPIs on the same screen, with confidence scores and page citations. An analyst can verify any extracted number against its source in seconds.

**Measurable outcome:** Quarterly-package KPI extraction drops from approximately two analyst-days per quarter to minutes. Covenant headroom is monitored continuously rather than quarterly.

### Act 4 — ML Early Warning: A Quarter Ahead of the Breach

The demo includes a **LightGBM credit risk early-warning model** trained on 16 quarters of portfolio KPI history. The model uses 45 engineered features — quarter-over-quarter deltas, four-quarter rolling averages, trend indicators, and covenant proximity scores — to predict next-quarter deterioration probability for each portfolio company.

The model is registered in Unity Catalog with full MLflow lineage, served via a **Model Serving endpoint** (scale-to-zero), and integrated into the application's Systematic Credit Risk tab. A portfolio manager can select any company, hit "Score," and receive a real-time inference result with risk probability, risk band (Red/Yellow/Green), and a note confirming that the Feature Store automatically joined the 15 rolling features at serving time — zero training/serving skew.

A **Batch Scoring job** triggered from the application scores all portfolio companies for a given quarter and writes predictions to a gold ML table. The Factor Attribution tab shows SHAP feature importance, macro scenario stress tests (base, recession, rate shock), and a concentration scatter plot that makes the relationship between customer concentration and credit risk immediately visible.

**Business outcome demonstrated:** The model flags companies with elevated deterioration probability a quarter before covenant breach — giving the investment team time to engage management, negotiate amendments, or exercise cure rights before the breach becomes a default.

### Act 5 — AI Agent: The IC Brief in Seconds

The demo closes with a **LangGraph supervisor agent** served on Model Serving that answers investment committee preparation questions by combining two tools:

- **Genie** (natural language to SQL over the seven core gold tables) for structured portfolio analytics
- **Document search** (vector search over the quarterly package corpus) for unstructured document Q&A

A suggested prompt — "Which companies are trending toward covenant breach and what does management say about it?" — demonstrates the agent crossing structured data and unstructured documents in a single answer, with citations to specific source documents and page numbers. The Agent Orchestration tab shows the full MLflow inference trace: tool routing decisions, latency per span, and token counts.

This is the capability the firm cannot replicate on its current platform: an IC brief that synthesizes financial data, covenant status, and management commentary in seconds, grounded in governed data with full auditability.

---

## Databricks Products Demonstrated

| Product | Role in Demo |
|---|---|
| **Lakeflow Declarative Pipelines** | Medallion lakehouse: 14 bronze streaming tables, 8+ silver SCD2 tables, 9 gold materialized views + ML features |
| **Auto Loader** | Streaming ingestion from UC Volume landing zones for all structured source feeds |
| **Unity Catalog** | Governance layer: lineage, column masking, access control, data discovery, audit |
| **UC Volumes** | Storage for 210 quarterly PDF packages; landing zone for structured source feeds |
| **Mosaic AI Functions** (`ai_parse_document`, `ai_classify`, `ai_extract`, `ai_gen`) | Document intelligence pipeline: PDF parsing, classification, KPI extraction, commentary generation |
| **Lakehouse Federation** | Live query of legacy PostgreSQL instances as foreign catalogs; cross-catalog SQL joins |
| **MLflow + Feature Store** | Credit risk model training, feature engineering, experiment tracking, model registry |
| **Model Serving** | Real-time credit risk scoring endpoint; supervisor agent endpoint; scale-to-zero |
| **Lakeflow Jobs** | Batch credit risk scoring, quant analytics, daily pricing refresh, quarterly orchestration |
| **Genie** | Natural language to SQL over gold tables; integrated as a tool in the supervisor agent |
| **SQL Alerts** | Covenant breach detection, headroom warnings, extraction confidence routing, high-risk score notification |
| **Databricks Apps** | React + FastAPI portfolio monitor application; OAuth-secured; service principal governed by Unity Catalog |
| **Databricks Asset Bundles** | Single-command idempotent deployment of all platform resources |
| **Serverless Compute** | SQL warehouse powering all application queries; serverless pipelines and jobs |

---

## Concrete Business Outcomes

| Pain Point | Before | After (Demo Shows) |
|---|---|---|
| Quarterly KPI extraction | ~2 analyst-days per quarter, manual re-keying from PDFs | Minutes — `ai_parse_document` + `ai_extract` processes the full portfolio automatically |
| Covenant breach detection | Discovered at quarterly review meeting, weeks after data arrives | SQL Alert fires within the hour new data lands; headroom warnings fire before breach |
| Credit risk early warning | Reactive — breach discovered after the fact | ML model flags elevated deterioration probability a quarter before breach |
| Cross-system position reconciliation | Standing weekly task, no single source of truth | Silver layer cross-source joins with price variance detection and enrichment status flags |
| Legacy data warehouse access | DBA required, multi-day turnaround for historical queries | Lakehouse Federation: cross-catalog SQL joins in seconds, no migration required |
| IC meeting preparation | Hours of manual data assembly across systems | Supervisor agent synthesizes financial data + document Q&A in seconds with source citations |

---

## Sub-Industry Fit: Banking and Payments / Private Credit

While the demo is framed around a private equity credit firm, the platform architecture and use cases map directly to the broader **private credit and alternative asset management** segment within banking and financial services:

- **Covenant monitoring and early warning** is a universal pain point for any lender or credit investor managing a portfolio of private obligations
- **Document intelligence over unstructured financial reporting** applies to any institution receiving quarterly packages, offering memoranda, or credit agreements in PDF form
- **Cross-system data reconciliation** (fund accounting, OMS, market data, portfolio reporting) is the defining data challenge of any multi-system asset manager
- **Legacy data warehouse consolidation** via federation is the entry point for firms that cannot afford a big-bang migration but need unified analytics today

The demo is designed to be reusable across these adjacent personas with minimal modification — the fictional firm name and synthetic data are the only elements that need to change.