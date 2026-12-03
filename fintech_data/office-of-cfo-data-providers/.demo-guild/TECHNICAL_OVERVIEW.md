# TECHNICAL_OVERVIEW — Office of the CFO (Data-Provider Edition)

## Summary

This demo is a Databricks-native “finance hub” for a **data-provider / data-licensing CFO archetype** (fintech data provider). It demonstrates how to unify revenue, entitlement/usage telemetry, content vendor costs, cloud infrastructure costs, and personnel costs into a governed **medallion architecture** (bronze → silver → gold), then serve:

- **Interactive executive views** via a **Databricks App** (Flask + HTML/JS)
- **Natural-language analytics** via **Databricks Genie** over curated **semantic views**
- **Transactional maker-checker workflows** via **Lakebase Postgres**
- **ML-driven signals** via **MLflow + Unity Catalog Model Registry**

The repo includes end-to-end orchestration using **Databricks Asset Bundles (DAB)**, a **Delta Live Tables (DLT) pipeline**, ML training notebooks, Lakebase bootstrap/sync logic, and an app that reads live data from a **SQL Warehouse** and Lakebase.

> Not used in this repo: **Vector Search**, **Model Serving**, **Agents/AgentBricks**, **Genie provisioning via DAB**, or any RAG/knowledge-base features. If you need those, they would be additive work.

---

## Business narrative (pain → outcome)

### Pain (data-provider CFO)
- Revenue is tied to **contracts + entitlements**, but actual usage is in **API gateway logs**.
- Costs are fragmented across **content vendors**, **multi-cloud billing exports**, and **people costs** (HR).
- Finance teams struggle to reconcile **recognized revenue vs invoicing vs usage**, and to quantify **revenue leakage** (unbilled overage) and **under-utilization** (churn risk).
- Approval workflows (pricing/renewal actions) often live in email/spreadsheets with weak auditability.

### Outcome (what the demo delivers)
- A governed **product economics store** (gold layer) with product P&L, TCO, client profitability, usage vs entitlement, and revenue assurance.
- ML signals for:
  - **Overage anomaly detection**
  - **Vendor cost forecasting**
  - **Client churn propensity**
- A **transactional approvals queue** (maker-checker) backed by Lakebase Postgres, federated back into analytics.
- **Genie spaces** over curated semantic views for CFO-style Q&A with SQL transparency.

---

## Databricks products used

### Core data + governance
- **Unity Catalog (UC)**: governance boundary for Delta tables/views and registered models.
- **Delta Lake**: storage format for bronze/silver/gold layers.
- **UC Volumes**: used to land raw cloud billing exports (files) before ingestion.

### Data engineering
- **Delta Live Tables (DLT)** (serverless + Photon enabled): transforms bronze → silver views → gold tables.
- **Auto Loader (`cloudFiles`)**: incremental ingestion of cloud billing exports from UC Volumes into bronze Delta tables.
- **Databricks Workflows (Jobs)**: orchestrates setup tasks end-to-end (data generation, conform, DLT run, ML training, semantic views, Lakebase sync, grants).

### Serving + consumption
- **SQL Warehouse**: app reads gold tables via the Statement Execution API for live metrics.
- **Databricks Apps**: hosts the Flask web app; supports user-on-behalf-of (OBO) calls for Genie.
- **Databricks Genie**: three spaces (created manually) attached to curated UC views.
- **Lakebase Postgres**: transactional workflow table + low-latency serving tables for drill-down UX.

### ML / MLOps
- **MLflow Tracking**: logs runs/metrics and ties predictions to run IDs.
- **Unity Catalog Model Registry**: registers three models under UC.
- **Batch scoring to Delta**: model outputs are written to gold “score tables” consumed by the app and Genie views.

---

## High-level architecture

```text
                ┌──────────────────────────────────────────────────────────┐
                │                    Source Systems / Feeds                │
                │  - SaaS connector-shaped bronze tables (CRM/ERP/ITSM/HR) │
                │  - Cloud billing exports (AWS/Azure/GCP) as files         │
                │  - API gateway logs (telemetry)                           │
                └───────────────┬───────────────────────────┬──────────────┘
                                │                           │
                                │                           │
                         (Conform notebooks)          (Auto Loader)
                                │                           │
                                ▼                           ▼
                     ┌───────────────────┐        ┌──────────────────────┐
                     │ BRONZE (Delta)    │        │ BRONZE (Delta)        │
                     │ canonical tables  │        │ cloud billing tables  │
                     └─────────┬─────────┘        └──────────┬───────────┘
                               │                              │
                               └──────────────┬───────────────┘
                                              ▼
                                   ┌─────────────────────┐
                                   │ DLT SILVER (views)   │
                                   │ cleansing + monthly   │
                                   │ normalization         │
                                   └──────────┬───────────┘
                                              ▼
                                   ┌─────────────────────┐
                                   │ DLT GOLD (tables)    │
                                   │ semantic layer for   │
                                   │ finance + ML         │
                                   └───────┬───────┬──────┘
                                           │       │
                                           │       │
                                  ┌────────▼─┐   ┌─▼───────────┐
                                  │ MLflow + │   │ Genie metric │
                                  │ UC Model │   │ views (UC)   │
                                  │ Registry │   └─────┬────────┘
                                  └────┬─────┘         │
                                       │                ▼
                                       │         ┌──────────────┐
                                       │         │ Genie spaces  │
                                       │         └─────┬────────┘
                                       │                │ (OBO)
                                       ▼                ▼
                              ┌──────────────────────────────────┐
                              │ Databricks App (Flask backend)    │
                              │ - SQL Warehouse reads (gold)      │
                              │ - Genie Q&A proxy (OBO)           │
                              │ - Lakebase workflow + serving     │
                              └───────────────┬──────────────────┘
                                              ▼
                                   ┌─────────────────────┐
                                   │ Lakebase Postgres    │
                                   │ - approvals workflow │
                                   │ - serving aggregates │
                                   └─────────────────────┘
```

---

## Medallion data model (bronze → silver → gold)

### Bronze (raw + canonicalized)
Bronze contains:
- **Canonical bronze tables** used by downstream logic (e.g., client master, product catalog, contracts, entitlements, GL revenue, invoices, vendor bills, support tickets, API logs).
- **Connector-shaped “native” bronze tables** (e.g., CRM/ERP/ITSM/HR objects) that are **conformed** into canonical bronze tables via notebooks.
- **Cloud billing bronze tables** ingested from files via Auto Loader (AWS/Azure/GCP).

Key patterns:
- **Conform notebooks** perform *pure renames/projections* from connector-shaped tables into canonical bronze tables (overwrite/replace).
- **Cloud billing** is ingested from files into bronze tables, then normalized in DLT silver.

### Silver (DLT views)
Silver is implemented as **DLT `@dlt.view`** (in-memory, not persisted) and performs:
- Monthly aggregation of API gateway logs to `client × product × month`
- Monthly entitlement expansion from contracts across active months
- Revenue aggregation to `client × product × month`
- Vendor content cost rollups to `product_family × month` (with a realism scaling factor)
- Multi-cloud normalization into a unified schema (currency normalization via FX reference table, tag extraction, service grouping)
- Personnel cost modeling from Workday roster snapshots + cost center allocation rules
- Product revenue share calculations used to allocate family-level costs down to products

### Gold (DLT tables)
Gold is the persisted semantic layer consumed by:
- The app (via SQL Warehouse)
- Genie semantic views
- ML training and score tables
- Optional BI/dashboarding

Gold includes (conceptually):
- **Product P&L** at `product × month × region`
- **Product TCO** at `product × month`
- **Product cost detail** at `product × month × category × component`
- **Usage vs entitlement** at `client × product × month`
- **Client profitability** at client-level trailing-12-month rollups
- **Vendor margin attribution** at `vendor × month`
- **Revenue assurance** at `client × product × month`
- **FP&A expense** at `function × month`
- **ML score tables** for anomaly detection, vendor forecast, and propensity

> The repo’s docs include a detailed end-to-end flow and lineage diagram; use those as the authoritative reference for table-level lineage. This overview intentionally avoids naming concrete object paths.

---

## Machine learning components (MLflow + UC Model Registry)

This demo trains and registers three models, then writes batch scores back to gold tables:

1. **Overage anomaly detector**
   - Algorithm: Isolation Forest (scikit-learn)
   - Training data: usage vs entitlement features (utilization, overage, blocked calls, etc.)
   - Output: anomaly score + boolean flag per `client × product × month`
   - Governance: registered in UC Model Registry; scores include MLflow run ID

2. **Vendor cost forecaster**
   - Algorithm: HistGradientBoostingRegressor with lag/seasonality features
   - Grain: vendor × month; forecasts next 6 months iteratively
   - Output: forecast table with horizon metadata + run ID

3. **Client renewal propensity**
   - Algorithm: GradientBoostingClassifier
   - Labels: derived from account/renewal status signals
   - Features: profitability + usage patterns + contract aggregates
   - Output: churn probability, risk band, recommended action + run ID

**How ML is surfaced**
- The app UI shows ML-driven queues/tables and exposes the **MLflow run ID** for auditability.
- Genie semantic views join score tables to business facts so Q&A can reference ML outputs.

> Model Serving is **not** used; inference is batch-scored into Delta tables.

---

## Serving layers

### 1) SQL Warehouse (analytics serving)
The app uses the Databricks SDK Statement Execution API to run SQL against gold tables through a configured **SQL Warehouse**. This provides:
- Live KPI cards
- Trend charts
- Tables for product P&L, usage/leakage, vendor cost, client profitability, revenue assurance, FP&A

### 2) Lakebase Postgres (transactional + low-latency serving)
Lakebase is used for two purposes:

1. **Transactional workflow**
   - A pricing approval workflow table supports approve/deny decisions.
   - The app writes decisions back to Postgres (maker-checker pattern).
   - This is the only read-write serving dataset in Lakebase.

2. **Low-latency drill-down serving**
   - Small, indexed aggregates are materialized from gold into Postgres for sub-second UX (e.g., product TCO drill-down).
   - These tables are rebuilt from gold and are intended to reconcile exactly to gold.

### 3) Genie (semantic Q&A)
- Three Genie spaces are used (created manually).
- The repo creates **three curated UC views** (“metric views” in the demo narrative) that Genie spaces attach to.
- The app proxies Genie questions and displays:
  - Natural language answer
  - The generated SQL
  - Returned tabular results (when present)

**Identity model**
- Genie calls are executed **user-on-behalf-of (OBO)** using the user token forwarded into the app runtime.
- Warehouse SQL reads are executed using the app’s service principal identity.

---

## Databricks App (Flask) component overview

The app is a multi-scene CFO “command center” with:
- Scene pages rendered server-side (Flask templates)
- Frontend charts/tables rendered with JavaScript (Chart.js + Tailwind)
- Backend APIs that query:
  - Gold tables via SQL Warehouse
  - Lakebase Postgres for approvals + drill-down serving tables
  - Genie via OBO for chat

**Persona simulation**
- The UI includes persona switching (cookie-based) and simulates row/column restrictions in backend SQL.
- This is explicitly described as a demo-only stand-in for **Unity Catalog row filters and column masks** bound to real identities.

---

## Orchestration & deployment (Databricks Asset Bundles)

### Databricks Asset Bundle (DAB)
The repo is packaged as a DAB that defines:
- A **data setup job** (multi-task workflow)
- A **DLT pipeline**
- A **Databricks App**
- A **teardown job**

### Data setup job (end-to-end build)
The setup workflow is designed to be **idempotent** (re-runnable) and performs:
1. UC schema setup (bronze/silver/gold/audit)
2. Synthetic data generation for canonical bronze
3. Raw cloud billing export generation to UC Volume
4. Auto Loader ingestion of cloud billing exports into bronze
5. Conform steps for connector-shaped sources into canonical bronze
6. DLT pipeline run (bronze → silver → gold)
7. ML training + registration + batch scoring tables
8. Creation of curated Genie semantic views
9. Re-granting SELECT permissions to the app principal (because overwrite can drop grants)
10. Lakebase schema/table bootstrap + seed data
11. Sync of serving aggregates into Lakebase

### Teardown
Teardown removes:
- The UC schemas created by the demo (cascade)
- The Lakebase schema used by the demo

Teardown does **not** remove:
- The UC catalog itself
- The Lakebase instance
- Genie spaces
- DAB-managed resources (those are removed via bundle destroy)

---

## Prerequisites

### Workspace / platform prerequisites
- A Databricks workspace with:
  - **Unity Catalog enabled**
  - Ability to run **serverless** compute for Jobs and DLT (the bundle is configured for serverless)
  - A **SQL Warehouse** available for the app to query
  - Permissions to create schemas/tables/views in a target UC catalog

### Manual prerequisites (cannot be provisioned by this bundle)
1. **Lakebase Postgres instance**
   - Must exist before running setup.
   - The setup job creates schema/tables inside the instance, but does not create the instance itself.

2. **Three Genie spaces**
   - Must be created manually in the UI and pointed at the curated UC views created by the setup job.
   - Their IDs are passed into the app configuration.

3. **Optional: Lakeview dashboard**
   - The repo references an optional dashboard ID variable, but dashboard creation is not automated here.

### Permissions / access
- The app requires:
  - Permission to **use** the SQL Warehouse
  - Permission to **connect** to Lakebase
  - Permission to **run** Genie spaces
  - SELECT on required UC tables/views (the setup includes a re-grant step)

---

## What to configure (placeholders)

When adapting this demo, treat these as environment-specific inputs:
- `{catalog}` and `{schema}` targets for bronze/silver/gold/audit
- SQL Warehouse ID
- Lakebase instance identifier
- Genie space IDs

Avoid hardcoding these into documentation or scripts; pass them as bundle variables / app environment variables.

---

## Notable “BYOD” (Bring Your Own Data) design

This repo explicitly supports repointing to customer data by changing only the **conform** layer:
- SaaS sources are expected to land as connector-shaped bronze tables (Salesforce/ERP/ITSM/HR patterns).
- Conform notebooks map native fields → canonical bronze tables.
- Downstream DLT + gold + app remain unchanged if the canonical contract is satisfied.

Cloud billing remains file-based (AWS/Azure/GCP exports) and is normalized in DLT silver.

---

## Limitations / non-goals (as implemented)

- No Vector Search / embeddings / RAG.
- No online inference via Model Serving; ML is batch-scored into Delta tables.
- Genie spaces are not provisioned by DAB (manual creation required).
- Persona-based access control is simulated in the app; it is not implemented as UC row filters/column masks in this repo.

---

## Suggested demo positioning (use cases)

- **CFO / FP&A**: live plan vs actual vs forecast, cost ratios, headcount allocation
- **Revenue assurance**: recognized vs invoiced vs usage reconciliation; leakage identification
- **FinOps / product economics**: multi-cloud cost normalization and allocation into product TCO
- **Vendor management**: vendor spend trend + forecast + repricing scenario impact
- **RevOps / renewals**: churn propensity + recommended actions + approvals workflow
- **Self-serve analytics**: governed natural-language Q&A via Genie with SQL transparency