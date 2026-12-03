# FINS Insurance Distribution App — Declarative Automation Bundle

A Databricks App for insurance distribution optimization (captive, non-captive, agent and
NPS views with embedded AI/BI dashboards, Genie spaces, and LLM-generated agent emails),
packaged as a Databricks bundle that deploys into any workspace.

All data is **synthetic**: names, emails (`@example.net`) and phone numbers are generated,
and "Haven Insurance" is a fictional brand.

## Enablement assets

| Asset | Link |
|---|---|
| Pitch deck | [The Databricks Data Intelligence Platform for Distribution](https://docs.google.com/presentation/d/1CNypWzBUmjEbwd7IihNS57bjnwMaX_8R5gyk6UA4uP0/edit) |
| Demo video | [Demo recording (9 min)](https://drive.google.com/file/d/1qYzE2nob7t5XmfiZhdFFcsTKh6_EVRET/view) |
| Demo script | [Insurance Distribution demo script](https://docs.google.com/document/d/1_7ZOeO-PrBrdmUy6XFFT8h4fEWThG9tOtPNcPbkpS0w/edit) |

See [`enablement/`](enablement/README.md) for how to prepare and run the demo.

## Prerequisites

| Requirement | Details |
|---|---|
| Databricks CLI | v0.250+ (`databricks --version`) |
| CLI profile | One authenticated profile per target workspace (`databricks auth login --host <url> --profile <name>`) |
| Python 3 + PyYAML | `python3 -c "import yaml"` (used to render dashboard/Genie templates) |
| Unity Catalog | An existing catalog where you can `CREATE SCHEMA` (or an existing schema where you can `CREATE TABLE`) |
| Workspace | A SQL warehouse and the `databricks-gpt-5-4-mini` serving endpoint (or override `model_endpoint`) |

## Repository layout

```
├── databricks.yml          # bundle root — per-target catalog/schema/warehouse name (no hosts or IDs)
├── resources/              # app, dashboards, Genie spaces, seed job
├── setup/                  # everything that builds or removes the demo
│   ├── setup.sh            # build from zero / re-run safely: render → deploy → seed → start app
│   ├── teardown.sh         # remove everything setup created (safe to re-run)
│   ├── teardown_data.py    # revoke app grants, drop seeded tables + schema
│   ├── bundle_vars.py      # resolves per-target values from databricks.yml
│   ├── render_templates.py # splices catalog/schema/suffix into dashboard/Genie JSON
│   ├── export_data.py      # re-exports DDL + CSV seed data from a source workspace
│   └── notebooks/load_seed.py  # seed job: CREATE SCHEMA IF NOT EXISTS + CREATE OR REPLACE TABLE
├── src/app/                # Flask app source
├── dashboards/             # Lakeview dashboard templates (table refs use {{TABLE_SUFFIX_ANCHOR}})
├── genie/                  # Genie space templates (table refs use {{TABLE_SUFFIX_ANCHOR}})
├── data/                   # templated DDL (data/ddl) and CSV seed data (data/seed), 14 tables
├── enablement/             # pitch deck, demo video, demo script (links)
└── build/                  # rendered templates (git-ignored)
```

## Setup and teardown

```bash
./setup/setup.sh    <target> <profile>          # e.g. ./setup/setup.sh test fevm-insurance-demo
./setup/setup.sh    <target> <profile> --seed   # also reload the seed data
./setup/teardown.sh <target> <profile>          # remove everything setup created
```

The workspace is whatever `<profile>` points at. Both scripts are idempotent and need no
manual pre-steps; `setup → teardown → setup` ends in a working demo.

**setup.sh**

1. Renders `dashboards/` and `genie/` into `build/` with the target's catalog, schema and suffix.
2. If any seeded table is missing (first run, or after teardown), deploys with empty Genie
   spaces, runs the `seed_data` job (`CREATE SCHEMA IF NOT EXISTS`, `CREATE OR REPLACE TABLE`,
   reload from CSV, grant the app read access), then redeploys with the full Genie config.
3. `databricks bundle deploy`, then `databricks bundle run ins_distribution` to deploy the
   app code with its command/env and start it.

**teardown.sh**

1. Revokes the app service principal's catalog/schema grants, drops the 14 seeded tables,
   and drops the schema (`RESTRICT`, so it never deletes objects setup didn't create;
   skipped when `teardown_drop_schema` is `"false"`).
2. `databricks bundle destroy`: app and its service principal, dashboards, Genie spaces,
   seed job, and the bundle's workspace files.
3. Waits for the app deletion to finish so the next setup can reuse the app name.

The catalog is never created or dropped — it must already exist.

### Adding a workspace

Add a target to `databricks.yml` with `catalog_name`, `schema_name`, `table_suffix` and
`warehouse_name` (looked up by name; defaults to `Serverless Starter Warehouse`). Any value
can also be overridden at deploy time, e.g. `BUNDLE_VAR_warehouse_id=<id> ./setup/setup.sh …`.

## How the app is wired (no manual steps)

| Need | Provided by |
|---|---|
| App command + env vars | `config` block in `resources/app.yml` (there is no `app.yaml`) |
| Warehouse access + ID | `sql_warehouse` app resource (`value_from: warehouse`) |
| Model endpoint access | `serving_endpoint` app resource (`value_from: llm`) |
| Genie access + IDs | `genie_space` app resources (`CAN_RUN`, `value_from`) |
| Dashboard access + IDs | `CAN_RUN` permissions for the app's service principal in `resources/dashboards.yml`; IDs via `${resources.dashboards.*.id}` |
| Table access | Seed job grants `SELECT` on each table (and tries `USE CATALOG` / `USE SCHEMA`) to the app's service principal |
| OAuth for embedding | `DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET` injected by the Apps runtime |
| Workspace ID (embed URLs) | Looked up at runtime from the workspace |

No secrets, tokens, hosts or resource IDs are stored in the app source.

## Targets

| | dev | test | prod |
|---|---|---|---|
| Tables | `financial_services.insurance_distribution.*_dev` | `insurance_demo_catalog.insurance_distribution.*` | `insur_prod.insurance_distribution.*` |
| Warehouse (by name) | Shared Endpoint | Serverless Starter Warehouse | Serverless Starter Warehouse |
| Teardown drops schema | no (shared schema) | yes | yes |
| App name | `fins-ins-distribution-dev` | `fins-ins-distribution-test` | `fins-ins-distribution-prod` |

The workspace for each target is chosen by the CLI profile you pass.

## Verification checklist

After deploying, open the app URL (`databricks apps get <app_name> -p <profile>`) and check:

- [ ] `/analytics?app=cap`, `/analytics?app=ncap`, `/analytics` — dashboards embed and show data
- [ ] `/nps` — NPS dashboard embeds
- [ ] `/genie` — a conversation returns answers from the target's tables
- [ ] `/broker-agent` — agent matching table loads
- [ ] `/approval` — approval workflow loads
- [ ] Email generation returns text from the model endpoint

## Refreshing seed data

```bash
python3 setup/export_data.py --profile <p> --warehouse-id <id> --catalog <c> --schema <s>
```

## Tests

```bash
python3 -m pytest -q tests
```
