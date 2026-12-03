# Technical Overview — Agentic Controller Workbench (CFO Office)

## Purpose & demo storyline (banking/payments)

This demo showcases a **GL-to-Risk reconciliation workbench** for CFO-office controllers in banking. It focuses on how **data breaks** between Finance (General Ledger) and Risk systems can **inflate Risk-Weighted Assets (RWA)** and trap regulatory capital, and how teams can drive each break to resolution using an **AI-assisted, maker-checker workflow** with a complete audit trail.

All data in this repo is **fully synthetic**.

---

## What’s in the solution (high level)

The solution is deployed as a **Databricks App** with:

- A **React** single-page UI (pre-built and shipped with the repo)
- A **FastAPI** backend that:
  - Reads/writes **immutable facts** in **Unity Catalog** via a **SQL Warehouse**
  - Stores **mutable workflow state** in **Lakebase (Postgres)**
  - Uses **Databricks Foundation Model APIs** for AI-assisted investigation and recommendations
  - Uses **Databricks Vector Search** to ground AI proposals on a “resolved breaks” knowledge base

It demonstrates:
- Governed “golden source” reference data in Unity Catalog
- Deterministic break detection logic (rule-based reconciliation)
- Human-in-the-loop approvals (maker-checker)
- Close-the-loop remediation (“fix at source” + re-detect)
- Persisted auditability of actions, evidence checks, and AI outputs

---

## Databricks products used

### 1) Databricks Apps
- Hosts the end-user workbench UI and backend as a single deployable application.
- The app runs a **FastAPI** service and serves a built React frontend.

**Why it matters:** Provides a governed, workspace-native way to deliver an interactive controller workflow without external hosting.

---

### 2) Unity Catalog (governance + system of record for facts)
Unity Catalog stores the **immutable** datasets used for:
- Position snapshots (GL vs Risk)
- Golden-source reference/config tables
- Reconciliation outputs (breaks + trend)
- A resolved-break knowledge base used for AI grounding

The app’s service principal requires UC privileges (granted during deployment):
- `USE CATALOG`
- `USE SCHEMA`, plus `SELECT` and `MODIFY` on the demo schema

**Note:** This repo intentionally separates **immutable facts (UC)** from **mutable workflow state (Lakebase)**.

---

### 3) Databricks SQL Warehouse (Statement Execution API)
The backend queries Unity Catalog using the **SQL Statement Execution API** against a configured SQL warehouse.

**Why it matters:** Enables low-latency, governed SQL access from the app backend without requiring a Spark cluster.

---

### 4) Lakebase (Postgres)
Lakebase stores **mutable operational state** for the maker-checker workflow, including:
- Current break state
- Transition history (append-only)
- Comments
- Users and role permissions
- AI proposals and AI advice logs
- Upload provenance
- Detection run history

The backend:
- Resolves the Lakebase host via the Databricks SDK (by instance name)
- Generates short-lived DB credentials at runtime
- Runs migrations on startup to create/upgrade the workflow schema

**Important:** The app must have a **Lakebase “database” resource binding** with `CAN_CONNECT_AND_CREATE` permission; UC grants alone are not sufficient for the app to connect.

---

### 5) Databricks Vector Search
Vector Search is used to ground AI proposals on a **resolved-break knowledge base** stored in Unity Catalog.

- A Vector Search endpoint is created (if missing)
- A **DELTA_SYNC** index is created over the knowledge base table
- The index embeds a text column using an embedding model endpoint

**Why it matters:** Provides retrieval grounding so AI proposals can cite similar resolved cases and reduce hallucinations.

---

### 6) Databricks Model Serving (Foundation Model APIs)
The app calls Databricks-hosted model endpoints for:
- **LLM reasoning / tool-calling investigation**
- **Embeddings** used by Vector Search

The setup scripts **verify** that required endpoints exist, but do **not** create them (they are treated as workspace prerequisites).

---

## What is *not* present in this repo (explicitly)

- **Lakeflow Pipelines / Delta Live Tables**: not implemented here. Break detection is executed via SQL logic invoked by the app/backend rather than a managed pipeline.
- **MLflow Tracking / Model Registry**: not used for training or registering custom models in this demo.
- **Genie**: not used.
- **Databricks Workflows (Jobs)**: not defined as a scheduled job in this repo; detection runs are triggered from the app/API (and can be treated as “nightly” conceptually).

---

## Data model & medallion-style layering (conceptual)

Although the repo does not implement a formal Lakeflow medallion pipeline, the tables align naturally to a medallion pattern:

- **Bronze (raw-ish snapshots / feeds):**
  - GL positions snapshot
  - Risk positions snapshot
  - Evidence tables (e.g., GL entries, payment history)
  - Golden-source reference/config tables (FX, counterparty master, risk weight config, collateral register, facility terms, credit status)

- **Silver (reconciled joins / rule evaluation):**
  - The detection logic builds a joined view of GL + Risk + golden sources and evaluates break rules.

- **Gold (business outputs):**
  - Reconciliation breaks table (current break population)
  - Break trend table (aggregations for dashboarding)
  - Resolved-break knowledge base (curated + live resolutions) used for retrieval grounding

**Workflow state is operational (Lakebase), not medallion.**

---

## End-to-end data flow

1. **Seed data creation (setup scripts)**
   - Creates a UC schema and tables
   - Loads synthetic data into UC tables
   - Creates Vector Search endpoint + DELTA_SYNC index over the resolved-break KB
   - Writes resolved configuration values into the app’s environment configuration (for deployment)

2. **Break detection**
   - Deterministic SQL rules compare Risk positions to golden sources and GL attributes.
   - Produces a stable `break_id` per `(asset_id, break_type)` so workflow state survives re-detection.
   - Writes/upserts break records into the UC breaks table.

3. **Controller workflow (maker-checker)**
   - Users triage and investigate breaks.
   - AI can propose a resolution grounded in evidence + similar resolved cases.
   - A human approver (different from the analyst) approves and either:
     - Applies a **data fix at source** (writes correction to canonical Risk position data), then re-runs detection so the break auto-resolves, or
     - Hands off to **external remediation** (no source write), and closes only after confirmation.

4. **Auditability**
   - Every transition and comment is persisted in Lakebase.
   - AI proposals and advice are persisted (including retrieval context) so the UI can reproduce what the model saw.

---

## Break types implemented

The detection logic supports these break categories:

- `COLLATERAL_GAP`: collateral exists in register but missing in Risk attachment
- `FX_MISMATCH`: Risk FX rate differs from golden FX rates
- `MISCLASSIFICATION`: Risk weight/category differs from golden risk-weight config
- `CRM_INELIGIBLE`: collateral treated as eligible in Risk but flagged ineligible in register
- `MATURITY_MISMATCH`: maturity differs between GL and Risk
- `LEI_MAPPING_GAP`: Risk LEI differs from golden counterparty master LEI

---

## Maker-checker workflow (finite-state machine)

The backend enforces a finite-state machine with terminal states such as:
- `Closed`
- `False Positive`
- `Auto-Resolved (Data Corrected)`

Key characteristics:
- **Role-based permissions** are stored in Lakebase (seeded on first startup).
- Personas are simplified to two roles:
  - `analyst`: triage/investigate/propose (and some operational actions)
  - `lead`: full authority including approve/verify/close
- **Maker-checker constraint:** approval must be performed by a different person than the one who worked/proposed the resolution.

---

## Architecture diagram (logical)

```text
[User Browser]
   |
   |  HTTPS
   v
[Databricks App]
   |-- React SPA (static assets)
   |
   |-- FastAPI backend (/api/*)
        |
        |-- Databricks SQL Warehouse (Statement Execution)
        |      -> Unity Catalog tables (facts, config, breaks, trend, KB)
        |
        |-- Lakebase (Postgres)
        |      -> workflow state, transitions, comments, users/permissions,
        |         AI logs, uploads, detection run history
        |
        |-- Foundation Model APIs (Model Serving endpoints)
        |      -> AI investigation + proposal generation + advice
        |
        |-- Vector Search
               -> retrieval over resolved-break KB (DELTA_SYNC index)
```

---

## Deployment & automation approach

### One-command deployment (recommended)
A deployment helper script provisions:
- UC schema + tables + seed data
- Vector Search endpoint + index
- Lakebase instance (created if missing)
- App creation + resource bindings (warehouse + Lakebase database binding)
- UC grants to the app service principal
- App sync + deploy, then waits for RUNNING

### Declarative deployment option (Databricks Asset Bundles)
A Databricks Asset Bundle is included to deploy the **Databricks App resource** reproducibly, including bindings for:
- SQL warehouse
- Model Serving endpoints (AI + embedding)

However, some components are **not expressible** in the bundle schema used here and are provisioned procedurally by the setup scripts:
- Lakebase instance creation
- App → Lakebase database binding (required)
- Vector Search endpoint/index
- UC table creation + data loading

---

## Prerequisites

### Workspace prerequisites
- A Unity Catalog **catalog** you can use (must already exist)
- A running **SQL Warehouse** (you need its warehouse ID)
- Availability of Databricks-hosted **Foundation Model endpoints**:
  - One LLM endpoint for reasoning/tool-calling (example: `databricks-claude-sonnet-4-5`)
  - One embedding endpoint for Vector Search (example: `databricks-gte-large-en`)
- Permissions to:
  - Create schemas/tables in the chosen catalog
  - Create/manage Vector Search endpoints (or at least create the required endpoint/index)
  - Create/connect Lakebase instances (or use an existing one)
  - Create and deploy Databricks Apps

### Local operator prerequisites
- Databricks CLI authenticated to the target workspace (profile-based auth)
- Python 3
- Git
- Node/npm only if rebuilding the frontend (otherwise the pre-built assets are used)

---

## Configuration (runtime environment)

The app reads configuration from environment variables (set in the app configuration), including:
- Unity Catalog location (catalog + schema)
- SQL warehouse ID
- Lakebase instance name + Postgres schema name
- AI model endpoint name

Use placeholders in documentation and commands, e.g.:
- `{catalog}`, `{schema}`, `{warehouse_id}`, `{lakebase_instance}`, `{pg_schema}`, `{ai_model}`, `{embedding_model}`

---

## Security & governance posture

- **No secrets are stored in the repo** for database access.
- The app authenticates as its **Databricks App service principal**.
- Lakebase credentials are generated dynamically (short-lived) via Databricks APIs.
- Unity Catalog governs access to all immutable datasets; the app is granted only the minimum required privileges for the demo schema.

---

## Operational notes for demos

- The demo includes a “reset” capability exposed via the backend API (used to restore the environment to a pristine state by reversing fixes and clearing workflow state, then re-running detection).
- Detection runs are tracked in Lakebase for audit/history and can be triggered manually from the UI/API (conceptually representing a nightly batch).

---

## Suggested use cases to position this demo

- **Regulatory capital optimization:** identify and remediate data issues that inflate RWA/CET1 consumption.
- **Finance–Risk reconciliation:** operationalize break triage between CFO controllers and risk data owners.
- **Governed AI for controls:** AI-assisted investigation with evidence grounding and human approvals.
- **Audit-ready operations:** persistent, reconstructable decision trails for internal/external audit.