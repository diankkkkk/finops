# Demo lifecycle — setup & teardown

Everything needed to stand the demo up from zero (or tear it down cleanly) lives here. All scripts are **idempotent** — safe to re-run over an existing install — and need **no third-party installs**: an authenticated Databricks CLI (`databricks auth login`) or, inside a notebook/job, the ambient `databricks-sdk`.

| File | Purpose |
|---|---|
| `setup.py` | One command: UC catalog/schema/volume → bronze/silver medallion + lineage → `dashboard_sections` from the checked-in snapshot → gold/Genie typed tables + date-floating story views → Genie space (create or update from `genie_space_export.json`). `--deploy prod` also deploys + starts the app via the bundle. |
| `teardown.py` | Removes everything setup created: bundle resources (`--bundle-target`), the app + jobs by name, the Genie space, then `DROP SCHEMA … CASCADE`. Prints the plan; requires `--yes` to execute. |
| `common.py` | Shared config + SQL/REST executor (databricks-sdk when available, CLI subprocess otherwise). |
| `seed_medallion.py` | Deterministic bronze subledgers + silver facts + `lineage_edges` (fixed seed — every rerun reproduces identical rows). |
| `genie_space.py` | Create/update/delete the Genie space from `genie_space_export.json`; remaps table identifiers when targeting a non-default schema and finds existing spaces by title so re-runs never duplicate. |
| `setup_data_notebook.py` | Notebook wrapper the bundle's `demo_setup` job runs on serverless. |

## Config

Environment variables (or the matching CLI flags / bundle variables in `databricks.yml`):

- `DATABRICKS_CONFIG_PROFILE` — CLI/SDK profile (else default profile / ambient auth)
- `DATABRICKS_WAREHOUSE_ID` — SQL warehouse (else first available; bundle: `var.warehouse_id`)
- `TREASURY_CATALOG` / `TREASURY_SCHEMA` — target location (default `treasury_catalog.treasury_cc`; bundle: `var.catalog` / `var.schema`)
- `GENIE_SPACE_ID` — existing Genie space to update (else resolved from the export → by title → created)

## Examples

```bash
python3 setup/setup.py --profile <profile>                    # data + Genie space
python3 setup/setup.py --profile <profile> --deploy prod      # …and the app
python3 setup/teardown.py --profile <profile> --yes           # full teardown (dry-run without --yes)

# Full sandbox copy — how setup → teardown → setup is verified without
# touching the live demo schema:
TREASURY_SCHEMA=treasury_cc_ci python3 setup/setup.py --profile <profile>
TREASURY_SCHEMA=treasury_cc_ci python3 setup/teardown.py --profile <profile> --keep-app --yes
```
