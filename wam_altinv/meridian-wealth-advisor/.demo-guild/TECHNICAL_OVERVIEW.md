# Technical Overview: Meridian Wealth Advisor Intelligence

## 1. Solution Summary

**Meridian Wealth Advisor Intelligence** is a full-stack Databricks App that consolidates a wealth advisor's entire operational workflow into a single, governed platform. Built for the Wealth & Asset Management (Alternative Investments) sub-industry, it replaces the typical five-system toggle (portfolio management, IPS tracking, document repository, CRM, spreadsheets) with one intelligent workspace that unifies:

- **Structured portfolio data** (positions, performance, IPS targets, drift)
- **Unstructured document intelligence** (SEC filings, earnings transcripts, trust/estate documents)
- **AI-generated insights** (grounded, cited, severity-scored)
- **Multi-agent orchestration** (research → portfolio construction → client personalization)
- **Natural-language data querying** (embedded AI/BI Genie)
- **Operational CRUD** (Lakebase/Postgres for audit and transactional state)

The demo is branded for the fictional firm **Meridian Partners**. All client names, households, beneficiaries, trusts, and documents are synthetic. No real customer data or PII is present.

---

## 2. Databricks Products Used

| Product | Role in This Demo |
|---|---|
| **Databricks Apps** | Hosts the full-stack React + Express application; manages resource bindings (SQL Warehouse, Genie, Model Serving, Volumes, Lakebase) and OAuth scopes |
| **Databricks Asset Bundles (DABs)** | Infrastructure-as-code for app deployment, setup/teardown jobs, and variable management across `dev`/`prod` targets |
| **Unity Catalog** | Governs all data assets (tables, volumes, lineage); enforces access control for the app's SQL Warehouse and Volume resources |
| **Serverless SQL Warehouse** | Executes all dashboard SQL queries from the client via the AppKit Analytics plugin |
| **AI/BI Genie** | Embedded natural-language SQL interface over the governed portfolio dataset; surfaced as a full-page embed and as a sub-agent of the Supervisor Agent |
| **Mosaic AI — Agent Bricks (Supervisor Agent)** | Orchestrates a two-sub-agent cascade: routes qualitative questions to the Knowledge Assistant and quantitative questions to the Genie sub-agent |
| **Mosaic AI — Agent Bricks (Knowledge Assistant)** | Semantic RAG sub-agent; reads three Vector Search indexes (signals, SEC filings, earnings transcripts) |
| **Mosaic AI Vector Search** | Indexes for AI-generated signals, SEC filing chunks, and earnings transcript chunks; backing store for the Knowledge Assistant |
| **Mosaic AI Model Serving** | Hosts the Supervisor Agent endpoint; also used by the floating Portfolio Assistant chat (streaming responses via the AI Gateway) |
| **MLflow** | Experiment tracking and trace logging for agent runs; linked from the Tech Stack page |
| **Lakeflow (Pipelines / Jobs)** | Upstream bronze→silver→gold data pipeline (managed separately from the app repo); setup/teardown jobs are DAB-managed |
| **Lakebase (Postgres)** | Managed Postgres instance for operational CRUD (advisor audit trail, to-do items, beneficiary edits); accessed via the AppKit Lakebase plugin |
| **Unity Catalog Volumes** | File storage for document uploads and retrieval; accessed via the AppKit Files plugin |

---

## 3. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DATABRICKS WORKSPACE                                 │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                     DATABRICKS APP (Runtime)                         │  │
│  │                                                                      │  │
│  │  ┌─────────────────────────┐   ┌──────────────────────────────────┐ │  │
│  │  │   React Frontend (Vite) │   │   Express Backend (Node.js)      │ │  │
│  │  │   TypeScript + Tailwind │   │   @databricks/appkit             │ │  │
│  │  │                         │   │                                  │ │  │
│  │  │  Pages:                 │   │  Routes:                         │ │  │
│  │  │  • Home (Advisor 360)   │   │  • /api/portfolio-chat           │ │  │
│  │  │  • Insights             │   │    (streams from Model Serving)  │ │  │
│  │  │  • Opportunities        │   │  • /api/lakebase/*               │ │  │
│  │  │  • Trust & Estate       │   │    (CRUD: beneficiaries, docs)   │ │  │
│  │  │  • Clause Intelligence  │   │                                  │ │  │
│  │  │  • Activities           │   │  Plugins:                        │ │  │
│  │  │  • Agent Orchestration  │   │  • Analytics (SQL Warehouse)     │ │  │
│  │  │  • Reports              │   │  • Genie                         │ │  │
│  │  │  • Leadership Dashboard │   │  • Files (UC Volume)             │ │  │
│  │  │  • Advisor Chat (Genie) │   │  • Lakebase (Postgres)           │ │  │
│  │  │  • Tech Stack           │   │  • Server                        │ │  │
│  │  │  • Settings             │   │                                  │ │  │
│  │  │                         │   │                                  │ │  │
│  │  │  Always-on:             │   │                                  │ │  │
│  │  │  • Morning Briefing Bell│   │                                  │ │  │
│  │  │  • Portfolio Assistant  │   │                                  │ │  │
│  │  │    (floating chat)      │   │                                  │ │  │
│  │  └────────────┬────────────┘   └──────────────┬───────────────────┘ │  │
│  └───────────────┼──────────────────────────────┼─────────────────────┘  │
│                  │                              │                          │
│         ┌────────▼──────────┐        ┌─────────▼──────────┐              │
│         │  Serverless SQL   │        │   Model Serving     │              │
│         │  Warehouse        │        │   Endpoint          │              │
│         │  (Analytics +     │        │   (Supervisor Agent │              │
│         │   Genie queries)  │        │    + Portfolio Chat) │              │
│         └────────┬──────────┘        └─────────┬──────────┘              │
│                  │                              │                          │
│         ┌────────▼──────────────────────────────▼──────────┐             │
│         │              UNITY CATALOG                        │             │
│         │                                                   │             │
│         │  {catalog}.{schema}                               │             │
│         │  ┌─────────────┐  ┌──────────────┐               │             │
│         │  │ Bronze Tables│  │ Silver Tables│               │             │
│         │  │ (raw ingest) │  │ (cleaned,    │               │             │
│         │  │              │  │  enriched)   │               │             │
│         │  └──────┬───────┘  └──────┬───────┘               │             │
│         │         │                 │                        │             │
│         │         └────────┬────────┘                        │             │
│         │                  ▼                                 │             │
│         │  ┌───────────────────────────────────────────┐    │             │
│         │  │           Gold App Tables                  │    │             │
│         │  │  gold_app_households                       │    │             │
│         │  │  gold_app_household_assets                 │    │             │
│         │  │  gold_app_household_signals                │    │             │
│         │  │  gold_app_managed_performance              │    │             │
│         │  │  gold_app_holdings_list                    │    │             │
│         │  │  gold_app_complex_assets                   │    │             │
│         │  │  gold_app_liabilities                      │    │             │
│         │  │  gold_app_household_liquidity              │    │             │
│         │  │  gold_app_asset_context                    │    │             │
│         │  │  gold_app_attrition_risk                   │    │             │
│         │  │  gold_app_wallet_share                     │    │             │
│         │  │  gold_app_opportunities                    │    │             │
│         │  │  gold_app_next_best_actions                │    │             │
│         │  │  gold_app_relationship_scores              │    │             │
│         │  │  gold_app_relationship_activity            │    │             │
│         │  │  gold_app_linked_insights                  │    │             │
│         │  │  gold_app_agent_insights                   │    │             │
│         │  │  gold_app_trusts                           │    │             │
│         │  │  gold_app_beneficiaries                    │    │             │
│         │  │  gold_app_beneficiary_alerts               │    │             │
│         │  │  gold_app_trust_documents                  │    │             │
│         │  │  gold_app_extracted_clauses                │    │             │
│         │  │  gold_app_clause_analysis                  │    │             │
│         │  │  gold_app_estate_workflow                  │    │             │
│         │  │  gold_app_proactive_agents                 │    │             │
│         │  │  gold_app_agent_cascades                   │    │             │
│         │  │  gold_app_cascade_steps                    │    │             │
│         │  │  gold_app_cascade_output                   │    │             │
│         │  │  gold_app_saved_reports                    │    │             │
│         │  │  gold_app_leadership_kpis                  │    │             │
│         │  │  gold_app_leadership_*                     │    │             │
│         │  │  app_morning_briefings                     │    │             │
│         │  │  app_client_communications                 │    │             │
│         │  └───────────────────────────────────────────┘    │             │
│         │                                                   │             │
│         │  Vector Search Indexes:                           │             │
│         │  • vs_signals                                     │             │
│         │  • vs_sec_filings                                 │             │
│         │  • vs_earnings_transcripts                        │             │
│         │  • vs_trust_docs                                  │             │
│         │                                                   │             │
│         │  UC Volume (file storage)                         │             │
│         └───────────────────────────────────────────────────┘             │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    MOSAIC AI AGENT LAYER                             │  │
│  │                                                                      │  │
│  │  Supervisor Agent (Agent Bricks)                                     │  │
│  │  ├── Knowledge Assistant sub-agent                                   │  │
│  │  │     └── Vector Search (signals, SEC filings, transcripts, trusts) │  │
│  │  └── Genie sub-agent                                                 │  │
│  │        └── Genie Space (natural-language SQL over {catalog}.{schema})│  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │  Lakebase (Postgres)  │  AI/BI Genie Space  │  MLflow Experiments   │  │
│  │  (operational CRUD)   │  (embedded in app)  │  (agent traces)       │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │  Lakeflow Jobs (upstream pipeline — separate repo)                   │  │
│  │  DAB Jobs: setup / teardown (this repo)                              │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Data Flow & Medallion Architecture

### 4.1 Medallion Layers

The data pipeline follows a standard bronze → silver → gold medallion pattern, managed by a **Lakeflow** pipeline in a separate data-engineering project. The app repo contains only the idempotent setup/teardown SQL that seeds the finished gold tables directly for demo purposes.

```
BRONZE (raw ingest)
  ├── Household master data (clients, accounts, holdings, transactions)
  ├── IPS targets (risk profile → asset class allocation bands)
  ├── Trust & estate data (trusts, beneficiaries, documents)
  ├── SEC filings (10-K, 10-Q, 8-K) — chunked
  ├── Earnings call transcripts — chunked
  └── Advisor notes, CRM activity

SILVER (cleaned, enriched, joined)
  ├── Household-level aggregates (total AUM, wallet share, attrition risk)
  ├── Trust-level aggregates (entity count, complex assets, beneficiary count)
  └── Document-level aggregates (clause extraction, risk scoring)

GOLD (analytics-ready, pre-joined, advisor-filtered at query time)
  ├── gold_app_households                → Home KPI row (managed assets, wallet share, trust entities, attrition risk)
  ├── gold_app_household_assets          → Managed vs held-away breakdown
  ├── gold_app_household_signals         → Propensity scores, engagement signals
  ├── gold_app_managed_performance       → YTD/QTD returns vs benchmark
  ├── gold_app_holdings_list             → Holdings selector (left panel, Documents page)
  ├── gold_app_complex_assets            → Complex asset allocation (Trust & Estate)
  ├── gold_app_liabilities               → Liabilities table (Home)
  ├── gold_app_household_liquidity       → Liquidity sufficiency (Trust & Estate)
  ├── gold_app_asset_context             → Asset allocation context (Opportunities)
  ├── gold_app_attrition_risk            → Attrition risk score + factors (Home)
  ├── gold_app_wallet_share              → Wallet share history (Opportunities)
  ├── gold_app_opportunities             → Opportunity detail (Opportunities page)
  ├── gold_app_next_best_actions         → Next best actions (Home)
  ├── gold_app_relationship_scores       → Propensity scores + sparklines (Home)
  ├── gold_app_relationship_activity     → Activity timeline (Activities page)
  ├── gold_app_linked_insights           → Linked insights (Home)
  ├── gold_app_agent_insights            → Agent-surfaced insights (Insights page)
  ├── gold_app_trusts                    → Trust inventory (Trust & Estate)
  ├── gold_app_beneficiaries             → Beneficiary list (Trust & Estate)
  ├── gold_app_beneficiary_alerts        → Beneficiary reconciliation alerts (Trust & Estate)
  ├── gold_app_trust_documents           → Document inventory (Trust & Estate)
  ├── gold_app_extracted_clauses         → Clause extraction (Clause Intelligence)
  ├── gold_app_clause_analysis           → Clause risk analysis (Clause Intelligence)
  ├── gold_app_estate_workflow           → Estate workflow stepper (Trust & Estate)
  ├── gold_app_proactive_agents          → Proactive agent status (Home, Trust & Estate)
  ├── gold_app_agent_cascades            → Agent cascade list (Agent Orchestration)
  ├── gold_app_cascade_steps             → Agent cascade steps (Agent Orchestration)
  ├── gold_app_cascade_output            → Agent cascade output (Agent Orchestration)
  ├── gold_app_saved_reports             → Saved report gallery (Reports page)
  ├── gold_app_leadership_kpis           → Leadership KPI cards (Leadership Dashboard)
  ├── gold_app_leadership_*              → Leadership drill-in tables (Leadership detail pages)
  ├── app_morning_briefings              → Morning briefing sections (Morning Briefing Bell)
  └── app_client_communications          → AI-drafted client emails (Agent Orchestration)
```

All gold tables are **advisor-scoped** at query time via a `WHERE advisor_id = :advisor_id` predicate (or `('ALL' = :advisor_id OR advisor_id = :advisor_id)` for supervisory personas). The app never hardcodes an advisor ID; the `AdvisorContext` provider injects the selected persona's effective advisor ID into every query.

### 4.2 Vector Search Indexes

| Index | Source Table | Embedding On | Contents |
|---|---|---|---|
| `{catalog}.{schema}.vs_signals` | `gold_unified_signals` | `rationale` | All AI signals (news, filings, transcripts, BDC XBRL) |
| `{catalog}.{schema}.vs_sec_filings` | `sec_filing_chunks` | `chunk_text` | SEC 10-K/10-Q/8-K chunks, section-labeled |
| `{catalog}.{schema}.vs_earnings_transcripts` | `bronze_transcript_chunks` | `chunk_text` | Earnings call transcript chunks |
| `{catalog}.{schema}.vs_trust_docs` | `trust_document_chunks` | `chunk_text` | Trust/estate document chunks (wills, trusts, prenups, memos) |

---

## 5. Application Structure

```
client/          React frontend
  src/pages/     one folder per screen (home, insights, opportunities, trust-estate,
                 documents, activities, agents, reports, leadership, genie, settings)
  src/components/ MorningBriefingBell, PortfolioAssistant, relationship/ (Family Map,
                 primitives), DocumentViewerModal, chat/
  src/roles.ts   role → nav + route-guard rules (unit-tested)
  src/nav.ts     nav model + ⌘K palette / entity search
server/          Express backend (routes/lakebase/ — outreach, document, beneficiary CRUD)
config/queries/  SQL for every dashboard widget
setup/           idempotent setup.sql / teardown.sql for the demo data
scripts/         portable cross-cloud export / deploy / teardown tooling + data generators
resources/       DAB job definitions + demo_snapshot/ (committed live-data snapshot)
databricks.yml   bundle configuration (dev / prod / aws / gcp targets)
app.yaml         Databricks App runtime + resource bindings
```

### 5.1 Frontend (React + TypeScript)

- **Framework:** React 19 + TypeScript, Vite, Tailwind CSS, React Router v7
- **UI Library:** Radix/shadcn via `@databricks/appkit-ui/react`
- **Data Fetching:** `useAnalyticsQuery(queryKey, params)` hook from `@databricks/appkit-ui/react` — every dashboard widget reads a pre-computed gold table via a parameterized SQL file in `config/queries/`
- **State Management:** Zustand for chat history (`useChatStore`), React Context for advisor/household selection
- **Routing:** React Router v7 with role-based route guards (`isPathAllowed(role, pathname)`)
- **Markdown Rendering:** `marked` for AI-generated content (chat responses, morning briefing sections, clause analysis)
- **PDF Export:** `exportChatPdf` generates a print-ready HTML document from a chat conversation
- **Family Map:** `@xyflow/react` (vendored) for the beneficiary relationship graph

### 5.2 Backend (Express + Node.js)

- **Framework:** Express via `@databricks/appkit`
- **Routes:**
  - `/api/portfolio-chat` — streams Claude API responses as SSE; system prompt includes advisor context, portfolio summary, and top holdings
  - `/api/lakebase/beneficiaries` — CRUD for beneficiary edits (add, edit, confirm, remove)
  - `/api/lakebase/documents` — CRUD for document metadata
  - `/api/lakebase/outreach` — CRUD for AI-drafted client communications
- **Plugins:**
  - **Analytics** — SQL Warehouse query execution
  - **Genie** — AI/BI Genie space integration
  - **Files** — UC Volume read/write
  - **Lakebase** — Postgres CRUD
  - **Server** — HTTP server with static file serving

### 5.3 SQL Queries

Every dashboard widget reads a pre-computed gold table via a parameterized SQL file in `config/queries/`. The SQL is executed by the AppKit Analytics plugin against the configured SQL Warehouse. Parameters are injected via the `useAnalyticsQuery(queryKey, params)` hook, which accepts a `params` object of `sql.string()`, `sql.number()`, etc. markers.

Example:

```typescript
const { data, loading } = useAnalyticsQuery('households', { advisor_id: sql.string('ADV001') });
```

The corresponding SQL file (`config/queries/households.sql`) contains:

```sql
SELECT household_id, name, tier, managed_assets, wallet_share, attrition_level
FROM {catalog}.{schema}.gold_app_households
WHERE advisor_id = :advisor_id
ORDER BY managed_assets DESC
```

The `{catalog}.{schema}` placeholders are substituted at deploy time by `scripts/materialize_schema.py` (see Deployment Model below).

---

## 6. Screen-by-Screen Feature Map

| Screen | Route | What it shows | Key Databricks Products |
|---|---|---|---|
| **Home — Advisor Cockpit** | `/` | Per-household 360° view: KPI row (managed assets, held-away estimate, wallet share, trust entities, attrition risk), three AI **Top Insight** cards with the evidence behind them, propensity scores, liabilities/net worth, and a bento of relationship cards. | SQL Warehouse, Unity Catalog, Model Serving (AI insights) |
| **Insights** | `/insights` | Book-wide relationship-intelligence feed (attrition, wallet-share expansion, Review-Needed trusts) derived per advisor. | SQL Warehouse, Unity Catalog |
| **Opportunity Detail** | `/opportunities` | How the agents built a specific opportunity — estimated value, conversion probability, wallet share, recommended next steps, and grounded **Source Evidence** (advisor notes + financial data). | SQL Warehouse, Unity Catalog, Model Serving (opportunity synthesis) |
| **Trust & Estate Services** | `/trust-estate` | Trust inventory with Review-Needed flags, a **Family & Beneficiary Map** (react-flow DAG), complex-asset allocation, guardianship/estate-workflow status, and a document inventory (open the real PDFs inline). | SQL Warehouse, Unity Catalog, Volumes (PDF serving), Lakebase (beneficiary edits) |
| **Clause Intelligence** | `/documents` | Clause-level review of a household's legal documents — detected clauses source-cited to article/page/line, plain-English interpretation, next steps, and an AI risk/suitability indicator. | SQL Warehouse, Unity Catalog, Vector Search (trust document chunks), Model Serving (clause analysis) |
| **Activities** | `/activities` | Relationship/action timeline (grouped by advisor for the leader persona). | SQL Warehouse, Unity Catalog |
| **Agent Orchestration** | `/agents` | The multi-step agent cascade (account analysis → CRM activity → trust-clause agent → recommendation) that drafts a client outreach email for human approval. | Model Serving (Supervisor Agent), MLflow (agent traces), Lakebase (outreach drafts) |
| **Reports** | `/reports` | Saved book-wide report gallery; each card opens a detail view. | SQL Warehouse, Unity Catalog |
| **Leadership Dashboard** | `/leadership` | Aggregated view across all advisors — six KPI cards, each with an AI insight and drill-in evidence; growth, risk, regional, and forecast panels. | SQL Warehouse, Unity Catalog, Model Serving (AI insights) |
| **Advisor Chat (Genie)** | `/genie` | Embedded AI/BI Genie for natural-language questions over the governed household dataset. | AI/BI Genie, SQL Warehouse, Unity Catalog |
| **Tech Stack** | `/tech-stack` | Deep-links into the Databricks workspace assets powering the demo (Lakeflow Jobs, Agent Bricks, MLflow Traces, Genie Space, Unity Catalog Lineage). | All products (metadata/links only) |
| **Settings** | `/settings` | Theme toggle, advisor picker, governance statement. | None (UI-only) |

Two always-on surfaces round it out: a **Morning Briefing** bell in the sidebar and a floating **Wealth Advisor** chat (streaming Claude via the AI Gateway).

---

## 7. AI & Agent Layer

### 7.1 Supervisor Agent (Agent Bricks)

The **Mosaic AI Supervisor Agent** orchestrates a two-sub-agent cascade:

1. **Knowledge Assistant** — semantic RAG over four Vector Search indexes (signals, SEC filings, earnings transcripts, trust documents)
2. **Genie sub-agent** — natural-language SQL over the governed `{catalog}.{schema}` dataset

The supervisor routes questions based on intent:

- **Qualitative** (management tone, filing disclosures, credit signals, news sentiment) → Knowledge Assistant
- **Quantitative** (IPS drift, AUM, P&L, fundamentals, BDC covenants, beat/miss) → Genie Space
- **Combined** (exposure to names with active credit warnings, draft client communication) → Both — Genie first, then KA

The supervisor is deployed as a Model Serving endpoint and queried via the `/api/portfolio-chat` route. Every agent call is logged in MLflow — full trace, full auditability.

### 7.2 Knowledge Assistant (Agent Bricks)

The **Knowledge Assistant** is a semantic RAG sub-agent that reads four Vector Search indexes:

| Index | Contents | Last Synced |
|---|---|---|
| `{catalog}.{schema}.vs_signals` | AI-generated signals from news, SEC filings, earnings transcripts, BDC XBRL. Fields: `symbol`, `source_type`, `signal_type`, `signal_value`, `sentiment`, `advisor_action_needed`, `rationale` | On-demand |
| `{catalog}.{schema}.vs_earnings_transcripts` | Earnings call transcript chunks by `call_section` (prepared_remarks / qa). Fields: `symbol`, `fiscal_year`, `quarter`, `chunk_text`, `doc_uri` | On-demand |
| `{catalog}.{schema}.vs_sec_filings` | SEC 10-K, 10-Q, 8-K filing chunks by section (MD&A, Risk Factors, Financial Statements, Notes). Fields: `symbol`, `form_type`, `section_name`, `chunk_text`, `fiscal_year`, `doc_uri` | On-demand |
| `{catalog}.{schema}.vs_trust_docs` | Trust/estate document chunks (wills, trusts, prenups, memos). Fields: `household_id`, `document_id`, `chunk_text`, `doc_uri` | On-demand |

The Knowledge Assistant is provisioned automatically by `scripts/provision_knowledge_assistant.sh` (no manual UI steps).

### 7.3 Genie Space

The **AI/BI Genie Space** is a natural-language SQL interface over all tables in `{catalog}.{schema}`. It is pre-configured with AWM domain terminology so it correctly interprets IPS, drift, rebalance, BDC covenant terms without disambiguation.

The Genie space is provisioned automatically by `scripts/provision_genie.sh` (no manual UI steps).

### 7.4 Outreach Email Drafting

The **outreach email** on Agent Orchestration is genuinely LLM-generated (Foundation Model API, `databricks-claude-sonnet-4-5`) and cached at most once per household per day in Lakebase, with a deterministic fallback so it always renders. The draft is editable inline and requires human approval before sending (human-in-the-loop).

---

## 8. Governance & Security

### 8.1 Unity Catalog

All data assets (tables, volumes, lineage) are governed by Unity Catalog. The app's SQL Warehouse and Volume resources are bound via Databricks Asset Bundles and enforced at runtime by the AppKit plugins.

### 8.2 Role-Based Access Control (RBAC)

The app supports three personas:

- **advisor** — the primary persona (Home → Opportunity → Trust & Estate → Clause Intelligence → Reports)
- **trust_officer** — Trust & Estate, Clause Intelligence, Activities
- **leader** — Leadership Dashboard (pinned first) + six drill-in report tabs, and can see across all advisors

Personas switch via the top-right "Viewing as" picker. This is a **demo affordance, not a security boundary** — persona is in-app React state, so governance/RBAC is described verbally in the demo rather than enforced at the row level.

### 8.3 Data Scoping

The two supervisory / fiduciary personas (trust_officer, leader) see the whole firm, so they use the firm-wide `'ALL'` sentinel — advisor-scoped queries return every family when `:advisor_id` is `'ALL'` (see the `('ALL' = :advisor_id OR …)` predicate in the SQL). This keeps every existing advisor-scoped query populated without a migration; it is a demo affordance, not a security boundary.

---

## 9. Deployment Model

### 9.1 Databricks Asset Bundles (DABs)

The app is deployed via Databricks Asset Bundles. The bundle defines `dev` (default), `prod`, `aws`, and `gcp` targets. The host comes from `DATABRICKS_HOST` or `-p <profile>`; per-target resource IDs are bundle variables (`sql_warehouse_id`, `genie_space_id`, `serving_endpoint_name`, `postgres_*`, …).

```bash
databricks bundle validate -t dev      # validate config
databricks bundle deploy   -t dev      # deploy the app
databricks bundle run app  -t dev      # start it (resource key: app)
```

Set your variables in `databricks.yml` (or via `--var` / `DATABRICKS_BUNDLE_VAR_*`) before deploying. Deploy to production with `-t prod`.

### 9.2 Portable Cross-Cloud Deploy

`scripts/` contains config-driven tooling to replicate the **entire** demo (structured data, generated PDFs, Lakebase rows, app, and AI layer) from a live workspace to any Databricks cloud with identical family names and documents:

```bash
bash scripts/export_demo.sh --config deploy.config.azure   # capture a live snapshot
bash scripts/deploy.sh      --config deploy.config.aws      # deploy to a target cloud
bash scripts/teardown.sh    --config deploy.config.aws      # tear it back down
```

The deploy script runs these steps in order; each is idempotent and safe to re-run:

| Step | What it does |
|---|---|
| `preflight` | `databricks current-user me`; confirms the target host matches the config |
| `catalog` | Creates the catalog (with storage-root fallback for Default Storage workspaces) |
| `schema` | Creates the schema + Files volume |
| `data` | Replays DDL from `resources/demo_snapshot/ddl/`, loads rows via staged Parquet |
| `docs` | Uploads `resources/demo_snapshot/volume_files/` to the target UC Volume |
| `grants` | Grants the app SP `USE_CATALOG` / `USE_SCHEMA` / `SELECT` |
| `app` | `databricks bundle deploy` + `bundle run app` |
| `vska` | Provisions Vector Search endpoint + 4 indexes + Knowledge Assistant |
| `lakebase` | Restores the Lakebase `app.*` schema from the snapshot dump |
| `genie` | Creates (or prompts for) the Genie space; writes `GENIE_SPACE_ID` back to config |
| `mas` | Runs `scripts/provision_mas.sh`; writes endpoint name to config; re-runs `app` to bind Genie + MAS |
| `verify` | Row-count + file-checksum check against `manifest.json` |

### 9.3 Schema Materialization

The `{catalog}.{schema}` placeholders in SQL files and environment variables are substituted at deploy time by `scripts/materialize_schema.py`. The script reads the `deploy.config.*` file, replaces all `{{SCHEMA_FQN}}` tokens with the actual catalog/schema, and writes the materialized files to a temporary directory. After deployment, a git-checkout trap restores the tokens so no real workspace URL or resource ID is checked in.

---

## 10. Prerequisites & Configuration

### 10.1 Prerequisites

| Requirement | Notes |
|---|---|
| **Node.js v22+** and **npm** | Required to build and run the app locally |
| **Databricks CLI v0.200+** | Required for `databricks bundle` commands |
| **Databricks workspace** | Must support Databricks Apps, Serverless SQL, Unity Catalog, Model Serving, Vector Search, and Lakebase |
| **`CREATE CATALOG` privilege** (or a pre-created catalog) | `scripts/deploy.sh` creates the catalog automatically (with a storage-root fallback for Default Storage workspaces); if you lack the privilege, pre-create the catalog and grant `CREATE SCHEMA` |
| **Serverless SQL Warehouse** | Used by the app at runtime and by the setup job |
| **Genie Space** | Provisioned automatically by `scripts/deploy.sh` (cloned from a template space) — no UI steps |
| **Agent Bricks Supervisor Agent + Knowledge Assistant** | Provisioned automatically by `scripts/deploy.sh` (`supervisor-agents` / `knowledge-assistants` APIs) — no UI steps |
| **Vector Search endpoint + indexes** | Provisioned automatically by `scripts/deploy.sh` and attached to the Knowledge Assistant |
| **Lakebase project/branch/database** | Provisioned automatically by `scripts/deploy.sh`; the app creates its own tables on first boot |

### 10.2 Configuration

Copy the environment template and fill in values for your workspace:

```bash
cp .env.example .env
```

Key variables (see `.env.example` for the full list):

| Variable | Description |
|---|---|
| `DATABRICKS_HOST` | Your workspace URL, e.g. `https://<workspace-host>` |
| `DATABRICKS_WAREHOUSE_ID` | Serverless SQL Warehouse ID |
| `DATABRICKS_VOLUME_FILES` | Volume path for file storage, e.g. `/Volumes/{catalog}/{schema}/{volume}` |
| `DATABRICKS_GENIE_SPACE_ID` | Genie Space ID (from the Genie space URL) |
| `LAKEBASE_ENDPOINT` | Lakebase Postgres endpoint resource path |
| `MAS_ENDPOINT_NAME` | Model Serving endpoint name for the Supervisor Agent |
| `VITE_DATABRICKS_WORKSPACE_URL` | *(build-time)* Workspace URL for Tech Stack deep-links |
| `VITE_DATABRICKS_ORG_ID` | *(build-time)* Workspace org ID for embed URLs |
| `VITE_TECHSTACK_*` | *(build-time)* IDs for Tech Stack page deep-links (Job, MAS agent, KA agent, Experiment, Genie Space, lineage table) — leave blank to render inert links |

> **Authentication:** The workspace host is intentionally not hardcoded in `databricks.yml`. Provide it via `DATABRICKS_HOST` in `.env` or via a CLI profile (`-p <profile>`). OAuth M2M is strongly recommended over personal access tokens.

To authenticate via the CLI:

```bash
databricks auth login --host https://<your-workspace-host>
```

Or configure a profile in `~/.databrickscfg`:

```ini
[my-profile]
host = https://<your-workspace-host>
client_id = <oauth-client-id>
client_secret = <oauth-client-secret>
```

---

## Summary

**Meridian Wealth Advisor Intelligence** is a full-stack Databricks App that consolidates a wealth advisor's entire operational workflow into a single, governed platform. It demonstrates how Databricks unifies structured portfolio data, unstructured document intelligence, AI-generated insights, multi-agent orchestration, and natural-language data querying — all governed by Unity Catalog and deployed via Databricks Asset Bundles. The app is built on Databricks AppKit (React + Express) and leverages Serverless SQL Warehouse, AI/BI Genie, Mosaic AI Agent Bricks (Supervisor Agent + Knowledge Assistant), Vector Search, Model Serving, MLflow, Lakeflow, Lakebase (Postgres), and Unity Catalog Volumes. The demo is portable across AWS, Azure, and GCP via a single `scripts/deploy.sh` command, with no manual UI steps required for provisioning Genie, Vector Search, or Agent Bricks.