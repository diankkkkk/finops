# CFO Treasury Command Center (Banking & Payments) — Technical Overview

## Purpose & demo narrative (business framing)

This demo presents a “day in the life of a bank Treasurer” command center that consolidates liquidity, ALM/interest-rate risk, capital planning, governance (ALCO), and real-time settlement monitoring into **one governed view**. It is designed to show how Databricks can:

- Replace spreadsheet-driven reconciliation with **governed, reproducible lakehouse tables**
- Provide **self-serve analytics + natural language Q&A** over the same governed data
- Support **real-time operational monitoring** patterns (e.g., payment rails / intraday liquidity)
- Generate **board/committee-ready narratives** grounded in governed metrics

> Note: The repo includes both a **mock mode** (no Databricks dependencies) and a **real mode** that reads from Unity Catalog via a SQL warehouse and integrates with Genie.

---

## Solution components (what’s in the repo)

### 1) Databricks App (UI + API)
**Databricks product:** Databricks Apps  
**Role:** Business-facing application surface for treasury stakeholders.

- **Backend:** Python Flask service that:
  - Serves the React single-page application (SPA)
  - Exposes JSON APIs for dashboard sections, scenario simulation, intraday/LCR endpoints, and Genie chat
- **Frontend:** React + TypeScript (Vite) SPA that renders:
  - Command Center (KPIs, market ticker, intraday chart, alerts)
  - ALM / Interest-Rate Risk
  - Liquidity & Funding + FedNow control tower
  - Capital (CCAR-style 9-quarter projection)
  - ALCO / Governance (limits, decisions, pre-read narrative)
  - Platform & Architecture tab (static explanatory content)

**Key runtime behaviors**
- The app can run in two modes:
  - **Mock backend**: reads a checked-in JSON snapshot for consistent demo storytelling
  - **Real backend**: queries governed Unity Catalog tables through a SQL warehouse

---

### 2) Unity Catalog governed data (serving layer)
**Databricks product:** Unity Catalog  
**Role:** Central governance layer for tables used by the app and Genie.

In real mode, the app reads a **single “dashboard sections” table** that stores one JSON payload per section (institution, alerts, command, ALM, liquidity, capital, ALCO, FedNow). This table is the **single source of truth** for the UI’s numbers and narratives.

The repo also includes a medallion-style dataset (bronze/silver/gold) used to generate Genie-facing tables and to demonstrate lineage.

> Important: This documentation intentionally avoids concrete catalog/schema/table names. Use placeholders like `{catalog}.{schema}`.

---

### 3) Genie space (Treasury Assistant)
**Databricks product:** Genie (AI/BI)  
**Role:** Natural-language assistant over governed tables.

The app embeds a chat experience that calls the **Genie Conversation API**. The Genie space is configured to use a curated set of governed tables (gold metrics, trends, decisions, limits, settlement events, etc.).

**Identity model options**
- **App identity** (default in this repo): Genie runs as the app’s service principal (requires grants + “Can run” on the space)
- **User authorization / OBO** (optional): Genie runs as the logged-in user using the forwarded access token (requires app scopes such as `sql` and Genie-related scopes)

---

### 4) “Ontology” / explainability layer for Genie answers
**Databricks product:** Unity Catalog (lineage + data explorer deep links)  
**Role:** Provide transparency into which governed entities grounded a Genie response.

The backend parses the SQL returned by Genie and maps referenced entities to:
- Business definitions (label, grain, measures)
- Upstream lineage (preferably from a materialized lineage snapshot table; otherwise a curated fallback map)
- Deep links to the workspace’s data explorer pages

This is used to show “what data did the assistant use?” alongside the response.

---

### 5) Market context via Databricks Marketplace
**Databricks product:** Databricks Marketplace + SQL Warehouse  
**Role:** Enrich the command center with external market rates context.

The backend includes an endpoint that queries a Marketplace dataset (Federal Reserve H.15 rates) via the SQL Statement Execution API and returns:
- Yield curve points
- Key maturities and daily changes
- 2Y–10Y spread and curve classification
- 30-day trend series

If the query fails (or in mock mode), the endpoint returns a mock payload.

---

### 6) Asset Bundle for deployment automation
**Databricks product:** Databricks Asset Bundles  
**Role:** Repeatable deployment of the app and supporting jobs.

The bundle defines:
- A Databricks App resource (the Flask + React app)
- A job to build frontend artifacts on Databricks compute (for environments without local npm access)
- A job to seed governed demo data and (optionally) create/update the Genie space

---

### 7) Setup/teardown lifecycle automation
**Databricks products:** Unity Catalog + SQL Warehouse + Jobs (via Asset Bundles)  
**Role:** Idempotent provisioning of demo data and AI/BI assets.

The repo includes scripts that can:
- Create UC containers (catalog/schema/volume as applicable)
- Seed a deterministic medallion dataset (bronze → silver → gold)
- Materialize a lineage snapshot table (when system lineage is available)
- Seed the “dashboard sections” serving table from a checked-in snapshot
- Create/update a Genie space from an exported definition
- Tear down all created resources cleanly

---

## Databricks products used (and not used)

### Used in this repo
- **Databricks Apps**: hosting the Flask backend + React UI
- **Unity Catalog**: governed tables, permissions, lineage concepts
- **SQL Warehouses**: Statement Execution API for querying UC tables and Marketplace data
- **Genie (AI/BI)**: conversational analytics over governed tables
- **Databricks Marketplace**: external rates dataset queried for market context
- **Databricks Asset Bundles**: deploy app + jobs; parameterize catalog/schema/warehouse

### Explicitly *not* implemented in this repo (callouts)
- **Lakeflow Pipelines / Delta Live Tables**: not present as pipeline definitions; the repo seeds data via scripts/notebook-style logic instead.
- **Vector Search**: not present.
- **Model Serving**: not present.
- **MLflow**: not present.
- **Agents / Agent Framework**: not present as Databricks agent endpoints; the “agentic” ALCO pre-read is implemented as an app-side document generator grounded in governed dashboard payloads and a backend pack-id API.
- **Lakebase**: referenced in narrative text in the UI snapshot, but no Lakebase implementation exists in the repo.

---

## Data flow (medallion + serving)

### Conceptual medallion layers
The demo includes a medallion-style model to illustrate how treasury data can be structured:

- **Bronze**: generated “raw” subledgers / source-like tables (deposits, loans, securities, funding, capital structure)
- **Silver**: cleaned facts (deposit fact, loan fact, security fact)
- **Gold**: computed KPI tables (deposit stability, loan portfolio, RWA by type, funding mix, NII sensitivity, regulatory/capital snapshot, CCAR projection, ALCO limits, etc.)
- **Serving**: a “dashboard sections” table containing JSON payloads per UI section (the app reads this directly)

### What the app reads at runtime
- **Primary UI payload**: the “dashboard sections” serving table (real mode) or a checked-in JSON snapshot (mock mode)
- **Genie**: queries the Genie space, which is configured over curated gold/serving tables
- **Market context**: queries a Marketplace dataset via SQL warehouse (real mode) or returns mock data (mock mode)

---

## Architecture diagram (logical)

```text
                        +--------------------------------------+
                        |            Databricks Apps           |
                        |  React SPA + Flask API (this repo)   |
                        +-------------------+------------------+
                                            |
                                            | REST (/api/*)
                                            v
+---------------------------+     +----------------------------+     +---------------------------+
|  Genie (AI/BI)            |     | SQL Warehouses             |     | Databricks Marketplace    |
|  - Genie Space            |<--->| - Statement Execution API  |<--->| - External rates dataset  |
|  - Conversation API       |     |                            |     | (e.g., Fed H.15)          |
+-------------+-------------+     +--------------+-------------+     +---------------------------+
              |                                  |
              | governed tables                  | governed tables
              v                                  v
        +------------------------------- Unity Catalog -------------------------------+
        |                                                                             |
        |  Bronze (raw subledgers) -> Silver (facts) -> Gold (KPIs) -> Serving (JSON) |
        |                                                                             |
        |  + lineage snapshot table (optional; used for explainability)               |
        +-----------------------------------------------------------------------------+
```

---

## Key application flows

### A) Dashboard rendering
1. React frontend calls `GET /api/dashboard?timeframe={...}`  
2. Flask backend returns:
   - Timestamp + “as-of” metadata
   - Section payloads (command, ALM, liquidity, capital, ALCO, FedNow, alerts, institution)
3. UI renders each tab directly from the returned section objects.

**Mock vs real**
- Mock mode loads the section payloads from a checked-in JSON snapshot.
- Real mode loads the section payloads from a UC table via SQL warehouse.

---

### B) Treasury Assistant (Genie) chat
1. UI posts `POST /api/genie/ask` with `{question, conversation_id?}`
2. Backend calls Genie Conversation API:
   - Starts a conversation or posts a follow-up message
   - Waits for completion
   - Optionally fetches query results for the first query attachment
3. Backend attaches an “ontology” object by parsing the returned SQL and mapping referenced governed entities + lineage.
4. UI displays:
   - Assistant response text
   - Optional SQL (expand/collapse)
   - Optional tabular results
   - Suggested follow-up questions (if provided)

---

### C) Scenario simulation (interactive controls)
1. UI posts `POST /api/scenarios/simulate` with slider inputs (deposit outflow %, rate shock bps, top depositor withdrawal)
2. Backend returns simulated impacts (LCR/NSFR/Fed balance/NII impacts in mock mode; simplified in real mode)

> Note: The simulation logic is implemented in Python and is not a trained model.

---

### D) ALCO pre-read generation (in-app document)
1. UI calls `POST /api/alco-pack` to get a pack id + timestamp (and/or uses a fallback)
2. UI assembles an HTML “pre-read” document grounded in the governed dashboard payload (limits, decisions, KPIs, narratives)
3. UI previews the document in an iframe and supports browser “print to PDF”

> This is not implemented as a Databricks agent endpoint; it is an application-side generator.

---

## Deployment & operations

### Asset Bundle resources
The bundle defines:
- **App resource**: deploys the Flask + React app
- **Job resource**: builds frontend artifacts on Databricks compute (optional workflow)
- **Job resource**: seeds demo data and configures Genie (idempotent)

### Databricks App configuration
At minimum, a deployed app typically needs:
- Environment variables for `{catalog}`, `{schema}`, and SQL warehouse id (or resource injection)
- App resources:
  - **SQL warehouse** resource (recommended)
  - **Genie space** resource (required for embedded assistant)

### Permissions (Unity Catalog + compute + Genie)
Grant the app’s runtime identity (service principal) and/or end users:
- `CAN USE` on the SQL warehouse
- `CAN RUN` on the Genie space
- `USE CATALOG` on the target catalog
- `USE SCHEMA` on the target schema(s)
- `SELECT` on the governed tables used by:
  - the dashboard sections serving table
  - the Genie space’s configured tables
  - the Marketplace dataset (if used)

---

## Prerequisites

### For mock-only demo (no Databricks dependencies)
- Python 3 environment with dependencies installed
- Frontend build artifacts available (either prebuilt or built locally)

### For real Databricks-backed demo
- A Databricks workspace with:
  - Unity Catalog enabled
  - A SQL warehouse available for Statement Execution
  - A Genie space configured over the governed tables
  - Marketplace dataset installed (optional; only needed for market context endpoint)
- Identity and permissions:
  - App service principal (for deployed app) with required UC/warehouse/Genie grants
  - Optional: user authorization enabled with required scopes if running Genie “as user”

### For automated setup/teardown
- Authenticated Databricks CLI profile or ambient auth in a Databricks job/notebook context
- Ability to create UC objects (catalog/schema/tables) in the target environment

---

## Configuration model (placeholders)

The solution is parameterized via environment variables / bundle variables. Use placeholders such as:

- `{warehouse_id}`: SQL warehouse id
- `{catalog}`: Unity Catalog catalog
- `{schema}`: Unity Catalog schema for serving + gold tables (or separate schemas if you choose)

The app also supports toggling:
- Mock vs real backend
- Genie identity mode (app identity vs user token)

---

## What to highlight in a demo (recommended talk track)

1. **One governed view**: the UI is driven by a single governed “dashboard sections” serving table (or snapshot in mock mode).
2. **Governance + explainability**: Genie answers include an ontology panel showing which governed entities were used and their lineage.
3. **Treasury workflows**:
   - Liquidity ratios and stress paths
   - ALM sensitivity and hedging narrative
   - CCAR-style capital projection
   - ALCO limits, decisions, and pre-read generation
4. **External context**: market rates pulled from Marketplace (when enabled).
5. **Operational pattern**: intraday settlement / payment rails monitoring (represented in the demo payload; real streaming ingestion is not implemented in this repo).

---

## Appendix: repo-grounded implementation notes (non-exhaustive)

- The frontend reads the new tab sections directly from the raw `/api/dashboard` payload; a legacy adapter exists but is intentionally non-blocking.
- The backend uses the SQL Statement Execution API for:
  - Reading the serving table in real mode
  - Querying Marketplace rates in real mode
- Genie integration uses the Genie Conversation API and supports:
  - New conversations and follow-ups
  - Suggested questions parsing
  - Query result retrieval for attachments (when available)
- Lineage explainability prefers a materialized lineage snapshot table; if unavailable, it falls back to a curated mapping.

---

*End of TECHNICAL_OVERVIEW.md*