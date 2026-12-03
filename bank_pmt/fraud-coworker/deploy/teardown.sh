#!/usr/bin/env bash
# Removes what setup.sh creates for one target, with no orphans. Dry run unless --yes.
#   1. Leftover gate scratch endpoints (<scoring endpoint>-plant), which gates normally delete.
#   2. UC models outside the bundle: fraud_ml.issuer_inhouse_xgb and fraud_ml.fraud_scoring_service.
#   3. bundle destroy with protect_history=false, which lifts prevent_destroy on the history
#      schemas and the Lakebase project. That deletes all demo data; setup.sh rebuilds it.
# The UC schemas and the scratch volume belong to the disputes state, so tear down with -t disputes to remove them.
# Not removed by this script (delete by hand): the Genie space, and MLflow experiments under your user folder.
# The catalog itself belongs to the workspace and is left in place.
# Usage: deploy/teardown.sh -t TARGET [-p PROFILE] [--yes]
set -euo pipefail
TARGET=""; PROFILE=""; YES=0
while [ $# -gt 0 ]; do
  case $1 in
    -t) TARGET=$2; shift 2 ;;
    -p) PROFILE=$2; shift 2 ;;
    --yes) YES=1; shift ;;
    *) echo "unknown arg $1" >&2; exit 2 ;;
  esac
done
[ -n "$TARGET" ] || { echo "usage: $0 -t TARGET [-p PROFILE] [--yes]  (disputes, demo or dev)" >&2; exit 2; }
PROFILE_ARGS=(); [ -n "$PROFILE" ] && PROFILE_ARGS=(-p "$PROFILE")
cd "$(dirname "$0")/.."
vars=$(databricks bundle validate -t "$TARGET" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} -o json | python3 -c "import json,sys;v=json.load(sys.stdin)['variables'];print(v['catalog']['value'], v['scoring_endpoint_name']['value'])")
CATALOG=${vars% *}; ENDPOINT=${vars#* }
do_() { if [ $YES = 1 ]; then echo "== $*"; "$@"; else echo "would run: $*"; fi; }
if databricks serving-endpoints get "${ENDPOINT}-plant" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} >/dev/null 2>&1; then
  do_ databricks serving-endpoints delete "${ENDPOINT}-plant" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"}
fi
for m in issuer_inhouse_xgb fraud_scoring_service; do
  if databricks registered-models get "$CATALOG.fraud_ml.$m" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} >/dev/null 2>&1; then
    do_ databricks registered-models delete "$CATALOG.fraud_ml.$m" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"}
  fi
done
do_ databricks bundle destroy -t "$TARGET" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} --var protect_history=false --auto-approve
[ $YES = 1 ] || echo "Dry run. Re-run with --yes to delete."
