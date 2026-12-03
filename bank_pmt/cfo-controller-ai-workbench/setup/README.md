# Setup & deploy

## One command → a running app (`deploy_all.py`)

Deploys the whole app to a **fresh workspace** in a single run — no manual steps,
**no npm** (the frontend ships pre-built and is workspace-agnostic):

```bash
python setup/deploy_all.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   <catalog> \
  --schema    <schema> \
  --lakebase  <instance-name> \
  --app       <app-name>
```

It runs six phases: **setup** (data + Vector Search + endpoint checks + writes
`app.yaml`) → **frontend** (uses the committed `app/dist`) → **create app** →
**grant** the service principal (UC `SELECT`/`MODIFY`, warehouse `CAN_USE`,
Lakebase `CAN_USE`) → **sync + deploy** → **wait for RUNNING** and print the URL.

Prerequisites: a SQL warehouse, a catalog you can use, the model endpoints
(`databricks-gte-large-en`, the AI model — usually default), and CLI auth to the
workspace. Idempotent — safe to re-run.

Only rebuild the frontend if its **source** changed (needs a working npm registry):
```bash
python setup/deploy_all.py ... --build            # or --build --npm-registry <mirror>
```
Then commit the regenerated `app/dist`.

---

## Teardown (`teardown.py`)

Removes **everything the setup path created**, in dependency-safe order and
idempotently (each step probes first, so a re-run — or a run against a
half-built / already-clean workspace — is a safe no-op):

```bash
python setup/teardown.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   <catalog> \
  --schema    <schema> \
  --app       <app-name> \
  --lakebase  <instance-name> \
  --yes                          # required; without it, prints a dry-run plan
```

Order: **app** (+ its deployed workspace folder) → **Vector Search** index then
endpoint → **Lakebase** instance → **Unity Catalog schema** (`DROP SCHEMA …
CASCADE`, all tables). It deliberately **does not** drop the catalog or the
shared Foundation Model endpoints (setup never creates those). Skip any layer
with `--keep-app` / `--keep-vector-search` / `--keep-lakebase` / `--keep-schema`.

Default is a **dry run** — it lists exactly what it would delete and exits.
`setup → teardown → setup` returns a clean, working state (verified end-to-end).

---

## Data-only setup (`setup.py`)

`deploy_all.py` calls this; run it directly if you only want the data/infra layer
(no app deploy). In one command it:

- verifies the **Lakebase** instance and **creates it if missing** (name defaults to `rwa-recon-lakebase`)
- creates the schema + **17 source tables** (`create_tables.sql`)
- loads their **data**, a faithful snapshot of the reference demo (`data/*.json`)
- creates the **Vector Search** endpoint + `DELTA_SYNC` index that grounds AI proposals
- verifies the **model endpoints** the app needs (`databricks-gte-large-en`, the AI model)
- writes the resolved values into **`app/app.yaml`** (`UC_CATALOG`, `UC_SCHEMA`,
  `DATABRICKS_WAREHOUSE_ID`, `PG_INSTANCE_NAME`, `PG_SCHEMA`, `AI_MODEL`)

> The Lakebase/Postgres workflow tables (`break_current_state`, `break_transitions`,
> `users`, `ai_proposals`, …) are **not** created here — `app/api.py` creates and
> seeds those automatically the first time the app starts.
>
> `app/app.yaml` is edited locally for your deploy. Don't commit it back to `main`
> (which keeps the reference config); use `--skip-app-yaml` to leave it untouched.

## Prerequisites

- **Databricks CLI** authenticated to the target workspace (a profile), e.g.
  `databricks auth login --profile <profile>`. No `pip install` needed — the
  script shells out to the CLI only.
- A **SQL warehouse** id in that workspace.
- A catalog you can create schemas in. The app reads `UC_CATALOG` / `UC_SCHEMA`
  from `app/app.yaml`; use the same values here.
- For Vector Search: the `databricks-gte-large-en` embedding endpoint available
  in the workspace (standard on Databricks).

## Run

```bash
python setup/setup.py \
  --profile   <cli-profile> \
  --warehouse <sql-warehouse-id> \
  --catalog   <catalog>   \   # default: serverless_stable_7wiqr3_catalog
  --schema    <schema>    \   # default: rwa
  --lakebase  <instance>      # Lakebase instance name (default rwa-recon-lakebase); created if missing
```

After it finishes, `app/app.yaml` already points at your workspace — just build
and deploy the app.

Options:
- `--lakebase <name>` — Lakebase instance name (default `rwa-recon-lakebase`); **verified, and created if missing** (capacity `--lakebase-capacity`, default `CU_1`). Written as `PG_INSTANCE_NAME`.
- `--ai-model` / `--pg-schema` — override `AI_MODEL` (default `databricks-claude-sonnet-4-5`) / `PG_SCHEMA` (default `rwa_recon_agentic`).
- `--vs-endpoint` / `--embedding-model` — override the Vector Search endpoint / embedding model.
- `--skip-vector-search` — create tables + data only.
- `--skip-app-yaml` — don't touch `app/app.yaml`.
- `--force` — delete + reload tables that already contain rows (otherwise a
  non-empty table is left untouched, so the script is safe to re-run).

The values you pass are written into `app/app.yaml`, so `--catalog`/`--schema`/
`--warehouse`/`--lakebase` stay in sync with the app automatically.

## Re-snapshotting the data (maintainers)

`data/*.json` is a point-in-time snapshot of the reference workspace. To refresh
it from a live source (read-only):

```bash
python setup/extract_from_live.py \
  --profile <profile> --warehouse <id> \
  --catalog <catalog> --schema <schema>
```

## What gets created

| Group | Tables |
|---|---|
| Reference / golden config (+ `_seed`) | `risk_weight_config(_seed)`, `fx_rates(_seed)`, `counterparty_master(_seed)`, `counterparty_credit_status`, `collateral_register(_seed)` |
| Evidence (AI tools) | `gl_entries`, `payment_history` |
| Core positions | `gl_positions`, `risk_positions` |
| Reconciliation output | `reconciliation_breaks` (PK, CDF), `reconciliation_break_trend` |
| AI grounding | `resolved_break_kb` (identity PK, CDF) + `resolved_break_kb_idx` (Vector Search) |
