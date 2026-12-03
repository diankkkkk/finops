# Deploying to your own Databricks workspace

This repo is fully parameterised — no workspace-specific values are hard-coded. Follow
these steps to stand up the whole demo (data → RAG → agents → analytics → app) in your
own workspace. All data is synthetic; the insurer is fictional.

## Prerequisites

- **Databricks CLI** (v0.2+): `brew install databricks` or see the docs. Authenticate:
  ```bash
  databricks auth login --profile <your-profile>
  ```
- A **SQL warehouse** (Serverless is fine) — note its id.
- A **catalog** you can write to. If you have `CREATE CATALOG` on the metastore, make a
  dedicated one; otherwise point at any catalog you can write to (schemas are namespaced
  with the `cc_` prefix, so they won't collide).
- **Foundation Model APIs** enabled: `databricks-claude-haiku-4-5`,
  `databricks-claude-sonnet-5`, `databricks-gte-large-en`.
- **Vector Search** available in the workspace.
- Python 3.10+ locally. The deploy scripts use **only the standard library** plus the
  Databricks CLI — no `pip install` required.

## 1. Configure

```bash
cp .env.example .env
```

Edit `.env` and fill in, at minimum:

| Variable | What |
|---|---|
| `DB_PROFILE` | the CLI profile you authenticated above |
| `DB_HOST` | `https://<workspace>.cloud.databricks.com` (no trailing slash) |
| `DB_USER` | your workspace user, e.g. `you@company.com` (owns the dashboards) |
| `DB_WAREHOUSE` | your SQL warehouse id |
| `DB_CATALOG` | the catalog to build into |
| `DB_SCHEMA_PREFIX` | keep `cc_` unless it clashes |

`.env` is git-ignored and auto-loaded by `scripts/db.py`. Shell environment variables
override it, so you can also `export DB_CATALOG=…` per invocation.

## 2. Build the data, RAG, agents and analytics

Run in order from the repo root. Each script prints progress and is idempotent
(`CREATE OR REPLACE`), so it's safe to re-run.

```bash
python3 scripts/generate_synthetic_data.py   # optional — outputs are already committed
python3 scripts/01_deploy_data.py            # schemas + Delta tables + synthetic data
python3 scripts/02_deploy_rag.py             # policy/playbook corpus + Vector Search indexes
python3 scripts/03_run_pipeline.py --fast    # runs the 5 agents + NBA over all 4 calls
python3 scripts/04_deploy_analytics.py       # Gold analytics views (+ optional Genie)
python3 scripts/07_ai_functions_demo.py      # ai_* SQL functions showcase (optional)
python3 scripts/10_ai_transcribe.py          # ai_transcribe: call audio -> transcript (optional)
python3 scripts/check_demo_health.py         # asserts each scenario behaves — exit 0 = good
```

> Vector Search index creation can take a few minutes to come online; `02` waits for it.

### About `scripts/10_ai_transcribe.py` (audio → transcript, in SQL)

This showcases Databricks' `ai_transcribe` SQL function, which turns call audio into
speaker-labelled, timestamped text — the same transcript contract the pipeline consumes.
It creates a Unity Catalog Volume, uploads any clips in `data/audio/` (see that folder's
README), runs `ai_transcribe` over them, and writes
`<catalog>.cc_gold.transcribed_utterances`. It also adds an `ai_transcribe` card to the
console's "AI functions in action" panel.

`ai_transcribe` is a **Beta** function: an admin must enable it on the workspace
**Previews** page, it has **limited regional availability**, and it supports **English and
Spanish** during Beta (see the [docs](https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_transcribe)).
The script is safe to run even if the function isn't enabled or you have no audio yet — it
falls back to a captured representative example so the showcase card still demonstrates how
`ai_transcribe` is used, clearly labelled as a sample. Add clips to `data/audio/` and re-run
to transcribe for real.

## 3. Build the Lakeview dashboard

```bash
python3 scripts/09_persona_dashboard.py      # Overview / Compliance Officer / Call Centre Manager
# (scripts/08 builds the older single-page supervisor dashboard, if you prefer)
```

The first run **creates** a dashboard and prints its id. Put that id in `.env` as
`DB_DASH_ID=<id>` so subsequent runs **update it in place** (keeping the same URL). Also
set the same value in `app/app.yaml` (see next step) so the console's "Open Lakeview
dashboard" link works.

## 4. Deploy the operator console (Databricks App)

1. **Create the app** once (UI: *Compute → Apps → Create app*, or CLI
   `databricks apps create callcentre-console`). Note the app's **service principal** —
   put its id in `.env` as `DB_APP_SP_ID` and re-run `04`/`09` so it's granted `SELECT`
   on the Gold tables (or grant it manually). If you'd rather the app read under your own
   identity, leave `DB_APP_SP_ID` blank — the grants are skipped.
2. **Create `app/app.yaml`** from the template and fill it in
   (`app.yaml` is git-ignored so your real values never get committed):
   ```bash
   cp app/app.yaml.example app/app.yaml    # then replace every <placeholder>
   ```
   Set `DB_CATALOG`, `DB_WAREHOUSE`, `DB_DASH_ID`, and the Lakebase fields if you use it.
3. **Upload and deploy:**
   ```bash
   databricks workspace import-dir ./app /Workspace/Users/<you>/callcentre-app --overwrite \
     --profile <your-profile>
   databricks apps deploy callcentre-console \
     --source-code-path /Workspace/Users/<you>/callcentre-app \
     --profile <your-profile>
   ```
4. Open the app URL the CLI prints. Pick a scenario and press **Start call**, or click
   **Guided tour** for the cockpit walkthrough.

Re-run the two commands in step 3 after any change to `app/` (the static assets are
cache-busted with `?v=` in `index.html` — bump it if a browser caches an old build).

## 5. (Optional) Lakebase serving layer

```bash
python3 scripts/05b_lakebase_direct.py       # needs LAKEBASE_HOST in .env
```

This is optional — the console reads from Delta by default. See the "Known limitations"
section of the README for the Lakebase notes.

## Troubleshooting

- **"Missing required configuration: …"** — a required `.env` value is blank. Set it.
- **Token / auth errors** — re-run `databricks auth login --profile <your-profile>`.
- **Dashboard shows "no data"** — confirm `03` and `04`/`09` ran without error and the
  warehouse in `.env` is running.
- **App can't read tables** — set `DB_APP_SP_ID` and re-run `04`/`09`, or grant the app's
  service principal `SELECT` on `<catalog>.cc_gold`.
