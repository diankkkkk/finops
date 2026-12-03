#!/usr/bin/env bash
# Bring Helix's data up to yesterday. Run this before a demo (takes ~2-3 minutes).
#
#   scripts/refresh-data.sh             # uses helix.config.env (HELIX_CONFIG=<path> for another)
#   scripts/refresh-data.sh --dry-run   # fetch + compare, write nothing
#
# Real market data (prices, FRED, bank financials, earnings) is topped up from Yahoo Finance and
# FRED; synthetic tables (news, audit, research dates) move forward in whole weeks; search indexes
# re-sync and dashboards refresh. Safe to run any number of times. Runs on your laptop because
# Databricks serverless can't reach Yahoo/FRED. Details: bundle/refresh/refresh_data.py
set -euo pipefail

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required (it installs the scripts' pinned Python deps): brew install uv" >&2
  exit 1
fi
cd "$(dirname "$0")/.."
# Explicit --profile means the caller is passing everything by hand (e.g. scratch-schema tests).
if [[ " $* " == *" --profile "* ]]; then
  exec uv run -q bundle/refresh/refresh_data.py "$@"
fi
eval "$(uv run -q scripts/helix_env.py exports)"
exec uv run -q bundle/refresh/refresh_data.py --profile "${HELIX_PROFILE}" --warehouse "${HELIX_WAREHOUSE_ID}" \
  --catalog "${HELIX_CATALOG}" --schema "${HELIX_SCHEMA}" "$@"
