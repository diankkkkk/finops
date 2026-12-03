#!/usr/bin/env bash
# Idempotent teardown of the fi-research demo data foundation.
#
# Drops the demo schema (all Delta tables + managed volumes) and deletes the
# model-serving endpoint. Uses IF EXISTS / guards so it is safe to re-run even
# if some objects are already gone. Target/profile come from data/config.py
# (override with FI_* env vars).
#
# Note: when the schema/volumes were created via `databricks bundle deploy`,
# prefer `databricks bundle destroy -t dev` to remove them through the bundle.
# This script is the config-driven equivalent for the data populated by setup.sh.
set -uo pipefail
cd "$(dirname "$0")"

PROFILE=$(python3 -c "import sys; sys.path.insert(0,'data'); import config; print(config.PROFILE)")
NS=$(python3 -c "import sys; sys.path.insert(0,'data'); import config; print(config.NS)")
ENDPOINT="${FI_SERVING_ENDPOINT:-fi-altsig-factor-model}"

echo "==> Dropping schema $NS (CASCADE — tables + volumes)"
# Use the resolved namespace literal (no {{ns}} placeholder) so the drop is
# unambiguous regardless of how run_sql.py is invoked.
python3 data/run_sql.py -e "DROP SCHEMA IF EXISTS ${NS} CASCADE"

echo "==> Deleting model-serving endpoint '$ENDPOINT' (if present)"
databricks serving-endpoints delete "$ENDPOINT" -p "$PROFILE" 2>/dev/null \
  && echo "    deleted" \
  || echo "    (not found / already removed)"

echo "✅ teardown complete"
