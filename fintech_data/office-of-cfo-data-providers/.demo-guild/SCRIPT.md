# Office of the CFO — Data Provider Edition: Demo Script

## Demo Overview

**Persona:** CFO of a financial data and analytics company — a firm whose revenue is data licensing, whose cost of goods is content acquisition, and whose "balance sheet" is a product catalog and entitlement graph.

**Core message:** Databricks is the single governed platform that connects every financial signal — from API gateway telemetry to vendor invoices to headcount — into one live, auditable view of the business. No spreadsheets, no stale exports, no dead buttons.

**Runtime:** ~5 minutes (expandable to 8–10 with Genie and the approval workflow)

---

## Pre-Demo Setup

- App is running and accessible in the browser
- You are logged in as the CFO persona (visible in the sidebar)
- All scenes load live data — no mock JSON, no slides with made-up numbers

---

## Talk Track

### Opening (30 seconds) — Welcome Screen

**Show:** The welcome / home screen with the navigation sidebar and the interactive data lineage diagram.

> "Before we look at any numbers, I want to show you something that almost never exists in a finance org: a single diagram that traces every dollar on screen back to its source system — live, in the same tool where the CFO makes decisions."

Point to the lineage diagram. Zoom in on the left side (sources) and trace a path to the right (consumers).

> "On the left: Salesforce contracts, NetSuite GL, ServiceNow tickets, Workday headcount, and three cloud billing feeds — AWS, Azure, GCP. On the right: the app you're looking at right now, three Genie spaces for natural-language questions, and an AI/BI dashboard. Everything in between is a governed Delta pipeline running on Databricks. The CFO doesn't have to trust a number — she can click through to its lineage."

**Value:** Unity Catalog governance + Lakeflow Connect + DLT lineage — not a diagram someone drew in PowerPoint, but the actual data graph.

---

### Scene 1 — FP&A: The CFO Morning View (60 seconds)

**Show:** Navigate to the FP&A scene. Point to the KPI cards at the top, then the stacked opex trend chart, then the plan-variance bar chart.

> "This is what the CFO sees when she opens her laptop. Revenue trailing twelve months, total operating expense, operating income, and — critically — plan variance. Right now she's [X]% over budget on [function]. That's not a month-end surprise; it's live."

Point to the functional P&L table.

> "Every row here is a cost function: content acquisition, cloud infrastructure, R&D, support, sales, G&A. The content and cloud lines come directly from vendor invoices and cloud billing feeds. The headcount line comes from Workday. Sales and G&A come from the GL. One governed source for all of it — no reconciliation meeting required."

**Value:** FP&A as a live management tool, not a month-end close artifact. Databricks consolidates finance and infrastructure spend into one view before the books close.

---

### Scene 2 — Product P&L Command Center (75 seconds)

**Show:** Navigate to the Product P&L scene. Point to the TCO waterfall chart, then the cloud provider mix donut, then click on a product bar in the revenue chart to open the TCO drill-down modal.

> "Now we go one level deeper. This is the question every data-provider CFO actually wants answered: which products make money, and what does it cost to run each one?"

Point to the waterfall.

> "Revenue minus content cost, minus cloud — that's gross margin. Minus fully-loaded Workday headcount — that's operating margin. For a data company, content is the biggest cost lever. You can see it here."

Click a product bar to open the drill-down modal.

> "Click any product and you get the full cost stack: content vendors by name, cloud broken out by AWS, Azure, and GCP, and allocated engineering headcount by cost center. This is the TCO view that used to take a finance analyst two weeks to build in Excel. It's a click."

Point to the ML anomaly table at the bottom.

> "And at the bottom — clients flagged by a machine learning model as anomalous. Not just 'they're over their entitlement.' The model scores both over-users, who represent revenue leakage, and under-users, who represent churn risk. Both are explicit pain points for a data-provider CFO."

**Value:** Product economics at the click level. MLflow-registered models surfaced directly in the finance workflow. Unity Catalog governs the gold tables the model reads and writes.

---

### Scene 3 — Usage Monitoring & Revenue Leakage (60 seconds)

**Show:** Navigate to the Usage & Leakage scene. Point to the KPI cards (leakage dollar amount, clients in overage), then the utilization distribution chart, then the top leakers table.

> "Revenue leakage is a structural problem for data providers. A client uses more than they're entitled to — you don't bill them — that's money left on the table. A client uses almost nothing — you don't notice — that's a churn risk you find out about at renewal."

Point to the leakage figure.

> "Right now there's [X] in unbilled overage across the portfolio. That's not estimated — it's the difference between what the API gateway logged and what the contracts say they're entitled to, computed continuously in a Delta pipeline."

Point to the ML score column in the table.

> "Every row has an anomaly score from a model trained on this data. The score tells the account manager which clients need attention today, not at the next QBR."

**Value:** Continuous revenue assurance — not a quarterly audit. Lakeflow Connect brings in the entitlement data from Salesforce; the API gateway feed provides the usage signal; DLT joins them; MLflow scores the result.

---

### Scene 4 — Vendor Cost Intelligence & Margin Modeling (45 seconds)

**Show:** Navigate to the Vendor Cost scene. Point to the vendor trend chart, then use the what-if scenario tool — select a vendor, move the re-pricing slider to +18%, click "Recompute margin."

> "Content vendors are the biggest cost lever for a data provider. When a major exchange feed raises prices, the CFO needs to know immediately which product families are exposed and by how much."

Move the slider and click recompute.

> "I just modeled an 18% price increase from [vendor name — illustrative example]. The table recomputes margin by product family in real time — no spreadsheet, no offline model. The CFO can walk into a vendor negotiation with this on her screen."

Point to the forecast chart.

> "And below that — a six-month cost forecast per vendor, from a time-series model registered in MLflow. The model uses lag features and seasonality so it propagates known price shocks forward."

**Value:** Scenario modeling as a first-class finance capability, not a one-off analysis. The what-if query runs live against the gold layer through a SQL warehouse.

---

### Scene 5 — Client Profitability & Pricing Approval (75 seconds)

**Show:** Navigate to the Client Profitability scene. Point to the churn risk distribution chart and the propensity table. Then navigate to the Approvals scene.

> "The last question: which clients actually make money, and which ones are about to leave?"

Point to the propensity table.

> "Every client has a fully-loaded net margin — revenue minus content, cloud, support, and sales cost — and a churn probability from a gradient boosting model trained on contract history, utilization patterns, and account health. The model run ID is in the tooltip so the CFO can audit exactly which model version produced this score."

Navigate to the Approvals scene.

> "Now here's where it gets interesting. The model doesn't just score — it generates a recommended action: right-size the contract, push activation, issue an overage credit, or accept the churn. Those recommendations land here as pending approvals."

Point to a pending approval card — specifically the anchor case (a Tier 1 asset manager with near-zero ESGView utilization and high churn probability — illustrative example).

> "This client has a $2.1M contract, zero utilization over 24 months, and an 88% churn probability. The recommended action is to right-size to $500K to defend the relationship. The CFO approves or denies with one click. That decision is written to a Lakebase Postgres database — transactional, sub-second, with a full audit trail."

Click Approve on the card.

> "Approved. That decision is now in the audit log, timestamped, with the persona who made it. And because Lakebase federates back to Unity Catalog, the realized revenue delta flows back into the gold layer at the next pipeline run."

**Value:** The full loop — governed data → ML model → human decision → transactional write-back → audit trail. Lakebase provides the transactional layer without leaving the Databricks platform.

---

### Scene 6 — Genie: Natural Language (45 seconds, optional)

**Show:** Navigate to the Conversation / Genie scene. Select the Renewal Strategy space. Type or click a suggested question such as: *"Which 10 clients have the highest churn probability and what is their TTM revenue at risk?"*

> "Everything we've seen so far is a structured view. But the CFO's real questions don't fit a dashboard. She wants to ask: 'Show me Tier 1 asset managers in APAC who are under-utilizing ESGView and are up for renewal in the next 90 days.' That's a Genie question."

Wait for the response to render.

> "Genie returns the answer, the SQL it generated, and the data it ran against — all from the same governed gold tables. The CFO isn't going to a separate AI tool. She's asking questions of the same data that powers every number on every screen she just saw."

**Value:** Genie as the natural-language interface to governed data — not a separate product, not a different data source. Three spaces, each scoped to a specific finance domain, each backed by curated metric views in Unity Catalog.

---

### Closing (30 seconds)

> "What you've seen is one platform doing five things that usually require five different tools: a governed data pipeline, a product economics store, ML models in production, a transactional approval workflow, and natural-language analytics. The CFO doesn't switch contexts. The data doesn't leave the platform. And every number on screen has a lineage path back to the source system it came from."

> "The demo is fully deployable — Databricks Asset Bundle, one command. And because the bronze layer mirrors real Lakeflow Connect sources — Salesforce, NetSuite, ServiceNow, Workday — a customer can point it at their own data by editing a single conform step. The rest of the pipeline is unchanged."

---

## Persona Switcher (Optional, 2 minutes)

If the audience includes a compliance or RevOps angle, use the persona switcher in the sidebar to demonstrate data access controls.

- **Switch to Controller persona:** Client names are masked in the revenue assurance and client profitability views. Churn predictions are hidden (separation of duties). The navigation scope narrows to FP&A, Product P&L, and Vendor Cost.
- **Switch to RevOps persona:** Row-level filtering restricts the client view to specific segments (Banks, Asset Managers, Hedge Funds). The Genie space defaults to Usage & Leakage.

> "In production, these access policies would be enforced by Unity Catalog row filters and column masks bound to the user's identity via OAuth. In the demo, we simulate them with a persona cookie so you can see the effect without needing three separate logins."

**Value:** Unity Catalog's governance model — the same data, different views, enforced at the platform layer, not in application code.

---

## Key Databricks Products Referenced

| Scene | Product |
|---|---|
| Data ingestion (SaaS sources) | Lakeflow Connect (Salesforce, NetSuite, ServiceNow, Workday HCM) |
| Data ingestion (cloud billing) | Auto Loader (`cloudFiles`) |
| Pipeline orchestration | Delta Live Tables (DLT) |
| Data governance & lineage | Unity Catalog |
| ML model training & registry | MLflow + UC Model Registry |
| Transactional workflow | Lakebase (Postgres-compatible) |
| Natural language analytics | Genie (AI/BI) |
| Visualization | AI/BI Lakeview Dashboard |
| Application hosting | Databricks Apps (Flask) |
| SQL serving | Serverless SQL Warehouse |
| Deployment | Databricks Asset Bundles (DAB) |