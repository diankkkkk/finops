# Global Risk Cockpit (CRO Risk Cockpit) — Technical Overview

## Purpose & demo positioning

This demo implements a **BarraOne-style institutional risk management cockpit** on Databricks, delivered as a **single web application** that unifies:

- **Trading-book / portfolio risk** (VaR, factor risk, stress testing, limits, positions, trades)
- **Banking-book / treasury risk** (Liquidity, IRRBB, regulatory liquidity reporting)
- **Operational risk** (loss events, KRIs, capital under BIA/SMA)
- **Capital & CCAR** (capital ratios, RWA decomposition, 9-quarter stress projections)
- **Conversational analytics** via **Databricks Genie** (SQL-grounded Q&A) with chat persistence

The repo is structured to be **fully reproducible**: a setup script provisions Databricks resources, seeds synthetic and semi-realistic datasets, registers ML models, configures Genie spaces, and deploys the app. A teardown script removes provisioned assets and data (with explicit exclusions).

> Note on “use case”: the submitter did not provide a formal use-case label. The repo itself positions the solution as a **Global Risk Cockpit** for cross-risk oversight (CRO / market risk / treasury / op risk / capital planning).

---

## Key Databricks products used

### 1) Databricks Apps
- Hosts the solution as a **serverless web app**.
- Backend: **FastAPI** serving `/api/*` endpoints and static frontend assets.
- Frontend: **React SPA** (built and served by the app runtime).

**Why it matters (use case):** deliver an interactive risk cockpit UI without managing infrastructure, while keeping data access governed through Databricks.

---

### 2) Unity Catalog (UC) governance + Delta Lake
- Primary system of record for risk datasets stored as **Delta tables** and views.
- Used by:
  - The app backend (via SQL queries)
  - Genie (SQL generation over governed tables)
  - Lakeflow pipelines (bronze/silver/gold outputs)
  - Vector Search (DELTA_SYNC index source)
  - ML models (training/calibration inputs and model registry)

**Governance:** UC provides centralized permissions, lineage, and auditability for tables used across BI/AI/Apps.

> The repo includes SQL that creates aggregation views; it does **not** include UC permission automation beyond Genie space permissions and app permissions in the bundle.

---

### 3) Lakeflow Declarative Pipelines (DLT)
Two pipeline patterns are present:

**A. ETF ingestion pipeline (DLT notebooks)**
- Bronze: fetch ETF holdings from public sources (with fallbacks)
- Silver: normalize holdings into a positions-like schema
- Gold: compute fund-level metrics and VaR history tables for ETF-based funds

**B. Liquidity pipeline (DLT Python pipeline)**
- Bronze: Auto Loader ingests simulated treasury/funding/intraday drops from UC Volumes
- Silver: typed transformations + `@dlt.expect` data quality rules
- Gold: bank-level liquidity metrics and intraday peak rollups

**Why it matters (use case):**
- Demonstrates **medallion architecture** and **data quality enforcement** for regulated risk reporting and treasury analytics.
- Shows how “static seed data” can be replaced by **repeatable ingestion + transformation**.

---

### 4) Databricks Workflows (Jobs)
- A scheduled job triggers the ETF ingestion pipeline daily.
- A one-time “data generation” job runs multiple tasks to seed synthetic datasets (market risk, banking book, op risk, capital/CCAR, signals, trades, yield curves, history tables, etc.).

**Why it matters:** repeatable environment setup and deterministic demo state.

---

### 5) Databricks Model Serving + MLflow + UC Model Registry
The repo registers multiple **MLflow pyfunc models** into **UC Model Registry**, then provisions **serving endpoints** (via setup scripts).

Models present in the repo:
- **Monte Carlo stress testing model** (calibrated from VaR history using EWMA)
- **Risk engine model** for ETF portfolios (computes risk metrics from live market data via `yfinance`)
- **CCAR projection model** (pyfunc model used for re-run / provenance)

**Why it matters (use case):**
- Demonstrates **governed model lifecycle** (MLflow tracking + UC registry) and **real-time inference** from the app for stress testing and analytics.

> The repo references endpoint creation/teardown scripts; the exact endpoint configuration details are not fully shown in the provided excerpts, but the setup flow clearly includes endpoint provisioning.

---

### 6) Databricks Genie (AI/BI)
- Multiple **Genie spaces** are configured for domain-specific SQL grounding:
  - Market risk
  - Liquidity & ALM
  - Capital & CCAR
  - Op Risk & Compliance
  - A “wide” fallback space for cross-domain questions

The app includes a chat experience that:
- Routes questions to the appropriate Genie space (router logic exists in the backend)
- Uses an LLM for response formatting (via Databricks-hosted foundation model endpoint)
- Persists chat history (see Lakebase below)

**Why it matters:** enables **natural-language risk Q&A** with SQL-backed answers and governed data access.

> The repo explicitly states that the **Genie “instructions” text** is pasted manually into the Genie UI (API automation for that block is intentionally avoided).

---

### 7) Vector Search
- Provisions a **Vector Search endpoint** and a **DELTA_SYNC index** over operational loss events.
- Embeds narrative text using a Databricks embedding model endpoint.
- Used by the Op Risk AI triage workflow (SQL notebook demonstrates `VECTOR_SEARCH()`).

**Why it matters (use case):** semantic similarity search over historical incidents for faster triage and consistent classification.

---

### 8) AI Functions (SQL)
A SQL notebook demonstrates:
- `ai_classify()` for Basel event type / severity / status inference
- `ai_extract()` for structured extraction from narrative text
- `VECTOR_SEARCH()` for similar historical events

**Why it matters:** shows **LLM-powered structured extraction and classification** directly in SQL, governed by UC.

---

### 9) Lakebase (Postgres) for chat persistence
- Chat conversations and messages are stored in **Databricks Lakebase Postgres**.
- The app uses OAuth-based connectivity and enforces per-user isolation via `user_email`.

**Why it matters:** provides durable, queryable chat audit trails and conversation continuity.

> The repo explicitly notes a Lakebase role-creation requirement for OAuth native login; the demo scripts do **not** create the Lakebase instance itself.

---

## High-level architecture

```text
+---------------------------+        +----------------------------------+
| Browser (React SPA)       |        | Databricks App (FastAPI)         |
| - Risk dashboards         | <----> | - REST API (/api/*)              |
| - Chat drawer (Genie)     |        | - SQL queries to UC via Warehouse|
+---------------------------+        | - Model invocations              |
                                     | - Chat persistence to Lakebase   |
                                     +------------------+---------------+
                                                        |
                                                        | SQL / Delta reads
                                                        v
                                     +----------------------------------+
                                     | Unity Catalog + Delta Lake       |
                                     | - Risk tables (fund + bank)      |
                                     | - Pipeline outputs (bronze/silver|
                                     |   /gold)                         |
                                     | - Views for aggregation/lineage  |
                                     +------------------+---------------+
                                                        |
                                                        | (for some features)
                                                        v
+---------------------------+        +----------------------------------+
| Conversational AI         |        | Databricks ML Platform           |
| - Genie spaces            |        | - MLflow tracking                |
| - SQL generation          |        | - UC Model Registry              |
| - LLM formatting model    |        | - Model Serving endpoints        |
+---------------------------+        +----------------------------------+
                                                        |
                                                        | embeddings + sync
                                                        v
                                     +----------------------------------+
                                     | Vector Search                    |
                                     | - DELTA_SYNC index over op risk  |
                                     +----------------------------------+

+----------------------------------+
| Lakebase Postgres                |
| - chat_conversations/messages    |
+----------------------------------+
```

---

## Data architecture & medallion flow

### A) ETF holdings → portfolio metrics (Lakeflow DLT)
**Bronze**
- Raw ETF holdings fetched from public sources (with fallback datasets when fetch fails).

**Silver**
- Normalized holdings into a consistent “positions-like” schema per ETF-based fund.

**Gold**
- Gold positions table for ETF funds
- Gold fund-level metrics table (NAV, P&L, VaR proxy, beta proxy, etc.)
- Gold VaR history table appended per run

**Consumption**
- App reads gold tables for ETF funds.
- Genie market-risk space includes these gold tables for Q&A.

---

### B) Liquidity ingestion → bank liquidity metrics (Lakeflow DLT + Auto Loader)
**Source landing**
- Simulated daily drops are written into **UC Volumes** (CSV/JSONL).

**Bronze**
- Auto Loader ingests raw files with metadata and rescued data handling.

**Silver**
- Typed transformations and `@dlt.expect` validations (drop/fail rules depending on expectation).

**Gold**
- Daily bank liquidity metrics (LCR/NSFR proxies, HQLA composition, outflow estimates)
- Daily intraday peak rollups

**Consumption**
- App banking-book pages query gold liquidity outputs.
- Genie liquidity space is configured to use these tables.

> The repo also seeds “static” banking-book tables; the pipeline demonstrates a more realistic ingestion path. Both exist in the repo.

---

### C) Seeded risk datasets (synthetic)
A Workflows job runs multiple tasks that create and populate Delta tables for:
- Fund metrics, positions, VaR history, limits, breaches
- Position-level VaR history (daily snapshots)
- Yield curves
- Trades and order book
- Risk signals and cross-risk signals + recommendations
- Banking-book liquidity and IRRBB tables
- Regulatory liquidity reporting tables + submission status
- Op risk loss events, KRIs, op risk capital
- Capital stack, RWA components, CCAR scenarios/projections/actions/history

**Consumption**
- App pages query these tables via SQL.
- Genie spaces are configured with curated table lists per domain.

---

## Application runtime: backend responsibilities

### Data access pattern
- Backend queries UC tables through a SQL warehouse (via Databricks APIs).
- Includes a **per-request fallback** to an in-memory mock store if SQL access fails (useful for cold starts or connectivity issues).

### Keep-alive behavior
- Background tasks periodically ping:
  - the SQL warehouse (to reduce cold-start latency)
  - the foundation model endpoint used for formatting (to reduce scale-to-zero warmup)

### API surface (conceptual)
The backend exposes endpoints for:
- Portfolio and risk metrics retrieval
- Limits and breaches
- Stress testing (Monte Carlo)
- ETF risk engine computations
- News sentiment ingestion/scoring (uses external data sources)
- Chat (Genie + fallback logic)
- Banking-book liquidity/IRRBB/regulatory views
- Op risk and capital/CCAR views
- Lineage endpoints (for signal-to-position explainability)

> The repo contains many route modules; this document intentionally avoids naming file paths. The presence of these routes is evident from the FastAPI router registrations.

---

## Conversational analytics design (Genie + routing)

### Multi-space Genie configuration
The setup provisions multiple Genie spaces and assigns:
- Display name, description
- Warehouse binding
- Table identifiers (curated per domain)
- Sample questions
- Permissions for the app runtime identity

**Manual step required:** paste the “instructions” text into each Genie space in the UI (repo provides instruction documents).

### Router evaluation
The repo includes a regression test script that:
- Sends representative questions to the chat endpoint
- Verifies the router selects the expected Genie space
- Includes multi-turn scenarios to ensure topic switching works

---

## Operational Risk AI triage (Vector Search + AI Functions)

### Vector Search provisioning
- Enables Delta Change Data Feed on the op loss events table
- Creates a Vector Search endpoint
- Creates a DELTA_SYNC index embedding the incident description field
- Polls until the index is online

### Analyst workflow (SQL)
- Classify a new incident narrative into Basel categories (`ai_classify`)
- Extract structured fields (`ai_extract`)
- Retrieve similar historical incidents (`VECTOR_SEARCH`)

> The notebook demonstrates the workflow; the repo does not claim a production streaming triage pipeline, though it suggests it as a next step.

---

## ML models & serving

### Monte Carlo stress testing model
- Calibrates volatilities from VaR history using EWMA (λ=0.94).
- Implements a multivariate normal simulation across asset classes.
- Logged to MLflow and registered to UC.

### ETF risk engine model
- Pulls price history from `yfinance`.
- Computes portfolio volatility, tracking error, beta, VaR percentile, factor proxy decomposition, and MCTR.
- Logged to MLflow and registered to UC.

### CCAR projection model
- Logged and registered as a pyfunc model with explicit input/output signature.
- Intended to support “re-run CCAR” flows with MLflow provenance.

---

## Setup & teardown lifecycle

### Setup (idempotent)
A single setup script orchestrates:
1. Deploy Databricks Asset Bundle resources (App, pipelines, jobs)
2. Run the data generation job (seeds Delta tables)
3. Provision liquidity pipeline infrastructure (UC volumes + pipeline + run)
4. Provision op risk AI infrastructure (Vector Search endpoint + index)
5. Register ML models and create serving endpoints
6. Create/patch Genie spaces and grant permissions
7. Upload demo notebooks to the workspace

### Teardown (destructive)
Teardown scripts remove:
- Bundle resources (app, pipelines, jobs)
- Registered models and indexes
- Serving endpoints and Vector Search endpoint
- Genie spaces (best-effort)
- Seeded data (drops schema and volumes)

**Not removed automatically**
- The Lakebase instance and database (explicitly called out as shared infra)

---

## Prerequisites

### Databricks workspace capabilities
- **Unity Catalog enabled**
- **Databricks Apps** enabled
- **Lakeflow Declarative Pipelines** (DLT) enabled (serverless pipelines used)
- **Databricks Workflows** enabled
- **Databricks Model Serving** enabled
- **Databricks Genie** enabled
- **Vector Search** enabled
- **AI Functions** enabled (for the op risk SQL notebook)

### Compute / SQL
- A **SQL warehouse** available for:
  - app queries
  - Genie spaces
  - provisioning scripts that execute SQL statements

### Identity & auth
- A service principal (or equivalent) for app runtime access to:
  - UC data via SQL warehouse
  - Model Serving invocation
  - Genie execution permissions
  - Lakebase connectivity (OAuth native login)

### Lakebase (for chat persistence)
- A Lakebase Postgres instance and database must exist.
- Native OAuth login must be enabled.
- A service-principal identity role must be created using the Lakebase roles API (repo notes that raw SQL role creation can produce incompatible roles).

### External data access
- Outbound access for:
  - ETF holdings fetch (public web sources)
  - `yfinance` price history and headlines (used by risk engine and news sentiment)

> If outbound access is restricted, the ETF ingestion notebooks include fallback holdings for some sources; live price-based computations may still fail without internet access.

---

## What is *not* present / not automated in this repo

- No automated creation of the **Lakebase instance** itself (explicitly excluded).
- Genie **instruction text** is not applied via API (manual paste step by design).
- No explicit **Unity Catalog grants** automation for all tables beyond what’s needed for the app/Genie in the bundle and provisioning scripts (any additional governance setup is workspace-dependent).
- No explicit **Vector Search query integration** in the app UI is guaranteed solely from provisioning; the repo includes the SQL notebook and backend route references, but UI behavior should be validated in the running app.

---

## Placeholder conventions for reuse

When adapting this demo, use placeholders rather than hard-coded names:

- UC objects: `{catalog}.{schema}.{table}`
- SQL warehouse: `{warehouse_id}`
- App runtime identity: `{service_principal}`
- Lakebase: `{lakebase_instance}`, `{lakebase_database}`
- Model registry names: `{catalog}.{schema}.{model_name}`
- Serving endpoints: `{serving_endpoint_name}`
- Vector Search: `{vs_endpoint_name}`, `{vs_index_name}`

This keeps the demo portable across workspaces and avoids coupling to a specific environment.