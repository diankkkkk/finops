# Business Value: Buy-Side CFO Demo Hub

## Executive Summary

The Buy-Side CFO Demo Hub is a **Databricks App** that serves as the unified front door to a three-demo suite covering the complete Office of the CFO at a buy-side firm — asset managers, alternatives, and private markets. Rather than presenting disconnected point solutions, the hub frames all three CFO use cases as a single, coherent story running on one governed Databricks Lakehouse. A prospect or customer lands on the hub, sees the full picture, and navigates directly to whichever use case is most relevant to them.

---

## The Customer Pain

Buy-side CFOs — and the fund operations, investor relations, and FP&A teams that report to them — face a structural data problem that manifests in three connected ways:

1. **Fund Operations:** NAV calculations, multi-custodian reconciliation, and performance attribution are assembled manually from fragmented data sources. Breaks are discovered late, traceability is weak, and every month-end is a fire drill.

2. **LP / Investor Reporting:** Investor letters and capital account statements are produced from a *separate* data assembly process — meaning the numbers delivered to LPs are reconciled independently from the numbers the operations team produced. This creates a reconciliation gap between what the fund calculated and what it reported, introducing compliance risk and operational overhead.

3. **FP&A:** Planning and forecasting run on spreadsheets or disconnected tools that are disconnected from live fund data. Assumptions are ungoverned, actuals arrive late, and variance analysis takes weeks rather than hours.

The deeper pain is that these three functions are **organizationally connected but technically siloed**. The same number — a fund's NAV, a position's P&L — is calculated, reported, and planned against in three separate systems, with three separate reconciliation processes. The CFO's team spends its time managing data pipelines instead of making decisions.

---

## Target Persona and Audience

The hub is designed for **executive and senior practitioner audiences** at buy-side firms in the wealth and asset management / alternatives sub-industry (`wam_altinv`):

| Persona | Primary Interest |
|---|---|
| **CFO / Head of Finance** | Platform consolidation, governance, cost of operations |
| **COO / Head of Fund Operations** | NAV accuracy, reconciliation automation, break detection |
| **Head of Investor Relations / Fund Reporting** | LP letter quality, compliance, chain of custody |
| **Head of FP&A** | Real-time actuals, governed assumptions, scenario modeling |
| **CTO / Head of Data Engineering** | Platform architecture, Unity Catalog governance, deployment model |

The hub is also designed for **Databricks SAs and field teams** as a discovery and qualification tool: open the hub with a prospect, identify which of the three use cases resonates most, and click through to the appropriate deep-dive demo.

---

## The Demo Narrative

The hub opens with a clean three-card landing page. Each card represents one CFO use case, and each card is rendered dynamically from a **governed Unity Catalog registry table** — the hub itself runs on the platform it is selling.

The talk track follows a natural arc:

> *"The Office of the CFO at a buy-side firm has three connected jobs. Fund Operations gets the numbers right. LP Reporting gets the right numbers to the right people. FP&A runs the business on those numbers. And it's literally the same governed data underneath all three — no reconciliation gap between them."*

Each card displays the Databricks products powering that use case (e.g., Unity Catalog, Delta Lake, Lakeflow, AI/BI, Genie, Model Serving, Agent Bricks, Delta Sharing), making the platform breadth visible before the customer even opens a demo. Clicking **Launch demo →** opens the corresponding live Databricks App in a new tab.

The footer surfaces a direct link to the governed Unity Catalog schema behind the hub itself — so a technical audience can inspect the registry table that drives the cards, demonstrating that the hub is not a mock-up but a live, governed application.

---

## The Three Use Cases

### 1. Fund Operations
**Persona:** Fund Operations · COO

The Fund Operations demo addresses the core operational challenge of a buy-side firm: producing a governed, traceable NAV. It demonstrates real-time NAV calculation, automated multi-custodian reconciliation with break detection, and performance attribution — all on a single governed dataset. Every number is traceable to its source. The demo showcases **Unity Catalog**, **Delta Lake**, **Lakeflow** (data pipelines), and **AI/BI**.

### 2. LP / Investor Reporting
**Persona:** Investor Relations · Fund Reporting

The LP Reporting demo addresses the compliance and operational risk of the reporting gap: LP letters generated from the *same* governed data that produced the NAV, with full chain of custody from source to delivered document. No separate reconciliation. The demo showcases **Delta Sharing**, **Unity Catalog**, **Agent Bricks** (multi-agent orchestration), and **Genie** (natural language data interaction).

### 3. FP&A & Forecasting
**Persona:** FP&A · Finance

The FP&A demo addresses the planning and forecasting gap: governed assumptions, live actuals, strategy-level unit economics, AI-driven forecasting, and scenario modeling — variance to action in minutes, not a multi-week close cycle. The demo showcases **AI/BI**, **Genie**, **Delta Lake**, and **Model Serving**.

---

## Business Value and Concrete Outcomes

| Outcome | How the Platform Delivers It |
|---|---|
| **Single source of truth across the CFO office** | All three functions read from the same governed Delta Lake tables in Unity Catalog — the NAV that operations calculated is the NAV that investor relations reports and FP&A plans against |
| **Eliminated reconciliation gap between operations and reporting** | LP letters are generated directly from the governed fund data, not from a separately assembled reporting dataset |
| **Automated break detection in reconciliation** | Lakeflow pipelines and governed data quality rules surface breaks automatically rather than requiring manual comparison |
| **Governed, auditable AI outputs** | Agent-generated LP letters and AI/BI forecasts carry full lineage back to source data via Unity Catalog |
| **Faster close and reporting cycles** | Real-time actuals and governed assumptions replace spreadsheet-based processes; variance analysis moves from weeks to minutes |
| **Platform consolidation** | One Databricks Lakehouse replaces point solutions for fund accounting data, reporting data marts, and FP&A tools — reducing vendor sprawl and total cost of ownership |
| **Demo registry as a governed asset** | The hub's card content is driven by a Unity Catalog table, not hardcoded UI — demonstrating that governance extends to the demo infrastructure itself |

---

## Databricks Products Showcased

The hub surfaces the following Databricks products across the three use cases:

| Product | Use Case(s) |
|---|---|
| **Unity Catalog** | All three — governance, lineage, and access control for the shared data foundation |
| **Delta Lake** | All three — the governed, ACID-compliant storage layer |
| **Lakeflow** | Fund Operations — automated data pipelines for NAV and reconciliation |
| **AI/BI** | Fund Operations, FP&A — dashboards and natural language analytics |
| **Genie** | LP Reporting, FP&A — conversational data interaction |
| **Agent Bricks** | LP Reporting — multi-agent orchestration for document generation |
| **Delta Sharing** | LP Reporting — governed data sharing with external parties |
| **Model Serving** | FP&A — AI-driven forecasting and scenario modeling |
| **Databricks Apps** | The hub itself — the deployment and serving layer for all four applications |
| **Databricks Asset Bundles** | Infrastructure-as-code deployment, portable across workspaces |
| **Serverless SQL Warehouse** | The hub's query layer for the governed registry |

---

## Where This Fits in the Sub-Industry

Within **wealth and asset management / alternatives** (`wam_altinv`), the hub addresses the full financial operations stack of a buy-side firm — from fund-level accounting through investor-facing reporting through enterprise financial planning. This is a differentiated positioning relative to point-solution vendors (fund accounting systems, reporting platforms, FP&A tools) because it demonstrates that a single governed platform can serve all three functions with a shared data foundation.

The hub is particularly relevant for:
- **Alternative asset managers** (private equity, private credit, hedge funds, real assets) where LP reporting obligations are complex and NAV calculation is non-trivial
- **Multi-strategy or multi-fund managers** where reconciliation across custodians and fund structures is a significant operational burden
- **Firms evaluating platform consolidation** — replacing a patchwork of fund accounting, reporting, and planning tools with a unified Lakehouse

---

## Technical Architecture Summary

The hub is a **Databricks App** (FastAPI backend + React/Vite/Tailwind frontend) deployed via a **Databricks Asset Bundle**. It is portable across workspaces — no workspace URL or credential is hardcoded; all configuration is injected at deploy time via bundle variables and the Databricks Apps runtime environment.

The hub's only persistent data is a **Unity Catalog registry table** that stores the demo suite metadata (title, tagline, live app URL, status, and product tags for each demo). This table is the single source of truth for the landing page cards — adding or retiring a demo requires only a row change, not a code change. The backend reads this table via a **Serverless SQL Warehouse** with a short TTL cache for navigation performance.

The three member demos are independent Databricks Apps with their own repositories and lifecycles. The hub links to them; it does not embed or merge them. This design keeps each demo independently deployable while presenting a unified front door to the suite.

Setup and teardown are fully automated via idempotent scripts: a single command provisions the Unity Catalog schema, populates the registry table, builds the frontend, and deploys the app bundle. Teardown leaves no orphaned resources.

---

## Enablement Assets

The repository includes the following enablement materials for SAs running this demo:

| Asset | Description |
|---|---|
| **Pitch deck** (Markdown source) | Slide-by-slide narrative covering the CFO pain, the three use cases, the through-line, and the call to action — ready to export to slides |
| **Demo script** | ~2-minute front-door talk track for the hub, with hand-off guidance to each member demo's own script |
| **Setup / teardown scripts** | One-command idempotent deploy and clean teardown; safe to re-run |
| **Demo video** | Link to be added per the enablement README |