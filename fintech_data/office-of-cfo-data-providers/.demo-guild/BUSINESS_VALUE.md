# Business Value: Office of the CFO — Data Provider Edition

## The Customer Pain

Financial data and analytics companies — firms whose core business is licensing proprietary data products to banks, insurers, asset managers, hedge funds, and corporates — face a CFO problem that is structurally different from most software businesses. Revenue is a licensing book, not a SaaS subscription stack. Cost of goods is content acquisition from exchanges, ESG providers, and alternative data vendors, not cloud compute alone. The "balance sheet" that matters most is the product catalog and the entitlement graph: who is licensed for what, at what price, and whether they are actually using it.

In practice, the Office of the CFO at a data provider is flying partially blind:

- **Product economics are invisible.** Revenue is tracked in the GL (NetSuite), contracts in CRM (Salesforce CPQ), content vendor spend in AP (NetSuite VendorBill), cloud infrastructure cost across three providers (AWS, Azure, GCP), and headcount cost in HR (Workday HCM). No single system joins these into a per-product P&L. The CFO cannot answer "what is the fully-loaded operating margin on our ESG product line?" without a multi-week finance exercise.
- **Revenue leakage goes undetected until renewal.** Clients who consume API calls beyond their contracted entitlement are often not billed for the overage — the gap between observed usage and the entitlement cap is invisible until a manual reconciliation at renewal time, by which point the commercial window has closed. Industry estimates for data-provider revenue leakage from untracked usage run 3–8% of addressable revenue.
- **Content vendor re-pricing is a margin shock with no early warning.** When a major exchange feed or ESG data provider raises prices mid-contract, the CFO has no tool to immediately model the margin impact by product family. The analysis is done in spreadsheets, after the fact.
- **Client profitability is unknown.** Fully-loaded margin per client — after content cost, cloud cost, support cost, and allocated personnel — is not computed anywhere. The renewal team negotiates on ACV without knowing whether a client is profitable.
- **Pricing approvals live in email.** When the account management team recommends a right-size, an overage credit, or a churn-acceptance decision, the CFO's sign-off travels through email threads and slides. There is no audit trail, no revenue-impact quantification at the point of decision, and no connection back to the financial forecast.

## Target Persona and Audience

**Primary:** The CFO of a financial data and analytics company — a firm that licenses proprietary ratings, credit risk models, ESG scores, entity data, or macroeconomic feeds to institutional clients. The archetype is a mid-to-large data provider with a multi-product catalog, a mix of Tier 1 and Tier 2/3 clients across banking, insurance, asset management, and hedge fund segments, and content acquisition as the dominant cost line.

**Secondary personas demonstrated in the app:**
- **VP Revenue Operations** — focused on usage monitoring, leakage detection, and client-level renewal risk; sees a territory-scoped view (row-level security applied by segment).
- **Group Controller** — focused on FP&A, plan-vs-actual variance, and vendor cost; client names and churn predictions are masked (column-level security, separation of duties).

**Broader applicability:** The demo is architected to generalize. The bronze layer mirrors the real source systems (Salesforce, NetSuite, ServiceNow, Workday HCM, cloud billing exports) that any data-provider CFO org would use. A customer can re-point the pipeline at their own data by editing only the conform step — the silver, gold, serving, and application layers require no changes.

## The Demo Narrative

The demo follows a single day in the life of the CFO of a fictional financial data company (the "Beacon Data Group" archetype). Every number on screen is read live from Unity Catalog or Lakebase — there are no mock JSON payloads or hardcoded values.

**Scene 0 — FP&A Morning View.** The CFO opens the app and sees the company's operating expense by function against the approved plan, the current forecast, and the revenue line — all in one view. Content acquisition, cloud infrastructure, R&D, customer support, sales, and G&A are consolidated from their source systems (NetSuite GL, Workday HCM, cloud billing) into a single governed gold table. The CFO can see, before month-end close, whether the company is tracking above or below budget and which function is driving the variance.

**Scene 1 — Product P&L Command Center.** The CFO drills into product economics. Each product in the catalog shows trailing-12-month revenue, content cost, cloud cost (broken out by AWS, Azure, and GCP), personnel cost, gross margin, and fully-loaded operating margin. A TCO waterfall chart shows the cost stack from revenue down to operating income. Clicking any product opens a drill-down modal with the exact cost components — which exchange feeds, which cloud service categories, which Workday cost centers — that make up that product's total cost of ownership. An ML-flagged anomaly table (powered by an Isolation Forest model registered in the Unity Catalog Model Registry) surfaces the clients whose usage patterns are most anomalous this month.

**Scene 2 — Usage Monitoring and Revenue Leakage Detection.** The app joins the API gateway telemetry against the entitlement graph (from Salesforce contracts) to compute utilization per client per product per month. Clients above 100% utilization are in overage — revenue that was consumed but not billed. The ML model scores each observation; the top leakers are surfaced with their overage call count, estimated leakage revenue, and renewal status. A maker-checker workflow (described in Scene 5) allows the CFO to approve overage credits or right-size actions directly from the app.

**Scene 3 — Content Vendor Cost Intelligence and Margin Modeling.** The CFO sees vendor spend by provider over 24 months, with a time-series forecast (a gradient-boosted model with lag and seasonality features, registered in MLflow) for the next six months. A live what-if scenario tool lets the CFO select any vendor, move a slider to a proposed price change (e.g., +18%), and immediately see the recomputed margin by product family — no spreadsheet, no waiting for finance to run the model.

**Scene 4 — Client Profitability and Renewal Strategy.** Fully-loaded net margin per client is computed in the gold layer (revenue minus content, cloud, support, and sales cost). A churn propensity model (a gradient-boosted classifier trained on contract renewal history, usage patterns, and client attributes, registered in the Unity Catalog Model Registry) scores every client. The top 25 highest-risk clients are surfaced with their TTM revenue, net margin, churn probability, risk band, and a recommended next-best action. Three Genie spaces (Product P&L, Usage and Revenue Leakage, Renewal Strategy) allow the CFO and their team to ask natural-language questions — "which 10 clients have the highest churn probability and what is their TTM revenue at risk?" — and receive answers with the SQL that was run and the data it returned.

**Scene 5 — Pricing Approval Workflow.** Renewal recommendations generated from the gold layer and the propensity model are written to a Lakebase Postgres table as pending approval records. The CFO sees the queue: client name, product, current ACV, proposed action (right-size, activation push, overage credit, renew at list, churn acceptance), revenue at risk, churn probability, and the account manager's rationale. One click approves or denies; the decision is written back to Lakebase with the actor's identity and timestamp, creating an auditable trail. The demo anchor case — a Tier 1 APAC asset manager with a multi-million-dollar ESG product contract and zero observed utilization over 24 months — illustrates the full loop: ML flags the anomaly, the account manager submits a right-size recommendation, and the CFO approves it in the app.

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Unity Catalog** | Governed bronze/silver/gold Delta tables; column-level security (client name masking for the Controller persona); row-level security (segment filtering for the RevOps persona); UC Model Registry for all three ML models |
| **Lakeflow Connect** | Modeled source connectors for Salesforce (Account, Product2, Contract, Entitlement), NetSuite (GL, Invoice, VendorBill, GL opex), ServiceNow (incident), and Workday HCM (Get_Workers); cloud billing via Auto Loader (AWS CUR, Azure Cost Management, GCP Billing export) |
| **Delta Live Tables (Lakeflow Pipelines)** | Declarative bronze-to-silver-to-gold pipeline; silver as in-memory `@dlt.view` for lineage without persistence; gold as persisted `@dlt.table` with data quality expectations; multi-cloud cost unification (FOCUS-like normalization) and Workday personnel cost allocation in the pipeline |
| **MLflow + UC Model Registry** | Three models trained and registered: overage anomaly detector (Isolation Forest), vendor cost forecaster (HistGradientBoosting with lag/seasonality features, iterative 6-month horizon), client renewal propensity (GradientBoostingClassifier); every ML claim on screen is tied to a registered model run ID |
| **Genie (AI/BI)** | Three Genie spaces backed by curated UC metric views with inline column comments; embedded in the app via the Genie API with user-on-behalf-of (OBO) authentication; conversation threading across follow-up questions |
| **Lakebase (Postgres)** | Sub-second product TCO drill-down (indexed point queries on materialized TTM aggregates); read-write pricing approval workflow table; short-lived OAuth credential management with in-process connection caching |
| **Databricks Apps** | Flask backend deployed as a Databricks App; OBO token forwarding for Genie calls; persona-based navigation with simulated RLS/CLS; all metrics read live from UC and Lakebase |
| **Databricks Asset Bundles** | Full infrastructure-as-code deployment: data setup job (16 notebook tasks, serverless throughout), DLT pipeline, and app defined in YAML; idempotent setup and teardown |
| **SQL Warehouse** | Live query execution for all gold table reads in the app; Genie space backing |
| **AI/BI Lakeview Dashboard** | Optional dashboard surface over the gold layer (referenced in the bundle) |

## Concrete Business Outcomes

- **Product-level P&L visibility in minutes, not weeks.** The CFO can see fully-loaded operating margin per product — content, cloud (by provider), and personnel — without a finance team exercise. For a data provider with a 10–20 product catalog, this replaces a recurring manual consolidation.
- **Revenue leakage recovery.** By continuously comparing observed API usage against the entitlement graph, the demo identifies unbilled overage that would otherwise surface only at renewal. At a data provider with $500M+ in licensing revenue, recovering 1–2% of leakage represents $5–10M in incremental annual revenue.
- **Vendor re-pricing response time reduced from weeks to seconds.** The live what-if scenario tool means the CFO can model the margin impact of a content vendor price increase at the moment the vendor sends the notice, not after a spreadsheet cycle.
- **Renewal decisions made with full financial context.** The approval workflow puts the churn probability, fully-loaded client margin, and revenue at risk in front of the CFO at the point of decision — not in a separate system. The audit trail is automatic.
- **A reusable data foundation.** Because the bronze layer mirrors real Lakeflow Connect source objects and the conform step is the only code a customer needs to change, the demo is a deployable starting point for a real data-provider CFO data platform — not a one-time slide.

## Sub-Industry Fit

This demo is purpose-built for the **fintech data / financial data provider** sub-industry: firms that monetize proprietary data assets through licensing rather than through transaction processing or balance sheet risk. The product economics model (content acquisition as COGS, entitlement-based revenue, API usage as the consumption signal) and the source system stack (Salesforce CPQ for contracts, NetSuite for GL and AP, Workday for headcount, exchange and ESG vendor feeds for content cost) are specific to this archetype. The demo is directly applicable to credit rating agencies, financial data aggregators, ESG data providers, alternative data vendors, and market data licensing businesses.