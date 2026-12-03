#!/usr/bin/env bash
# Remove everything setup created for one bundle target: data first, then apps/jobs.
# Safe to re-run.
#   setup/teardown.sh [target] [extra bundle flags, e.g. -p <profile>]
set -euo pipefail
cd "$(dirname "$0")/.."

TARGET="${1:-dev}"
shift || true

# The teardown job must exist in the workspace to run it; deploy only if it isn't there yet
if ! databricks bundle summary -t "$TARGET" "$@" -o json \
    | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["resources"]["jobs"]["teardown"].get("id") else 1)'; then
  databricks bundle deploy -t "$TARGET" "$@"
fi
databricks bundle run -t "$TARGET" "$@" teardown
databricks bundle destroy -t "$TARGET" "$@" --auto-approve
