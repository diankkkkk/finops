#!/usr/bin/env bash
# Capture the live demo (structured tables, Volume files, Lakebase rows) into
# resources/demo_snapshot/. Run once against the SOURCE workspace, then commit.
#
# Usage: bash scripts/export_demo.sh --config deploy.config.azure
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/lib/config.sh"

CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) echo "unknown arg $1"; exit 2;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config <file> required"; exit 2; }
load_config "$CONFIG"
require_vars DATABRICKS_PROFILE SQL_WAREHOUSE_ID CATALOG SCHEMA VOLUME_PATH || exit 1

SNAP="$ROOT/resources/demo_snapshot"
STAGE="$VOLUME_PATH/_export_stage"
mkdir -p "$SNAP/ddl" "$SNAP/parquet" "$SNAP/volume_files" "$SNAP/lakebase"

# Run one SQL statement, print JSON result to stdout.
run_sql() {
  # Assignment-first: passing the substitution directly as an arg trips bash 3.2's
  # nested-quote command-substitution parser (brace-expands the dict -> empty --json).
  local body
  body="$(python3 -c "import json,sys;print(json.dumps({'warehouse_id':sys.argv[1],'catalog':sys.argv[2],'schema':sys.argv[3],'statement':sys.argv[4],'wait_timeout':'50s'}))" "$SQL_WAREHOUSE_ID" "$CATALOG" "$SCHEMA" "$1")"
  dbx api post /api/2.0/sql/statements --json "$body"
}

echo "== 1. enumerate tables in $CATALOG.$SCHEMA =="
# Use information_schema (NOT SHOW TABLES, which also lists views) and exclude
# VIEWs: the snapshot's data step TRUNCATEs + COPY INTOs every entry, both of
# which are invalid on a view and would hard-abort the deploy. Views are
# recreated from DDL at deploy time (scripts/genie_views.sql), not snapshotted.
tables=$(run_sql "SELECT table_name FROM $CATALOG.information_schema.tables WHERE table_schema = '$SCHEMA' AND table_type <> 'VIEW' ORDER BY table_name" | python3 -c "import sys,json;d=json.load(sys.stdin);print('\n'.join(r[0] for r in d.get('result',{}).get('data_array',[])))")
echo "$tables" | sed '/^$/d' > "$SNAP/tables.txt"
echo "   $(wc -l < "$SNAP/tables.txt") tables (views excluded)"

echo "== 2. DDL + parquet per table =="
for t in $tables; do
  [ -n "$t" ] || continue
  # DDL
  run_sql "SHOW CREATE TABLE $CATALOG.$SCHEMA.$t" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('result',{}).get('data_array',[['']])[0][0])" \
    > "$SNAP/ddl/$t.sql"
  # rows -> parquet on the Volume staging path (overwrite)
  run_sql "INSERT OVERWRITE DIRECTORY '$STAGE/$t' USING PARQUET SELECT * FROM $CATALOG.$SCHEMA.$t" >/dev/null
  rm -rf "$SNAP/parquet/$t"; mkdir -p "$SNAP/parquet/$t"
  dbx fs cp --recursive --overwrite "dbfs:$STAGE/$t" "$SNAP/parquet/$t" >/dev/null
  echo "   [ok] $t"
done

echo "== 3. download Volume source_docs =="
rm -rf "$SNAP/volume_files/source_docs"
dbx fs cp --recursive --overwrite "dbfs:$VOLUME_PATH/source_docs" "$SNAP/volume_files/source_docs" >/dev/null

echo "== 4. Lakebase pg_dump (app schema) =="
# Uses the databricks postgres OAuth token; see DEPLOYMENT.md for the psql env setup.
if command -v pg_dump >/dev/null 2>&1 && [ -n "${PGHOST:-}" ]; then
  PGPASSWORD="$(dbx postgres generate-database-credential --json '{}' 2>/dev/null | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))" 2>/dev/null || true)" \
    pg_dump --no-owner --no-privileges -n app "${LAKEBASE_PG_DATABASE}" > "$SNAP/lakebase/app_dump.sql" 2>"$SNAP/lakebase/dump.log" \
    && echo "   dumped app schema" || echo "   WARN: pg_dump failed (see lakebase/dump.log); Lakebase will start empty on deploy"
else
  echo "   SKIP: pg_dump or PGHOST not set; Lakebase will start empty on deploy" > "$SNAP/lakebase/app_dump.sql"
fi

echo "== 5. clean stage + write manifest =="
dbx fs rm --recursive "dbfs:$STAGE" >/dev/null 2>&1 || true
python3 "$ROOT/scripts/lib/write_manifest.py" "$SNAP" "$WORKSPACE_ORG_ID"
echo "Done. Review 'git diff resources/demo_snapshot/manifest.json' then commit."
