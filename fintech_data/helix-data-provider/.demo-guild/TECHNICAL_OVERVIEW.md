# Helix — AI-Native Financial Data Provider on Databricks

## Technical Overview

---

## 1. What This Demo Is

**Helix** is a fictional financial data provider — modeled on a global market-data, index, and analytics vendor — built end-to-end on Databricks and served as a subscriber-facing web application on Databricks Apps. It demonstrates what a modern data-provider business looks like when Databricks is the entire platform stack: governed data products in Unity Catalog, metric views as the single definition of every measure, Genie for natural-language access, Vector Search over research content, AI/BI dashboards, and a subscriber-facing app with an embedded AI assistant.

**Target audience:** FinTech / data-provider accounts (index providers, ratings agencies, market-data and research vendors) and the FINS SAs who sell to them.

**Core pain addressed:** A data publisher ships the same data through many channels (feeds, files, portals, marketplaces, AI agents), each with its own copy, its own metric definitions, and its own entitlement logic. Helix demonstrates one governed copy serving all channels, with the same metric definition resolving identically across every surface, and a complete audit trail for both data reads and AI-generated answers.

---

## 2. Databricks Products Used

| Product | Role in the Demo |
|---|---|
| **Unity Catalog** | Governs all tables, metric views, and Vector Search indexes; enforces entitlements for the app service principal; provides lineage and audit |
| **UC Metric Views** | Six governed measures (OAS spreads, yield curve, policy rate, bank net income, sector YTD return, dividend yield) defined once and consumed identically by Genie, dashboards, SQL, and AI agents via `MEASURE()` |
| **Serverless SQL Warehouse** | Executes all SQL from the app (Statement Execution API), powers Genie spaces and AI/BI dashboards |
| **AI/BI Genie** | Four curated natural-language workspaces (Bond Risk, Equity Markets, Stress Testing & Capital, Research & Insights) exposed via the Genie Conversation API; curation (instructions, trusted SQL, join specs, sample questions) is version-controlled and deployed programmatically |
| **AI/BI Dashboards** | Four certified dashboards (Bond Risk, Equity Markets, Stress Testing, Research) embedded in the app via the `/embed/dashboardsv3` iframe with viewer workspace SSO |
| **Mosaic Vector Search** | Delta-sync index over analyst research notes (hybrid search + managed reranker); second index over a unified search corpus (companies, products, models, research) backing the topbar AI search |
| **Databricks Apps** | Hosts the Next.js subscriber-facing application; the app service principal authenticates via auto-injected credentials; no PAT in configuration |
| **Foundation Model APIs / Model Serving** | Claude Sonnet endpoint (illustrative example: `databricks-claude-sonnet-4-6`) powers the "Ask Helix" dock, all inline page agents (Profiler, Movers, Factor/ESG lenses, screener), and the Index Builder methodology assistant |
| **Lakebase (Databricks-managed Postgres)** | Stores AI conversation history (chat turns, persona, page, latency, error state) for the dock; surfaces live AI audit turns on the `/audit` page alongside data-read events |
| **Databricks Asset Bundle (DAB)** | Owns the Unity Catalog schema and seed volume; provides idempotent, version-controlled infrastructure deployment |

---

## 3. Data Architecture

### 3.1 Data Sources

| Source | Type | Tables |
|---|---|---|
| Yahoo Finance | Real, refreshed daily | Equity prices (503 S&P 500 names), bond ETF prices, corporate actions (dividends, splits), bank quarterly financials, earnings calendar for ~40 curated names |
| FRED (St. Louis Fed) | Real, refreshed daily | 29 macro series: Treasury yields, credit spreads (IG/HY OAS), Fed Funds rate, unemployment, GDP, CPI |
| Committed parquet snapshot | Real + synthetic baseline | All 17 tables shipped in the repo; `refresh-data.sh` tops up real tables with actual values for missing days |
| Synthetic generator | Synthetic | 463 mid-cap fundamentals, news events, analyst research notes (50), audit events, persona portfolios and watchlists; dates shift forward with each refresh |

### 3.2 Unity Catalog Data Model

All demo objects live in a single schema (`{catalog}.{schema}`). The schema and a staging volume are owned by the Databricks Asset Bundle.

**17 base tables:**

| Domain | Tables |
|---|---|
| Equities | `equity_universe`, `equity_universe_enriched`, `equity_prices_daily`, `corporate_actions`, `earnings_calendar`, `news_events` |
| Fixed Income | `bond_etf_universe`, `bond_etf_prices_daily`, `fred_series` |
| Financial Institutions | `bank_universe`, `bank_financials_quarterly`, `macro_scenarios` |
| Research | `analyst_reports`, `report_ticker_mentions` |
| Governance / Demo | `audit_events`, `persona_portfolios`, `persona_watchlists` |

**6 UC Metric Views** (governed measures, queryable via `MEASURE()`):

| Metric View | Concept |
|---|---|
| `ig_hy_oas_spread` | IG OAS, HY OAS, HY-minus-IG differential |
| `treasury_curve_2s10s` | 10Y yield, 2Y yield, 2s10s spread in bps |
| `policy_rate_path` | Effective Federal Funds rate |
| `bank_net_income_qoq` | Quarterly net income by bank and category (pre-joined to bank universe) |
| `sector_ytd_total_return` | YTD total return by GICS sector |
| `sector_dividend_yield_ttm` | Trailing-12-month dividend yield by sector |

**2 Vector Search indexes:**
- Research notes index: Delta-sync over `analyst_reports`, embedding on the `body` column, managed embeddings (`databricks-gte-large-en`), primary key `report_id`
- Unified search corpus index: Delta-sync over a `search_corpus` table (companies + research + products + models), hybrid search + managed reranker, backing the topbar AI search

### 3.3 Medallion / Data Flow

The demo uses a **flat single-schema layout** (not a multi-layer medallion) appropriate for a demo deployment, but the logical data quality tiers are:

```
External Sources                  Unity Catalog ({catalog}.{schema})
─────────────────                 ──────────────────────────────────────────────────────
Yahoo Finance ──────────────────► equity_prices_daily          (real, refreshed daily)
                                  bond_etf_prices_daily         (real, refreshed daily)
                                  corporate_actions             (real, refreshed daily)
                                  bank_financials_quarterly     (real, refreshed daily)
                                  earnings_calendar             (real, refreshed daily)

FRED ───────────────────────────► fred_series                   (real, refreshed daily)

Committed parquet snapshot ─────► equity_universe               (real reference data)
                                  bond_etf_universe             (real reference data)
                                  bank_universe                 (real reference data)
                                  macro_scenarios               (real-calibrated scenarios)

Synthetic generator ────────────► equity_universe_enriched      (40 real + 463 synthetic)
                                  analyst_reports               (synthetic text)
                                  report_ticker_mentions        (synthetic bridge)
                                  news_events                   (synthetic)
                                  audit_events                  (synthetic)
                                  persona_portfolios            (synthetic)
                                  persona_watchlists            (synthetic)

                                  ┌─────────────────────────────────────────────────┐
                                  │  6 UC Metric Views (governed measures)          │
                                  │  ig_hy_oas_spread, treasury_curve_2s10s,        │
                                  │  policy_rate_path, bank_net_income_qoq,         │
                                  │  sector_ytd_total_return,                       │
                                  │  sector_dividend_yield_ttm                      │
                                  └─────────────────────────────────────────────────┘

                                  ┌─────────────────────────────────────────────────┐
                                  │  2 Vector Search Indexes                        │
                                  │  analyst_reports_idx  (research semantic search)│
                                  │  search_corpus_idx    (unified topbar search)   │
                                  └─────────────────────────────────────────────────┘

                                  ┌─────────────────────────────────────────────────┐
                                  │  4 Genie Spaces (Conversation API)              │
                                  │  4 AI/BI Dashboards (iframe embed)              │
                                  └─────────────────────────────────────────────────┘
```

---

## 4. Application Architecture

### 4.1 Technology Stack

- **Frontend/Backend:** Next.js 15 (App Router, standalone output), TypeScript, Tailwind CSS v4, shadcn/ui, TanStack Query, Recharts
- **Deployment:** Databricks Apps (Node.js standalone server, pre-built bundle uploaded at deploy time)
- **Authentication:** App service principal credentials auto-injected by Databricks Apps (`DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET`); the app mints scoped tokens for SQL, Vector Search, and UC REST calls
- **Persistent state:** Lakebase (Databricks-managed Postgres) for AI conversation history; browser `localStorage` for demo-only state (persona, brand, saved screeners)

### 4.2 Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        SUBSCRIBER BROWSER                                   │
│  Next.js App (Databricks Apps)                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │  Pages: /data-explorer  /genie  /assets  /markets  /index-builder   │   │
│  │         /products  /companies  /research  /connect-ai  /audit  ...  │   │
│  │                                                                      │   │
│  │  Components: Ask Helix Dock │ Page Agent Tiles │ Dashboard Embed    │   │
│  │              Genie Chat Panel │ SQL Workbench │ Vector Search UI    │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                │ API Routes (Next.js server)                                 │
│  ┌─────────────┼──────────────────────────────────────────────────────────┐ │
│  │  /api/sql/execute          → Statement Execution API (SQL warehouse)  │ │
│  │  /api/genie/spaces/...     → Genie Conversation API                   │ │
│  │  /api/vector-search/query  → Vector Search REST API                   │ │
│  │  /api/unity-catalog/...    → UC REST API (catalog browser)            │ │
│  │  /api/ai/product-qa        → Foundation Model API (Claude endpoint)   │ │
│  │  /api/chat/...             → Lakebase (Postgres) conversation history │ │
│  │  /api/dashboards/...       → SQL warehouse (dashboard data APIs)      │ │
│  │  /api/search               → Vector Search (unified search corpus)    │ │
│  └─────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
                │  App Service Principal (auto-injected credentials)
                │
┌───────────────▼─────────────────────────────────────────────────────────────┐
│                     DATABRICKS WORKSPACE                                    │
│                                                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  Unity Catalog  ({catalog}.{schema})                                │   │
│  │  17 tables · 6 metric views · 2 VS indexes                         │   │
│  │  Entitlements: USE CATALOG / USE SCHEMA / SELECT (app SP)          │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────────┐  │
│  │  Serverless SQL  │  │  Genie Spaces    │  │  AI/BI Dashboards        │  │
│  │  Warehouse       │  │  (4 spaces)      │  │  (4 dashboards, iframe)  │  │
│  │  Statement Exec  │  │  Conversation API│  │  /embed/dashboardsv3     │  │
│  └──────────────────┘  └──────────────────┘  └──────────────────────────┘  │
│                                                                             │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────────┐  │
│  │  Mosaic Vector   │  │  Foundation      │  │  Lakebase                │  │
│  │  Search          │  │  Model APIs      │  │  (Managed Postgres)      │  │
│  │  2 indexes       │  │  Claude endpoint │  │  helix_chat tables       │  │
│  │  hybrid + rerank │  │  (Model Serving) │  │  conversation history    │  │
│  └──────────────────┘  └──────────────────┘  └──────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                │
┌───────────────▼──────────────────────────────────────────────────────────┐
│  DATA REFRESH (runs on installer's laptop, not on Databricks compute)    │
│  Yahoo Finance → equity prices, bond ETF prices, corporate actions,      │
│                  bank financials, earnings                                │
│  FRED          → macro series (Treasury yields, credit spreads, etc.)    │
│  Synthetic     → date-shift news, audit events, research publish dates   │
│  → parquet → UC Volume (seed) → MERGE INTO tables via SQL warehouse      │
└──────────────────────────────────────────────────────────────────────────┘
```

### 4.3 AI Routing

The AI assistant ("Ask Helix") uses a single Foundation Model endpoint (Claude Sonnet via Model Serving) as the brain for all AI surfaces:

- **Page agent tiles** (Profiler, Movers, Factor/ESG lenses, screener): each page registers a typed action manifest; the API route sends the manifest + page grounding to the FM endpoint; the model returns either a prose answer or a structured action proposal (a typed object the page can consume)
- **Ask Helix dock**: persistent across pages; sends page context + available actions to the FM endpoint; action proposals are rendered as "action pills" the user must explicitly apply (human-in-the-loop)
- **Genie**: natural-language questions over structured tables via the Genie Conversation API; Genie resolves metric view references to `MEASURE()` calls, returning the same governed number as direct SQL
- **Vector Search**: semantic search over research notes and the unified search corpus; results joined back to structured price data for "how did the call play out?" queries

### 4.4 Governance and Security

- **Entitlements:** The app service principal is granted exactly `USE CATALOG`, `USE SCHEMA`, and `SELECT` on the demo schema, plus `CAN_USE` on the SQL warehouse, `CAN_USE` on the Vector Search endpoint, and `CAN_EDIT` on Genie spaces (required for the curation internals panel). No broader permissions.
- **Audit trail:** Every AI turn in the dock is written to Lakebase with persona, page, latency, and error state. The `/audit` page surfaces these alongside seeded data-read events in a single timeline.
- **Dashboard embedding:** Dashboards are embedded via the plain `/embed/dashboardsv3` iframe with viewer workspace SSO. The app's domain must be approved for embedding in workspace settings (setup handles this automatically).
- **No secrets in configuration:** On Databricks Apps, `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` are auto-injected; no PAT or secret scope is required.

---

## 5. Key Demo Surfaces

| Route | What It Shows | Databricks Products |
|---|---|---|
| `/data-explorer` | UC tables with live row counts; dataset detail pages with schema, sample SQL, lineage | Unity Catalog, Statement Execution API |
| `/ontology` | Business concepts mapped to certified metric views; formal W3C OWL schema | UC Metric Views |
| `/workbench` | SQL editor with `MEASURE()` autocomplete against metric views | Serverless SQL, UC Metric Views |
| `/genie` | 4 curated Genie spaces via Conversation API; curation (instructions, trusted SQL, joins) visible in left panel | AI/BI Genie |
| `/assets` | Equity screener with AI-proposed filter actions (intent → typed proposal → human applies) | Foundation Model APIs, Statement Execution API |
| `/markets/*` | Market workspace pages with inline AI tiles and embedded dashboards | AI/BI Dashboards, Foundation Model APIs |
| `/index-builder` | AI-assisted index methodology; AI fills setup fields from a natural-language description | Foundation Model APIs |
| `/products` | Data product catalog with schema, ontology, embedded dashboard, SQL, semantic search, and Genie tabs | Unity Catalog, AI/BI Dashboards, Genie, Vector Search |
| `/connect-ai` | How a subscriber's AI agent reaches data via Databricks managed MCP (Genie, Vector Search) | Genie, Vector Search |
| `/audit` | Data reads + live AI turns in one timeline | Lakebase, Unity Catalog |
| Ask Helix dock | Persistent AI assistant on every page; grounded on page context; action proposals | Foundation Model APIs (Model Serving) |

---

## 6. Install and Deployment

### 6.1 Prerequisites

- Databricks workspace with:
  - Unity Catalog enabled
  - Serverless SQL warehouse
  - Databricks Apps
  - Mosaic Vector Search
  - Model Serving with a Claude endpoint (illustrative example: `databricks-claude-sonnet-4-6`)
  - Lakebase (optional; without it the dock has no history and `/audit` shows no live AI turns)
- An existing catalog in which a schema can be created
- Workspace admin access (or admin assistance) for one setting: allowing the app's domain to embed dashboards
- Laptop tools: Databricks CLI (authenticated), `uv`, Node 20 + `pnpm`

### 6.2 Install Flow

```
helix.config.env          (one file per install; gitignored)
        │
        ▼
scripts/setup.sh          (~10 min, idempotent)
  ├── databricks bundle deploy   → schema + seed volume (DAB)
  ├── seed_data.py               → 17 tables from committed parquet
  ├── run_sql.py (metric-views)  → 6 UC metric views
  ├── genie_spaces.py            → 4 Genie spaces (create or update)
  ├── vector_search.py           → VS endpoint + research index
  ├── search_corpus.py           → unified search corpus + index
  ├── dashboards.py              → 4 AI/BI dashboards (create or update)
  ├── setup_workspace.py         → app, UC grants, Lakebase, embedding approval
  └── refresh-data.sh            → real market data to yesterday
        │
        ▼
scripts/deploy.sh         (~1 min)
  ├── export NEXT_PUBLIC_* from config + CLI profile
  ├── pnpm run build             → Next.js standalone bundle
  ├── render app.yaml.template   → app.yaml with workspace values
  └── upload bundle + deploy to Databricks Apps
        │
        ▼
scripts/smoke.sh          (~30 s, 19 checks)
```

All IDs minted during setup (Genie space IDs, dashboard IDs) are written back to `helix.config.env`. Re-running `setup.sh` updates existing objects in place. Multiple installs in the same workspace are supported by using separate config files; bundle state is keyed by app name.

### 6.3 Data Refresh (before every demo)

```bash
scripts/refresh-data.sh
```

Runs on the installer's laptop (Databricks serverless compute cannot reach Yahoo Finance or FRED). Fetches real market data for missing days, rescales historical prices for any splits or dividend adjustments, shifts synthetic table dates forward, re-syncs Vector Search indexes, and refreshes dashboards. Safe to re-run; idempotent.

---

## 7. What Is Real vs. Illustrative

| Real (live on the platform) | Illustrative (static/synthetic in the demo) |
|---|---|
| S&P 500 daily prices (503 names), bond ETF prices, FRED macro series, bank quarterly financials, earnings for ~40 curated names | Mid-cap fundamentals (~463 names), earnings for non-curated names, persona portfolios, news events, analyst note text |
| UC tables, 6 metric views, 4 Genie spaces, 4 AI/BI dashboards, 2 Vector Search indexes | Index Builder backtest chart, scorecard, and constituents (same numbers regardless of methodology inputs) |
| Live AI turns on `/audit` (from Lakebase) | Data-read rows on `/audit` (seeded); Clean Room flow; Delta Sharing to non-Databricks platforms (architecture talk track only) |
| AI action proposals authored live by the model | Saved screeners, submitted indexes, licenses (stored in browser, not in Unity Catalog) |

---

## 8. Known Limitations

- The Index Builder backtest, constituents, and scorecard are illustrative and not computed from methodology inputs.
- Research note text references events from a specific time period and does not update with data refreshes.
- A small number of tickers have no recent Yahoo Finance price data; their prices end at the snapshot date.
- The app is single-tenant (no user management or auth flow); persona is set via a demo setup menu stored in `localStorage`.
- Saved screeners, submitted indexes, and licenses are stored in the browser only and do not persist to Unity Catalog.