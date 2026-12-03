#!/usr/bin/env bash
# Investment Research & Demand Intelligence — full teardown. Removes EVERYTHING setup + the bundle created, with
# no orphans, and is safe to re-run (every step is idempotent):
#   1. `databricks bundle destroy`  -> the two jobs + the app
#   2. setup/teardown.py            -> Vector Search index+endpoint, Genie
#                                      spaces (via GENIE_SPACE_IDS), and the six
#                                      research_* UC schemas (cascade)
#
# Destructive by design, so it will NOT act unless you confirm:
#   ./setup/teardown.sh --yes        (or set FORCE=1)
# Without --yes it prints the plan and exits without changing anything.
#
# Env:
#   APP_PROFILE       CLI profile (default: DEFAULT)
#   TARGET            bundle target to destroy (default: dev)
#   APP_CATALOG       catalog holding the research_* schemas (default: ray_serverless_catalog)
#   APP_VS_ENDPOINT   Vector Search endpoint name (default: research-vs-endpoint)
#   GENIE_SPACE_IDS   optional comma-separated Genie space ids to delete
set -euo pipefail

cd "$(dirname "$0")/.."

: "${APP_PROFILE:=DEFAULT}"
: "${TARGET:=dev}"
: "${APP_CATALOG:=ray_serverless_catalog}"
: "${APP_SCHEMA:=research_demand_intelligence}"
: "${APP_VS_ENDPOINT:=research-vs-endpoint}"
: "${GENIE_SPACE_IDS:=}"
export APP_PROFILE APP_CATALOG APP_SCHEMA APP_VS_ENDPOINT GENIE_SPACE_IDS

CONFIRM=0
[ "${1:-}" = "--yes" ] && CONFIRM=1
[ "${FORCE:-0}" = "1" ] && CONFIRM=1

echo "== Investment Research & Demand Intelligence teardown plan =="
echo "   profile=$APP_PROFILE  target=$TARGET  catalog=$APP_CATALOG  schema=$APP_SCHEMA"
echo "   1) databricks bundle destroy -t $TARGET   (jobs + app)"
echo "   2) drop VS index+endpoint ($APP_VS_ENDPOINT), Genie spaces, and the $APP_SCHEMA schema"
echo

if [ "$CONFIRM" != "1" ]; then
  echo "Dry run — nothing changed. Re-run with --yes (or FORCE=1) to execute." >&2
  exit 0
fi

echo ">> databricks bundle destroy -t $TARGET"
databricks bundle destroy -t "$TARGET" -p "$APP_PROFILE" --auto-approve || \
  echo "   (bundle destroy reported an issue — continuing with data teardown)"

echo ">> python3 setup/teardown.py"
python3 setup/teardown.py

echo
echo "== Teardown complete =="
