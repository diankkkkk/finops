# Technical Overview: AI-Managed Services — Service Delivery Intelligence Cockpit

## 1. Executive Summary

This demo showcases a **Service Delivery Intelligence (SDI) cockpit** for a managed-services provider (MSP) running IT and operations for a portfolio of clients across four practices. The central persona is a non-technical Service Delivery Director who moves from a reactive, monthly-review cadence to a proactive morning briefing: the portfolio is scanned overnight, anomalies are explained in plain language, and findings are acted on with a full audit trail.

The demo is built entirely on the Databricks Data Intelligence Platform and shows how **Lakeflow Spark Declarative Pipelines, Lakeflow Jobs, Unity Catalog (incl. a metric view), AI Functions, Genie, Model Serving, MLflow, Lakebase and Databricks Apps** compose into one governed operational system — from raw ITSM/CRM/staffing feeds through to an agent that writes approved decisions back to the operational record. The whole stack ships as one Declarative Automation Bundle (DAB).

---

## 2. Business Scenario

| Element | Description |
|---|---|
| **Provider** | A managed-services provider running IT and operations for 31 clients across four practices |
| **Hero persona** | Service Delivery Director (non-technical) — owns SLA attainment, escalations and margin. A Delivery VP persona has its own pages |
| **Problem** | Since the ISO 20022 payments migration, incidents at three Financial-Services clients have been bouncing between queues for five weeks while volume stayed flat. ~$620K in SLA service credits are in play; Meridian Trust's P2 SLA crosses its MSA floor in ~11 days |
| **Root cause** | Payments incidents are mis-triaged at intake — no skill tag exists for the new message-format failures, so they bounce to generalists and accumulate ~2× the cohort-normal handoffs per incident |
| **Outcome** | The director asks one question in the app; the agent traces the root cause, drafts ranked remediation paths checked against each client's MSA/SOW, and — after explicit approval — writes the decision back to the operational record in one transaction |

---

## 3. Architecture Overview

### 3.1 High-Level Text Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        SOURCE SYSTEMS (talk track)                          │
│  ITSM (ServiceNow) · Contact Centre (Zendesk) · Staffing · CRM / MSA / SOW  │
└────────────────────────────────┬────────────────────────────────────────────┘
                                 │  Lakeflow Connect (talk track)
                                 ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                    UNITY CATALOG  ({catalog}.{schema})                      │
│                                                                             │
│  raw_data VOLUME  — synthetic parquet + config CSVs (rules, segment,        │
│                      remediation playbook)                                  │
│        │                                                                    │
│        ▼                                                                    │
│  SDP PIPELINE (serverless, Photon)                                          │
│    00_rules.sql → 01_silver.sql → 02_gold.sql → 03_gold_findings.sql        │
│                                             → 04_gold_insights.sql          │
│    ai_query() narrates findings / insights; narration is cached in the      │
│    narrative_cache Delta table (frozen → deterministic re-runs)             │
│        │                                                                    │
│        ▼                                                                    │
│  SILVER  incidents · incident_routing · interactions · analysts ·           │
│          contract · engagement · client_manager · remediation_playbook ·    │
│          detection_rules · focus_segment · scan_metadata · …                │
│  GOLD    incident_daily · handoff_weekly · sla_breach_window ·              │
│          client_scorecard · cohort_benchmark · kpi_trend · practice_rollup ·│
│          vp_kpis · sla_exposure · signal_* (handoff_divergence,            │
│          escalation, coverage_gap, root_cause, concentration, benchmark) ·  │
│          findings_facts · findings · finding_root_causes ·                  │
│          remediation_paths · scope_creep_engagements · vp_findings_facts ·  │
│          insights · …                                                       │
│  METRIC VIEW  mv_service  (KPIs defined once)                               │
│  app_settings (Genie IDs written by the setup job)                          │
└───────┬───────────────────────┬────────────────────────┬────────────────────┘
        │                       │                        │
        ▼                       ▼                        ▼
┌────────────────┐   ┌──────────────────────┐   ┌──────────────────────────────┐
│ GENIE AGENT    │   │ GENIE AGENT          │   │ LAKEFLOW JOBS                │
│ Service Ops    │   │ Portfolio Commercial │   │ sdi_setup (one-time)         │
│ (Delivery Mgr) │   │ (Delivery VP)        │   │ sdi_nightly_scan (PAUSED):   │
└───────┬────────┘   └──────────┬───────────┘   │  pipeline → freeze narratives│
        └──────────┬────────────┘               │  → sync Lakebase mirror      │
                   │                            │ sdi_cleanup (pre-destroy)    │
                   │                            └──────────────────────────────┘
        ┌──────────▼──────────────────────────────────────────────────────────┐
        │  DATABRICKS APP  (AppKit: Node/Express server + React/Vite client)  │
        │  Pages: Findings (briefing) · Investigations · Clients · Client     │
        │  Profile · Benchmarking · Exec Briefing · Practices · QBR (VP) ·    │
        │  Platform · Admin                                                   │
        │                                                                     │
        │  ASK GENIE AGENT (floating dock, OpenAI Agents SDK →                │
        │  Databricks Model Serving, Responses API; default databricks-gpt-5-4)│
        │    query_data(space = delivery | portfolio)  → Genie agents         │
        │    get_finding_detail / get_vp_finding        → Lakebase / gold     │
        │    draft_remediation_plan  (pure, no write)                         │
        │    commit_remediation      (atomic write, only after approval)      │
        │  Traced in MLflow; thumbs feedback → MLflow assessments             │
        │                                                                     │
        │  Auth: user OBO token where forwarded; app SP otherwise             │
        │  Resource bindings: SQL warehouse · Lakebase (postgres)             │
        └──────────────────────────────┬──────────────────────────────────────┘
                                       │ reads + writes (app SP)
                                       ▼
                     ┌────────────────────────────────────────┐
                     │ LAKEBASE (serverless Postgres, bundle) │
                     │ schema app:                            │
                     │  mirrors: findings · client_scorecard ·│
                     │           remediation_paths            │
                     │  state:   finding_events ·             │
                     │           remediation_tasks ·          │
                     │           escalations ·                │
                     │           customer_briefings ·         │
                     │           client_action_drafts ·       │
                     │           conversations · messages ·   │
                     │           conversation_findings ·      │
                     │           feedback · reports ·         │
                     │           sync_state                   │
                     │  decision log = findings.decision_log  │
                     │                 (append-only JSONB)    │
                     └────────────────────────────────────────┘
```

### 3.2 Medallion Data Architecture

| Layer | Contents | Built by |
|---|---|---|
| **Raw** | Parquet in the `raw_data` UC volume (incidents, routing/activity, clients, interactions, analysts, contracts, engagements, …) plus config CSVs (detection rules, focus segment, remediation playbook) | `generate_data` + `publish_config` setup-job tasks (synthetic); Lakeflow Connect in production |
| **Silver** | Cleaned, typed, one-row-per-entity materialized views: incidents with routing hops, interactions, analyst roster with skill tags, per-client MSA/SOW terms, engagement financials, rules/segment/playbook | SDP — `00_rules.sql`, `01_silver.sql` |
| **Gold** | KPI tables (daily incidents, weekly handoffs, SLA breach windows, client scorecards, cohort benchmarks, practice/VP rollups, SLA exposure), detection signals, ranked findings, root causes, remediation paths, VP findings, AI insights | SDP — `02_gold.sql`, `03_gold_findings.sql`, `04_gold_insights.sql` |
| **Metric view** | `mv_service`: one governed definition of every service KPI with shared dimensions | `deploy_metric_view` setup-job task (after the pipeline) |
| **Lakebase (`app` schema)** | Mirrors of `gold_findings`, `gold_client_scorecard`, `gold_remediation_paths`, plus the app-owned operational state (tasks, escalations, briefings, drafts, chat, feedback, reports) | App server: Drizzle migrations + fingerprint-based mirror sync at boot; agent write-back on approval |

---

## 4. Databricks Products Used

### 4.1 Lakeflow Connect *(talk track)*
In production this is the ingestion layer for ServiceNow (incidents), Zendesk (contact-centre interactions), the staffing system and Salesforce (CRM/MSA). In the demo, synthetic parquet files in the `raw_data` volume stand in for these feeds. The talk track: no custom plumbing, so a new signal (e.g. a post-migration routing wave) is visible the morning it peaks.

### 4.2 Lakeflow Spark Declarative Pipelines (SDP)
The core transformation engine: one **serverless, Photon** pipeline (`Service Delivery Intelligence Pipeline_d849bb`) with five SQL files, all materialized views:

1. **`00_rules.sql`** — detection-rules registry and focus segment from the published config CSVs
2. **`01_silver.sql`** — cleans and types the raw parquet into silver tables
3. **`02_gold.sql`** — KPI aggregates (incident daily, handoff weekly, SLA breach window, client scorecard, cohort benchmark, KPI trend, practice rollup, VP KPIs, SLA exposure)
4. **`03_gold_findings.sql`** — detection signals → findings facts → ranked findings (narrated with `ai_query`), root causes, remediation paths, VP findings and insight flags
5. **`04_gold_insights.sql`** — AI-narrated insight text for the briefing and VP pages

**Narrative freeze:** `ai_query` is called only on a cache miss. `narrative_cache` is a plain Delta table outside the pipeline, keyed by an evidence hash. `freeze_narratives.sql` runs after every pipeline update, so re-runs reproduce the same text. The pipeline is declared in `databricks.yml` and run by the setup job and by the (paused) nightly scan job.

### 4.3 Lakeflow Jobs
Three jobs are declared in the bundle:

- **`sdi_setup`** — run once after `bundle deploy`: `generate_data → publish_config → create_narrative_cache → run_pipeline → freeze_narratives → deploy_metric_view → deploy_genie → grant_app_uc → grant_app_lakebase → export_resources`. `export_resources` writes the Genie IDs to `app_settings` and restarts the app.
- **`sdi_nightly_scan`** (schedule **PAUSED** in demo mode) — pipeline refresh → freeze narratives → `sync_lakebase_mirror`. It stands for the production overnight cadence behind the morning briefing.
- **`sdi_cleanup`** — run before `bundle destroy`. It removes what setup created outside bundle state: the Genie agents, the MLflow traces experiment and the app SP's catalog grant.

### 4.4 AI Functions
`ai_query` inside the SDP pipeline writes the plain-language finding titles and summaries and the briefing insights. It reads only the computed evidence, so every number in the narrative comes from gold.

### 4.5 Unity Catalog
- **Schema and volume** — all tables and raw files live in one catalog/schema, both declared in the bundle.
- **Metric view `mv_service`** — dimensions: date, week, month, client, practice, domain, category, region, priority, is_affected. Measures include incident_count, handoffs_per_incident, fcr_rate, avg_mttr_hours, open_backlog, sla_breaches, sla_attainment_pct, credits_usd, mistriage_rate, kb_usage_pct, auto_resolve_pct and reopen_rate. The Service Ops Genie agent queries it.
- **Grants** — the `grant_app_uc` task gives the app's service principal `USE CATALOG` plus schema-level read access. Users' own UC permissions apply to OBO calls such as Genie.
- **Lineage** — UC lineage covers volume → silver → gold → metric view. Lakebase write-back is not part of UC lineage; its audit trail is `findings.decision_log` plus `finding_events`.
- *Talk track only:* tenant-scoped reads (no client's row-level data crossing a tenant boundary; cross-client comparison through benchmark views only) are part of the narrative. The demo does **not** implement row filters or column masks.

### 4.6 Genie (Genie agents)
The setup job (`deploy_genie.py`, SDK) creates or updates two agents idempotently. Payloads include tables, instructions, sample questions and example SQL.

| Agent | Persona | Main tables |
|---|---|---|
| **Service Ops (Delivery Manager)_d849bb** | Service Delivery Director / Delivery Manager | `mv_service`, handoff weekly, client scorecard, cohort benchmark, findings, remediation paths, signal_* tables, finding root causes, playbook coverage, SLA breach window, client ops profile/health snapshot, KPI trend, detection rules, focus segment, `silver_incidents` |
| **Portfolio Commercial (Delivery VP)_d849bb** | Delivery VP / COO | VP KPIs, VP findings facts/evidence, scope-creep engagements, practice rollup/quarterly, practice and portfolio insight flags, client scorecard, detection rules |

These agents are the data-query backend of the in-app Ask Genie agent. Its single `query_data` tool takes `space = delivery | portfolio`, and the answer (text, table, SQL, chart) renders as a Genie result card in the chat.

**Genie One** (talk track) — the no-code front door to the same governed data for people outside the delivery team.

### 4.7 Model Serving (Foundation Model API)
The Ask Genie agent uses the OpenAI Agents SDK against a Databricks serving endpoint through the Responses API (via AI Gateway). The default model is `databricks-gpt-5-4` and it is configurable; any Responses-API-capable model works. Because the agent's LLM calls run on the user's OBO token, the app requests the `model-serving` / `serving.serving-endpoints` / `ai-gateway` user scopes.

### 4.8 MLflow Tracing
Each agent turn produces a root span plus per-tool and per-LLM child spans in the MLflow experiment `/Shared/solution_builder/<app_name>-agent-traces`. Thumbs-up/down in the chat is logged to MLflow as an assessment on that trace and also stored locally in `app.feedback`. The chat's **Thinking panel** streams reasoning and tool-call events live; a step-detail toggle sits alongside the technical view.

### 4.9 Lakebase (Serverless Postgres)
Lakebase is the operational write surface that makes the cockpit an *app* rather than a dashboard.

- **Provisioned by the bundle** — `postgres_projects.sdi_lakebase` (PG 17, `purge_on_delete`) uses its default `production` branch, primary endpoint and `databricks_postgres` database. The app binds to it through a `postgres` resource. The `grant_app_lakebase` setup task gives the app SP its Postgres privileges.
- **Schema** — Drizzle migrations (committed in `app/drizzle/`) run at app boot and create the `app` schema.
- **Mirror sync** — at boot the server reads `gold_findings`, `gold_client_scorecard` and `gold_remediation_paths` through the SQL warehouse. It upserts them into Lakebase only when the gold fingerprint has changed, tracked in `app.sync_state`. The nightly job runs the same sync.
- **Live finding queue** — findings and their status are read from Lakebase, so agent writes appear immediately without a pipeline refresh.
- **Agent write-back** — after approval, `commit_remediation` runs **one Postgres transaction** that:
  - flips the finding to `in_remediation`,
  - inserts one `remediation_tasks` row per selected path,
  - inserts one `escalations` row,
  - appends to `findings.decision_log` (JSONB),
  - marks the `customer_briefings` row ready.
- **Chat state** — conversations, messages, conversation↔finding links, feedback and saved reports.
- **Demo reset** — Admin → *Reset* (`POST /api/admin/reset`) wipes the app-owned tables and re-syncs the mirror from Delta. It does **not** use Lakebase branching; branching remains a talk-track capability.

### 4.10 Databricks Apps
- **Runtime** — AppKit: Node/Express server plus a React/TypeScript/Vite client. The Apps container builds it (`npm install` → `npm run build`), so the deployer needs no local Node.
- **Configuration** — `command` and `env` come from the bundle's `apps.sdi_app.config` (warehouse and Lakebase endpoint through `value_from`; catalog, schema and pipeline ID from bundle resources). The Genie space IDs, which exist only after the setup job, are read at runtime from `{catalog}.{schema}.app_settings`.
- **Authentication** — when Databricks Apps forwards the user's `x-forwarded-access-token`, outbound calls such as Genie, model serving and MLflow use it (OBO, scoped by the `user_api_scopes` declared in the bundle). Otherwise the SDK credential chain falls back to the app's service principal. The SP is used for SQL warehouse reads and for Lakebase.
- **Resource bindings** — SQL warehouse and Lakebase (`postgres`). Genie agents and the serving endpoint are not bound resources; they are reached with OBO scopes. No credentials are hardcoded.
- **Pages** — Findings (morning briefing), Investigations, Clients, Client Profile, Benchmarking, Executive Briefing (VP), Practices & Verticals (VP), QBR Narrative (VP), Platform (architecture diagram) and Admin (operator tools).
- **Ask Genie dock** — a floating dock on every page. Conversations are persisted and can be resumed across navigation.

### 4.11 Genie One / Genie Code *(talk track)*
- **Genie One** — the no-code ask-anything interface over the same governed data.
- **Genie Code** — how the cockpit (pipeline, Genie agents, app) is built and iterated on inside Databricks.

---

## 5. Data Flow (Step by Step)

1. **Ingest** — The data generator writes synthetic, story-consistent parquet to the `raw_data` volume, and `publish_config` publishes the rules, segment and playbook CSVs. In production this step is Lakeflow Connect.
2. **Transform** — The SDP pipeline builds silver, then gold KPIs and benchmarks, then detection signals into ranked findings, root causes and MSA/SOW-constrained remediation paths, then AI-narrated insights. Narration is cached and frozen.
3. **Govern** — `mv_service` defines the KPIs once. Genie and the app read the same gold tables and metric definitions.
4. **Orchestrate** — In demo mode the setup job runs the pipeline once and the state is pinned. The nightly scan job (paused) is the production cadence: refresh, freeze, sync Lakebase.
5. **Consume (read path)** — Chart routes query gold through the SQL warehouse. The finding queue and remediation paths come from the Lakebase mirror. Ask Genie routes natural-language questions to the Service Ops or Portfolio Genie agent, which generates SQL over gold and the metric view.
6. **Act (write path)** — `draft_remediation_plan` builds the ranked plan with no writes, and the agent stops for approval. On approval, `commit_remediation` writes everything in one Lakebase transaction and the app re-renders live. A rejection is kept in the conversation and decision history.

---

## 6. Agent Architecture

```
User question (chat dock)
        │
        ▼
  AskGenie agent loop (OpenAI Agents SDK → Model Serving, Responses API)
        │
        ├── query_data(space='delivery')  ──► Service Ops Genie agent
        │                                     (gold + mv_service) → answer/table/SQL/chart
        ├── query_data(space='portfolio') ──► Portfolio Commercial Genie agent
        │                                     (VP KPIs, practice rollup, scope creep)
        ├── get_finding_detail            ──► finding + evidence + remediation paths
        ├── get_vp_finding                ──► VP finding facts / evidence
        ├── draft_remediation_plan        ──► PURE: ranked paths + MSA/SOW constraints,
        │                                     escalation target, briefing scaffold
        │        ── STOP: user must approve (approval chip / "approve") ──
        └── commit_remediation            ──► ONE Lakebase transaction:
                                              finding status · remediation_tasks ·
                                              escalations · decision_log · briefing
                │
                ▼
          App re-renders (KPI tiles, finding status, queue)
```

**Key design decisions**
- Writes happen only through `commit_remediation`, and the agent instructions require explicit approval after `draft_remediation_plan`. The draft tool cannot write anything.
- The commit is atomic: one Postgres transaction. The server reads owner and effort from the stored path instead of trusting LLM-echoed values, and it returns the actual row counts written.
- A numeric guard (`numberGuard.ts`) checks figures in answers against tool outputs.
- Every turn is traced in MLflow (root span, tool spans, LLM spans), and feedback is logged as assessments.
- The Thinking panel streams reasoning and tool events so the audience can watch the agent work.

---

## 7. Key Components Summary

| Component | Databricks Product | Role |
|---|---|---|
| `raw_data` volume | Unity Catalog Volume | Synthetic source parquet + config CSVs |
| `sdi_pipeline` | Lakeflow SDP (serverless, Photon) | Rules → silver → gold → findings → AI insights |
| Narration | AI Functions (`ai_query`) + `narrative_cache` | Plain-language findings and insights, frozen for repeatability |
| `mv_service` | UC Metric View | Single definition of service KPIs |
| `sdi_setup` / `sdi_nightly_scan` / `sdi_cleanup` | Lakeflow Jobs | One-time build · overnight cadence (paused) · pre-destroy cleanup |
| Service Ops / Portfolio Commercial | Genie agents | Natural-language analytics for the Delivery Manager / Delivery VP |
| Ask Genie agent | Model Serving + OpenAI Agents SDK | Routes questions, drafts remediation, commits only on approval |
| Tracing & feedback | MLflow | Agent observability; feedback as assessments |
| `sdi_lakebase` | Lakebase (serverless Postgres) | Finding queue mirror, tasks, escalations, briefings, decision log, chat state |
| Service Delivery cockpit | Databricks Apps (AppKit) | Briefing, investigations, clients, benchmarking, VP views, admin |
| Governance | Unity Catalog | Schema, volume, metric view, grants, lineage |

---

## 8. Prerequisites

### Platform
- A Databricks workspace with Unity Catalog, serverless compute (jobs + SDP), Lakebase and Databricks Apps enabled
- A SQL warehouse (serverless or pro), used for the app's chart queries and for Genie
- A Foundation Model API endpoint that supports the Responses API (default `databricks-gpt-5-4`), plus `ai_query` access for pipeline narration
- One free app slot in the workspace's app quota

### Tooling
- **Databricks CLI ≥ 1.26** — this is the only requirement. You do not need local Node/npm, psql or shell scripts to deploy. The app builds in the Apps container, and Lakebase and its grants come from the bundle and the setup job.
- Node.js 22+ only for local app development (`npm run dev`, or `npm run db:generate` after a schema change).

### Permissions
- Permission to create schemas, volumes, pipelines, jobs, Genie agents, apps and Lakebase projects in the target catalog and workspace
- The app's service principal is created with the app. Its UC and Lakebase grants are applied by the setup job.

### Setup Flow
```bash
databricks bundle deploy  --var warehouse_id=<id> [--var app_name=<name>] [-t dev|prod]
databricks bundle run sdi_setup --var warehouse_id=<id> [...]
```
1. `bundle deploy` creates the schema, volume, pipeline, the three jobs, the Lakebase project and the app. The app is built and started in the container, and Drizzle migrations create the `app` schema.
2. `bundle run sdi_setup` generates data, runs the pipeline, freezes narratives, deploys the metric view and both Genie agents, grants UC and Lakebase access to the app SP, writes the Genie IDs to `app_settings` and restarts the app.

`setup/setup.sh` is a thin wrapper around these two commands.

### Teardown
```bash
databricks bundle run sdi_cleanup --var warehouse_id=<id> [...]   # Genie agents, MLflow experiment, SP catalog grant
databricks bundle destroy --var warehouse_id=<id> [...]           # app, jobs, pipeline + tables, volume, schema, Lakebase project (purged)
```
`setup/teardown.sh` wraps both and leaves no orphaned resources.

---

## 9. Demo Modes

| Mode | Description |
|---|---|
| **Demo mode** (default) | The pipeline runs once during setup and the state is pinned to one representative scan day, with narratives frozen. The nightly scan job is paused. Admin → *Reset* wipes the app-owned Lakebase tables and re-syncs from Delta to restore the zero state between runs. |
| **Live mode** (parked, phase 2) | A separate, stopped live stack advances the scan one day at a time to simulate an operational cadence (`APP_MODE=live`, `advance_day.py`, `*_live.sql`). It is excluded from the bundle and inactive in the current demo. |

---

## 10. What This Demo Does NOT Include

- An AI/BI dashboard. It is not part of the demo flow or the bundle.
- The live-mode advance-day pipeline (parked for phase 2).
- A Multi-Agent Supervisor endpoint (retired; routing lives in the Ask Genie agent).
- Knowledge-article / Vector Search retrieval. The agent uses Genie and its own finding tools for all data access.
- Implemented row-level security. Tenant-scoped reads are a talk track; no row filters or masks are applied.
- Lakebase branching for reset. Reset is wipe-and-resync.
