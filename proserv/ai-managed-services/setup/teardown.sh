#!/usr/bin/env bash
# Remove everything setup/setup.sh created, with no orphans. Safe to re-run.
#   WAREHOUSE_ID=<id> [TARGET=dev|prod] [APP_NAME=..] ./setup/teardown.sh
#   1. bundle run sdi_cleanup : Genie agents, MLflow traces experiment, app SP catalog grant
#   2. bundle destroy         : app, jobs, pipeline (+ tables), volume, schema, Lakebase project
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
. "$ROOT/setup/_vars.sh"
echo "[teardown] 1/2 cleanup job"
databricks bundle run sdi_cleanup "${BUNDLE_ARGS[@]}" \
    || echo "[teardown] cleanup job failed or not deployed — continuing with destroy"
echo "[teardown] 2/2 bundle destroy"
databricks bundle destroy "${BUNDLE_ARGS[@]}" --auto-approve
echo "[teardown] done"
