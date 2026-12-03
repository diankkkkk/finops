# Tokenized Deposit Control Tower for Banking
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: banking-tokenized-deposit demo.

| Overview |  |
|---|---|
| What it is | A runnable Databricks demo for banking executives showing how a global bank can operate across both traditional (SWIFT/FEDWIRE/ACH) and tokenized deposit rails simultaneously. It demonstrates unified AML monitoring, cross-rail fraud detection, intraday liquidity analytics, reconciliation, and natural-language querying—proving that tokenization moves the money but Databricks handles the hard part: governance, compliance, and intelligence. |
| Intended audience | Teams pursuing Cross-rail AML monitoring; Tokenized deposit operations, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving, Unity Catalog (Governance), Lakebase). |
| Time to deploy | About 1–2 hours for the demo (including the data build); 3–6 months to a production deployment. |
| Built with | Data Warehousing (Databricks SQL), AI/BI Genie, Mosaic AI / GenAI, Model Serving, Unity Catalog (Governance), Lakebase |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Tokenized deposit operations generate two fundamentally different data streams — structured ledger events and payments data on one side, unstructured investigation notes, case narratives, and regulatory correspondence on the other — and they arrive across both traditional rails (SWIFT, FEDWIRE, ACH) and tokenized rails simultaneously. A stitched stack forces reconciliation across systems that were never designed to share a data model, a governance layer, or an AI runtime. Databricks eliminates that seam: Delta Lake and Lakeflow pipelines land and unify cross-rail data in one governed lakehouse; Unity Catalog enforces column-level lineage and business semantics across every consumer; Lakebase holds low-latency operational state for AML cases and exceptions; Mosaic AI and Model Serving score risk in the same platform where the data lives; a Genie space exposes the entire corpus to natural-language query without data movement; and a Databricks App delivers the control-tower front end — all under one identity and access model, with no ETL hops between intelligence and action.

**The problem this solves:**

Banks operating across both traditional and tokenized payment rails face a structural intelligence gap: the tokenized rail settles instantly, but the compliance, liquidity, reconciliation, and risk functions that must wrap every settlement were built for batch, single-rail, siloed architectures. AML rules cannot fire across rail boundaries in real time. Liquidity positions cannot reflect tokenized balances alongside core deposits. Investigators work in disconnected case tools. Executives cannot ask cross-rail questions without waiting for a data team. This solution closes that gap by making the lakehouse the single system of record and intelligence layer for both rails, turning settlement speed into an operational advantage rather than a compliance liability.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| AML monitoring operates per-rail in batch, missing cross-rail structuring and layering patterns that span tokenized and traditional payments within the same session. | A unified cross-rail data model scores every transaction against a composite AML rule set in near-real time, surfacing critical alerts with full lineage to an investigator case queue backed by Lakebase. |
| Liquidity and reconciliation teams pull from separate core-banking and blockchain data exports, producing positions that are hours stale and manually reconciled. | Gold-layer liquidity and reconciliation views continuously reflect both rails, with matched and exception status available to analysts and executives through Databricks SQL and AI/BI dashboards. |
| Business users depend on data teams to answer cross-rail questions, creating a bottleneck between settlement events and executive or compliance decision-making. | A Genie space over the governed semantic layer lets any authorized user ask natural-language questions across customers, wallets, payments, risk scores, and positions and receive verified, lineage-backed answers instantly. |

## 2. Solution Components
The solution delivers five governed, cross-rail capabilities on Databricks, spanning real-time financial crime detection through natural-language executive analytics.

| Capability | Purpose | Databricks products |
|---|---|---|
| Cross-rail AML monitoring | Unify traditional and tokenized payment flows into a single risk-scored alert queue with additive rule scoring across both rails | Lakeflow, Unity Catalog, Model Serving |
| Tokenized deposit operations | Resolve wallet-to-customer identity, enrich on-chain events with banking context, and maintain operational state for cases and exceptions | Lakeflow, Unity Catalog, Lakebase |
| Intraday liquidity management | Aggregate real-time positions across rails and currencies into executive-ready liquidity metrics and drill-down views | Lakeflow, Unity Catalog, Genie |
| Payment reconciliation | Match and status-track payments across SWIFT, FEDWIRE, ACH, and tokenized rails in a unified reconciliation model | Lakeflow, Unity Catalog, Databricks Apps |
| Financial crime detection | Score customers and transactions for structuring, velocity anomalies, high-risk jurisdiction exposure, and cross-rail laundering patterns; surface cases for investigation | Model Serving, Lakebase, Unity Catalog, Databricks Apps |

## 3. Reference Architecture
*(Bound reference architecture: `arch_lakebase_app` — bind_with_review @ MED.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog · Lakebase roles | Analytical governance + operational access; unified identity |
| Store — OLTP | Lakebase (Postgres) | Low-latency app state, transactional reads/writes |
| Store — analytical | Delta Lake / UC tables | Governed system of record + analytics/ML |
| Sync | Lakebase ↔ lakehouse | Keep operational + analytical copies coherent |
| Intelligence | Model Serving · Genie · SQL | Endpoints the app calls |
| Experience | Databricks Apps | Interactive UI / API |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Operational | App reads/writes to Lakebase (OLTP) | app_sessions, transactions |
| Silver/Gold | Synced into the governed lakehouse; conformed + aggregated | orders, daily_activity |
| Serving | Governed endpoints the app calls back into | scoring_endpoint, genie_room |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| genie_space | Natural-language analytics over the solution's gold tables |
| databricks_app | Interactive front end for the solution |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|---|---|---|---|
| Synthetic blockchain / tokenized ledger events (demo-only) | Tokenized deposit transactions, wallet addresses, on-chain settlement status | Generated and loaded into the lakehouse bronze layer by the data setup scripts | Static synthetic dataset; 30 deterministic days of history |
| Synthetic traditional rail payments — SWIFT, FEDWIRE, ACH (demo-only) | Core payment transactions across correspondent and domestic rails, amounts, counterparties, jurisdictions | Generated and loaded into the lakehouse bronze layer by the data setup scripts | Static synthetic dataset; 30 deterministic days of history |
| Synthetic KYC events (demo-only) | Customer identity records, onboarding dates, risk classifications | Generated and loaded into the lakehouse bronze layer by the data setup scripts | Static synthetic dataset |
| Synthetic FX transactions (demo-only) | Foreign-exchange conversion records tied to cross-border payment flows | Generated and loaded into the lakehouse bronze layer by the data setup scripts | Static synthetic dataset; 30 deterministic days of history |
| Synthetic reference data — customers, accounts, wallets (demo-only) | Customer master, account registry, wallet-to-customer mappings | Generated and loaded into the lakehouse reference layer by the data setup scripts | Static synthetic dataset |
| Synthetic sanctions list (demo-only) | Flagged entities and jurisdictions used for AML rule evaluation; not a real OFAC or regulatory list | Generated and loaded into the lakehouse reference layer by the data setup scripts | Static synthetic dataset |

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |


## 5. Modules in Detail
### Module 1 — Cross-Rail Transaction Intelligence

**Purpose:** Unify traditional-rail payments (SWIFT, FEDWIRE, ACH) and tokenized-deposit transfers into a single analytical model for cross-rail visibility. **Primary persona:** Treasury operations analyst, payments operations manager.

**Functionality:** Lakeflow pipelines ingest and normalize events from both rails into a unified payment schema, resolving wallet-to-customer identity and enriching each record with counterparty, jurisdiction, and risk context. Analysts query the combined dataset through a Genie space for natural-language analytics or through curated gold-layer views surfaced in the Databricks App.

**Databricks products:** Lakeflow, Unity Catalog, Genie, Databricks Apps

---

### Module 2 — AML and Financial Crime Detection

**Purpose:** Score every customer and transaction across both rails using a composite, multi-rule AML engine and surface actionable alerts for investigation. **Primary persona:** AML investigator, financial crime compliance officer.

**Functionality:** Seven additive risk rules (covering large transactions, rapid movement, structuring, high-risk jurisdictions, new wallets, velocity anomalies, and cross-rail movement) produce a composite risk score banded from LOW to CRITICAL; the alert queue presents the highest-priority cases with full rule-contribution detail. Investigators open, annotate, and track cases in a low-latency operational store backed by Lakebase, with case state persisted independently of the analytical lakehouse.

**Databricks products:** Lakeflow, Unity Catalog, Lakebase, Databricks Apps, Genie

---

### Module 3 — Cross-Rail AML Pattern Monitoring

**Purpose:** Detect laundering patterns that span both the traditional and tokenized rails within a compressed time window. **Primary persona:** AML investigator, financial intelligence unit analyst.

**Functionality:** The pipeline correlates SWIFT, FEDWIRE, and tokenized-deposit events at the customer level to identify layering sequences, such as a fiat payment followed by a near-simultaneous tokenized transfer to a high-risk jurisdiction, firing multiple AML rules in combination and escalating the composite score to CRITICAL. The Databricks App presents the full cross-rail event chain alongside the contributing rule breakdown so investigators can reconstruct the pattern without manual data assembly. In the demo, a Nova Shipping scenario illustrates this with a split across a tokenized transfer and a SWIFT payment completing in roughly 27 minutes.

**Databricks products:** Lakeflow, Unity Catalog, Lakebase, Databricks Apps, Genie

---

### Module 4 — Intraday Liquidity Management

**Purpose:** Give treasury teams a real-time view of liquidity positions across accounts, rails, and geographies to support intraday funding decisions. **Primary persona:** Treasury manager, liquidity risk officer.

**Functionality:** Gold-layer liquidity position views aggregate settled and pending balances across traditional and tokenized rails, updated continuously by Lakeflow pipelines, and are exposed through the Databricks App as position dashboards and through a Genie space for ad-hoc natural-language queries such as net intraday exposure by currency or region.

**Databricks products:** Lakeflow, Unity Catalog, Genie, Databricks Apps

---

### Module 5 — Payment Reconciliation

**Purpose:** Automatically match tokenized-deposit transfers and traditional-rail payments to their expected counterparts and flag exceptions for operations teams. **Primary persona:** Payments operations analyst, reconciliation specialist.

**Functionality:** Lakeflow pipelines apply matching logic across the unified payment schema, stamping each record with a reconciliation status (matched, unmatched, or exception) and writing exceptions to Lakebase for operational follow-up. The Databricks App surfaces reconciliation dashboards showing match rates by rail and time window, and the Genie space allows analysts to query unmatched items or drill into specific transactions in natural language.

**Databricks products:** Lakeflow, Unity Catalog, Lakebase, Genie, Databricks Apps

---

### Module 6 — Tokenized Deposit Operations

**Purpose:** Provide operations staff with a governed, 360-degree view of tokenized deposit activity including wallet registry, token lifecycle events, and settlement status. **Primary persona:** Tokenized-asset operations manager, client services.

**Functionality:** Wallet-to-customer resolution and token transaction enrichment are handled by Lakeflow pipelines, with the resulting customer and transaction 360 views governed in Unity Catalog with column-level business definitions and lineage. The Databricks App exposes transaction detail, wallet registry lookups, and settlement confirmation, while the Genie space allows operations staff to ask questions spanning both the tokenized and traditional deposit books without writing SQL.

**Databricks products:** Lakeflow, Unity Catalog, Genie, Databricks Apps

---

### Module 7 — Natural-Language Analytics (Ask the Bank)

**Purpose:** Give any business persona governed, natural-language access to cross-rail data without requiring SQL expertise. **Primary persona:** Banking executive, relationship manager, risk officer.

**Functionality:** A Genie space built over the governed gold-layer semantic model answers questions spanning payments, liquidity, AML risk, reconciliation, and customer activity across both rails, using verified example SQL and a curated ontology of banking concepts and relationships to ensure accurate, auditable responses. When the Genie space is active, the Databricks App routes questions through the Genie API; a Foundation Model fallback over curated SQL ensures the capability remains available in any deployment configuration.

**Databricks products:** Genie, Unity Catalog, Model Serving (Foundation Model), Databricks Apps

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI authenticated to your workspace (`databricks auth login`); Python 3.11+ with `databricks-sdk` installed; `psql` (v16) on PATH for Lakebase provisioning; Node 18+ for the app frontend.

**Compute:** Serverless (all SQL and app execution targets serverless SQL warehouses; no pinned Databricks Runtime cluster is required).

```bash
# 1. Clone the repository and install Python dependencies
git clone <repo-url>
cd <repo-dir>
pip install databricks-sdk

# 2. Build the data foundation, Lakebase operational store, and Genie space
#    Idempotent — safe to re-run. Provisions Unity Catalog schemas and tables,
#    generates synthetic data, scores AML rules, builds metric views,
#    creates the Lakebase instance and seeds operational state,
#    and registers the Genie space.
#    Requires psql on PATH. Skip subsystems with TD_SKIP_LAKEBASE=1 or TD_SKIP_GENIE=1.
#    Target an isolated copy with TD_CATALOG=<scratch> / LAKEBASE_INSTANCE=<scratch>.
python setup/setup_all.py

# 3. Deploy the Databricks App via Asset Bundle
#    Use -t dev for an isolated deployment or -t fevm for the shared live deployment.
#    The bundle attaches the SQL warehouse, Lakebase database, and Foundation Model
#    endpoint (routed via AI Gateway) and grants permissions at deploy time.
databricks bundle deploy -t dev

# 4. Grant the app service principal SELECT on the Unity Catalog data
#    (replace <app-sp> with the service principal name shown in bundle deploy output)
databricks bundle run grant-app-sp-select -t dev
```

**Validation:** Run the verification script after step 2 to confirm all tables, AML scores, metric views, Lakebase seed data, and the Genie space are present and consistent:

```bash
python setup/verify.py
```

A clean run produces no errors and confirms row counts and AML alert generation across all gold-layer assets. After bundle deploy, open the app URL printed by the CLI and confirm the Transaction 360 view loads data and the Ask Genie page responds.

> **Note:** The Foundation Model endpoint used for AI Gateway routing is a built-in Databricks platform capability. The bundle grants query access but does not create or manage the endpoint itself. No Asset Bundle teardown is needed for this component. To remove all other resources: `databricks bundle destroy -t <target>` (the app), then `python setup/teardown.py --yes` (Unity Catalog, Lakebase instance, and Genie space).

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Performance Efficiency** — Postgres-native OLTP for the app; lakehouse for analytics/ML.
- **Governance** — one governed analytical system of record behind the operational tier.
- **Reliability** — managed Postgres + coherent sync instead of a bolted-on external DB.
- **Production gap-fill (for IGs):** real auth/SSO, connection pooling + scaling, sync SLAs and
  conflict handling, backup/DR for the operational tier.

## 7. Project Plan & Timeline
| Phase | Activities | Outcome | Indicative duration |
|---|---|---|---|
| Foundation | Workspace + UC + access; deploy the demo | Running reference | 1-2 weeks |
| Data integration | Connect sources; map to the target tables; data quality | Production data flowing | 2-4 weeks |
| Hardening | Governance, CI/CD, observability, tuning | Production-ready | 2-3 weeks |
| Go-live | UAT, validation, cutover | Live | 1-2 weeks |

## 8. Professional Services Sizing
| Scenario | Scope | Indicative PS effort |
|---|---|---|
| Small | Supported sources, light governance, single environment | S |
| Medium | Some custom ingestion, multi-environment, standard governance | M |
| Large | Complex/custom integration, strict compliance, multi-region | L |

## 9. Resources & Next Steps
| Resource | Location |
|---|---|
| Source code | demo repository |
| Product documentation | docs.databricks.com |
| Guided build | Engage your Databricks Solutions Architect or a partner |

*Prepared by Databricks Field Engineering. Generated from the demo's `.demo-meta.yaml` + Unity Catalog schema.*
