# Buy-Side CFO Demo Hub — Technical Overview

> **Sub-industry:** Wealth & Asset Management / Alternative Investments (`wam_altinv`)
> **Demo Guild:** FINS Demo Guild — General Reference

---

## 1. Purpose & Narrative

The **Buy-Side CFO Demo Hub** is a thin, governed launcher application that unifies three independent buy-side Office-of-the-CFO demos under a single entry point. Rather than presenting each demo in isolation, the hub frames the complete CFO narrative:

| Module | Persona | Core Job |
|--------|---------|----------|
| **Fund Operations** | Fund Ops · COO | Get the numbers right — NAV, reconciliation, attribution |
| **LP / Investor Reporting** | Investor Relations · Fund Reporting | Get the right numbers to the right people — governed LP letters |
| **FP&A & Forecasting** | FP&A · Finance | Run the business on those numbers — actuals, unit economics, scenarios |

The through-line is consistency: all three demos draw from the same governed Lakehouse, so the numbers Fund Operations produces are the same numbers LP Reporting delivers and FP&A plans on. The hub makes that story visible before a customer opens any individual demo.

> **Note on scope:** The hub itself is a launcher and registry — it does *not* contain the Fund Operations, LP Reporting, or FP&A demo logic. Those live in separate repositories with their own lifecycles. The hub hyperlinks to their deployed Databricks Apps.

---

## 2. Databricks Products Used

| Product | Role in This Demo |
|---------|-------------------|
| **Databricks Apps** | Hosts the hub as a first-class, OAuth-secured web application; injects credentials and resource references at runtime |
| **Unity Catalog** | Governs the demo registry table (schema, table, lineage, access control); provides deep-link URLs surfaced in the hub footer |
| **Serverless SQL Warehouse** | Executes queries against the registry table from the FastAPI backend; attached to the app as a named resource |
| **Databricks Asset Bundles (DABs)** | Declares and deploys the app, its resource bindings (SQL warehouse), and all bundle variables in a single portable `databricks.yml` |
| **Databricks SDK (Python)** | Unified authentication layer — service-principal OAuth when deployed as an app, CLI profile locally; used by both the backend and setup/teardown scripts |

> **Products referenced in the registry data (member demos, not the hub itself):** Delta Lake, Lakeflow, AI/BI, Genie, Delta Sharing, Agent Bricks, Model Serving. These appear as "POWERED BY" chips on each card, sourced from the `powered_by` column of the registry table.

---

## 3. Architecture

### 3.1 High-Level Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Databricks Platform                          │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │                   Databricks App (Hub)                       │   │
│  │                                                              │   │
│  │  ┌─────────────────────┐   ┌──────────────────────────────┐ │   │
│  │  │  React 18 SPA        │   │  FastAPI Backend             │ │   │
│  │  │  (Vite + Tailwind)   │◄──│  (uvicorn, port 8000)        │ │   │
│  │  │                      │   │                              │ │   │
│  │  │  ModuleCard ×3        │   │  GET /api/demos              │ │   │
│  │  │  WorkspaceLinks       │   │  GET /api/workspace-links    │ │   │
│  │  │                      │   │  GET /api/me                 │ │   │
│  │  └─────────────────────┘   │  GET /api/health             │ │   │
│  │                             │                              │ │   │
│  │                             │  TTL result cache (5 min)    │ │   │
│  │                             │  Connection pool (size 2)    │ │   │
│  │                             └──────────────┬───────────────┘ │   │
│  └────────────────────────────────────────────│─────────────────┘   │
│                                               │ Databricks SQL      │
│                                               │ Connector           │
│  ┌────────────────────────────────────────────▼─────────────────┐   │
│  │              Serverless SQL Warehouse                        │   │
│  │              (attached as app resource)                      │   │
│  └────────────────────────────────────────────┬─────────────────┘   │
│                                               │ SQL query           │
│  ┌────────────────────────────────────────────▼─────────────────┐   │
│  │                    Unity Catalog                             │   │
│  │                                                              │   │
│  │   {catalog}.{schema}.demo_registry                           │   │
│  │   ┌──────────────────────────────────────────────────────┐  │   │
│  │   │ card_no │ slug │ title │ tagline │ app_url │ status   │  │   │
│  │   │ persona │ description │ powered_by                   │  │   │
│  │   └──────────────────────────────────────────────────────┘  │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘

         │ Launch demo →          │ Launch demo →          │ Launch demo →
         ▼                        ▼                        ▼
  ┌─────────────┐         ┌──────────────┐         ┌──────────────┐
  │ Fund Ops    │         │ LP Reporting │         │ FP&A         │
  │ Databricks  │         │ Databricks   │         │ Databricks   │
  │ App         │         │ App          │         │ App          │
  │ (separate   │         │ (separate    │         │ (separate    │
  │  repo)      │         │  repo)       │         │  repo)       │
  └─────────────┘         └──────────────┘         └──────────────┘
```

### 3.2 Data Flow

```
Setup script
    │
    ├─► SQL bootstrap scripts ──► Unity Catalog schema (CREATE IF NOT EXISTS)
    │                          ──► demo_registry table (CREATE OR REPLACE + INSERT)
    │
    ├─► npm build ──────────────► React SPA static assets (bundled into app source)
    │
    └─► databricks bundle deploy ► Databricks App registered + SQL warehouse bound
                                 ► App started (uvicorn)

Runtime (per request)
    Browser ──► Databricks App (OAuth-gated)
                    │
                    ├─► GET /api/me        ◄── identity headers injected by Apps platform
                    │
                    ├─► GET /api/demos     ──► TTL cache check
                    │                              │ cache miss
                    │                              ▼
                    │                         SQL Warehouse
                    │                              │
                    │                              ▼
                    │                         Unity Catalog: demo_registry
                    │                              │
                    │                         rows → JSON → ModuleCard ×3
                    │
                    └─► GET /api/workspace-links ──► deep-links into UC schema explorer
                                                      and SQL editor (host from SDK config)
```

### 3.3 Fallback Behaviour

The backend embeds a static fallback registry (three hard-coded card definitions). If the Unity Catalog table is unreachable (e.g., warehouse cold-start, first boot before setup completes), the `/api/demos` endpoint returns the fallback list and marks `source: "fallback"` in the response. The hub never renders blank.

---

## 4. Component Breakdown

### 4.1 Databricks App

- Declared in the Asset Bundle as a named app resource.
- Source code path points to the `app/` directory (backend + built frontend static assets).
- The SQL warehouse is attached as a **named app resource** (`sql-warehouse`); its ID is injected into the backend at runtime via an environment variable (`valueFrom` binding) — no warehouse ID is hardcoded.
- The platform injects `DATABRICKS_HOST` and OAuth credentials automatically; the backend uses these for both SQL connectivity and identity resolution.
- Authentication for end users is handled entirely by the Databricks Apps platform (SSO/OAuth); the backend reads forwarded identity headers to display the signed-in user's name and initials.

### 4.2 FastAPI Backend

- Serves the compiled React SPA as static files (catch-all route).
- Exposes four JSON endpoints:
  - **`/api/health`** — liveness check; returns catalog/schema config and deployment context.
  - **`/api/me`** — resolves the signed-in user from Apps identity headers; returns display name, email, initials.
  - **`/api/demos`** — queries the Unity Catalog registry table; returns card data for the three module cards. Falls back to built-in definitions if the table is unavailable.
  - **`/api/workspace-links`** — constructs deep-links into the Unity Catalog schema explorer and SQL editor for the current workspace.
- Maintains a small connection pool (size 2) to the SQL warehouse and a 5-minute TTL result cache; the registry rarely changes, so navigation is instant after the first load.

### 4.3 React Frontend

- Built with React 18, Vite, and Tailwind CSS using a shared design token system consistent with the broader CFO demo suite.
- Two primary components:
  - **ModuleCard** — renders one demo card (title, persona, tagline, description, status badge, "POWERED BY" product chips, and a "Launch demo →" link that opens the target app in a new tab).
  - **WorkspaceLinks** — renders footer deep-links into the Unity Catalog schema and SQL editor, so a technical viewer can inspect the governed registry that powers the hub.
- The frontend fetches card data from `/api/demos` at load time; no data is baked into the build.

### 4.4 Unity Catalog — Demo Registry Table

The single governed table in `{catalog}.{schema}` is the source of truth for the hub's content:

| Column | Type | Purpose |
|--------|------|---------|
| `card_no` | INT | Display order |
| `slug` | STRING | Demo identifier |
| `title` | STRING | Card heading |
| `persona` | STRING | Primary user persona |
| `tagline` | STRING | One-line hook |
| `description` | STRING | Card body copy |
| `app_url` | STRING | Live Databricks App URL for the member demo |
| `status` | STRING | `live` or `coming_soon` |
| `powered_by` | STRING | Comma-separated Databricks product names |

Adding or retiring a demo is a single row change — no code change, no redeployment of the hub.

### 4.5 Databricks Asset Bundle

- Defined in `databricks.yml` at the repo root.
- Parameterised via bundle variables: catalog, schema, warehouse ID, app name — all supplied at deploy time; no workspace URL or resource ID is hardcoded.
- Target workspace is resolved from the Databricks CLI profile (`-p <profile>`), making the bundle portable across workspaces.
- Supports a `dev` target (development mode, default).

---

## 5. Setup & Teardown

### 5.1 One-Command Setup

A Python setup script orchestrates the full deployment in three idempotent steps:

1. **Registry bootstrap** — runs SQL scripts against the target warehouse to create the schema (`CREATE SCHEMA IF NOT EXISTS`) and populate the registry table (`CREATE OR REPLACE TABLE` + `INSERT`). Template tokens (`{{CATALOG}}`, `{{SCHEMA}}`, `{{WORKSPACE_ID}}`) are substituted at runtime.
2. **Frontend build** — runs `npm install` and `npm run build` in the frontend directory, producing static assets consumed by the backend.
3. **Bundle deploy + run** — executes `databricks bundle deploy` followed by `databricks bundle run` with all variable flags, registering and starting the app.

The setup is safe to re-run; all SQL uses `CREATE OR REPLACE` / `IF NOT EXISTS`, and bundle operations are idempotent.

### 5.2 One-Command Teardown

A Python teardown script removes all resources with no orphans:

1. `databricks bundle destroy` — removes the app and bundle-managed resources.
2. `DROP SCHEMA … CASCADE` — removes the Unity Catalog schema and registry table.
3. Optionally `DROP CATALOG … CASCADE` — only if the catalog is dedicated to this demo (opt-in flag).

A clean workspace can run **setup → teardown → setup** and end in a working state.

---

## 6. Authentication & Security

| Context | Mechanism |
|---------|-----------|
| Deployed app (end users) | Databricks Apps platform SSO/OAuth — no credentials in app code |
| Deployed app (backend → SQL warehouse) | Service principal OAuth injected by the Apps platform via `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` environment variables |
| Local development (backend → SQL warehouse) | Databricks CLI profile (`~/.databrickscfg`) |
| Setup/teardown scripts | Databricks CLI profile passed via `--profile` flag |

The `sdk_config()` helper in the backend detects the deployment context automatically: if `DATABRICKS_APP_PORT` or `DATABRICKS_CLIENT_ID` is set, it uses injected credentials; otherwise it falls back to the CLI profile.

---

## 7. Local Development

```bash
# Terminal 1 — backend (requires DATABRICKS_CONFIG_PROFILE or injected credentials)
pip install -r app/requirements.txt
uvicorn app.backend.app:app --reload --port 8000

# Terminal 2 — frontend (proxies /api/* to localhost:8000)
cd app/frontend
npm install
npm run dev        # served at http://localhost:5173
```

The Vite dev server proxies all `/api` requests to the local FastAPI backend, so the full stack runs locally without any platform-specific configuration beyond a valid Databricks CLI profile and a reachable SQL warehouse.

---

## 8. Prerequisites

| Requirement | Notes |
|-------------|-------|
| Databricks workspace with Apps enabled | The hub is deployed as a Databricks App |
| Databricks CLI authenticated | `databricks auth login --host <host> --profile <profile>` |
| Serverless SQL Warehouse | Warehouse ID required at deploy time; no default |
| Unity Catalog enabled | Required for the governed registry schema and table |
| Permissions | `CREATE SCHEMA` / `CREATE TABLE` on the target catalog; `CAN_USE` on the SQL warehouse; permission to create and run Databricks Apps |
| Node.js 18+ / npm | Required to build the React frontend during setup |
| Python 3.9+ | Required for the backend and setup/teardown scripts |
| Databricks Asset Bundles CLI | `databricks bundle` commands used by setup/teardown |

---

## 9. What This Demo Does Not Include

The following capabilities are **referenced** in the registry data (as products showcased by the member demos) but are **not implemented** in the hub itself:

- **Lakeflow / Delta Live Tables pipelines** — no data ingestion or transformation pipelines in this repo.
- **MLflow / Model Serving** — no ML models or model endpoints.
- **Vector Search** — no vector index or semantic search.
- **Genie / AI/BI** — no natural-language query interface.
- **Agent Bricks / multi-agent orchestration** — no agent workflows.
- **Delta Sharing** — no cross-workspace or external data sharing.

These capabilities live in the three member demo repositories. The hub's role is solely to frame, govern, and launch those demos from a single, consistent entry point.