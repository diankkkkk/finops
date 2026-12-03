# ARCHITECTURE.md — fi-research-intel (Fixed Income Research Intelligence Platform)

> **Demo:** `fi-research` · Sub-industry: WAM / Alternative Investments · Use case: Fixed Income Research
> **Submitter:** michael.harrington@databricks.com
> **Target workspace:** `${WORKSPACE_HOST}`
> **Unity Catalog namespace:** `state_street_demo_catalog.fi_demo`

---

## 1. Purpose and Pain Point

Quant research teams at fixed-income asset managers (the demo persona is a large institutional asset manager) operate in **siloed workflows**: credit analysts, quant researchers, and portfolio managers each maintain separate tooling, and institutional knowledge is lost between research cycles. This demo shows how Databricks collapses those silos into a single governed platform — taking the per-issuer research cycle from ~2 weeks of manual filing review to minutes, with the NLP-augmented factor model (champion Sharpe 0.978 vs. the signal-free baseline) flagging credit deterioration ~2 quarters before the rating downgrade — by combining structured credit data (spreads, fundamentals, ratings), unstructured company filings (SEC EDGAR 8-K/10-K, FOMC minutes), and internal model results (MLflow experiments, factor model outputs) under one roof.

---

## 2. High-Level Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        EXTERNAL / RAW DATA SOURCES                              │
│  FRED API (macro/spreads)  │  SEC EDGAR (8-K, 10-K)  │  FOMC minutes (PDFs)    │
│  Synthetic BA forward docs │  Internal model results  │                         │
└────────────┬───────────────┴──────────┬──────────────┴──────────────────────────┘
             │  fetch_fred.py           │  fetch_edgar.py / fetch_fomc.py
             │  fetch_fomc.py           │  gen_synthetic_ba_docs.py
             ▼                          ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                    UNITY CATALOG  ·  state_street_demo_catalog.fi_demo          │
│                                                                                 │
│  UC Volumes                                                                     │
│  ┌──────────────────────┐  ┌──────────────────────┐                            │
│  │  fi_demo.filings     │  │  fi_demo.staging      │                            │
│  │  (EDGAR/FOMC/synth   │  │  (CSV/Parquet handoff)│                            │
│  │   PDFs & text)       │  └──────────────────────┘                            │
│  └──────────────────────┘                                                       │
│                                                                                 │
│  Delta Tables  (48 tables, build order D1 → D10)                                │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │ D1 Dimensions                                                            │   │
│  │   dim_issuer · dim_bond · dim_date · dim_strategy · dim_benchmark        │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D2 Market & Macro (Bronze)                                               │   │
│  │   bronze_macro_daily · bronze_fomc                                       │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D3 Pricing / Risk / Arcs (Bronze + Silver)                               │   │
│  │   silver_issuer_spread_daily · bronze_fundamentals_quarterly             │   │
│  │   bronze_rating_actions · bronze_case_studies                            │   │
│  │   bronze_bond_pricing_daily · bronze_cds_daily · bronze_equity_daily     │   │
│  │   silver_bond_curve_daily · silver_distance_to_default_daily             │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D4 Documents (Bronze)                                                    │   │
│  │   bronze_documents  (pointers into fi_demo.filings volume)               │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D5 NLP Signals (Silver)                                                  │   │
│  │   silver_extracted_sentiment · silver_categorized_events                 │   │
│  │   silver_cross_source_agreement · silver_signal_features_daily           │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D6 Factor Model / Watchlist / Backtest (Gold)                            │   │
│  │   gold_factor_model_predictions_daily · gold_factor_model_params         │   │
│  │   gold_factor_model_metrics · gold_factor_model_lift_by_sector           │   │
│  │   gold_factor_model_lift_by_rating · gold_factor_model_lift_daily        │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D7 MLflow Experiments                                                    │   │
│  │   (experiment grid table; 72-run AltSig factor sweep)                    │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D8 Strategy / Breach                                                     │   │
│  │   gold_metrics_drift · gold_strategy_book                                │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D9 Optimizer                                                             │   │
│  │   opt_inputs · opt_summary  (portfolio construction results)             │   │
│  ├──────────────────────────────────────────────────────────────────────────┤   │
│  │ D10 Narrative / Alerts                                                   │   │
│  │   gold_alerts_citations · gold_narrative                                 │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                 │
│  UC Model Registry                                                              │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │  fi_altsig_factor_model  v1  @Champion                                   │   │
│  │  (IG_plus_HY · 90d · blended · NLP-on · Sharpe 0.978)                   │   │
│  │  Registered from MLflow exp_001 · experiment id 4330284198004323         │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────┘
             │                          │                          │
             ▼                          ▼                          ▼
┌────────────────────┐   ┌──────────────────────────┐   ┌─────────────────────────┐
│  DBSQL Warehouse   │   │  AI / AGENT LAYER         │   │  LAKEBASE (Postgres)    │
│  id: 747ac113…     │   │                           │   │  project: stt-demo-     │
│                    │   │  Genie Space              │   │  lakebase-prj           │
│  Executes all      │   │  "FI Credit Signal        │   │  branch: production     │
│  app/config/       │   │   Explorer (fi_demo)"     │   │                         │
│  queries/*.sql     │   │  id: 01f15fb765…          │   │  Tables (OLTP):         │
│  via AppKit        │   │                           │   │  saved_experiments      │
│  Analytics plugin  │   │  Knowledge Assistant      │   │  audit_log              │
│                    │   │  fi-demo-credit-filings   │   │  escalations            │
│                    │   │  ka-7b4bb194-endpoint     │   │  approvals              │
│                    │   │                           │   │                         │
│                    │   │  MAS Supervisor Agent     │   │  Accessed via AppKit    │
│                    │   │  supervisor-agent-…       │   │  Lakebase plugin        │
│                    │   │  mas-188bcafe-endpoint    │   │  (PGHOST / PGDATABASE   │
│                    │   │                           │   │   injected at runtime)  │
└────────────────────┘   └──────────────────────────┘   └─────────────────────────┘
             │                          │                          │
             └──────────────────────────┼──────────────────────────┘
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                  DATABRICKS APP  ·  fi-research-intel                           │
│                  https://fi-research-intel-7474659550336318.aws.databricksapps.com│
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐   │
│  │  Express Server  (Node.js / TypeScript)  ·  dist/server.js              │   │
│  │                                                                         │   │
│  │  Routes:                                                                │   │
│  │    POST /api/mas-chat          → SSE proxy → MAS supervisor endpoint    │   │
│  │    GET/POST /api/escalations/* → Lakebase escalation workflow           │   │
│  │    GET/POST /api/saved-experiments → Lakebase saved experiments         │   │
│  │    GET /api/audit-log          → Lakebase audit log                     │   │
│  │    GET  /api/lakebase/todos    → Lakebase todo routes (scaffold)        │   │
│  │    Static file serving + Vite dev proxy                                 │   │
│  └─────────────────────────────────────────────────────────────────────────┘   │
│                                                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐   │
│  │  React SPA  (Vite + TypeScript + Tailwind + shadcn/ui)                  │   │
│  │                                                                         │   │
│  │  Pages / Screens:                                                       │   │
│  │  /           HomePage          — 2×2 use-case card grid                 │   │
│  │  /research   ResearchAcceleratorPage  — S1: research memory + MLflow    │   │
│  │  /sentinel   StrategySentinelPage     — S2: Boeing credit breach        │   │
│  │  /altsig     AltSignalEnginePage      — S3: NLP signal engine           │   │
│  │  /construction PortfolioConstructionPage — S4: optimizer agent          │   │
│  │  (+ /analytics, /genie, /files, /lakebase scaffold pages)               │   │
│  │                                                                         │   │
│  │  Shared components:                                                     │   │
│  │    Sidebar · TopBar · ArchitectureBar · SupervisorChat · ThemeToggle    │   │
│  │                                                                         │   │
│  │  Client libs:                                                           │   │
│  │    masChat.ts   — SSE streaming to /api/mas-chat                        │   │
│  │    appstate.ts  — Lakebase saved-experiments + audit-log client         │   │
│  │    escalations.ts — Lakebase maker-checker escalation client            │   │
│  │    assets.ts    — Live asset URL registry (mirrors ASSETS.md)           │   │
│  └─────────────────────────────────────────────────────────────────────────┘   │
│                                                                                 │
│  AppKit Plugins active (appkit.plugins.json):                                   │
│    analytics · files · genie · lakebase · server · serving (declared)          │
└─────────────────────────────────────────────────────────────────────────────────┘
             │
             ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  LAKEVIEW DASHBOARD  (consolidated, all 4 screens)                              │
│  "FI · Credit Intelligence Platform"                                            │
│  id: 01f15fbda78819d9a3b72b809bd1803f                                           │
│  (separate from the app; used for standalone demo / executive view)             │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Repository Structure

```
dais-pm-workflow/
├── ASSETS.md                  # Single source of truth for all live asset IDs + links
├── NEXT_STEPS.md              # Handoff / resume-from-here notes
├── README.md                  # Repo scaffold readme
│
├── data/                      # Data pipeline — Python generators + SQL scripts
│   ├── config.py              # Central config: catalog, schema, warehouse, dates
│   ├── run_sql.py             # SQL runner with {{ns}}/{{vol}}/{{demo_as_of}} substitution