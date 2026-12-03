#!/usr/bin/env bash
# Build the whole demo from zero with the bundle. Thin wrapper — the same two
# commands work on their own (see dab_instructions.md). Safe to re-run. Needs
# only the Databricks CLI (>= 1.26).
#   WAREHOUSE_ID=<id> [TARGET=dev|prod] [APP_NAME=..] [LAKEBASE_PROJECT=..] \
#   [CATALOG=..] [SCHEMA=..] ./setup/setup.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
. "$ROOT/setup/_vars.sh"
echo "[setup] target=$TARGET app=$APP_NAME lakebase=$LAKEBASE_PROJECT"
echo "[setup] 1/2 bundle deploy"
databricks bundle deploy "${BUNDLE_ARGS[@]}"
echo "[setup] 2/2 setup job"
databricks bundle run sdi_setup "${BUNDLE_ARGS[@]}"
echo "[setup] done — open the app from the Apps page (or: databricks apps get $APP_NAME)"
