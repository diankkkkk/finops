# TECHNICAL_OVERVIEW.md — fi-research-intel (Fixed Income Research Demo)

## Table of Contents
1. [Demo Purpose & Narrative](#1-demo-purpose--narrative)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Repository Structure](#3-repository-structure)
4. [Data Layer (`data/`)](#4-data-layer-data)
5. [Databricks Platform Components](#5-databricks-platform-components)
6. [Application Layer (`app/`)](#6-application-layer-app)
7. [The Four Use-Case Screens](#7-the-four-use-case-screens)
8. [Data Flow](#8-data-flow)
9. [Live Asset Registry](#9-live-asset-registry)
10. [Prerequisites & Environment Setup](#10-prerequisites--environment-setup)
11. [Deployment](#11-deployment)
12. [Known Limitations & Deferred Work](#12-known-limitations--deferred-work)

---

## 1. Demo Purpose & Narrative

**Sub-industry:** Wealth & Asset Management / Alternative Investments (`wam_altinv`)
**Use case:** Fixed Income Research
**Target customer archetype:** quant research teams at a large institutional fixed-income asset manager

**Pain addressed:** Siloed workflows on quant research teams — researchers work in disconnected tools, institutional knowledge is lost between cycles, and producing high-quality research is slow.

**Demo story arc:** A single Boeing (`BA`) fallen-angel credit event threads through all four screens:
- **2024-Q1** — Boeing door-plug incident; early NLP signals appear in EDGAR filings
- **2025-Q3** — CreditWatch negative; spread blowout begins
- **2026-06-03 (`DEMO_AS_OF`)** — IG→HY downgrade; active strategy breaches constraints; portfolio construction agent re-optimises

Microsoft (`MSFT`) serves as a stable control issuer throughout.

**Outcome demonstrated:** the per-issuer research cycle drops from ~2 weeks of manual filing review to minutes, and the NLP-augmented factor model (champion Sharpe **0.978** vs. the signal-free baseline) flags Boeing's deterioration **~2 quarters before** the IG→HY downgrade — delivered via agent-driven signal extraction, persistent research memory, automated surveillance, and natural-language portfolio construction.

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        Databricks Workspace                             │
│              (${WORKSPACE_HOST})              │
│                                                                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────────┐ │
│  │  Unity       │  │  SQL         │  │  MLflow      │  │  Model     │ │
│  │  Catalog     │  │  Warehouse   │  │  Tracking    │  │  Serving   │ │
│  │  (48 tables) │  │  747ac113…   │  │  (72 runs)   │  │  Endpoints │ │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └─────┬──────┘ │
│         │                 │                  │                │        │
│  ┌──────▼─────────────────▼──────────────────▼────────────────▼──────┐ │
│  │              Databricks App (fi-research-intel)                    │ │
│  │         Node.js/Express + React/TypeScript (AppKit)                │ │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────────┐ │ │
│  │  │ Research │ │Strategy  │ │AltSignal │ │Portfolio Construction│ │ │
│  │  │Accelerat.│ │Sentinel  │ │Engine    │ │Agent                 │ │ │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────────────────┘ │ │
│  └────────────────────────────────────────────────────────────────────┘ │
│                                                                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                 │
│  │  Genie Space │  │  Knowledge   │  │  MAS          │                 │
│  │  (SQL NL)    │  │  Assistant   │  │  Supervisor   │                 │
│  │  01f15fb7…   │  │  ka-7b4bb194 │  │  mas-188bcafe │                 │
│  └──────────────┘  └──────────────┘  └──────────────┘                 │
│                                                                         │
│  ┌──────────────┐  ┌──────────────┐                                    │
│  │  Lakebase    │  │  UC Volumes  │                                    │
│  │  (Postgres)  │  │  (filings,   │                                    │
│  │  OLTP state  │  │   staging)   │                                    │
│  └──────────────┘  └──────────────┘                                    │
└─────────────────────────────────────────────────────────────────────────┘
         ▲
         │  External data ingestion (Python scripts)
┌────────┴────────────────────────────────────────────────────────────────┐
│  FRED API (macro/spreads) · EDGAR (SEC filings) · FOMC minutes          │
│  Synthetic BA forward docs (gen_synthetic_ba_docs.py)                   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Repository Structure

```
dais-pm-workflow/
├── README.md                    # Minimal scaffold readme
├── ASSETS.md                    # Single source of truth for all live asset IDs/links
├── NEXT_STEPS.md                # Handoff/status document
│
├── data/                        # Data pipeline (Python + SQL generators)
│   ├── config.py                # Central config: catalog, schema, warehouse, dates
│   ├── run_sql.py               # SQL runner with placeholder substitution
│   ├── run_all_checks.sh        # Runs all dN_story_checks.sql; must be 105/105 green
│   ├── fetch_edgar.py           # Downloads SEC EDGAR filings to UC Volume
│   ├── fetch_fomc.py            # Downloads FOMC minutes to UC Volume
│   ├── fetch_fred.py            # Downloads FRED macro data (credit spreads, yields)
│   ├── gen_synthetic_ba_docs.py # Generates synthetic Boeing forward documents
│   └── sql/                     # Ordered SQL generators (D1–D10) + story checks
│       ├── d1_*.sql             # Dimension tables
│       ├── d2_*.sql             # Bronze macro/FOMC
│       ├── d3_*.sql             # Silver pricing/risk/arcs
│       ├── d4_*.sql             # Bronze documents
│       ├── d5_*.sql             # NLP signals (sentiment, events, agreement)
│       ├── d6_*.sql             # Factor model, watchlist, backtest
│       ├── d7_*.sql             # MLflow experiment tables
│       ├── d8_*.sql             # Strategy book, breach/drift metrics
│       ├── d9_*.sql             # Optimizer inputs/outputs
│       ├── d10_*.sql            # Narrative, alerts, citations
│       ├── dN_story_checks.sql  # Per-phase assertion gates
│       ├── story_assertions.sql # Master assertion suite
│       └── demo_dryrun.sql      # End-to-end dry-run query
│
├── notebooks/
│   ├── s3_mlflow_altsig.py      # 72-run MLflow sweep; registers UC model @Champion
│   └── s3_mlflow_altsig_test.py # Verification: loads @Champion and scores
│
├── plans/
│   ├── 00_master_plan.md        # Overall demo plan
│   ├── 01_data_generation.md    # Data pipeline plan (D0–D11)
│   ├── 02_agent_buildout.md     # Agent/Genie/KA/MAS plan
│   ├── 03_app_buildout.md       # App build plan with A0–A6 checklist
│   └── RECON_findings.md        # Workspace recon findings
│
└── app/                         # Databricks App (AppKit)
    ├── databricks.yml           # Databricks Asset Bundle definition
    ├── app.yaml                 # App runtime config (env var bindings)
    ├── appkit.plugins.json      # AppKit plugin declarations
    ├── package.json             # Node.js dependencies
    ├── server/                  # Express backend
    │   ├── server.ts            # Entry point
    │   └── routes/
    │       ├── mas-chat.ts      # SSE proxy to MAS supervisor endpoint
    │       ├── escalations.ts   # Lakebase-backed maker-checker workflow
    │       └── lakebase/
    │           └── todo-routes.ts  # Lakebase CRUD routes
    ├── client/                  # React frontend
    │   ├── src/
    │   │   ├── App.tsx          # Router + Layout
    │   │   ├── main.tsx         # React root (ThemeProvider, ErrorBoundary)
    │   │   ├── components/      # Shared UI components
    │   │   │   ├── ArchitectureBar.tsx  # "Live on Databricks" deep-link chips
    │   │   │   ├── Sidebar.tsx
    │   │   │   ├── TopBar.tsx
    │   │   │   ├── SupervisorChat.tsx   # MAS streaming chat widget
    │   │   │   └── ThemeToggle.tsx
    │   │   ├── data/
    │   │   │   └── screens.ts   # Screen registry (metadata, arch chips, roles)
    │   │   ├── lib/
    │   │   │   ├── assets.ts    # Live asset IDs + deep-link URLs
    │   │   │   ├── masChat.ts   # SSE streaming hook for MAS supervisor
    │   │   │   ├── appstate.ts  # Lakebase client (saved experiments, audit log)
    │   │   │   └── escalations.ts  # Lakebase escalation maker-checker client
    │   │   └── pages/
    │   │       ├── home/HomePage.tsx
    │   │       ├── research/ResearchAcceleratorPage.tsx
    │   │       ├── sentinel/StrategySentinelPage.tsx
    │   │       ├── altsig/AltSignalEnginePage.tsx
    │   │       ├── construction/PortfolioConstructionPage.tsx
    │   │       ├── genie/GeniePage.tsx
    │   │       ├── analytics/AnalyticsPage.tsx
    │   │       ├── lakebase/LakebasePage.tsx
    │   │       └── files/FilesPage.tsx
    │   └── public/              # Favicons, PWA manifest
    └── config/
        └── queries/             # Named SQL query files (≈25 files)
```

---

## 4. Data Layer (`data/`)

### 4.1 Configuration

`data/config.py` is the single source of truth for:
- `FI_CATALOG` — Unity Catalog catalog name (default: `state_street_demo_catalog`)
- `FI_SCHEMA` — schema name (default: `fi_demo`)
- `FI_WAREHOUSE_ID` — SQL Warehouse ID
- `FI_PROFILE` — Databricks CLI profile
- `DEMO_AS_OF` — the "today" anchor date (default: `2026-06-03`)
- `START_DATE` — historical start of the time series

All SQL files use placeholders (`{{ns}}`, `{{vol}}`, `{{demo_as_of}}`, `{{start_date}}`) that `run_sql.py` substitutes at execution time. Override any value via environment variable.

### 4.2 External Data Fetchers

| Script | Source | Destination | Notes |
|--------|--------|-------------|-------|
| `fetch_fred.py` | FRED API | UC Volume `staging/` → `bronze_macro_daily` | Credit spreads (IG/HY OAS), Treasury yields |
| `fetch_fomc.py` | Federal Reserve website | UC Volume `filings/fomc/` → `bronze_fomc` | FOMC meeting minutes |
| `fetch_edgar.py` | SEC EDGAR | UC Volume `filings/edgar/` → `bronze_documents` | 8-K, 10-K for 28 issuers; ~30 min; uses declared User-Agent |
| `gen_synthetic_ba_docs.py` | Synthetic generation | UC Volume `filings/synthetic/` → `bronze_documents` | Boeing forward-looking documents for the demo arc |

### 4.3 SQL Build Pipeline (D1–D10)

The pipeline is strictly ordered. Each phase has a `dN_story_checks.sql` gate that must pass before proceeding. The full suite is 105 assertions, all green as of `2026-06-03`.

| Phase | Files | Output tables | Description |
|-------|-------|---------------|-------------|
| **D1** | `d1_dim_*.sql` | `dim_issuer`, `dim_bond`, `dim_date`, `dim_strategy`, `dim_benchmark` | Dimension tables — 28 issuers across 