# Setup

Two parts: **(A)** deploy the app with the Databricks Asset Bundle, and **(B)** build the
data/RAG/analytics with the idempotent setup scripts. Full detail and troubleshooting are in
[DEPLOY.md](DEPLOY.md).

## Prerequisites

- Databricks CLI ≥ 0.280, authenticated: `databricks auth login --profile <profile>`
- A SQL warehouse (Serverless is fine) and a catalog you can write to
- Foundation Model APIs enabled (`databricks-claude-haiku-4-5`, `-sonnet-5`,
  `databricks-gte-large-en`) and Vector Search available
- Python 3.10+ locally (setup scripts use only the standard library + the CLI)

## A. Deploy the app (Databricks Asset Bundle)

```bash
# Validate and deploy; every workspace-specific value is a bundle variable.
databricks bundle validate -t dev
databricks bundle deploy  -t dev \
  --var="catalog=<catalog>,warehouse_id=<warehouse-id>,dash_id=<dashboard-id>"
```

The bundle (`databricks.yml`) creates/updates the `claims-call-centre` app, syncs `app/`, and
grants the app `CAN_USE` on the warehouse. Set the app's runtime env from
`app/app.yaml.example` (copy to `app/app.yaml`, which is git-ignored).

## B. Build the data, RAG, agents, analytics

One idempotent entrypoint builds everything from zero (and is safe to re-run):

```bash
cp .env.example .env               # set catalog / warehouse / host / user, etc.
python3 scripts/setup.py           # runs 01 -> 02 -> 03 -> 04 -> 07 -> 10 -> 09 in order
python3 scripts/setup.py --with-lakebase   # also builds the optional Lakebase layer
python3 scripts/check_demo_health.py       # asserts each scenario behaves — exit 0 = good
```

You can still run the individual numbered scripts (`scripts/01_deploy_data.py` …) one at a
time — `setup.py` just sequences them. All scripts are idempotent (`CREATE OR REPLACE` /
`IF NOT EXISTS`) and read config from `.env`; no workspace paths or resource IDs are hardcoded.

## C. Teardown (clean removal)

```bash
python3 scripts/teardown.py        # drops schemas (CASCADE), Vector Search, dashboard, Genie
databricks bundle destroy -t dev   # removes the app resource
```

`teardown.py` removes everything `setup.py` created with no orphans and tolerates missing
resources, so **`setup → teardown → setup` returns a clean, working state**. Set `DB_DASH_ID`
and `DB_GENIE_ID` (and `LAKEBASE_HOST` if used) so those resources are torn down too;
otherwise they're skipped.

## Rebranding / reuse

See the README "Rebranding" section — company name/logo, scenarios, products, and policy
wording are all synthetic and easy to swap. All data is fictional.
