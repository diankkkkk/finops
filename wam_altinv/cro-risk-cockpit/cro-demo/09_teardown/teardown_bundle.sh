#!/usr/bin/env bash
# teardown_bundle.sh — Destroy the DAB-deployed resources (the "code" side):
# the Databricks App, ETF ingestion pipeline, ETF daily job, and data-generation
# job. Optionally deletes a manually-synced workspace folder too.
#
# Does NOT drop data — use teardown_data.py for that.
#
# DRY-RUN by default; pass --confirm to actually destroy.
#
# Config (env-overridable):
#   TARGET                (default: dev)
#   DATABRICKS_PROFILE    (default: fevm-serverless)
#   SYNCED_WORKSPACE_PATH (default: unset -> skipped; e.g. /Workspace/Users/<you>/cro-demo)
set -euo pipefail

TARGET="${TARGET:-dev}"
PROFILE="${DATABRICKS_PROFILE:-fevm-serverless}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIRM="${1:-}"

echo "Bundle root : $ROOT"
echo "Target      : $TARGET   Profile: $PROFILE"
[ -n "${SYNCED_WORKSPACE_PATH:-}" ] && echo "Synced dir  : $SYNCED_WORKSPACE_PATH"

if [ "$CONFIRM" != "--confirm" ]; then
  echo
  echo "[dry-run] would run:"
  echo "  databricks bundle destroy --target $TARGET --profile $PROFILE --auto-approve"
  [ -n "${SYNCED_WORKSPACE_PATH:-}" ] && \
    echo "  databricks workspace delete $SYNCED_WORKSPACE_PATH --recursive --profile $PROFILE"
  echo
  echo "Re-run with --confirm to actually destroy the deployed resources."
  exit 0
fi

cd "$ROOT"
databricks bundle destroy --target "$TARGET" --profile "$PROFILE" --auto-approve
echo "✓ Bundle resources destroyed (app, pipeline, jobs)."

if [ -n "${SYNCED_WORKSPACE_PATH:-}" ]; then
  databricks workspace delete "$SYNCED_WORKSPACE_PATH" --recursive --profile "$PROFILE"
  echo "✓ Deleted synced workspace folder: $SYNCED_WORKSPACE_PATH"
fi
