# CFO Operations Platform — Technical Overview

A Databricks Asset Bundle that deploys a complete CFO Operations Platform for professional services firms, demonstrating real-time financial analytics, AI-powered insights, and unified data governance across ERP, CRM, and HR systems.

---

## Architecture

The solution implements a **medallion architecture** (bronze → silver → gold) on the Databricks Lakehouse, with AI/BI dashboards, a Databricks App, and Genie-powered natural language analytics. All components are deployed via a single `databricks bundle deploy` command.

```
┌─────────────────────────────────────────────────────────────────────┐
│                         DATA SOURCES                                │
│  (SAP, Salesforce, Workday, Concur — ingested separately)          │
└────────────────┬────────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    BRONZE LAYER (Views)                             │
│  • 15 bronze_* views over source tables (no copy)                   │
│  • Minimal transformation: column renaming, type casting            │
│  • OR synthetic data generation (demo mode)                         │
└────────────────┬────────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│              SILVER LAYER (Cleaned Tables)                          │
│  • 9 silver_* tables: fact tables (timecards, AR, AP, expenses)     │
│    + dimension tables (employees, clients, projects)                │
│  • Deduplication, null handling, FK resolution                      │
│  • Unified grain: one row per transaction/snapshot                  │
└────────────────┬────────────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│               GOLD LAYER (Analytics Tables)                         │
│  • 12 gold_* tables: enterprise metrics, regional P&L, project      │
│    profitability, AR/AP aging, persona insights cache               │
│  • Pre-aggregated for dashboard/app performance                     │
│  • Metric views (Unity Catalog) for Genie semantic layer            │
└────────────────┬────────────────────────────────────────────────────┘
                 │
                 ├──────────────────┬──────────────────┬───────────────┐
                 ▼                  ▼                  ▼               ▼
         ┌───────────────┐  ┌──────────────┐  ┌─────────────┐  ┌──────────┐
         │ AI/BI         │  │ Genie Space  │  │ Databricks  │  │ MLflow   │
         │ Dashboards    │  │ (NL queries) │  │ App (Flask) │  │ Registry │
         │ (Lakeview)    │  │              │  │             │  │          │
         └───────────────┘  └──────────────┘  └─────────────┘  └──────────┘
```

### Data Flow

1. **Ingestion** (outside bundle scope): Source systems → Unity Catalog tables via Databricks ingestion pipelines, Lakehouse Federation, or Delta Sharing.
2. **Bronze**: Views over ingested tables (or synthetic generation for demo).
3. **Silver**: Lakeflow pipeline tasks clean, deduplicate, and join bronze data.
4. **Gold**: Aggregation tasks compute KPIs, P&L, aging buckets, and cache AI-generated insights.
5. **Consumption**: Dashboards embed gold tables; Genie queries silver/gold via metric views; App reads gold + calls Genie API for chat.

---

## Components

### 1. **Lakeflow Data Pipeline** (`cfo_data_pipeline` job)

A Databricks Workflow with 7 tasks, orchestrating the end-to-end data refresh:

| Task | Purpose | Runtime |
|------|---------|---------|
| `hydrate_bronze` | Generate synthetic bronze tables (demo mode) or no-op (customer data mode) | ~2 min |
| `build_silver_gold` | Transform bronze → silver → gold via Spark SQL | ~8 min |
| `envelope_safety_net` | Validate gold aggregates against plausibility bounds | ~1 min |
| `create_metric_views` | Register Unity Catalog metric views for Genie semantic layer | ~30 sec |
| `provision_genie_space` | Create/update Genie space with instructions, trusted queries, metric views | ~1 min |
| `generate_insights` | Claude orchestrator: decompose persona questions → Genie sub-queries → synthesize markdown insights → cache in `gold_persona_insights` | ~25 min |
| `validate_consistency` | Verify cached insights for numeric consistency (sum-of-parts, scale mismatches) | ~2 min |
| `refresh_dashboards` | Trigger immediate Lakeview dashboard refresh (invalidates tile cache) | ~10 sec |

**Scheduling**: Monthly by default (1st of month, 06:00 UTC). Configurable via Workflows UI or `databricks.yml`.

**Idempotency**: All tasks use `CREATE OR REPLACE` / `MERGE` / upsert patterns. Safe to re-run.

---

### 2. **AI/BI Dashboards** (Lakeview)

Two embedded dashboards, deployed as Lakeview resources:

- **CFO Finance Dashboard**: DSO, DPO, receivables aging, top unpaid clients/vendors. Filters: region, location, practice area, industry, customer.
- **Admin Dashboard**: Revenue vs. forecast, partner headcount, revenue per partner, expenses, project margins. Same filter set.

**Data source**: Gold tables via SQL datasets. Each tile is a parameterized query with multi-select filter support.

**Refresh**: Scheduled daily (configurable). `refresh_dashboards` task triggers immediate refresh post-pipeline.

**Embedding**: Dashboards render in `<iframe>` elements within the Databricks App. URLs resolved at deploy time via bundle variables.

---

### 3. **Genie Space** (Natural Language Analytics)

A Databricks Genie space configured with:

- **Metric views**: Unity Catalog views defining KPIs (DSO, utilization, revenue per partner) with business-friendly names and descriptions.
- **Instructions**: Markdown files guiding Genie's query planning (e.g., "DSO is computed from month-end AR snapshots, not invoice cohort age").
- **Trusted queries**: Pre-validated SQL snippets for common questions (e.g., "What's our current DSO?").
- **Tables**: Silver and gold tables registered as queryable entities.

**Provisioning**: `provision_genie_space` task creates the space on first deploy, updates it on subsequent runs. Space ID cached in job output; subsequent tasks reference it.

**Usage**: App's chat UI calls Genie API (`/api/2.0/genie/spaces/{id}/start-conversation`, `/messages`) to answer user questions. Responses include SQL, result tables, and natural language summaries.

---

### 4. **Databricks App** (Flask)

A Python Flask app deployed via Databricks Apps, serving:

- **Executive Summary**: Persona-specific KPI tiles (Finance Director, Senior Partner, Talent Leader). Each tile shows a metric + trend + click-through to detailed analysis.
- **Deep-Dive Pages**: Finance, Admin, HR pages with embedded dashboards + persona-scoped action areas.
- **AI Cost & Governance Tab**: Attribution of GenAI spend to clients, engagements, practices, cost centers (reads `system.ai_gateway.*` and `system.billing.*` tables).
- **Chat Interface**: Modal overlay with Genie-powered Q&A. Supports follow-up questions, cites sources (SQL + tables), and caches responses for instant replay.

**Data access**: Reads gold tables via Databricks SQL Statement Execution API. No Spark session required.

**Authentication**: Runs as an auto-created service principal. Bundle grants `USE CATALOG`, `USE SCHEMA`, `SELECT` on demo schema + `CAN_USE` on SQL warehouse + `CAN_RUN` on Genie space.

**Deployment**: `databricks bundle deploy` syncs source code to workspace, `databricks apps deploy` restarts the app. Environment variables (warehouse ID, schema, Genie space ID) injected via `app.yml` (generated by `scripts/build_app_yml.py` at deploy time).

---

### 5. **Claude Orchestrator** (Insight Generation)

A notebook task (`generate_insights`) that pre-computes root-cause analyses for persona-specific questions:

1. **Decompose**: Claude Opus breaks a high-level question (e.g., "Why is DSO elevated?") into 3-5 sub-questions.
2. **Fan-out**: Each sub-question is sent to Genie in parallel (via ThreadPoolExecutor).
3. **Synthesize**: Claude Haiku composes a markdown answer from the sub-query results, with tables, trends, and actionable recommendations.
4. **Cache**: Final markdown + sub-query payloads written to `gold_persona_insights` table.

**Models**: Opus for decomposition (judgment-heavy), Haiku for synthesis (speed + cost). Both served via Databricks AI Gateway (Foundation Model API).

**Caching**: App reads cached insights on page load (instant). Cache miss falls back to live Genie call (~15-30 sec).

**Validation**: `validate_consistency` task runs regex + optional LLM checks on cached prose to catch arithmetic bugs (e.g., "declined by 10 ... (3), (2), (2) → 7 ≠ 10").

---

## Databricks Products Used

| Product | Role |
|---------|------|
| **Unity Catalog** | Schema/table governance, metric views, fine-grained access control |
| **Lakeflow (Workflows)** | Pipeline orchestration (7-task DAG), scheduling, monitoring |
| **Databricks SQL** | Warehouse for dashboard queries, app reads, Genie execution |
| **AI/BI Dashboards (Lakeview)** | Embedded analytics with filters, drill-downs, scheduled refresh |
| **Genie** | Natural language → SQL translation, semantic layer (metric views), conversational analytics |
| **Databricks Apps** | Flask app hosting, auto-scaling compute, OAuth service principal |
| **Foundation Model API (AI Gateway)** | Claude Opus/Haiku serving, token tracking, rate limiting |
| **MLflow** | (Optional) Model registry for custom embeddings/reranking models |
| **Delta Lake** | ACID transactions, time travel, schema evolution for all tables |
| **Lakehouse Federation** | (Optional) Query SAP/Salesforce/Workday in place via connectors |
| **Delta Sharing** | (Optional) Secure data sharing with external partners (e.g., Databricks–SAP partnership) |

---

## Prerequisites

### Workspace Requirements

- **Databricks Runtime**: 13.3 LTS or later (for Unity Catalog + Genie support).
- **Workspace tier**: Premium or Enterprise (Genie + Apps require Premium).
- **Features enabled**:
  - Unity Catalog (metastore attached to workspace)
  - AI Gateway + Foundation Model serving (Claude Opus 4.7, Haiku 4.5, BGE embeddings)
  - Genie spaces
  - AI/BI Dashboards (Lakeview)
  - Databricks Apps

### User Permissions

Deploying user must have:

- `CREATE SCHEMA` on target Unity Catalog catalog (most common first-deploy failure).
- `USE CATALOG` on target catalog.
- `CAN USE` on a SQL warehouse (Serverless or Pro).
- `CAN QUERY` on Foundation Model endpoints: `databricks-claude-opus-4-7`, `databricks-claude-haiku-4-5`, `databricks-bge-large-en`.
- Workspace-level permissions: create jobs, apps, dashboards, Genie spaces.

**OR** workspace admin / metastore admin (covers all above).

### CLI Setup

1. Install Databricks CLI v0.299.1+:
   ```bash
   # macOS
   brew tap databricks/tap && brew install databricks
   # Linux/WSL
   curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh
   ```
2. Authenticate:
   ```bash
   databricks auth login --host https://{workspace}.cloud.databricks.com --profile {name}
   ```

### Values to Gather

| Value | How to Find | Used As |
|-------|-------------|---------|
| CLI profile | From `databricks auth login` | `--profile` flag |
| Catalog | Any UC catalog where you have `CREATE SCHEMA` | `--catalog` |
| Schema | New schema name (bundle creates it) | `--schema` |
| SQL warehouse ID | Workspace UI → SQL Warehouses → click warehouse → copy ID from URL | `--warehouse-id` |
| Genie space title | Any unique string (e.g., "Acme CFO Demo") | `--genie-space-title` |

---

## Deployment Modes

### 1. **Synthetic Demo** (Default)

Generates realistic financial data for a Tier-1 consulting firm (~$20B revenue, 2,500 partners, 24 offices). No external data sources required.

**Use case**: Demos, POCs, training environments.

**Command**:
```bash
./deploy.sh --profile {profile} --catalog {catalog} --schema {schema} \
            --warehouse-id {id} --genie-space-title "{title}"
```

**What it creates**:
- Schema `{catalog}.{schema}` with 15 bronze, 9 silver, 12 gold tables.
- Genie space with metric views + instructions.
- 2 Lakeview dashboards (Finance, Admin).
- Databricks App with chat UI + persona tiles.
- Scheduled job (monthly refresh).

**Data anchor**: Dataset is "frozen" to a specific as-of date by default (`CFO_AS_OF_MODE=dynamic` anchors to pipeline run date; `anchored` mode pins to a fixed date for byte-stable demos).

---

### 2. **Customer Data** (Production)

Maps the bundle's bronze schema to your real ERP/CRM/HR tables, then builds silver/gold on top.

**Use case**: Production deployments on customer data.

**Steps**:

1. **Deploy synthetic** (Step 1 above) to create schema + infrastructure.
2. **Run customer mapping notebook** (`genie_insights/customer_mapping.py`):
   - Profiles your source tables (column names, types, sample values).
   - Embeds both sides (your schema + demo schema) via `databricks-bge-large-en`.
   - Recalls top candidates per demo column via semantic similarity.
   - Reranks with Claude Opus, assigns confidence + rationale.
   - Flags uncertain mappings for manual review (low confidence, wrong source table, no match).
   - Writes `mappings.yaml` + `gaps.md` to workspace files.
3. **Review + approve**: Open `gaps.md` (grouped by source system), then `mappings.yaml`. For each `⚠️` flagged column, confirm or fix `source_column`, then delete the `action:` line to mark reviewed.
4. **Apply mappings**: Re-run notebook Step 7. Builds `bronze_*` views in `{catalog}.{schema}` over your real tables.
5. **Re-deploy with customer data**:
   ```bash
   ./deploy.sh --profile {profile} --catalog {catalog} --schema {schema} \
               --warehouse-id {id} --genie-space-id {id} \
               --genie-space-title "{title}" --refresh-data --skip-bronze-hydrate
   ```
   - `--skip-bronze-hydrate`: Pipeline skips synthetic generation; uses your bronze views.
   - `--refresh-data`: Triggers full pipeline run (silver → gold → insights cache).

**Result**: App, dashboards, and Genie now serve your real data.

---

## Data Refresh

**Scheduled**: `cfo_data_pipeline` job runs monthly (1st of month, 06:00 UTC) by default. Adjust via Workflows UI or `databricks.yml`.

**Manual**: Trigger job via Workflows UI or CLI:
```bash
databricks jobs run-now {job-id} --profile {profile}
```

**Incremental**: Pipeline uses `MERGE` for silver tables (upsert on primary key), `CREATE OR REPLACE` for gold aggregates. No full table scans on re-run.

**Cache invalidation**: `generate_insights` task rewrites `gold_persona_insights` rows for updated personas. `refresh_dashboards` task triggers immediate Lakeview refresh (bypasses tile cache).

---

## Customization

### Adding a New Persona

1. **Define persona in orchestrator**: Edit `genie_insights/generate_insights.py` → add persona key (e.g., `"coo"`) to `PERSONA_CONFIGS` dict with questions + prompt.
2. **Add UI tile**: Edit `templates/cfo_landing.html` → add `.user-card` div with `data-user="coo"`.
3. **Add insights container**: Add `.user-insights[data-user="coo"]` div to hold KPI tiles.
4. **Re-deploy**: `./deploy.sh ... --refresh-data` to regenerate insights cache.

### Adding a New KPI

1. **Gold table**: Add column to relevant gold table in `data_pipeline/02_build_silver_gold.py`.
2. **Metric view**: Define in `genie_config/metric_views/{name}.yml` with business-friendly name + description.
3. **Dashboard tile**: Add dataset + visualization in Lakeview dashboard JSON (or via UI, then export).
4. **Genie instruction**: Document calculation in `genie_config/instructions/{persona}.md` so Genie knows how to query it.
5. **Re-deploy**: `./deploy.sh ... --refresh-data`.

### Changing Models

Override via environment variables in `databricks.yml` → `apps.config.env`:

```yaml
env:
  - name: "CFO_CLAUDE_MODEL_AGENT"
    value: "databricks-claude-opus-4-7"  # or any FMAPI-served model
  - name: "CFO_CLAUDE_MODEL_COMPOSE"
    value: "databricks-claude-haiku-4-5"
```

Re-deploy to apply.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `PERMISSION_DENIED: User does not have CREATE SCHEMA` | Missing UC permission | `GRANT CREATE SCHEMA ON CATALOG {catalog} TO {user}` |
| `Unable to find dashboard [...]` during deploy | Stale local terraform state | `rm -rf .databricks/bundle/{target}` then re-deploy |
| Genie space lookup fails | Title mismatch or space deleted | Pass explicit `--genie-space-id` or use exact title from first deploy |
| App shows empty tiles | Service principal lacks SELECT on schema | Bundle auto-grants on deploy; check `USE SCHEMA` + `SELECT` on `{catalog}.{schema}` |
| Chat returns 403 | Service principal lacks `CAN_RUN` on Genie space | Bundle auto-grants; verify via Workspace UI → Genie → Permissions |
| Dashboard tiles show stale data | Lakeview cache not invalidated | `refresh_dashboards` task runs post-pipeline; or click "Refresh" in dashboard UI |

---

## Security & Governance

- **Unity Catalog**: All tables governed by UC. Fine-grained access control via `GRANT` statements.
- **Service Principal**: App runs as auto-created SP (not user identity). Principle of least privilege: only `SELECT` on demo schema, `CAN_USE` on warehouse, `CAN_RUN` on Genie space.
- **Secrets**: No hardcoded credentials. OAuth tokens managed by Databricks runtime.
- **Audit**: All queries logged in `system.query.history`. Genie calls logged in `system.ai_gateway.*`.
- **Data Lineage**: Unity Catalog tracks table → dashboard/app dependencies. Visible in Catalog Explorer.

---

## Performance

| Component | Latency | Notes |
|-----------|---------|-------|
| Dashboard tile load | ~1-3 sec | Lakeview caches query results (TTL: 1 hour default) |
| App page load (cached insights) | ~500 ms | Reads pre-computed `gold_persona_insights` rows |
| Chat (cache hit) | ~2-3 sec | Replays cached Genie sub-query results via Haiku synthesis |
| Chat (cache miss) | ~15-30 sec | Opus decompose → Genie fan-out → Haiku synthesis |
| Pipeline (full refresh) | ~40 min | Bronze (2 min) + Silver/Gold (8 min) + Insights (25 min) + Validation (2 min) |

**Optimization levers**:
- **Warehouse size**: Larger warehouse → faster dashboard queries. Serverless recommended for auto-scaling.
- **Caching**: `generate_insights` pre-computes 80% of user questions. Cache hit rate ~70-80% in production.
- **Parallelism**: Genie sub-queries run in parallel (ThreadPoolExecutor, 5 workers). Scales to 10+ sub-questions per persona.

---

## Cost Estimation (Synthetic Demo, Monthly Refresh)

| Component | Usage | Cost (USD/month) |
|-----------|-------|------------------|
| SQL Warehouse (Serverless, Small) | ~2 DBU-hours/month (pipeline + dashboard queries) | ~$1.50 |
| Databricks Apps compute | ~10 hours/month (app uptime) | ~$3.00 |
| Foundation Model API (Claude) | ~500K tokens/month (insights generation) | ~$15.00 |
| Storage (Delta tables) | ~50 GB (bronze + silver + gold) | ~$1.00 |
| **Total** | | **~$20.50/month** |

**Notes**:
- Assumes 1 user, monthly pipeline refresh, 100 chat queries/month.
- Production (customer data) costs scale with data volume + query frequency.
- Serverless SQL auto-scales; cost proportional to actual query time.

---

## Next Steps

1. **Deploy synthetic demo**: Follow README.md Step 1 to stand up the full stack in ~10 minutes.
2. **Explore the app**: Open the App URL printed at end of deploy. Click persona tiles, try chat, filter dashboards.
3. **Map your data**: Run `customer_mapping.py` notebook to point bronze views at your real tables.
4. **Re-deploy with customer data**: Follow README.md Step 3 to rebuild silver/gold on your data.
5. **Customize**: Add personas, KPIs, or dashboards per "Customization" section above.

---

## Support

- **Demo assets**: [Pitch deck](https://docs.google.com/presentation/d/1hR4j-6PD5E06qucErUczIg3HVlTOKjgn/edit?slide=id.g3d0ef77d9b5_0_616), [demo script](https://docs.google.com/document/d/1L-WcqRxdH8ULn5PJjudHHRkH2ZV68UlmWZQCv2kmkIc/edit), [video walkthrough](https://drive.google.com/file/d/1DiYDZxxf3r3puKBSGl3UElKVn-v3hvwk/view) in `enablement/` folder.
- **Issues**: File via your Databricks account team or Solutions Architect.
- **Contributions**: This is a reference architecture. Fork + customize for your use case.