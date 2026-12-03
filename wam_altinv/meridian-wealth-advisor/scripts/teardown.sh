#!/usr/bin/env bash
# Reverse of deploy.sh. Default: drop the demo.awm SCHEMA only (never the catalog).
# Flags enable the heavier, shareable resources.
#
# Usage:
#   bash scripts/teardown.sh --config deploy.config.aws
#   bash scripts/teardown.sh --config deploy.config.aws --drop-ai --drop-lakebase --destroy-app
#   bash scripts/teardown.sh --config deploy.config.meridian --all   # full teardown, no orphans
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/lib/config.sh"
CONFIG=""; DROP_AI=0; DROP_LB=0; DESTROY_APP=0
while [ $# -gt 0 ]; do case "$1" in
  --config) CONFIG="$2"; shift 2;;
  --drop-ai) DROP_AI=1; shift;;
  --drop-lakebase) DROP_LB=1; shift;;
  --destroy-app) DESTROY_APP=1; shift;;
  --all) DROP_AI=1; DROP_LB=1; DESTROY_APP=1; shift;;
  *) echo "unknown arg $1"; exit 2;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"; require_vars DATABRICKS_PROFILE DATABRICKS_HOST SQL_WAREHOUSE_ID CATALOG SCHEMA || exit 1
confirm_host || exit 1

run_sql() { local body; body="$(python3 -c "import json,sys;print(json.dumps({'warehouse_id':sys.argv[1],'statement':sys.argv[2],'wait_timeout':'50s'}))" "$SQL_WAREHOUSE_ID" "$1")"; dbx api post /api/2.0/sql/statements --json "$body" >/dev/null; }

if [ "$DESTROY_APP" = "1" ]; then
  echo "== bundle destroy app =="
  DATABRICKS_HOST="$DATABRICKS_HOST" dbx bundle destroy -t "$BUNDLE_TARGET" --auto-approve || true
fi
if [ "$DROP_AI" = "1" ]; then
  echo "== drop MAS / KA / VS / Genie (CLI; idempotent) =="
  # MAS serving endpoint
  if [ -n "${MAS_ENDPOINT_NAME:-}" ]; then
    dbx serving-endpoints delete "$MAS_ENDPOINT_NAME" 2>/dev/null && echo "   deleted serving endpoint $MAS_ENDPOINT_NAME" || echo "   (serving endpoint already gone: $MAS_ENDPOINT_NAME)"
  fi
  # MAS supervisor agent — rediscover by display name (resource name = supervisor-agents/{id})
  mas_agent=$(dbx supervisor-agents list-supervisor-agents -o json 2>/dev/null | python3 -c "
import sys,json
raw=sys.stdin.read().strip(); d=json.loads(raw) if raw else []
items=d.get('supervisor_agents',[]) if isinstance(d,dict) else d
print(next((a.get('name','') for a in items if isinstance(a,dict) and a.get('display_name')=='${MAS_NAME:-}'),''))" 2>/dev/null || true)
  if [ -n "$mas_agent" ]; then
    dbx supervisor-agents delete-supervisor-agent "$mas_agent" 2>/dev/null && echo "   deleted supervisor agent $mas_agent" || echo "   (supervisor agent delete skipped: $mas_agent)"
  fi
  # Knowledge Assistant — rediscover by display name (resource name)
  ka_res=$(dbx knowledge-assistants list-knowledge-assistants -o json 2>/dev/null | python3 -c "
import sys,json
raw=sys.stdin.read().strip(); d=json.loads(raw) if raw else []
items=d.get('knowledge_assistants',[]) if isinstance(d,dict) else d
print(next((k.get('name','') for k in items if isinstance(k,dict) and k.get('display_name')=='${KA_NAME:-}'),''))" 2>/dev/null || true)
  if [ -n "$ka_res" ]; then
    dbx knowledge-assistants delete-knowledge-assistant "$ka_res" 2>/dev/null && echo "   deleted knowledge assistant $ka_res" || echo "   (KA delete skipped: $ka_res)"
  fi
  # Vector Search indexes + endpoint
  for idx in vs_signals vs_sec_filings vs_earnings_transcripts vs_trust_docs; do
    dbx vector-search-indexes delete-index "$CATALOG.$SCHEMA.$idx" 2>/dev/null && echo "   deleted index $idx" || true
  done
  if [ -n "${VS_ENDPOINT:-}" ]; then
    dbx vector-search-endpoints delete-endpoint "$VS_ENDPOINT" 2>/dev/null && echo "   deleted VS endpoint $VS_ENDPOINT" || echo "   (VS endpoint already gone: $VS_ENDPOINT)"
  fi
  # Genie space (trash)
  if [ -n "${GENIE_SPACE_ID:-}" ]; then
    dbx genie trash-space "$GENIE_SPACE_ID" 2>/dev/null && echo "   trashed genie space $GENIE_SPACE_ID" || echo "   (genie space already gone: $GENIE_SPACE_ID)"
  fi
  # Return the config to its intended blank state so the next deploy provisions
  # fresh Genie/MAS instead of feeding a now-trashed GENIE_SPACE_ID into bundle deploy
  # (which would 404 with "Space <id> has been trashed"). Blank -> deploy.sh uses
  # the 'placeholder' default, exactly like a first-time deploy.
  set_config_var GENIE_SPACE_ID ""
  set_config_var MAS_ENDPOINT_NAME ""
fi
if [ "$DROP_LB" = "1" ]; then
  echo "== drop Lakebase app schema =="
  if command -v psql >/dev/null 2>&1 && [ -n "${PGHOST:-}" ]; then
    PGPASSWORD="$(dbx postgres generate-database-credential --json '{}' 2>/dev/null | python3 -c "import sys,json;print(json.load(sys.stdin).get('token',''))")" \
      psql "$LAKEBASE_PG_DATABASE" -c "DROP SCHEMA IF EXISTS app CASCADE" || true
  else echo "   SKIP: psql/PGHOST not set"; fi
fi
echo "== drop schema $CATALOG.$SCHEMA (never the catalog) =="
run_sql "DROP SCHEMA IF EXISTS $CATALOG.$SCHEMA CASCADE"
echo "teardown complete."
