# Front-Middle-Back Office Collaboration — Demo Script

## Overview

**Demo:** Front-Middle-Back Office Collaboration (Insurance)
**Runtime:** ~12 minutes (reference recording available)
**Audience:** Insurance CFO, Chief Actuary, investment-operations leaders, and their architects
**Core narrative:** One asset/liability duration mismatch, followed from detection to an approved, reconciled portfolio change — four personas, one governed Databricks platform, zero data copies

---

## Before You Present

- Deploy the full demo environment using the provided setup script. Open all three app URLs at least once so they are warm.
- Open the Portfolio Requests app before presenting. The app sends a background warm-up ping to the AI agent endpoint (once per browser session) so it scales from zero. Agent responses can still be slow — have a prior chat response ready as a fallback.
- Pre-load a Databricks One chat session that has already answered the duration mismatch question, in case the live response is slow.
- Have the reference architecture slide open (the Insurance Reference Architectures deck, slide 7).

---

## Step 0 — Set the Stage (1 min)

**Show:** Reference architecture slide.

> "What you're about to see is one business problem — an asset/liability duration mismatch — flowing through four teams on a single governed platform. The actuary, the portfolio manager, operations, and finance each see only what their role permits, but they all work from the same data, the same definitions, and the same source of truth. Unity Catalog centralizes governance, permissions, and auditing, so we get self-service without creating copies of data or losing control."

**Value to emphasize:** Unified governance across all four personas. No spreadsheet hand-offs. No siloed tools.

---

## Step 1 — Actuary: Detect the Mismatch and Trigger Action (3 min)

### 1a — Role Assignment App

**Show:** Open the **Role Assignment app** and select the **Actuarial** business team.

> "This is the entry point for any persona. When I select my team, the platform automatically scopes my data access and surfaces the tools relevant to my role."

Scroll to the **Data Access** section.

> "As an actuary, I can read positions and portfolio data, but I cannot see private holding details in the security master. I have read and write access to liability tables. I can also request access to additional data and contribute to the shared business ontology — the definitions that every team downstream will use. Notice the term 'Duration' here: it's defined consistently for everyone, so when the actuary flags a duration mismatch, the portfolio manager and finance team are working from the same concept."

**Value to emphasize:** Role-scoped access enforced by Unity Catalog. Shared business vocabulary prevents definitional drift across teams.

### 1b — Databricks One Chat (ALM Q&A Agent)

**Show:** Click the **Asset Liabilities Management Q&A** link (Databricks One chat, powered by an Agent Bricks agent).

Ask: *"Do the durations of insurance liabilities match the durations of assets?"*

> "The actuary asks a domain question in plain language. The answer is grounded in governed Unity Catalog tables — liability inforce data covering over 11,000 policies with 360-month cash-flow projections, cross-referenced against asset holdings and positions. There's no export, no waiting on a custom analysis, and no risk of the actuary working from a stale copy."

Point out the duration mismatch in the response.

> "The model flags the gap. Now the actuary can trigger a rebalance request — tied to the same definitions everyone downstream will use."

**Value to emphasize:** Natural-language analytics grounded in governed data. Genie and AI/BI capabilities surface insights without requiring SQL expertise.

### 1c — Optional: Lakeflow Designer Pipeline

**Show:** Click the **Liability Data Aggregation Pipeline** link (Lakeflow Designer).

> "When actuaries need to enrich centrally managed data — aggregating seriatim policy records into portfolio-level liability metrics — they do it visually with drag-and-drop, governed the same way as everything else. No shadow pipelines, no untracked transformations."

**Value to emphasize:** Lakeflow Designer brings data engineering into the governed platform for business users.

---

## Step 2 — Portfolio Manager: Decide and Act with AI (3 min)

### 2a — Role Assignment App

**Show:** Switch the business team to **Portfolio Relationship / Management**. Note the updated data access and asset links.

> "The portfolio manager sees the same investment data tables, but not the liability tables — that's the actuary's domain. The app surfaces the Portfolio Requests portal and the Investment Data Genie Space."

### 2b — Portfolio Requests App

**Show:** Open the **Portfolio Requests Portal** (Databricks App).

**Step 1 — Select Client:** Choose a pension fund client (e.g., *Alpha Pension Fund*, illustrative example) and click **Load Client Information**.

> "This is a Databricks App — a clean business UI built on Flask, running on Databricks Apps infrastructure. The data access runs as *this user* against a SQL warehouse, so Unity Catalog row- and column-level permissions apply automatically. The portfolio manager sees the current mandate: allowed assets, expected return target, sector exposure limits, and live position data and YTD return pulled from the positions table."

**Step 2 — Select Pending Request:** Open the actuary's duration rebalance request from the pending request list.

> "The request the actuary triggered is already here, waiting. No email, no ticket in a separate system."

### 2c — AI Companion (Agent with MCP Web Search)

**Show:** Click **AI Companion** to open the side panel.

Ask: *"How should I adjust expected return if I were to increase target duration by 0.5 years?"*

> "The AI companion is a Databricks-hosted agent that calls an external MCP server — in this case a web search tool — to pull live market outlook. The answer cites current research from named sources, with publication dates, under centralized governance. That replaces hours of hunting across research portals and manually reconciling views."

> "Notice the tool call indicator — the agent is transparently showing you it performed a web search before answering. The MCP connection is managed through a Unity Catalog HTTP connection, so the API key never leaves the platform and every call is auditable."

**Value to emphasize:** Mosaic AI Agent Framework + MCP integration brings real-time external context into a governed workflow. Model Serving hosts the agent; Foundation Model APIs power the reasoning.

### 2d — Submit the Mandate Change

**Show:** Apply the recommended change (e.g., expected return 6% → 6.5%, illustrative) and click **Submit**.

> "The decision is captured. The change goes through a controlled, repeatable workflow. Operations and finance will see this immediately — no batch hand-off, no email."

---

## Step 3 — Operations: Reconcile IBOR vs ABOR (2.5 min)

### 3a — Role Assignment App

**Show:** Switch to **Operations / Valuation** and open **Daily Reconciliation** (operations view).

### 3b — Reconciliation App — Operations View

**Show:** Set the **Valuation Date** filter to the latest date (e.g., 2025-09-01, illustrative).

> "Every day there are 400 IBOR/ABOR differences to triage across 13 portfolios and 81 securities — quantity mismatches, price differences, daily P&L breaks. The operations view shows only Open and Pending Approval breaks. Today there are 294 Open and 37 waiting on approval."

> "This app reads from and writes to Lakebase — Databricks' managed Postgres layer. That means the app can write status updates with low latency, while staying connected to the lakehouse for analytics and AI. Operations doesn't need a separate reconciliation system."

### 3c — Investigate a Break

**Show:** Click **Investigate Break** on an Open row. The investigation modal opens showing Break ID, Portfolio, Asset, and Valuation Date.

Click **Ask Genie** inside the modal.

> "The analyst can run complex analysis in natural language without leaving the workflow. Genie queries the investment data tables — positions, transactions, asset holdings — to help identify the root cause."

**Show:** Return to the modal. Select a root cause from the dropdown (e.g., *Corporate action not reflected* or *Trade booked late*) and click **Submit**.

> "The break status moves from Open to Pending Approval. That update is written to Lakebase immediately — finance sees it the moment it happens. No batch file, no overnight process."

**Value to emphasize:** Lakebase enables operational, low-latency writes while keeping data connected to the lakehouse. Genie brings AI-assisted investigation into the workflow.

---

## Step 4 — Finance: Approve and Monitor (2 min)

### 4a — Role Assignment App

**Show:** Switch to **Investment Office / Finance** and open **Daily Reconciliation** (finance view).

### 4b — Reconciliation App — Finance View

> "Finance sees a different slice of the same data — Pending Approval and Resolved breaks. The mode switcher in the app header controls this. Same app, same Lakebase backend, role-appropriate view."

**Show:** Find the break Operations just root-caused (status: Pending Approval). Click **Approve**.

> "Finance doesn't redo the investigation. They review the root cause Operations recorded, confirm it, and approve. Separation of duties is enforced in the workflow. The break moves to Resolved, and that change is written to Lakebase instantly."

**Value to emphasize:** Controlled approval workflow with clear separation of duties. Every approval is traceable to the governed data.

### 4c — Reconciliation Insights

**Show:** Click the **Insights** tab.

> "The same records that drive the operational workflow also power the analytics view — no separate reporting extract. Finance can see break status trends over time, root cause distribution by field type, and resolution rates. This is AI/BI built on the same Lakebase data."

> "If finance wants to go deeper — ask why a particular root cause is spiking, or which portfolios have the most persistent breaks — they click Ask Genie and get an answer grounded in the same governed tables."

**Value to emphasize:** Transactional and analytical work share one platform. AI/BI and Genie provide self-service analytics without creating separate reporting pipelines.

---

## Step 5 — Close (30 sec)

> "We followed one business problem through four personas on one platform. The actuary found the mismatch in natural language, grounded in governed liability and investment data. The portfolio manager acted in a Databricks App with AI and live market context from an MCP-connected agent. Operations reconciled on Lakebase with Genie-assisted investigation. Finance approved with clear controls and monitored trends in AI/BI."

> "The result: fewer hand-offs, faster time from insight to action, and stronger governance — because Databricks unifies governed data, AI, and operational apps instead of stitching together tools and copies of data."

**Suggested next step for a POC:**
- Cycle time from ALM finding to implemented mandate change
- Breaks resolved per analyst per day
- Percentage of breaks closed with a categorized root cause
- Days to close

---

## Databricks Products Demonstrated

| Step | Persona | Databricks Product |
|---|---|---|
| Role scoping & ontology | All | Unity Catalog (row/column security, data lineage, business glossary) |
| ALM Q&A | Actuary | Databricks One / Agent Bricks, Genie, Foundation Model APIs |
| Liability pipeline | Actuary | Lakeflow Designer |
| Portfolio portal | Portfolio Manager | Databricks Apps (Flask, on-behalf-of-user SQL), SQL Warehouse |
| AI companion | Portfolio Manager | Mosaic AI Agent Framework, Model Serving, MCP (external web search via UC connection) |
| Break reconciliation | Operations | Databricks Apps, Lakebase (managed Postgres), Genie |
| Approval & insights | Finance | Databricks Apps, Lakebase, AI/BI Dashboards, Genie |
| Data generation & setup | Platform | Serverless Jobs, Databricks Asset Bundles, MLflow |

---

## Reset Between Runs

Re-run the setup job from the bundle. It regenerates all Unity Catalog tables and reloads Lakebase, wiping any approvals and root causes recorded during the demo.