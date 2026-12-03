# Agentic Controller Workbench — CFO Office

A GL-to-Risk **reconciliation** demo for CFO-office controllers, deployed as a
**Databricks App**. It shows how data breaks between the General Ledger (GL) and
the Risk system inflate **Risk-Weighted Assets (RWA)** and trap regulatory
capital — and drives each break to resolution through an **agentic maker-checker
workflow**: an AI analyst investigates the break against governed evidence,
proposes a resolution, a human approves, and the fix is applied at source
(auto-resolving on the next detection run) — all with a full audit trail.

> Internal Field Engineering demo. All data is **fully synthetic**.

## Enablement

- **Pitch deck:** https://drive.google.com/file/d/1hJVJWVtW1G1L2MC0qPOBQQAW6DFPfuMw/view?usp=drive_link

---

## What it demonstrates

- **Governed data as the source of truth.** Breaks are *derived* by comparing the
  divergent Risk positions against golden-source config (FX rates, counterparty
  master, risk-weight config, collateral register) in Unity Catalog.
- **Agentic investigation, human decision.** The AI runs a tool-calling loop over
  evidence tables to reach an evidence-cited conclusion, but the irreversible call
  (approve / apply) stays with a human — maker-checker is enforced (the approver
  must differ from the analyst who worked the break).
- **Close-the-loop remediation.** "Fix at source" writes the correction to the
  canonical Risk position and re-runs detection so the break auto-resolves, which
  releases the trapped RWA / CET1 capital — visible live on the dashboard.
- **Auditability.** Every state transition, AI proposal, and piece of evidence
  checked is persisted and reconstructable.

## Break types

| Type | What diverges | Golden source |
|------|---------------|---------------|
| `COLLATERAL_GAP` | Eligible collateral missing in Risk → unsecured treatment | collateral register |
| `FX_MISMATCH` | Wrong FX rate applied | `fx_rates` |
| `MISCLASSIFICATION` | Exposure class / risk category wrong (Past-Due, Bank→Corp, secured) | payments / counterparty / collateral |
| `CRM_INELIGIBLE` | Credit-risk-mitigation claimed but ineligible (CRR Art 194/197/208) | collateral register |
| `MATURITY_MISMATCH` | Stale contractual maturity (IRB M-factor) | facility terms |
| `LEI_MAPPING_GAP` | Missing / lapsed LEI (CRR Art 395 large-exposure) | counterparty master |

## Workflow (maker-checker FSM)

```
Open → Investigating → Resolution Proposed → Approved
   → (data fix)   apply-at-source → Auto-Resolved (Data Corrected)
   → (external)   hand off → Pending External Remediation → Closed
side states: On Hold · Escalated · False Positive
```

Capital is released only on a true close (Verified or confirmed external
remediation), never at hand-off. Two resolution paths: **correct at source**
(realign Risk to the golden value, auto-resolves) or **external remediation**
(handed to another team, e.g. Data Engineering).

## Tabs

`Overview` (executive summary + charts) · `Breaks` (filterable table + break
detail / workflow) · `Counterparties` · `Capital Impact` · `Uploads` (config /
feed files that correct the golden source and re-run detection).

---

## Architecture

```
React + Vite + Recharts (app/src)  ──build──▶  app/dist
                │  fetch /api/*
                ▼
FastAPI  (app/api.py, uvicorn)
   ├── Unity Catalog  (read facts + write corrections via SQL warehouse)
   │      gl_positions · risk_positions · reconciliation_breaks · *_trend
   │      config: fx_rates · counterparty_master · risk_weight_config · collateral_register
   │      evidence: payment_history · counterparty_credit_status · facility_terms · gl_entries
   │      resolved_break_kb (+ Vector Search index for grounding)
   ├── Lakebase Postgres  (mutable workflow state; schema self-created on startup)
   │      break_current_state · break_transitions · comments · users · role_permissions
   │      ai_proposals · ai_advice_log · excel_uploads · detection_runs
   └── Foundation Model API  (agentic tool-calling investigation)
```

- **Immutable facts** live in Unity Catalog; **mutable workflow state** lives in
  Lakebase. `detection.py` derives breaks (golden config vs. Risk positions).
- The app's service principal needs `USE CATALOG` + `USE SCHEMA` / `SELECT` /
  `MODIFY` on the reconciliation schema, and binds two resources: a **SQL
  warehouse** (`CAN_USE`) and a **Lakebase instance** (`CAN_CONNECT_AND_CREATE`).

## Personas

Seeded on startup: **S. Chen** (Finance Analyst — `analyst`), **L. Brennan** and
**T. Okonkwo** (Lead Controllers — `lead`). Two leads so maker-checker always has a
valid approver. Switch identity via the "Acting as" selector in the header.

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Layout

```
app/
  api.py             FastAPI backend — endpoints, FSM, agentic AI, Lakebase DDL
  detection.py       break-detection SQL (golden config vs. risk positions)
  app.yaml           Databricks App config (uvicorn command + env)
  requirements.txt   Python dependencies
  index.html         Vite entry (fonts, title)
  src/
    App.jsx          shell, tabs, data loading
    components/      ExecutiveSummary, Charts, BreaksTable, BreakDetail,
                     ApplyFixCard, AIProposalCard, ApprovalAssistant,
                     Uploads, CapitalImpact, CounterpartyView, Users, Primer
    data/            api.js (fetch client), mockData.js (labels/colors/constants)
    styles.css       theme (dark graphite + teal) and all component styles
  dist/              built frontend (committed pre-built; rebuild with `npm run build`)
```

## Configuration (`app/app.yaml` env)

| Var | Purpose |
|-----|---------|
| `UC_CATALOG` / `UC_SCHEMA` | Unity Catalog location of the reconciliation facts |
| `PG_INSTANCE_NAME` | Lakebase instance name |
| `PG_SCHEMA` | Postgres schema for this app's workflow state (self-created) |
| `DATABRICKS_WAREHOUSE_ID` | SQL warehouse used for UC queries |
| `AI_MODEL` | Foundation-model serving endpoint (e.g. `databricks-claude-sonnet-4-5`) |

## Deploy to a new workspace — one command

`setup/deploy_all.py` takes a fresh workspace to a **running app** in a single
run: data + 17 tables + Vector Search index, the Lakebase instance, all
service-principal access and resource bindings, the app itself, and the deploy —
then waits for `RUNNING` and prints the URL. **No npm needed** — the frontend
ships pre-built in `app/dist` and is workspace-agnostic.

### 1. What you provide

Five values you must supply, plus the Lakebase name (which has a default):

| Flag | Required | What to give it |
|------|----------|-----------------|
| `--profile` | **yes** | Databricks CLI profile authenticated to the **target** workspace |
| `--warehouse` | **yes** | SQL warehouse **ID** in that workspace |
| `--catalog` | **yes** | Unity Catalog catalog to use — **must already exist** |
| `--schema` | **yes** | Schema name to create for the demo data (e.g. `rwa`) |
| `--app` | **yes** | Databricks App name to create/deploy (e.g. `agentic-controller-wb`) |
| `--lakebase` | no | Lakebase instance name — defaults to `rwa-recon-lakebase`, **auto-created if missing** |

Everything else has a working default (`--ai-model`, `--embedding-model`,
`--vs-endpoint`, `--pg-schema`, `--pg-database`); override only if your workspace
differs. Full list in [`setup/README.md`](setup/README.md).

### 2. Prerequisites (must exist before you run it)

- **Catalog** — the `--catalog` must already exist (the script creates the *schema*, not the catalog).
- **SQL warehouse** — running; pass its ID as `--warehouse`.
- **Model endpoints** — `databricks-claude-sonnet-4-5` and `databricks-gte-large-en` (standard Foundation Model APIs; the script verifies them and warns if absent).
- **CLI auth to the workspace** — `databricks auth login --host https://<workspace>.cloud.databricks.com --profile <profile>`.
- **Local tools** — `git`, `python3`, the Databricks CLI.

### 3. Run

```bash
git clone https://github.com/databricks-field-eng/cfo-agent-controller-internal.git
cd cfo-agent-controller-internal

python setup/deploy_all.py \
  --profile   <profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   <catalog> \
  --schema    <schema> \
  --app       <app-name>
```

Open the URL it prints at the end. Idempotent — safe to re-run.

### What it does for you (no manual steps)

1. Verifies / **creates the Lakebase** instance
2. Creates the schema + **17 tables + data** and the **Vector Search** endpoint + index
3. Verifies the **model endpoints** and writes `app/app.yaml`
4. Uses the committed pre-built **frontend** (`app/dist`)
5. Creates the **app**, **binds its resources** (SQL warehouse + Lakebase database — the Lakebase binding is what lets the app connect to Postgres), and **grants** the service principal UC access (`USE CATALOG` + `USE SCHEMA`/`SELECT`/`MODIFY`)
6. **Syncs + deploys**, waits for `RUNNING`, prints the URL

### Changing the frontend

Only if you edit `app/src/…`: re-run with `--build` (add `--npm-registry <mirror>`
if the public npm registry is blocked), then commit the regenerated `app/dist`.

### Deploy with a Databricks Asset Bundle (DABs)

The app is also defined as a bundle resource in [`databricks.yml`](databricks.yml),
so it deploys reproducibly per target:

```bash
databricks bundle validate -t dev
databricks bundle deploy   -t dev      # deploys the app as `cfo-agent-controller-dev`
```

Per-workspace values are bundle **variables** (`host`, `warehouse_id`, `catalog`,
`schema`, `lakebase_instance`, `pg_schema`, `ai_model`, `embedding_model`) — set
them under the target in `databricks.yml`, or with `--var 'warehouse_id=…'` at
deploy. The bundle covers the **app** and its SQL-warehouse + serving-endpoint
bindings. Everything the bundle schema can't express — the **Lakebase instance
and its `database` binding, Vector Search, the Unity Catalog tables + seed data,
and the shared model endpoints** — is provisioned by `setup/deploy_all.py` and
documented in [`MANUAL_DEPLOY.md`](MANUAL_DEPLOY.md). (`deploy_all.py` remains the
fastest single-command path; the bundle is the declarative alternative for the
app itself.)

### Manual deploy (advanced / by hand)

`deploy_all.py` automates all of this; you only need the manual path when debugging.
Data-only setup is `setup/setup.py` (see [`setup/README.md`](setup/README.md)); the
app itself is `npm run build` → `databricks sync app <ws-path>` →
`databricks apps deploy <app> --source-code-path <ws-path>`, plus creating the app,
binding the warehouse + Lakebase `database` resources, and granting the service
principal UC access. The app's Postgres schema/tables self-create on first startup.

## Local development

```bash
cd app
npm install
npm run dev        # Vite dev server (frontend)
# backend runs against Databricks; set env vars from app.yaml + a valid
# Databricks auth profile for UC / Lakebase / FMA access.
```
