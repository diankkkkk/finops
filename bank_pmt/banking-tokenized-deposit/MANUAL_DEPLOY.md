# Deploy matrix — bundle vs. scripts

Every component is created and torn down by a script or the bundle — **no manual UI steps**.
The Asset Bundle (`databricks.yml`) owns the **Databricks App**; everything else is a
first-class Databricks resource that isn't a DAB resource type, so it's provisioned by the
idempotent scripts in `setup/`. All workspace URLs/IDs are bundle variables or
env-overridable defaults.

## 1. Databricks App — the bundle
- **Deploy:** `databricks bundle deploy -t dev` (isolated `td-control-tower-dev`) or
  `-t fevm` (shared live `td-control-tower`). Attached resources (SQL warehouse, Lakebase
  database, and the `databricks-claude-sonnet-5` serving endpoint, routed via the **AI
  Gateway**) are declared in `databricks.yml` and granted at deploy time.
- **Teardown:** `databricks bundle destroy -t <target>`.

## 2. Everything else — `setup/` scripts (idempotent, scripted create + teardown)
| Component | Create | Teardown |
|---|---|---|
| **Unity Catalog** `${TD_CATALOG}` (schemas/tables/data/AML/metric views) | `python setup/setup_all.py` | `python setup/teardown.py --yes` → `DROP CATALOG … CASCADE` |
| **Lakebase instance** `${LAKEBASE_INSTANCE}` + `atlas_control_tower` DB + schema + seed | `python setup/lakebase_setup.py` (creates the instance if absent, ensures the DB, applies schema, seeds) | `setup/teardown.py --yes` → `delete-database-instance` |
| **Genie space** (`GENIE_SPACE_ID`) | `python setup/genie_setup.py` (creates from `genie/serialized_space.json` if absent; idempotent by title) | `setup/teardown.py --yes` → `trash-space` |

`setup/setup_all.py` runs all of section 2 in order (skip parts with `TD_SKIP_LAKEBASE=1` /
`TD_SKIP_GENIE=1`; Lakebase needs `psql` on PATH). `setup/teardown.py --yes` removes all of
section 2 in one shot (guarded — dry-runs without `--yes`), and is idempotent (missing
resources are skipped). Set `TD_CATALOG` / `LAKEBASE_INSTANCE` / `GENIE_SPACE_TITLE` to work
an isolated (e.g. CI) copy without touching the shared demo.

## 3. Nothing to deploy
- **Foundation Model endpoint** `databricks-claude-sonnet-5` — a built-in Databricks FM
  endpoint routed via the AI Gateway. The bundle only grants the app `CAN_QUERY`; there is
  nothing to create or tear down.

## Full lifecycle (clean workspace → working demo → clean workspace)
```
# up
python setup/setup_all.py            # UC data + Lakebase + Genie
databricks bundle deploy -t fevm     # the app

# down
databricks bundle destroy -t fevm    # the app
python setup/teardown.py --yes       # UC catalog + Lakebase instance + Genie space
```
