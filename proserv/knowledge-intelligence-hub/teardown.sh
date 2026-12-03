#!/usr/bin/env bash
# Tear down everything the demo creates in a workspace, so it can be rebuilt
# from scratch. Idempotent: anything already gone is skipped, so the script can
# be re-run safely after a partial teardown.
#
# Usage:
#   ./teardown.sh                 # dry run: list what would be deleted
#   ./teardown.sh --yes           # delete it
#
# Options:
#   -t, --target <name>     bundle target (default: dev)
#   -p, --profile <name>    Databricks CLI profile (default: DATABRICKS_CONFIG_PROFILE)
#   --keep-data             keep the Unity Catalog schema (tables, volumes, model)
#   --keep-lakebase         keep the Lakebase project (app state)
#   --yes                   actually delete (without it nothing is changed)
#
# Resource names come from the bundle variables in databricks.yml; override any
# of them with --var name=value, e.g. --var catalog=my_catalog.
#
# Deletes, in order:
#   1. the Databricks App
#   2. the bundle's jobs and pipeline, and its workspace files
#   3. the triage Model Serving endpoint
#   4. the Vector Search indexes and endpoint
#   5. the Genie space
#   6. the UC schema (tables, volumes, metric view, registered model)
#   7. the Lakebase project
#
# To rebuild afterwards, follow "Running it" in README.md.
set -uo pipefail

TARGET="dev"
PROFILE="${DATABRICKS_CONFIG_PROFILE:-}"
APPLY=0
KEEP_DATA=0
KEEP_LAKEBASE=0
VAR_OVERRIDES=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        -t|--target)    TARGET="$2"; shift 2 ;;
        -p|--profile)   PROFILE="$2"; shift 2 ;;
        --var)          VAR_OVERRIDES+=("$2"); shift 2 ;;
        --keep-data)    KEEP_DATA=1; shift ;;
        --keep-lakebase) KEEP_LAKEBASE=1; shift ;;
        --yes)          APPLY=1; shift ;;
        -h|--help)      sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *)              echo "Unknown arg: $1 (see --help)" >&2; exit 1 ;;
    esac
done

cd "$(dirname "${BASH_SOURCE[0]}")"

CLI=(databricks)
[[ -n "$PROFILE" ]] && CLI+=(--profile "$PROFILE")
BUNDLE_FLAGS=(-t "$TARGET")
for v in "${VAR_OVERRIDES[@]+"${VAR_OVERRIDES[@]}"}"; do BUNDLE_FLAGS+=(--var "$v"); done

log()  { echo "[teardown] $*"; }

# Run a delete; treat "not found" as already done so re-runs are clean.
run() {
    local what="$1"; shift
    if [[ $APPLY -eq 0 ]]; then
        log "would delete $what"
        return 0
    fi
    local out
    if out="$("${CLI[@]}" "$@" 2>&1)"; then
        log "deleted $what"
    elif grep -qiE "not.?found|does not exist|RESOURCE_DOES_NOT_EXIST|404" <<<"$out"; then
        log "skip $what (already gone)"
    else
        log "FAILED $what: $(tail -1 <<<"$out")"
        FAILURES=$((FAILURES + 1))
    fi
}
FAILURES=0

# ── Resolve names from the bundle ───────────────────────────────────────────
SUMMARY="$("${CLI[@]}" bundle summary "${BUNDLE_FLAGS[@]}" -o json 2>/dev/null)" || {
    echo "[teardown] ERROR: 'databricks bundle summary' failed. Check the profile / target." >&2
    exit 1
}
VALIDATE="$("${CLI[@]}" bundle validate "${BUNDLE_FLAGS[@]}" -o json 2>/dev/null)"

var() {
    python3 -c "import json,sys; print(json.load(sys.stdin)['variables']['$1']['value'])" <<<"$VALIDATE"
}
CATALOG="$(var catalog)"
SCHEMA="$(var schema)"
WAREHOUSE_ID="$(var warehouse_id)"
APP_NAME="$(var app_name)"
GENIE_SPACE_ID="$(var genie_space_id)"
VS_ENDPOINT="$(var vs_endpoint_name)"
TRIAGE_ENDPOINT="$(var triage_endpoint_name)"
LAKEBASE_PROJECT="$(var lakebase_project_id)"

read -r ROOT_PATH < <(python3 -c "import json,sys; print(json.load(sys.stdin)['workspace']['root_path'])" <<<"$SUMMARY")
JOB_IDS="$(python3 -c "
import json,sys
for j in json.load(sys.stdin)['resources'].get('jobs',{}).values():
    if j.get('id'): print(j['id'])" <<<"$SUMMARY")"
PIPELINE_IDS="$(python3 -c "
import json,sys
for p in json.load(sys.stdin)['resources'].get('pipelines',{}).values():
    if p.get('id'): print(p['id'])" <<<"$SUMMARY")"

[[ $APPLY -eq 0 ]] && log "DRY RUN — nothing will be changed. Re-run with --yes to delete."
log "target=$TARGET catalog=$CATALOG schema=$SCHEMA app=$APP_NAME"

# ── 1. App ───────────────────────────────────────────────────────────────────
run "app $APP_NAME" apps delete "$APP_NAME"

# ── 2. Bundle jobs, pipeline, workspace files ───────────────────────────────
# Deleted directly rather than via `bundle destroy`, because the app resource
# has prevent_destroy set.
for id in $JOB_IDS; do run "job $id" jobs delete "$id"; done
for id in $PIPELINE_IDS; do run "pipeline $id" pipelines delete "$id"; done
run "bundle files $ROOT_PATH" workspace delete "$ROOT_PATH" --recursive

# ── 3. Triage serving endpoint ──────────────────────────────────────────────
run "serving endpoint $TRIAGE_ENDPOINT" serving-endpoints delete "$TRIAGE_ENDPOINT"

# ── 4. Vector Search ────────────────────────────────────────────────────────
for idx in vs_asset_index kb_index; do
    run "vector index $CATALOG.$SCHEMA.$idx" vector-search-indexes delete-index "$CATALOG.$SCHEMA.$idx"
done
run "vector search endpoint $VS_ENDPOINT" vector-search-endpoints delete-endpoint "$VS_ENDPOINT"

# ── 5. Genie space ──────────────────────────────────────────────────────────
run "genie space $GENIE_SPACE_ID" genie trash-space "$GENIE_SPACE_ID"

# ── 6. Unity Catalog schema ─────────────────────────────────────────────────
if [[ $KEEP_DATA -eq 1 ]]; then
    log "keep schema $CATALOG.$SCHEMA (--keep-data)"
else
    run "model $CATALOG.$SCHEMA.sanitization_triage_classifier" \
        registered-models delete "$CATALOG.$SCHEMA.sanitization_triage_classifier"
    if [[ $APPLY -eq 0 ]]; then
        log "would drop schema $CATALOG.$SCHEMA (CASCADE)"
    else
        stmt="$(python3 -c "import json; print(json.dumps({'warehouse_id': '$WAREHOUSE_ID', 'wait_timeout': '50s', 'statement': 'DROP SCHEMA IF EXISTS \`$CATALOG\`.\`$SCHEMA\` CASCADE'}))")"
        state="$("${CLI[@]}" api post /api/2.0/sql/statements --json "$stmt" 2>&1 \
            | python3 -c "import json,sys; print(json.load(sys.stdin)['status']['state'])" 2>/dev/null)"
        if [[ "$state" == "SUCCEEDED" ]]; then
            log "dropped schema $CATALOG.$SCHEMA"
        else
            log "FAILED drop schema $CATALOG.$SCHEMA (state=${state:-error})"
            FAILURES=$((FAILURES + 1))
        fi
    fi
fi

# ── 7. Lakebase ─────────────────────────────────────────────────────────────
if [[ $KEEP_LAKEBASE -eq 1 ]]; then
    log "keep Lakebase project $LAKEBASE_PROJECT (--keep-lakebase)"
else
    run "Lakebase project $LAKEBASE_PROJECT" postgres delete-project "projects/$LAKEBASE_PROJECT"
fi

if [[ $FAILURES -gt 0 ]]; then
    log "finished with $FAILURES failure(s); fix and re-run (completed steps are skipped)."
    exit 1
fi
log "done."
