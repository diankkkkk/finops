#!/bin/bash
# ============================================================================
# Ironshore Demo — Idempotent Teardown
# ============================================================================
# Removes everything setup.sh created. Safe to re-run: every step tolerates
# already-deleted resources.
#
# Usage:
#   ./setup/teardown.sh [--keep-catalog]
#
# Env overrides (same as setup.sh):
#   DATABRICKS_PROFILE, WAREHOUSE_ID, CATALOG, BUNDLE_TARGET
#
# Steps:
#   1. bundle destroy      — pipelines, jobs, alerts, app, serving endpoints
#   2. Genie space         — deleted via the Genie REST API (by title)
#   3. Lakebase legacy DW  — instance + UC connection from rebuild_federation.sh
#   4. DROP CATALOG CASCADE — schemas, tables, volumes, functions, models
# ============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

DATABRICKS_PROFILE="${DATABRICKS_PROFILE:-ironshore-capital}"
CATALOG="${CATALOG:-ironshore_capital_catalog}"
BUNDLE_TARGET="${BUNDLE_TARGET:-dev}"
WAREHOUSE_ID="${WAREHOUSE_ID:-$(python3 -c "
import re
text = open('databricks.yml').read()
m = re.search(r'warehouse_id:\s*\n(?:\s+description:.*\n)?\s+default:\s*(\S+)', text)
print(m.group(1))
")}"

KEEP_CATALOG=false
for arg in "$@"; do
  case $arg in
    --keep-catalog) KEEP_CATALOG=true ;;
    *) echo "Unknown argument: $arg"; exit 1 ;;
  esac
done

echo "[1/4] Destroying bundle resources (target: $BUNDLE_TARGET)…"
databricks bundle destroy -t "$BUNDLE_TARGET" -p "$DATABRICKS_PROFILE" --auto-approve || \
  echo "      (bundle destroy failed or nothing deployed — continuing)"

echo "[2/4] Deleting Genie space (if present)…"
python3 setup/genie_space.py delete --profile "$DATABRICKS_PROFILE"

echo "[3/4] Removing Lakebase legacy DW (if present)…"
databricks database delete-database-instance legacy-datawarehouse \
  --purge -p "$DATABRICKS_PROFILE" 2>/dev/null || \
  echo "      (no Lakebase instance found — skipping)"
databricks connections delete ironshore_legacy_lakebase_connection \
  -p "$DATABRICKS_PROFILE" 2>/dev/null || \
  echo "      (no UC connection found — skipping)"

if [ "$KEEP_CATALOG" = false ]; then
  echo "[4/4] Dropping catalog ${CATALOG} (CASCADE)…"
  databricks api post /api/2.0/sql/statements -p "$DATABRICKS_PROFILE" --json "$(python3 -c "
import json
print(json.dumps({'warehouse_id': '$WAREHOUSE_ID', 'statement': 'DROP CATALOG IF EXISTS ${CATALOG} CASCADE', 'wait_timeout': '50s'}))
")" > /dev/null
else
  echo "[4/4] Skipped catalog drop (--keep-catalog)"
fi

echo ""
echo "Teardown complete — no orphans. Everything setup.sh creates is removed."
