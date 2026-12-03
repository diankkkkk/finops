#!/bin/bash
# ============================================================================
# Ironshore Demo — Idempotent Setup
# ============================================================================
# Rebuilds the demo from zero. Safe to re-run: every step is CREATE IF NOT
# EXISTS / OR REPLACE / bundle deploy (which is itself idempotent).
#
# Usage:
#   ./setup/setup.sh [--skip-data] [--skip-models]
#
# Env overrides (defaults match the demo workspace):
#   DATABRICKS_PROFILE   CLI profile           (default: ironshore-capital)
#   WAREHOUSE_ID         SQL warehouse ID      (default: bundle var default)
#   CATALOG              UC catalog            (default: ironshore_capital_catalog)
#   BUNDLE_TARGET        DAB target            (default: dev)
#
# Steps:
#   1. Catalog + schemas + volumes        (SQL, IF NOT EXISTS)
#   2. Generate synthetic data + PDFs     (local, deterministic seed)
#   3. Upload to UC volumes               (overwrite = idempotent)
#   4. Deploy the bundle                  (pipelines, jobs, alerts, app, endpoints)
#   5. Run pipeline + register models     (training job; agent log_model scripts)
#   6. Column masking                     (CREATE OR REPLACE functions)
#   7. UC grants for the app SP           (idempotent GRANT statements)
#   8. Genie space                        (create-or-update by title)
#
# Remaining manual (non-DAB) components are documented in MANUAL_DEPLOY.md.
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

SKIP_DATA=false
SKIP_MODELS=false
for arg in "$@"; do
  case $arg in
    --skip-data) SKIP_DATA=true ;;
    --skip-models) SKIP_MODELS=true ;;
    *) echo "Unknown argument: $arg"; exit 1 ;;
  esac
done

run_sql() {
  databricks api post /api/2.0/sql/statements -p "$DATABRICKS_PROFILE" --json "$(python3 -c "
import json, sys
print(json.dumps({'warehouse_id': '$WAREHOUSE_ID', 'statement': sys.argv[1], 'wait_timeout': '50s'}))
" "$1")" > /dev/null
}

echo "[1/8] Catalog, schemas, volumes (IF NOT EXISTS)…"
run_sql "CREATE CATALOG IF NOT EXISTS ${CATALOG}"
# setup_workspace.sql is already fully IF NOT EXISTS
while IFS= read -r stmt; do
  [ -n "$stmt" ] && run_sql "$stmt"
done < <(python3 -c "
import re
sql = open('setup_workspace.sql').read()
sql = re.sub(r'--.*', '', sql)
sql = sql.replace('ironshore_capital_catalog', '${CATALOG}')
for s in sql.split(';'):
    s = s.strip()
    if s:
        print(s.replace(chr(10), ' '))
")

if [ "$SKIP_DATA" = false ]; then
  echo "[2/8] Generating synthetic data + PDFs…"
  python3 generate_data.py
  python3 generate_pdfs.py
  echo "[3/8] Uploading to UC volumes (overwrite)…"
  CATALOG="$CATALOG" python3 upload_to_volumes.py --profile "$DATABRICKS_PROFILE" --all
else
  echo "[2/8] [3/8] Skipped (--skip-data)"
fi

echo "[4/8] Deploying bundle (target: $BUNDLE_TARGET)…"
databricks bundle deploy -t "$BUNDLE_TARGET" -p "$DATABRICKS_PROFILE" --auto-approve

if [ "$SKIP_MODELS" = false ]; then
  echo "[5/8] Running pipeline + training job to register models…"
  databricks bundle run ironshore_lakehouse_pipeline -t "$BUNDLE_TARGET" -p "$DATABRICKS_PROFILE"
  databricks bundle run ironshore_credit_risk_training -t "$BUNDLE_TARGET" -p "$DATABRICKS_PROFILE"
  echo "      Agent models: run agents/*/log_model.py in the workspace (see MANUAL_DEPLOY.md),"
  echo "      then redeploy the bundle to update serving endpoints."
else
  echo "[5/8] Skipped (--skip-models)"
fi

echo "[6/8] Column masking (CREATE OR REPLACE)…"
while IFS= read -r stmt; do
  [ -n "$stmt" ] && run_sql "$stmt"
done < <(python3 -c "
import re
sql = open('setup_column_masking.sql').read()
sql = re.sub(r'--.*', '', sql)
sql = sql.replace('ironshore_capital_catalog', '${CATALOG}')
for s in sql.split(';'):
    s = s.strip()
    if s:
        print(s.replace(chr(10), ' '))
")

echo "[7/8] UC grants for the app service principal…"
# Warehouse/endpoint/job permissions are granted declaratively via the app
# `resources:` block in databricks.yml. UC data access (catalog/schema/tables)
# is granted here because app uc_securable resources cover only volumes/
# tables/functions/connections one-by-one, not whole schemas.
APP_SP=$(databricks apps get ironshore-portfolio-monitor -p "$DATABRICKS_PROFILE" 2>/dev/null | python3 -c "
import json, sys
try:
    print(json.load(sys.stdin).get('service_principal_client_id', ''))
except Exception:
    print('')
")
if [ -n "$APP_SP" ]; then
  run_sql "GRANT USE CATALOG ON CATALOG ${CATALOG} TO \`${APP_SP}\`"
  for schema in gold ml legacy_dw; do
    run_sql "GRANT USE SCHEMA ON SCHEMA ${CATALOG}.${schema} TO \`${APP_SP}\`" || true
    run_sql "GRANT SELECT ON SCHEMA ${CATALOG}.${schema} TO \`${APP_SP}\`" || true
  done
  echo "      Granted USE CATALOG + USE SCHEMA/SELECT (gold, ml, legacy_dw) to $APP_SP"
else
  echo "      App not deployed yet — re-run setup.sh after 'bundle deploy' creates it (grants are idempotent)"
fi

echo "[8/8] Genie space (create-or-update)…"
GENIE_SPACE_ID=$(python3 setup/genie_space.py create \
  --profile "$DATABRICKS_PROFILE" --catalog "$CATALOG" --warehouse-id "$WAREHOUSE_ID")
echo "      Genie space: $GENIE_SPACE_ID"
echo "      The supervisor agent reads GENIE_SPACE_ID from the environment;"
echo "      export it before running agents/supervisor/log_model.py."

echo ""
echo "Setup complete. Start the app with:"
echo "  databricks bundle run ironshore_portfolio_monitor -t $BUNDLE_TARGET -p $DATABRICKS_PROFILE"
echo "Remaining manual components: see MANUAL_DEPLOY.md"
