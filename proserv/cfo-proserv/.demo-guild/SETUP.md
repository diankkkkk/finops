# CFO Operations Platform — Setup Guide

A Databricks Asset Bundle that deploys a complete CFO Operations Platform demo: synthetic financial data pipeline, Genie space with curated queries, AI/BI dashboards, and a Databricks App with chat UI, persona-keyed insight tiles, and AI cost attribution.

---

## Prerequisites

### 1. Databricks CLI

Install version `v0.299.1` or later:

```bash
# macOS
brew tap databricks/tap
brew install databricks

# Linux / WSL
curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh
```

Verify:

```bash
databricks --version
```

### 2. CLI Profile

Authenticate to your workspace:

```bash
databricks auth login --host https://<workspace-url> --profile <profile-name>
```

Verify:

```bash
databricks current-user me --profile <profile-name>
```

### 3. Unity Catalog Permissions

Your user must have `CREATE SCHEMA` on the target catalog:

```sql
GRANT USE CATALOG, CREATE SCHEMA ON CATALOG <catalog> TO `<user-or-group>`;
```

Additional required permissions (workspace admin or metastore admin covers all):

- `USE SCHEMA`, `CREATE TABLE`, `MODIFY`, `SELECT` on the demo schema (auto-created)
- `CAN USE` on your SQL warehouse
- `CAN QUERY` on Foundation Model serving endpoints (`databricks-claude-opus-4-7`, `databricks-claude-haiku-4-5`, `databricks-bge-large-en`)
- Create permissions for jobs, apps, dashboards, Genie spaces at workspace level

### 4. Required Values

| Value | How to Find | Used As |
|---|---|---|
| Profile name | From step 2 | `--profile <name>` |
| Catalog | Any UC catalog with `CREATE SCHEMA` permission | `--catalog <name>` |
| Schema | New schema name (bundle creates it), e.g. `cfo_proserv` | `--schema <name>` |
| SQL warehouse ID | Workspace UI → SQL Warehouses → click warehouse → copy ID from URL | `--warehouse-id <id>` |
| Genie space title | Unique string, e.g. `"Acme CFO Demo"` | `--genie-space-title "<title>"` |

### 5. Workspace Features

Modern Databricks workspaces have these enabled by default. Confirm with your SA if any are missing:

- AI Gateway + Foundation Model serving (Claude Opus 4.7, Haiku 4.5, BGE embeddings)
- Genie spaces
- AI/BI Dashboards (Lakeview)
- Databricks Apps

---

## Step 1 — Initial Deploy (Synthetic Data)

From the repo root:

```bash
./deploy.sh \
  --profile <your-cli-profile> \
  --catalog <your-catalog> \
  --schema cfo_proserv \
  --warehouse-id <your-warehouse-id> \
  --genie-space-title "<unique-title>"
```

**What this does:**

1. Creates the schema `{catalog}.cfo_proserv`
2. Generates synthetic bronze data (23 tables modeling SAP, Workday, Salesforce, Concur sources)
3. Builds silver (9 tables) and gold (12 tables) layers
4. Provisions a Genie space with curated queries and metric views
5. Deploys two AI/BI dashboards (Finance, Admin)
6. Deploys the Databricks App
7. Pre-caches insight tiles and chat answers (runs in background ~25-30 min)

**Wall-clock:** 5-7 min for the script. The app is usable immediately; chip clicks fall back to live agent generation (~30-60s each) until the cache populates.

**Verify:** Open the App URL printed at the end. Click any chip — you should see a Claude response within seconds (cached) or minutes (live).

---

## Step 2 — Map Your Real Schema (Optional)

To point the demo at your real data instead of synthetic data, run the customer-mapping notebook:

```
/Workspace/Users/<you>/cfo-app/files/genie_insights/customer_mapping.py
```

**Prerequisite:** The notebook calls two model endpoints through the AI Gateway — `databricks-bge-large-en` (embeddings) and `databricks-claude-opus-4-7` (rerank). Both must be enabled in your workspace.

### How the Mapping Works

The notebook maps your raw columns to the demo's bronze schema (15 tables / 126 columns — only the columns the app actually needs). For each demo column it runs three steps:

1. **Exact / lexical name match** — an exact column-name twin is boosted
2. **Semantic similarity** — both sides are embedded from the same shape (name + type + description + sample values), so a column matches on meaning and value-shape even when named differently
3. **LLM rerank** — Claude makes the final pick from top candidates and assigns confidence + rationale

It **auto-maps only what it's confident about** (high confidence, from the table's primary source). Everything uncertain is **flagged for your review** rather than silently wired up.

> **Note:** The AI Cost & Governance tab mapping is work-in-progress. Until that mapping ships, the AI cost tab runs on synthetic data.

### Run It Top-to-Bottom

1. **Set widgets:**
   - `CFO_CUSTOMER_SOURCES` = your real `{catalog}.{schema}`. For data spread across multiple catalogs, use semicolon-separated list: `workday_catalog.hr_schema;sap_catalog.finance_schema;sfdc_catalog.crm_schema`
   - `CFO_TARGET_SCHEMA` must be a new/empty schema (≠ your sources, ≠ the demo)

2. **Run Steps 1–6:** Profiles your schema, embeds + recall-matches against the demo's bronze shape, has Claude rerank, and writes `mappings.yaml` + `gaps.md` to workspace files

3. **Review:**
   - Open `gaps.md` first (everything we're unsure about, grouped by source system)
   - Open `mappings.yaml` and **search `⚠️`**
   - For each flagged column: confirm or fix `source_column`, then **delete its `action:` line** to mark it reviewed

4. **Run Step 7 (Apply):** Builds `bronze_*` VIEWS in `{catalog}.cfo_demo`. It will **not** build while anything is unresolved. To stand the app up now with unresolved columns left **blank** (NULL, never a guess), set the `CFO_ALLOW_GAPS` widget to `true`.

**What you have after this:** A new schema `{catalog}.cfo_demo` containing bronze views over your real data. Silver and gold tables do not exist yet — Step 3 builds them.

The synthetic schema from Step 1 (`cfo_proserv`) is **not touched**. After Step 3 succeeds, you can drop it manually if you want: `DROP SCHEMA {catalog}.cfo_proserv CASCADE;`

---

## Step 3 — Re-point the Demo at Your Real Data

```bash
./deploy.sh \
  --profile <your-cli-profile> \
  --catalog <your-catalog> \
  --schema cfo_demo \
  --warehouse-id <your-warehouse-id> \
  --genie-space-id <existing-space-id> \
  --genie-space-title "<same-title-as-step-1>" \
  --refresh-data \
  --skip-bronze-hydrate
```

**Two new flags:**

- `--skip-bronze-hydrate`: The bundle's bronze tables don't exist in `cfo_demo` — your views from Step 2 are the bronze layer. This flag tells the pipeline to skip bronze generation.
- `--refresh-data`: Triggers the data pipeline to rebuild silver and gold tables on top of your bronze views, then regenerates the chip pre-cache against your real data.

Find `--genie-space-id` in the workspace UI: Genie → your space → URL contains the ID. (Omitting it also works — the script falls back to title lookup.)

This is an **incremental** deploy — it repoints the app and the Genie space at `cfo_demo` and runs the pipeline on your views. It does not rebuild infrastructure from scratch.

**Wall-clock:** ~30 min. App, dashboards, and Genie now point at `{catalog}.cfo_demo` and serve your real data.

---

## Step 4 — Refresh Schedule (Enabled by Default)

If your underlying data updates regularly, schedule the data pipeline job so silver/gold + the chip pre-cache stay fresh. A monthly schedule (1st of the month, 06:00 UTC) ships enabled by default in `databricks.yml`; adjust or pause it under Workflows → job name → Schedule.

### Dynamic vs. Anchored Dates (Synthetic Data)

The synthetic dataset anchors its "as of" date to the pipeline **run date** by default, so KPIs, trends, and Genie answers always read as current — and the monthly schedule keeps them that way. The engineered narrative (seasonal dip, latest-month rebound, budget stories) is keyed to offsets from the anchor, so it lands on the same *relative* months no matter when you deploy.

To pin a byte-stable snapshot instead (e.g., to rehearse a demo script against fixed numbers), set the job parameters in the Workflows UI and pause the schedule while frozen.

---

## Re-deploy Reference

| What Changed | Command |
|---|---|
| App code, prompts, instructions, dashboards | Same deploy command as Step 3, **without** `--refresh-data` and **without** `--skip-bronze-hydrate` |
| Data layer (silver/gold + chip cache) | Same deploy command as Step 3, **with** `--refresh-data` and `--skip-bronze-hydrate` |
| Repoint same bundle target to a different workspace | `rm -rf .databricks/bundle/<target>` first, then deploy (clears stale local terraform state) |

---

## Teardown

The teardown script removes everything the demo creates, with no orphans, and is safe to re-run:

```bash
./teardown.sh \
  --profile <your-profile> \
  --catalog <your-catalog> \
  --schema <your-schema> \
  --warehouse-id <warehouse-id>
```

**It runs three idempotent steps:**

1. **`databricks bundle destroy`** — removes the DAB-managed resources (the Databricks App, the data pipeline job, both Lakeview dashboards, and the synced workspace files)
2. **Genie space deletion** — deletes the Genie space (which the pipeline creates at runtime and therefore has no DAB resource type)
3. **`DROP SCHEMA … CASCADE`** — drops the Unity Catalog schema and every table / view / metric view created in it

Every step is idempotent — a second run just reports "nothing to remove."

**Useful options:**

- `--keep-schema` — tear down the app/job/dashboards/Genie space but leave the UC data in place (omit `--warehouse-id` in this case)
- `--yes` — skip the interactive confirmation prompt (for scripted runs)
- `--force-lock` — steal a stale bundle deploy lock

Run `./teardown.sh --help` for the full flag reference.

---

## Troubleshooting

**`PERMISSION_DENIED: User does not have CREATE SCHEMA on Catalog '...'`**  
Run the `GRANT` from Prerequisites §3, or deploy to a catalog you own.

**`Unable to find dashboard [...]` during bundle deploy**  
Local terraform state has IDs from a different workspace. Clear it:
```bash
rm -rf .databricks/bundle/<target>
```
Then re-run the deploy.

**Genie space lookup fails on re-deploy**  
The `--genie-space-title` doesn't match an existing space. Either pass the explicit `--genie-space-id` or use the exact title from your initial deploy.

**Apps deploy fails with "maximum limit of 200 apps"**  
Workspace cap reached. Delete unused apps in the UI or ask your admin to raise the cap.

---

## `deploy.sh` Flag Reference

| Flag | Required | Notes |
|---|---|---|
| `--profile` | Yes | CLI profile name |
| `--catalog` | Yes | Unity Catalog catalog |
| `--schema` | Yes | Schema where demo data lives |
| `--warehouse-id` | Yes | SQL warehouse ID |
| `--target` | No | Bundle target (`dev` or `prod`). Default: `dev` |
| `--genie-space-title` | No | Display title for the Genie space. Make it unique per deploy |
| `--genie-space-id` | No | Use on re-deploy to skip title lookup |
| `--app-name` | No | App name in workspace. Default: `cfo-demo` |
| `--workspace-root-path` | No | Bundle sync root. Default: `/Workspace/Users/<you>/cfo-app` |
| `--refresh-data` | No | Runs data pipeline at the end. Adds 25-30 min. Required for Step 3. Not needed on first-time deploy (auto-triggered) |
| `--skip-bronze-hydrate` | No | Pipeline skips bronze generation. Required for Step 3 (your views are bronze) |

---

## Data Generation & Refresh

### Synthetic Data

The demo ships with a synthetic data generator that creates realistic financial data for a Tier-1 professional services firm:

- **Bronze layer:** 23 tables modeling SAP (GL, AR, AP), Workday (employees, timecards), Salesforce (clients, engagements), and Concur (expenses)
- **Silver layer:** 9 cleaned/enriched tables
- **Gold layer:** 12 aggregated tables (enterprise metrics, regional P&L, project profitability, AR/AP aging)

The generator is **envelope-driven** — all values are constrained by plausibility bounds defined in a YAML configuration file. This ensures the synthetic data is realistic and consistent across all tables.

### How to (Re)generate Synthetic Data

The data pipeline job (`cfo_data_pipeline`) regenerates the entire dataset when triggered. It runs automatically on the monthly schedule (1st of the month, 06:00 UTC) or can be triggered manually:

1. **Via Workflows UI:** Navigate to Workflows → job name → Run Now
2. **Via CLI:**
   ```bash
   databricks jobs run-now <job-id> --profile <profile-name>
   ```
3. **Via deploy script:** Pass `--refresh-data` flag to `./deploy.sh`

The pipeline runs seven tasks in sequence:

1. **hydrate_bronze** — Generates synthetic bronze data (or skips if `--skip-bronze-hydrate` is set)
2. **build_silver_gold** — Builds silver and gold tables
3. **envelope_safety_net** — Validates data against plausibility bounds
4. **create_metric_views** — Creates Unity Catalog metric views for Genie
5. **provision_genie_space** — Creates/refreshes Genie space with curated queries
6. **generate_insights** — Claude orchestrator pre-computes insight tiles and chat answers
7. **validate_consistency** — Checks prose-vs-data drift in generated insights
8. **refresh_dashboards** — Refreshes Lakeview dashboards against fresh data

**Wall-clock:** ~25-30 min for full pipeline run.

### Data Sourcing (Real Data)

To use your real data instead of synthetic data, follow Step 2 above (Map Your Real Schema). The customer-mapping notebook creates bronze views over your existing tables, then Step 3 rebuilds silver/gold on top of those views.

**Source systems supported:**

- **SAP:** GL, AR, AP
- **Workday:** Employees, timecards, compensation
- **Salesforce:** Clients, engagements, opportunities
- **Concur:** Expense transactions

The mapping process is **semantic** — it matches columns by meaning and value-shape, not just name. This allows the demo to work with different naming conventions and schema structures across customer environments.

---

## Running the App

After deployment completes, the app is accessible at the URL printed by the deploy script. The app has four main sections:

### 1. Executive Summary (Landing Page)

- **Persona switcher:** Toggle between Finance Director (Sarah), Senior Partner (Priya), and Talent Leader (Michael) views
- **Key Insights:** Pre-computed insight tiles with click-through to detailed analysis
- **Action Areas:** Priority items requiring attention, with drill-down questions
- **Bottom chips:** Curated demo questions for each persona

### 2. Finance Deep-Dive

- Embedded AI/BI dashboard with DSO, DPO, receivables aging, and cash flow metrics
- Filter by region, location, practice area, industry, customer
- Chat interface for ad-hoc financial questions

### 3. Admin Deep-Dive

- Embedded AI/BI dashboard with revenue, expenses, project margins, and partner metrics
- Same filter dimensions as Finance
- Chat interface for operational questions

### 4. AI Cost & Governance

- GenAI spend attribution to clients, engagements, practices, cost centers
- Recoverable vs. absorbed cost analysis
- Repricing recommendations

**Chat Interface:**

- Available on all pages via the floating chat button (bottom-right)
- Powered by Claude Opus 4.7 (agent mode) or Haiku 4.5 (synthesis mode)
- Queries Genie space for data, synthesizes markdown responses
- Pre-cached answers for common questions (~2-3s response time)
- Live agent generation for novel questions (~15-30s response time)

---

## Architecture

The demo follows a medallion architecture:

```
Bronze (Views)          Silver (Tables)              Gold (Tables)
─────────────────       ───────────────────          ──────────────────────
SAP GL                  fact_timecards               enterprise_metrics
SAP AR                  fact_accounts_receivable     regional_pnl
SAP AP                  fact_accounts_payable        project_profitability
Workday Employees       fact_expenses                ar_snapshot_aging
Workday Timecards       dim_employees                payables_aging
Salesforce Clients      dim_clients                  persona_insights
Salesforce Engagements  dim_projects                 (+ 6 more)
Concur Expenses         dim_offices
(+ 16 more)             dim_practices
```

**Bronze:** Views over source data (synthetic or real). No extra copy — just a logical layer.

**Silver:** Cleaned, enriched, conformed. Adds derived columns (e.g., `days_outstanding`, `cost_rate`), resolves foreign keys, applies business rules.

**Gold:** Aggregated, denormalized, optimized for analytics. Pre-joined dimensions, pre-computed KPIs, time-series rollups.

**Genie Space:** Curated queries, metric views, trusted questions. Powered by Unity Catalog metric views (defined in YAML, materialized by the pipeline).

**Dashboards:** Two AI/BI dashboards (Finance, Admin) with embedded SQL queries against gold tables. Refreshed daily by schedule.

**App:** Flask app with embedded dashboards, chat UI, and persona-keyed insight tiles. Reads from `gold_persona_insights` table (populated by Claude orchestrator).

---

## Enablement Assets

New to this demo? Start here:

| Asset | Link |
|---|---|
| Pitch deck | [Google Slides](https://docs.google.com/presentation/d/1hR4j-6PD5E06qucErUczIg3HVlTOKjgn/edit?slide=id.g3d0ef77d9b5_0_616#slide=id.g3d0ef77d9b5_0_616) |
| Demo script | [Google Doc](https://docs.google.com/document/d/1L-WcqRxdH8ULn5PJjudHHRkH2ZV68UlmWZQCv2kmkIc/edit?tab=t.r27mhrnuszf3) |
| Demo video | [Google Drive](https://drive.google.com/file/d/1DiYDZxxf3r3puKBSGl3UElKVn-v3hvwk/view) |

See [`enablement/README.md`](enablement/README.md) for details.