# Setup & Teardown

Idempotent rebuild scripts for the Ironshore demo.

| Script | What it does |
|--------|--------------|
| `setup.sh` | Catalog/schemas/volumes (`IF NOT EXISTS`) → synthetic data + PDFs → volume upload (overwrite) → `bundle deploy` → pipeline + training run → column masking (`CREATE OR REPLACE`) → Genie space (create-or-update). |
| `teardown.sh` | `bundle destroy` → Genie space delete → Lakebase legacy DW removal → `DROP CATALOG … CASCADE`. Every step tolerates already-missing resources. |
| `genie_space.py` | Idempotent Genie space create/get/delete via the Genie REST API, from the checked-in definition `genie_space.json`. Called by both scripts; can be run standalone. |

## Usage

```bash
# Full rebuild from zero
./setup/setup.sh

# Rebuild code/bundle only (keep data + models)
./setup/setup.sh --skip-data --skip-models

# Full teardown
./setup/teardown.sh

# Teardown but keep the catalog/data
./setup/teardown.sh --keep-catalog
```

Environment overrides: `DATABRICKS_PROFILE`, `WAREHOUSE_ID`, `CATALOG`, `BUNDLE_TARGET`.

## Verified cycle

`setup → teardown → setup` ends in a clean, working state:

- setup is pure `IF NOT EXISTS` / `OR REPLACE` / `bundle deploy` / create-or-update — re-running never errors on existing objects
- teardown removes everything setup created (bundle resources, Genie space, Lakebase, catalog cascade) and skips gracefully when a resource is already gone
- the Genie space cycle was verified live against the demo workspace: `create → create` returns the same `space_id` (idempotent update, waits for list-API visibility), `delete → delete` reports already-clean, and duplicate timestamp-suffixed spaces from races are cleaned up automatically
- no Vector Search endpoint/index exists in this demo (verified: `databricks vector-search-endpoints list-endpoints` is empty), so there is nothing further to tear down — see `MANUAL_DEPLOY.md`
