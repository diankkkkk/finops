# Business Value: Front-Middle-Back Office Collaboration (Insurance)

## The Problem: Four Teams, Four Systems, One Broken Process

Life and annuity insurers managing general-account assets against long-dated policy liabilities face a structural collaboration problem. Four teams — Actuarial (ALM), Portfolio Management, Investment Operations, and Finance — each own a critical piece of the same decision, but each works in a different tool:

- The **actuary** detects an asset/liability duration mismatch in one system.
- The **portfolio manager** receives a rebalance request by email and researches market outlook manually in another.
- **Operations** reconciles the Investment Book of Record (IBOR) against the Accounting Book of Record (ABOR) daily, logging root causes in yet another tool.
- **Finance** approves adjustments it cannot trace back to the original break.

Every hand-off creates a copy of the data, introduces delay, and — critically — each team works from its own definition of "duration," "exposure," or "break." The result is slow cycle times, reconciliation backlogs, and governance gaps that regulators and auditors increasingly scrutinize.

---

## The Demo: One Business Request, Four Personas, One Platform

This demo follows a single asset/liability duration mismatch from detection to an approved, reconciled portfolio change — entirely within Databricks — in approximately 12 minutes. It is designed for an audience of insurance CFOs, Chief Actuaries, and investment-operations leaders, along with their architects.

| Step | Persona | What They Do | Databricks Capability |
|---|---|---|---|
| 1 | **Actuary** | Asks in natural language whether liability durations match asset durations; receives a grounded answer flagging the mismatch; triggers a rebalance request | Databricks One (Agent Bricks chat), Genie, Lakeflow Designer |
| 2 | **Portfolio Manager** | Opens the pending request for a client (illustrative example: a pension fund with a 6% expected return target), asks an AI companion how to adjust expected return if target duration increases, and submits the mandate change | Databricks Apps (Flask), Mosaic AI Agent Framework, MCP (external web search via Unity Catalog connection), Model Serving |
| 3 | **Operations** | Works the day's in-flight IBOR/ABOR breaks, uses Ask Genie to investigate, records a root cause, and sends the break for approval | Databricks Apps on Lakebase (Postgres), Genie |
| 4 | **Finance** | Reviews breaks pending approval, approves them, and reviews trends in Reconciliation Insights | Databricks Apps on Lakebase, AI/BI Dashboards |

---

## Databricks Products Demonstrated

### Unity Catalog — Governed, Role-Scoped Data
All four personas read from the same tables in a single Unity Catalog schema: asset holdings, portfolio mandates, positions, transactions, liability inforce, liability cashflows, and reconciliation breaks. Unity Catalog enforces role-scoped access automatically:

- The actuary sees positions but not private holding details in asset holdings, and only insurance portfolios in the portfolios table.
- Operations sees positions and transactions but not private holdings.
- Finance sees the full reconciliation picture.

A shared **Data and Business Ontology** — terms like "duration," "exposure," "IBOR," and "ABOR" — is surfaced in the Role Assignment app and editable by any team, so every downstream AI answer and dashboard uses the same definitions.

### Databricks Apps — Business-Native UIs on Governed Data
Three Flask applications are deployed as Databricks Apps, each scoped to a persona:

- **Role Assignment App**: persona switcher that assigns users to Unity Catalog groups, surfaces role-scoped data access, the shared business ontology, and deep links to that persona's dashboards, Genie spaces, and sibling apps.
- **Portfolio Requests App**: the portfolio manager's portal — client mandate details, current positions and YTD return queried on behalf of the logged-in user via a SQL warehouse, pending requests from the actuary, and an AI companion panel backed by the agent endpoint.
- **Reconciliation App**: the operations and finance view of daily IBOR/ABOR breaks, with inline investigation and approval workflows writing directly to Lakebase, plus a Reconciliation Insights tab with break-status trends and root-cause distribution charts.

### Mosaic AI Agent Framework + MCP — AI with Live Market Context
The portfolio manager's AI companion is a `ResponsesAgent` built with the Mosaic AI Agent Framework. It is logged to MLflow, registered to Unity Catalog, and deployed via `agents.deploy()` on Model Serving. The agent calls an external web search tool (Tavily) through a Unity Catalog HTTP connection flagged as an MCP connection, so the portfolio manager receives mandate recommendations grounded in current market outlook from named sources — replacing hours of manual research — under centralized governance. All agent runs are traced in MLflow.

### Genie — Natural-Language Analytics for Every Persona
- The **actuary** asks "Do the durations of insurance liabilities match the durations of assets?" against liability inforce and cashflow tables (11,429 seriatim policies with 360-month cash-flow projections) and asset holdings. No export, no custom analysis request.
- **Operations** clicks Ask Genie directly from the break investigation dialog to run complex analysis in natural language without leaving the workflow.
- **Finance** explores reconciliation trends in the Insights tab, with an Ask Genie button linking to the investment data Genie space.

### Lakebase — Operational Latency for Reconciliation Workflows
The Reconciliation app reads and writes break status and root causes to a managed Postgres instance (Lakebase). This gives operations and finance sub-second write latency for workflow state — root cause recorded, status changed to `PendingApproval`, approval written as `Resolved` — while the same records remain queryable from Unity Catalog Delta tables for analytics and AI. There is no batch hand-off between the operational workflow and the analytical layer.

The demo runs against a realistic reconciliation volume: 400 breaks per day across 13 portfolios and 81 securities, spanning multiple months. On the latest valuation date, 350 breaks are in flight: 294 `Open`, 37 `PendingApproval`, 19 `Investigating`.

### Lakeflow Designer — Governed Data Engineering for Actuaries
The actuary's persona card links to a Lakeflow Designer pipeline for liability data aggregation. When actuaries need to enrich centrally managed data, they do so visually with drag-and-drop, governed the same way as all other data assets.

### AI/BI Dashboards — Operational and Analytical Reporting
Pre-built dashboards for the Operations and Investment Office personas are linked from the Role Assignment app. The Reconciliation Insights tab renders break-status-by-date bar charts and root-cause doughnut charts per field name directly in the app using Chart.js over Lakebase data.

### Databricks Asset Bundles — Repeatable, Infrastructure-as-Code Deployment
The entire demo — three apps, a setup job, a teardown job, and an MLflow experiment — is defined in a single Asset Bundle (`databricks.yml` + `resources/`). A single shell script builds the demo from zero: deploys the bundle, runs the setup job (which creates the Unity Catalog schema, generates all synthetic data with a fixed seed, loads Lakebase, and deploys the agent endpoint), and starts all three apps. Teardown is equally one command. Per-target variables (catalog, schema, warehouse, Lakebase instance, agent endpoint name) are injected at deploy time, making the demo safe to run in parallel across multiple targets.

---

## Concrete, Measurable Outcomes

| Outcome | What the Demo Shows |
|---|---|
| **Zero data copies** | Every persona reads the same Unity Catalog tables, scoped by role. No exports, no spreadsheets passed between teams. |
| **End-to-end in ~12 minutes** | Mismatch detected → mandate change submitted → breaks root-caused → adjustments approved, in one session ([reference recording](https://drive.google.com/file/d/1_SekDXjCSJo8XpTVivCVGrkufpsZ1TxE/view)). |
| **Realistic reconciliation volume** | 400 breaks/day, 13 portfolios, 81 securities; 350 in-flight on the latest date. |
| **Instant hand-off** | Each root cause and status change is written to Lakebase as it happens; Finance sees it immediately with no batch delay. |
| **Governed AI** | The portfolio agent's web search runs through a Unity Catalog MCP connection; all calls are traced in MLflow; the model is registered in Unity Catalog. |
| **Shared vocabulary** | A business ontology editable by any team is surfaced in the Role Assignment app and used by every AI answer and dashboard. |

---

## POC Metrics to Propose

A customer proof-of-concept should instrument:

- **Cycle time** from the ALM finding to an implemented mandate change
- **Breaks resolved per analyst per day**
- **Percentage of breaks closed with a categorized root cause**
- **Days to close** (average age of resolved breaks)

---

## Where This Fits in the Insurance Sub-Industry

This demo addresses the **general account investment management** function of life and annuity insurers — the segment responsible for matching long-duration liabilities (annuity reserves, whole-life reserves) with fixed-income and multi-asset portfolios. It is directly relevant to:

- **Chief Actuaries and ALM teams** seeking faster feedback loops between liability modeling and portfolio construction.
- **CIOs and portfolio managers** at insurers who need AI-assisted mandate management without leaving a governed environment.
- **Investment operations and finance leaders** under pressure to reduce reconciliation cycle times and strengthen controls for regulatory reporting (NAIC, Solvency II, IFRS 17).
- **Enterprise architects** evaluating whether a single lakehouse platform can replace the patchwork of ALM systems, OMS/PMS tools, IBOR/ABOR reconciliation platforms, and reporting databases that currently define the insurer's investment technology stack.

The demo is also directly reusable for **pension funds**, **sovereign wealth funds**, and **asset managers** with similar front-middle-back collaboration pain — the personas, data model, and Databricks capabilities transfer with minimal adaptation.

---

## Supporting Assets

| Asset | Link |
|---|---|
| Demo script | Available in the repository under the enablement directory |
| Demo recording (12 min) | [Google Drive](https://drive.google.com/file/d/1_SekDXjCSJo8XpTVivCVGrkufpsZ1TxE/view) |
| Pitch deck | [Insurance Reference Architectures](https://docs.google.com/presentation/d/1nv5Rrrcpc-qoSl8vEk_6JvpXt9uaHkNx) (demo setup on slide 7) |
| Demo script (Google Doc) | [Front Office – Back Office Insurance Demo Script](https://docs.google.com/document/d/1nagkYusbwkYDUqwEn72q90VpUBbQcOZBKDNM3LqSUrU/edit?tab=t.0) |
| Blog | [How FSIs eliminate silos between clients, operations, and finance](https://www.databricks.com/blog/how-fsis-eliminate-silos-between-clients-operations-and-finance) |

**Demo owner:** Shirly Wang (shirly.wang@databricks.com) · **Demo script:** Anindita Mahapatra