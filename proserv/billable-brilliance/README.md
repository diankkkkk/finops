# Billable Brilliance — Handoff Bundle

A **self-contained [Databricks Asset Bundle](https://docs.databricks.com/dev-tools/bundles/)**
that deploys the **Billable Brilliance demo** into any Databricks workspace
with a single set of commands. It stands up the application, the demo data, Vector Search,
an AI/BI dashboard, and a Genie Space — no upstream "base demo" to install first, and no
dependency on LLM generation succeeding at install time.

> **The demo in one line:** a professional-services firm sees demand rising →
> utilization up → scarce skill gaps (AI, Tax SME, SQL, Healthcare SME) → contractor costs
> climbing → "money left on the table," and then *acts on it* in the **Resource Management**
> workspace (swap resources, staff the pipeline) with AI-assisted recommendations.

---

## Business context & narrative

**Persona:** the CFO / COO / Head of Delivery at a mid-to-large professional-services firm
(consulting, staffing, systems integration) — a firm whose product *is* its billable people.

**The pain (specific and real).** In a services business, margin is the gap between the rate a
consultant is billed at and what they cost. That gap silently erodes in three ways, and none of
them show up in a single system of record:

1. **Utilization drift** — senior consultants slip below target billable utilization while
   demand is actually rising. Revenue is being left on the bench.
2. **Skill-gap contracting** — when demand needs a skill the bench doesn't have (here: **AI**,
   **Tax SME**, **SQL**, **Healthcare SME**), the firm back-fills with expensive contractors
   instead of its own lower-cost, higher-margin FTEs. Contractor spend spikes.
3. **Unstaffed pipeline** — signed and near-signed work (RFPs) sits unstaffed because nobody can
   quickly see who on the bench matches the required skills, so sold contract value outruns the
   headcount actually assigned to deliver it.

**The named data it uses** (all in `${catalog}.${schema}`, ~930 rows across 10 tables):

- `employees` / `employees_cfo` — the consultant roster: seniority, bill & cost rates, region,
  skills (Business + Technical), availability, and a `skills_embed` column for semantic search.
- `projects_cfo` + `project_staffing_cfo` — active projects with financials/margins and the
  per-seat staffing that drives them.
- `rfp_extract_structured_cfo` — the pipeline: RFP status, deal value, required skills.
- `monthly_metrics_cfo` + `sold_projects_monthly_cfo` — 12 months (6 actual + 6 forecast) of
  utilization, outsourcing cost, and sold-value-vs-open-headcount trends.
- `skill_demand_supply_cfo` — monthly demand-vs-supply per skill with gap severity.
- `documents_cfo` (+ the `documents` volume) — RFP/SOW narrative text, indexed for retrieval.

**The concrete, measurable outcome.** The demo makes the leak visible on the **Analytics**
dashboard (utilization dipping, contractor cost climbing in the forecast, a widening sold-value
vs. open-headcount gap), then lets the user *act on it* in the **Resource Management** command
center: for a flagged over-contracted role, Vector Search surfaces bench FTEs whose skills match,
and swapping a contractor seat for an FTE recomputes the projected margin on the spot — turning
"we think we're leaking margin" into "here are the named people to swap, and here's the margin we
recover." An AI chat drawer (Foundation Model Claude) and a Genie panel answer the follow-up
questions ("who on the bench can fill the AI gap?") against the same governed tables.

---

## Technical architecture

```
┌───────────────────────────────────────────────────────────────────────┐
│  Databricks App  (Flask — src/app/, service principal auth)             │
│    Home · Talent Matching · Analytics · Resource Management             │
└───────────────────────────────────────────────────────────────────────┘
        │                    │                    │              │
        │ SQL (warehouse)    │ Vector Search      │ Foundation   │ Genie
        │                    │ similarity_search  │ Model Claude │ Conversation API
        ▼                    ▼                    ▼              ▼
  Unity Catalog        employees_vsi /        databricks-      Genie Space
  ${catalog}.${schema} documents_vsi          claude-* +       (over the demo
  (10 tables +         (delta-sync indexes,   gte-large-en     tables; id in
   employees_reserved,  embed via FM)         (embeddings)     _app_config)
   _app_config)
        ▲
        │  AI/BI dashboard  (embedded via iframe; id wired from the bundle-deployed dashboard)
```

- **Compute / data:** all reads go through a SQL Warehouse against Unity Catalog; no data leaves
  UC. Tables are loaded from a shipped **seed snapshot** (`src/data_generation/seed_data/`), so
  install does not depend on LLM generation succeeding.
- **Retrieval:** two Delta-sync **Vector Search** indexes (`employees_vsi`, `documents_vsi`)
  power "find candidates" / talent matching. The app degrades gracefully to a SQL fallback if
  the index is unavailable.
- **GenAI:** chat and swap-explanations call the workspace's built-in **Foundation Model Claude**
  endpoints (no API keys); the Genie Space answers NL questions over the same tables.
- **Portability:** catalog, schema, warehouse, VS endpoint, model endpoints, and app name are all
  bundle variables / env vars; the dashboard id is wired from the bundle-deployed dashboard and
  the Genie id self-discovers from the `_app_config` table — so there are no hardcoded ids to edit
  per workspace. See **§8. How portability works** for the full mechanics.

For the exact resource inventory, see **§1. What gets deployed**; for the app UI, **§6**.

---

## Enablement assets

The polished enablement assets — **pitch deck**, **demo video**, and **demo script** — live on
the Billable Brilliance page in the internal Demo Catalog (Databricks-internal access):

**➡️ [Billable Brilliance — Demo Catalog page](https://dbdemos-demo-catalog-2556758628403379.aws.databricksapps.com/demo/98)** (`go/demo-catalog` → Billable Brilliance)

| Asset | Where |
|-------|-------|
| Pitch deck | Demo Catalog page (link above) |
| Demo video | Demo Catalog page (link above) |
| Demo script | Demo Catalog page (link above) |

> **Note:** the Demo Catalog link is Databricks-internal. This README is self-sufficient without
> it — the **Business context & narrative** section below is the demo script/talk-track in text
> form, **Technical architecture** documents how it is built, and **§4. Step-by-step deployment**
> plus **§5. Validation checklist** let any SA stand the demo up and run it from this repo alone.

---

## 1. What gets deployed

| # | Resource | Created by | Name (target = `dev`) |
|---|----------|-----------|-----------------------|
| 1 | Unity Catalog **schema** | bundle | `${catalog}.${schema}` |
| 2 | **Volume** `documents` | bundle | `${catalog}.${schema}.documents` |
| 3 | **AI/BI dashboard** | bundle | `[dev] Billable Brilliance — People Analytics` |
| 4 | **Flask app** | bundle | `${app_name}-dev` (default `bb-cfo-dev`) |
| 5 | **Setup job** (3 tasks) | bundle | `[dev] Billable Brilliance — Setup Pipeline` |
| 6 | **10 demo tables** (~930 rows) | job → notebook `00` | in `${catalog}.${schema}` |
| 7 | **Vector Search** endpoint + `employees_vsi`, `documents_vsi` | job → notebook `12` | endpoint reused if it exists |
| 8 | Runtime tables `employees_reserved`, `_app_config` | job → notebook `13` | |
| 9 | **Genie Space** | job → notebook `13` | id auto-written to `_app_config` |

The app reads everything from the catalog/schema you choose and the workspace's built-in
**Databricks Foundation Model Claude** endpoints — no API keys required.

---

## 2. Prerequisites

Before you start, make sure you have:

1. **Databricks CLI ≥ 0.281.0.** Check with `databricks --version`. Upgrade:
   `brew upgrade databricks` (macOS) or see [install docs](https://docs.databricks.com/dev-tools/cli/install.html).
   *(Earlier versions reject the dashboard `dataset_catalog`/`dataset_schema` fields and have a
   Terraform download bug.)*
2. **A configured CLI profile** for your workspace:
   `databricks auth login --host https://<your-workspace> --profile <your-profile>`.
   Verify: `databricks current-user me --profile <your-profile>`.
3. **A Unity Catalog catalog that already exists** and in which you can `CREATE SCHEMA`
   (set via the `catalog` variable; default `financial_services`). *Catalog creation needs a
   metastore admin and is intentionally left as a prerequisite.*
4. **A running SQL Warehouse** — note its ID (set via `warehouse_id`).
5. **Foundation Model APIs enabled** in the workspace. The app and notebooks use
   `databricks-claude-*` (chat) and `databricks-gte-large-en` (embeddings). Confirm with:
   `databricks serving-endpoints list --profile <your-profile> | grep claude`.
6. **Permissions** for the identity you deploy with:
   - `CREATE SCHEMA` / `CREATE VOLUME` / `CREATE TABLE` in the target catalog,
   - ability to `GRANT` on that catalog (the setup job grants the app `USE CATALOG`),
   - permission to create Vector Search endpoints/indexes and Genie Spaces.
7. **Network access** to the workspace (if it enforces an IP allowlist / requires VPN, be on it).

---

## 3. Configuration

All settings are bundle **variables** with sensible defaults in `databricks.yml`. Override any
of them at deploy/run time with `--var "name=value"`.

| Variable | Default | Purpose |
|----------|---------|---------|
| `catalog` | `financial_services` | Target catalog (must already exist) |
| `schema` | `billable_brilliance` | Target schema (the bundle creates it) |
| `warehouse_id` | *(demo warehouse)* | SQL warehouse for the app + setup job |
| `vs_endpoint` | `one-env-shared-endpoint-0` | Vector Search endpoint (created if it doesn't exist) |
| `embedding_model` | `databricks-gte-large-en` | Embedding FM endpoint |
| `llm_model_opus` | `databricks-claude-opus-4-6` | Chat / swap-explanation model |
| `llm_model_sonnet` | `databricks-claude-sonnet-4-6` | Reserved for content generation |
| `app_name` | `bb-cfo` | App base name (target is appended) |
| `notification_email` | *(set in databricks.yml)* | Setup-job failure notifications |

The workspace URL is intentionally not hardcoded in `databricks.yml`, because the
`workspace.host` field cannot be a bundle variable. Supply your target workspace at deploy time
with `--profile <your-profile>` (recommended) or by setting the `DATABRICKS_HOST` environment
variable — the CLI resolves the host from either source on every command, which keeps the bundle
portable across workspaces.

> Throughout this guide, replace `<profile>` with your CLI profile name. The examples target
> the `dev` environment; for production use `-t prod` (see §7).

---

## 4. Step-by-step deployment

### Step 0 — Get the code

```bash
git clone https://github.com/emersonbayuk/billable-brilliance-handoff.git
cd billable-brilliance-handoff
```

### Step 1 — Validate the bundle

```bash
databricks bundle validate -t dev --profile <profile>
```

✅ **Expect:** a summary ending in `Validation OK!`. If you see `unknown field: dataset_catalog`,
your CLI is too old (see prerequisite #1).

### Step 2 — Deploy the resources

```bash
databricks bundle deploy -t dev --profile <profile>
```

This uploads the code and creates the schema, volume, dashboard, app, and setup job. It also
applies the app service principal's **schema/volume grants** declaratively.

✅ **Expect:** output ending in `Deployment complete!`

> To target a different catalog/schema/warehouse, add `--var` flags here **and** on every
> subsequent `run` command, e.g.
> `--var "catalog=my_catalog" --var "schema=billable_brilliance" --var "warehouse_id=abc123..."`

### Step 3 — Run the setup pipeline (data + Vector Search + Genie)

```bash
databricks bundle run data_generation_pipeline -t dev --profile <profile>
```

This runs three tasks in order:
1. `load_seed_data` — recreates the 10 demo tables from the shipped snapshot.
2. `create_vector_search` — creates the endpoint (if needed) + both indexes, and grants the app
   SP `SELECT` on the indexes.
3. `setup_genie_space` — creates `employees_reserved` + `_app_config`, grants the app SP
   `USE CATALOG` (+ schema/volume), creates the Genie Space, and records its id in `_app_config`.

⏱️ **Takes ~10–20 minutes** — most of it is the Vector Search index sync.

✅ **Expect:** the run reaches `TERMINATED ... SUCCESS` with all three tasks green. (You can watch
it via the **Run URL** printed at the top of the output, or in **Workflows → Jobs**.)

### Step 4 — Start the app

```bash
databricks bundle run billable_brilliance_cfo -t dev --profile <profile>
```

✅ **Expect:** `App started successfully` followed by the app URL, e.g.
`https://bb-cfo-dev-<workspace-id>.<region>.databricksapps.com`. Open it in a browser (you'll be
asked to sign in with your Databricks identity).

---

## 5. Validation checklist

Run these to confirm each layer works. Replace `<SCHEMA>` with your fully-qualified schema
(e.g. `financial_services.billable_brilliance`) and `<WH>` with your warehouse id.

| ✓ | What to check | How |
|---|---------------|-----|
| ☐ | **Data loaded** (10 tables) | `databricks api post /api/2.0/sql/statements --profile <profile> --json '{"warehouse_id":"<WH>","statement":"SHOW TABLES IN <SCHEMA>","wait_timeout":"30s"}'` — expect employees, employees_cfo, projects_cfo, project_staffing_cfo, rfp_extract_structured(_cfo), monthly_metrics_cfo, sold_projects_monthly_cfo, skill_demand_supply_cfo, documents_cfo, plus `_app_config` & `employees_reserved`. |
| ☐ | **Row counts sane** | `SELECT count(*) FROM <SCHEMA>.employees_cfo` → **133**; `documents_cfo` → **32**; `projects_cfo` → **16**. |
| ☐ | **Vector Search indexes ready** | `databricks vector-search-indexes get-index <SCHEMA>.employees_vsi --profile <profile>` → `status.ready = true`, `indexed_row_count = 133`. Repeat for `documents_vsi` (32). |
| ☐ | **Genie id recorded** | `SELECT * FROM <SCHEMA>._app_config WHERE key='genie_space_id'` → returns one row with a space id. |
| ☐ | **App is RUNNING** | `databricks apps get <app_name>-dev --profile <profile>` → `app_status.state = RUNNING`. |
| ☐ | **App grants in place** | `databricks api get "/api/2.1/unity-catalog/permissions/schema/<SCHEMA>" --profile <profile>` → the app SP has `USE_SCHEMA, SELECT, MODIFY`. |
| ☐ | **Home page loads** | Open the app URL → the navigation dashboard renders. |
| ☐ | **Resource Management has data** | Open the **Resource Management** tab → project cards, margins, and the bench roster populate (this proves catalog/schema + warehouse access). |
| ☐ | **AI chat works (FM Claude)** | In the Resource Management chat drawer, ask *"Who's on the bench that could fill an AI skills gap?"* → a Claude answer citing named employees (proves the Foundation Model wiring). |
| ☐ | **Swap candidates work (Vector Search)** | On a flagged staff member, click **Find candidates** → ranked candidates with skill-match grades appear (proves VS index access). |
| ☐ | **Genie Q&A works** | In the **Analytics** tab, open the dashboard's Genie panel and ask *"How many employees are available?"* → you get a conversational answer (proves the app self-discovered the Genie space id from `_app_config`). |
| ☐ | **Analytics dashboard embeds** | Open the **Analytics** tab → the AI/BI dashboard renders in the iframe (proves the dashboard id was wired from the bundle-deployed dashboard). |

If every box is checked, the handoff is complete and working end-to-end.

---

## 6. What the app looks like (tabs)

The app's navigation has four tabs:

- **Home** — landing page and navigation into the workspace.
- **Talent Matching** — match available talent to RFPs/projects by skills and fit.
- **Analytics** — the embedded AI/BI dashboard (utilization, skills matrix, outsourcing, sold
  projects vs open headcount), with a built-in Genie panel for natural-language Q&A over the
  demo tables.
- **Resource Management** — the Resource Command Center: sold projects, pipeline proposals,
  margins, and bench roster; swap flagged resources and staff RFPs with AI-assisted
  recommendations plus a context-aware chat drawer.

---

## 7. Deploying to production (`prod` target)

The `prod` target uses `mode: production` (no dev name-prefixing) and an explicit root path.
Supply the workspace with `--profile` (or `DATABRICKS_HOST`), then:

```bash
databricks bundle validate -t prod --profile <profile>
databricks bundle deploy   -t prod --profile <profile> --var "catalog=..." --var "schema=..." --var "warehouse_id=..."
databricks bundle run data_generation_pipeline -t prod --profile <profile> --var "catalog=..." --var "schema=..." --var "warehouse_id=..."
databricks bundle run billable_brilliance_cfo  -t prod --profile <profile> --var "catalog=..." --var "schema=..." --var "warehouse_id=..."
```

---

## 8. How portability works (design notes)

- **Catalog/schema** — every notebook reads `catalog`/`schema` job parameters; the app reads
  `DATABRICKS_CATALOG`/`DATABRICKS_SCHEMA` env vars. Defaults preserved so nothing breaks if you
  keep them.
- **LLM** — the OpenAI-compatible client points at `${DATABRICKS_HOST}/serving-endpoints` with a
  `databricks-claude-*` model, so it's portable to any workspace with Foundation Model APIs.
- **Dashboard** — the app builds its embed URL from the *bundle-deployed* dashboard id
  (`${resources.dashboards.people_analytics.id}`), so it always points at the right dashboard.
- **Genie** — notebook 13 creates the space and writes its id to `_app_config`; the app reads it
  from there at runtime (no redeploy, no hardcoded id). Set the `GENIE_SPACE_ID` env var to
  override.
- **Grants** — the bundle grants the app service principal `USE_SCHEMA/SELECT/MODIFY` on the
  schema and `READ_VOLUME` on the volume (declarative). The setup job additionally grants
  `USE CATALOG` on the catalog and `SELECT` on each **Vector Search index** (these aren't bundle
  resources). After deploy + job run, the app has exactly the access it needs — no manual grants.

---

## 9. Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `unknown field: dataset_catalog` on validate | CLI < 0.281.0 — upgrade (prereq #1). |
| App tabs load but data is empty / permission errors in logs | The setup job grants the app SP. Re-run `data_generation_pipeline`, or check `databricks api get /api/2.1/unity-catalog/permissions/schema/<SCHEMA>`. The app needs `USE CATALOG` on the catalog too. |
| Swap candidates fall back / empty | Vector Search index not `ready`, or the app SP lacks `SELECT` on the index / `USE` on the endpoint. Re-run the `create_vector_search` task; for a customer-created endpoint, grant the app SP **CAN_USE** on the endpoint. |
| Genie Q&A errors | `_app_config.genie_space_id` empty (re-run `setup_genie_space`) or the deploy identity lacks permission to create Genie Spaces. |
| Chat returns a non-AI fallback | Foundation Model APIs not enabled, or `llm_model_opus` endpoint name doesn't exist in this workspace — check `databricks serving-endpoints list \| grep claude` and override `--var "llm_model_opus=..."`. |
| `ModuleNotFoundError: databricks.vector_search` | Only relevant if you edit notebook 12 — it already `%pip install`s the package on serverless. |
| `Source IP ... blocked by Databricks IP ACL` | The workspace enforces an IP allowlist — connect to the required network/VPN. |
| App logs | `databricks apps logs <app_name>-dev --profile <profile>` |

---

## 10. Teardown

Teardown is two steps, in this order. The first removes the resources the setup **job**
created (which `bundle destroy` does not manage); the second removes the bundle-managed
resources. Both are idempotent, so `setup → teardown → setup` returns to a clean, working
state with no orphans.

```bash
# 1) Remove job-created resources: Genie Space, Vector Search indexes, and all
#    tables in the demo schema. Run this BEFORE destroy (destroy deletes this job too).
databricks bundle run teardown_pipeline -t dev --profile <profile>

# 2) Remove bundle-managed resources: app, setup/teardown jobs, dashboard, schema, volume.
databricks bundle destroy -t dev --profile <profile>
```

What step 1 (`teardown_pipeline` → `src/data_generation/99_teardown.py`) removes:

- the **Genie Space** (id read from `_app_config` before the tables are dropped),
- the **Vector Search indexes** `employees_vsi` / `documents_vsi`,
- every **table/view** in the demo schema (seed tables, `employees_reserved`, `_app_config`),
  leaving an empty schema so step 2 can drop it cleanly.

By default the teardown **leaves the Vector Search endpoint in place** because the demo
defaults to a shared endpoint. If you deployed with a **dedicated** endpoint you own and want
it deleted too, pass `--var` is not needed — set the job param instead:
`databricks bundle run teardown_pipeline -t dev --profile <profile> --params drop_endpoint=true`.
The script still refuses to delete any endpoint whose name looks shared
(`one-env*`, `shared*`, `dbdemos*`).

> Full rebuild from zero: run the two teardown steps above, then re-run §4 (deploy → run
> setup pipeline → start app). No manual cleanup steps are required in between.

---

## 11. Repository layout

```
databricks.yml                  Bundle config: variables, targets, includes
resources/
  app.yml                       Databricks App resource (env + warehouse binding)
  data_generation.job.yml       Setup job: load → vector search → genie
  teardown.job.yml              Teardown job: Genie + VS indexes + demo tables
  schema_volume.yml             UC schema + documents volume (+ app SP grants)
  dashboards.yml                AI/BI dashboard resource
src/
  app/                          Flask app (fully parameterized via env vars)
  dashboards/
    people_analytics.lvdash.json
  data_generation/
    00_load_seed_data.py        Loads the seed snapshot (used by the bundle)
    12_create_vector_search.py  VS endpoint + indexes + index grants
    13_setup_genie_space.py     Runtime tables + catalog grant + Genie Space
    99_teardown.py              Teardown: Genie + VS indexes + demo tables
    01-11_*.py                  Original generation notebooks (reference only)
    seed_data/                  Finished demo data: <table>.create.sql + <table>.ndjson
    genie_space_template.json   Genie Space definition (catalog/schema templated)
    dashboard_datasets/         Dataset SQL (reference)
```

> **Note:** notebooks `01`–`11` are the original generation notebooks, kept for reference. The
> deployed pipeline uses `00`, `12`, and `13`. To regenerate the data from scratch (instead of
> the snapshot), you'd need the upstream base tables and Foundation Model access — the snapshot
> path is recommended for handoff.

---

## 12. Ownership & support

- **Owner / maintainer:** Emerson Bayuk (Solutions Architect, Financial Services ProServ) —
  emerson.bayuk@databricks.com
- **Team:** Databricks Field Engineering — Financial Services ProServ
- **Industry / sub-industry:** Financial Services → Professional Services
- **Repository:** `databricks-field-eng/fins-ps-industry-demo-billable-brilliance`
- **Questions & contributions:** open an issue or PR on this repo, or reach out in the
  **#fins-demo-creation-community** Slack channel.

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
