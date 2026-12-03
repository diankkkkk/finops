#!/usr/bin/env bash
# Build the demo from zero (or refresh it) for one bundle target. Safe to re-run.
#   setup/setup.sh [target] [extra bundle flags, e.g. -p <profile>]
set -euo pipefail
cd "$(dirname "$0")/.."

TARGET="${1:-dev}"
shift || true

databricks bundle deploy -t "$TARGET" "$@"
databricks bundle run -t "$TARGET" "$@" setup
for app in reconciliation portfolio_requests role_assignment; do
  databricks bundle run -t "$TARGET" "$@" "$app"
done
