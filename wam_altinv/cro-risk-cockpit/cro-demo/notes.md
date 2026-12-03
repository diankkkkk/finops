# Notes — Folder Reorganization (2026-07-25)

Grouped the loose root-level scripts into numbered folders by functionality.

## Folders created
- `01_schema_sql/` — `aggregation_views.sql` (moved from `sql/`)
- `02_data_seeding/` — all `seed_*.py` + `backfill_dv01_cs01.py`
- `03_setup_provisioning/` — `setup_genie_space.py`, `setup_liquidity_pipeline.py`, `setup_op_risk_ai.py`, `register_ccar_model.py`, `upload_notebooks.py`, `eval_genie_router.py`
- `04_pipelines/` — merged `pipeline/` + `pipelines/` (`databricks.yml`, `liquidity_pipeline.py`, `notebooks/`)
- `05_notebooks/` — `op_risk_ai_classification.sql`
- `06_risk_engine/` — renamed from `tools/` (`register_mc_model.py`, `register_risk_engine.py`, `register_risk_engine_job.json`)
- `07_architecture/` — `.drawio` + `.png` diagrams
- `08_docs/` — renamed from `docs/`

## Kept at root (would break the app if moved)
- `app.py`, `app.yaml`, `requirements.txt`, `README.md`, `frontend/`, `server/`
- `schema.sql` — loaded at runtime by `server/data/seed.py`
- `genie_spaces.json` — loaded at runtime by `server/genie_router.py`

## Path fixes applied (in moved scripts)
- `upload_notebooks.py`: `parent / "notebooks"` → `parent.parent / "05_notebooks"`
- `register_ccar_model.py`: `parent` → `parent.parent` (to reach `server/`)
- `setup_genie_space.py`: `parent` → `parent.parent` (to reach root `genie_spaces.json`)
- `setup_liquidity_pipeline.py`: `parent / "pipelines"` → `parent.parent / "04_pipelines"`
- `06_risk_engine/` docstring CLI paths: `@tools/...` → `@06_risk_engine/...`

All moved Python scripts byte-compile cleanly; no cross-references broken.
