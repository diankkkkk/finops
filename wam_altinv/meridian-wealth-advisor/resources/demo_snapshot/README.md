# demo_snapshot — captured-live replication source of truth

This directory is a self-contained capture of the AWM Advisor demo data, produced by
`scripts/export_demo.sh` against the source workspace (see `manifest.json` for when/where).
`scripts/deploy.sh` replays it into any target workspace (AWS/Azure/GCP).

## Contents
- `ddl/<table>.sql`        — `SHOW CREATE TABLE demo.awm.<t>` (exact Delta DDL: CDF, PK, props)
- `parquet/<table>/`       — table rows as Parquet (Delta-fidelity on reload)
- `volume_files/source_docs/` — files downloaded live from the source UC Volume
- `lakebase/app_dump.sql`  — `pg_dump` of the Lakebase `app` schema (interaction data)
- `manifest.json`          — table list, row counts, file SHA-256s, capture metadata

## Authority
- `setup/setup.sql` + `data/source_docs/` are the *from-scratch authoring* source.
- THIS directory is the *captured-live* source of truth for replication. Its
  `volume_files/` SUPERSEDES `data/source_docs/` for the deploy-time Volume upload.

## Refreshing
Re-run `bash scripts/export_demo.sh --config deploy.config.azure`. It overwrites in place;
`git diff manifest.json` shows row-count/checksum drift even though parquet is binary.
