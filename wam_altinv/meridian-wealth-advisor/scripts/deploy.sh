#!/usr/bin/env bash
# Idempotent, cloud-neutral orchestrator: replays resources/demo_snapshot/ into
# the workspace named by --config. Safe to re-run. Stops on first hard error.
#
# Usage:
#   bash scripts/deploy.sh --config deploy.config.aws
#   bash scripts/deploy.sh --config deploy.config.aws --only data
#   bash scripts/deploy.sh --config deploy.config.aws --skip mas
#   bash scripts/deploy.sh --config deploy.config.aws --setup-profile
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/lib/config.sh"
SNAP="$ROOT/resources/demo_snapshot"

CONFIG=""; ONLY=""; SKIP=""; SETUP_PROFILE=0; DATA_SOURCE="snapshot"
while [ $# -gt 0 ]; do case "$1" in
  --config) CONFIG="$2"; shift 2;;
  --only) ONLY="$2"; shift 2;;
  --skip) SKIP="$SKIP $2"; shift 2;;
  --setup-profile) SETUP_PROFILE=1; shift;;
  --data-source) DATA_SOURCE="$2"; shift 2;;
  *) echo "unknown arg $1"; exit 2;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config <file> required"; exit 2; }
load_config "$CONFIG"

run_sql() {
  # NOTE: build the JSON into a local var first. Passing "$(python3 -c "…{…}…")"
  # directly as a command argument trips bash 3.2's nested-quote-in-command-
  # substitution parser (macOS /bin/bash), which brace-expands the dict literal
  # and yields an empty --json. Assignment-first is immune.
  local body
  body="$(python3 -c "import json,sys;print(json.dumps({'warehouse_id':sys.argv[1],'statement':sys.argv[2],'wait_timeout':'50s'}))" "$SQL_WAREHOUSE_ID" "$1")"
  dbx api post /api/2.0/sql/statements --json "$body" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);st=d.get('status',{}).get('state','?');print(st);sys.exit(0 if st=='SUCCEEDED' else 1)"
}
want() { # want STEP -> 0 if this step should run
  local s="$1"
  case " $SKIP " in *" $s "*) return 1;; esac
  [ -z "$ONLY" ] || [ "$ONLY" = "$s" ]
}

# Build the Tech Stack deep-link --token args (app.yaml) for materialize_schema.py
# from the (possibly just-reloaded) config. Stable values derive from config;
# ephemeral agent/job/experiment IDs come from deploy.config.* — blank leaves the
# matching tile inert. Rebuilt at each call so a reloaded GENIE_SPACE_ID is picked
# up. No real workspace URL/ID lives in committed source (app.yaml keeps tokens).
build_ts_tokens() {
  TS_TOKENS=(
    --token "TECHSTACK_WORKSPACE_URL=${DATABRICKS_HOST:-}"
    --token "TECHSTACK_ORG_ID=${WORKSPACE_ORG_ID:-}"
    --token "TECHSTACK_GENIE_SPACE_ID=${GENIE_SPACE_ID:-}"
    --token "TECHSTACK_LINEAGE_CATALOG=${CATALOG}"
    --token "TECHSTACK_LINEAGE_SCHEMA=${SCHEMA}"
    --token "TECHSTACK_LINEAGE_TABLE=${TECHSTACK_LINEAGE_TABLE:-gold_app_households}"
    --token "TECHSTACK_JOB_ID=${TECHSTACK_JOB_ID:-}"
    --token "TECHSTACK_MAS_AGENT_ID=${TECHSTACK_MAS_AGENT_ID:-}"
    --token "TECHSTACK_KA_AGENT_ID=${TECHSTACK_KA_AGENT_ID:-}"
    --token "TECHSTACK_EXPERIMENT_ID=${TECHSTACK_EXPERIMENT_ID:-}"
  )
}

if [ "$SETUP_PROFILE" = "1" ]; then
  echo "Run:  databricks auth login --host <workspace-url> --profile <name>"
  echo "Then: databricks current-user me --profile <name>"
  echo "Then set DATABRICKS_PROFILE/DATABRICKS_HOST/CLOUD in $CONFIG and re-run without --setup-profile."
  exit 0
fi

require_vars DATABRICKS_PROFILE DATABRICKS_HOST SQL_WAREHOUSE_ID CATALOG SCHEMA VOLUME VOLUME_PATH BUNDLE_TARGET APP_NAME || exit 1

if want preflight; then
  echo "== preflight =="
  dbx current-user me >/dev/null || { echo "auth failed for profile $DATABRICKS_PROFILE"; exit 1; }
  confirm_host || exit 1
fi

if want catalog; then
  echo "== catalog $CATALOG =="
  if ! dbx catalogs get "$CATALOG" >/dev/null 2>&1; then
    # storage-root fallback for Default Storage accounts: reuse an existing catalog's root
    SR="$(dbx catalogs list -o json 2>/dev/null | python3 -c "import sys,json;[print(c.get('storage_root','')) or exit() for c in json.load(sys.stdin) if c.get('storage_root')]" 2>/dev/null | head -1 || true)"
    if [ -n "$SR" ]; then dbx catalogs create "$CATALOG" --storage-root "$SR" --comment "AWM Advisor demo (synthetic)";
    else dbx catalogs create "$CATALOG" --comment "AWM Advisor demo (synthetic)"; fi
  fi
fi

if want schema; then
  echo "== schema $CATALOG.$SCHEMA + volume $VOLUME =="
  run_sql "CREATE SCHEMA IF NOT EXISTS $CATALOG.$SCHEMA" || { echo "  SQL FAILED — aborting"; exit 1; }
  dbx volumes create "$CATALOG" "$SCHEMA" "$VOLUME" MANAGED 2>&1 | grep -viE 'already exists' || true
fi

if want data; then
  echo "== structured data ($DATA_SOURCE) =="
  if [ "$DATA_SOURCE" = "setup-sql" ]; then
    AWM_PROFILE="$DATABRICKS_PROFILE" AWM_WAREHOUSE="$SQL_WAREHOUSE_ID" AWM_CATALOG="$CATALOG" AWM_SCHEMA="$SCHEMA" \
      python3 "$ROOT/scripts/run_setup_sql.py"
  else
    STAGE="$VOLUME_PATH/_import_stage"
    DDL_TMP="$(mktemp)"
    for t in $(cat "$SNAP/tables.txt"); do
      [ -n "$t" ] || continue
      # Defense-in-depth: the data step TRUNCATEs + COPY INTOs each entry, which is
      # invalid on a view. export_demo.sh already excludes views from tables.txt, but
      # skip anything whose captured DDL is not a CREATE TABLE (e.g. a stale view DDL)
      # so a view can never hard-abort the deploy. Views are recreated separately.
      if ! grep -qiE '^\s*CREATE TABLE ' "$SNAP/ddl/$t.sql"; then
        echo "   [skip non-table] $t"; continue
      fi
      # 1) create the Delta table from captured DDL (rewrite catalog/schema if they differ from source;
      #    inject IF NOT EXISTS so re-runs are idempotent)
      sed -e "s/demo\.awm\./$CATALOG.$SCHEMA./g" -e "s/^CREATE TABLE /CREATE TABLE IF NOT EXISTS /" "$SNAP/ddl/$t.sql" > "$DDL_TMP"
      run_sql "$(cat "$DDL_TMP")" || { echo "  SQL FAILED — aborting"; exit 1; }
      # 2) upload parquet to a Volume stage, then load rows
      dbx fs cp --recursive --overwrite "$SNAP/parquet/$t" "dbfs:$STAGE/$t" >/dev/null
      run_sql "TRUNCATE TABLE $CATALOG.$SCHEMA.$t" || { echo "  SQL FAILED — aborting"; exit 1; }
      run_sql "COPY INTO $CATALOG.$SCHEMA.$t FROM 'dbfs:$STAGE/$t' FILEFORMAT = PARQUET COPY_OPTIONS ('mergeSchema'='true','force'='true')" || { echo "  SQL FAILED — aborting"; exit 1; }
      echo "   [ok] $t"
    done
    rm -f "$DDL_TMP"
    dbx fs rm --recursive "dbfs:$STAGE" >/dev/null 2>&1 || true
  fi
fi

if want docs; then
  echo "== docs -> volume =="
  bash "$ROOT/scripts/upload_docs.sh" --config "$CONFIG"
fi

if want genie; then
  echo "== genie space (automated) =="
  bash "$ROOT/scripts/provision_genie.sh" --config "$CONFIG"
  load_config "$CONFIG"  # reload captured GENIE_SPACE_ID
fi

if want pipeline; then
  echo "== ingestion pipeline (builds VS source/chunk tables) =="
  # Materialize the schema token into shipped-as-source files, then guarantee restore.
  # Also pass the FULL var set so bundle deploy does not revert the app resource to
  # branded defaults (genie/MAS/Lakebase) when only the pipeline step is re-run.
  MAT_FILES=$(git ls-files -- 'config/queries/*.sql' app.yaml)
  restore_tokens() { git checkout -- $MAT_FILES 2>/dev/null || true; }
  trap restore_tokens EXIT
  build_ts_tokens
  python3 "$ROOT/scripts/materialize_schema.py" --catalog "$CATALOG" --schema "$SCHEMA" "${TS_TOKENS[@]}" $MAT_FILES
  DBX_VARS=(--var "sql_warehouse_id=$SQL_WAREHOUSE_ID" --var "app_name=$APP_NAME" --var "catalog=$CATALOG" --var "schema=$SCHEMA" \
    --var "files_path=$VOLUME_PATH" --var "files_id=$CATALOG.$SCHEMA.$VOLUME" \
    --var "genie_space_name=$GENIE_SPACE_NAME" --var "genie_space_id=${GENIE_SPACE_ID:-placeholder}" \
    --var "serving_endpoint_name=${MAS_ENDPOINT_NAME:-placeholder}" \
    --var "outreach_model_endpoint_name=$OUTREACH_MODEL_ENDPOINT" \
    --var "postgres_branch=${LAKEBASE_BRANCH:-placeholder}" --var "postgres_database=${LAKEBASE_DATABASE:-placeholder}")
  DATABRICKS_HOST="$DATABRICKS_HOST" dbx bundle deploy -t "$BUNDLE_TARGET" "${DBX_VARS[@]}"
  DATABRICKS_HOST="$DATABRICKS_HOST" dbx bundle run meridian_wealth_demo_ingest -t "$BUNDLE_TARGET" "${DBX_VARS[@]}"
  restore_tokens; trap - EXIT
fi

if want lakebase-create; then
  echo "== lakebase create (idempotent) =="
  bash "$ROOT/scripts/provision_lakebase.sh" --config "$CONFIG"
fi

if want grants; then
  echo "== app SP grants (best-effort; app may not exist on first deploy) =="
  SP="$(dbx apps get "$APP_NAME" -o json 2>/dev/null | python3 -c "import sys,json;print(json.load(sys.stdin).get('service_principal_client_id',''))" 2>/dev/null || true)"
  if [ -n "$SP" ]; then
    dbx grants update catalog "$CATALOG" --json "{\"changes\":[{\"principal\":\"$SP\",\"add\":[\"USE_CATALOG\"]}]}" >/dev/null || true
    dbx grants update schema "$CATALOG.$SCHEMA" --json "{\"changes\":[{\"principal\":\"$SP\",\"add\":[\"USE_SCHEMA\",\"SELECT\"]}]}" >/dev/null || true
    echo "   granted $SP"
  else echo "   (no app SP yet — will grant after first app deploy; re-run '--only grants' then '--only app')"; fi
fi

if want vska; then
  echo "== vector search + knowledge assistant =="
  bash "$ROOT/scripts/provision_vector_search.sh" --config "$CONFIG"
  bash "$ROOT/scripts/provision_knowledge_assistant.sh" --config "$CONFIG"
fi

if want lakebase; then
  echo "== lakebase restore =="
  if [ -s "$SNAP/lakebase/app_dump.sql" ] && ! grep -q "^SKIP:" "$SNAP/lakebase/app_dump.sql"; then
    if command -v psql >/dev/null 2>&1 && [ -n "${PGHOST:-}" ]; then
      PGPASSWORD="$(dbx postgres generate-database-credential --json '{}' 2>/dev/null | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")" \
        psql "$LAKEBASE_PG_DATABASE" -v ON_ERROR_STOP=0 -f "$SNAP/lakebase/app_dump.sql" && echo "   restored app schema" || echo "   WARN: restore had errors (tables auto-create empty on app boot)"
    else echo "   SKIP: psql/PGHOST not set; app auto-creates empty tables on boot"; fi
  else echo "   no dump captured; app auto-creates empty tables on boot"; fi
fi

if want mas; then
  echo "== MAS supervisor (automated) =="
  bash "$ROOT/scripts/provision_mas.sh" --config "$CONFIG" || { echo "ERROR: provision_mas.sh failed (exit $?) — aborting"; exit 1; }
  load_config "$CONFIG"  # reload captured MAS_ENDPOINT_NAME
  if [ -z "${MAS_ENDPOINT_NAME:-}" ]; then echo "ERROR: MAS_ENDPOINT_NAME empty after provision_mas.sh — aborting app rebind"; exit 1; fi
fi

if want app; then
  echo "== bundle deploy + run app ($APP_NAME, target=$BUNDLE_TARGET) =="
  # Materialize the schema token into shipped-as-source files, then guarantee restore.
  MAT_FILES=$(git ls-files -- 'config/queries/*.sql' app.yaml)
  restore_tokens() { git checkout -- $MAT_FILES 2>/dev/null || true; }
  trap restore_tokens EXIT
  build_ts_tokens
  python3 "$ROOT/scripts/materialize_schema.py" --catalog "$CATALOG" --schema "$SCHEMA" "${TS_TOKENS[@]}" $MAT_FILES
  DBX_VARS=(--var "sql_warehouse_id=$SQL_WAREHOUSE_ID" --var "files_path=$VOLUME_PATH" --var "files_id=$CATALOG.$SCHEMA.$VOLUME" \
    --var "app_name=$APP_NAME" --var "catalog=$CATALOG" --var "schema=$SCHEMA" \
    --var "genie_space_id=${GENIE_SPACE_ID:-placeholder}" --var "genie_space_name=$GENIE_SPACE_NAME" \
    --var "serving_endpoint_name=${MAS_ENDPOINT_NAME:-placeholder}" --var "outreach_model_endpoint_name=$OUTREACH_MODEL_ENDPOINT" \
    --var "postgres_branch=${LAKEBASE_BRANCH:-placeholder}" --var "postgres_database=${LAKEBASE_DATABASE:-placeholder}")
  DATABRICKS_HOST="$DATABRICKS_HOST" dbx bundle deploy -t "$BUNDLE_TARGET" "${DBX_VARS[@]}"
  DATABRICKS_HOST="$DATABRICKS_HOST" dbx bundle run app -t "$BUNDLE_TARGET" "${DBX_VARS[@]}"
  restore_tokens; trap - EXIT
fi

if want verify; then
  echo "== verify =="
  python3 "$ROOT/scripts/lib/verify_snapshot.py" "$SNAP" "$DATABRICKS_PROFILE" "$SQL_WAREHOUSE_ID" "$CATALOG" "$SCHEMA"
  echo "Now run the browser acceptance gate in DEPLOYMENT.md."
fi
echo "deploy.sh complete."
