# Shared variables for setup/setup.sh and setup/teardown.sh (sourced, not run).
# Every value maps to a DAB variable in databricks.yml; override via env.
: "${WAREHOUSE_ID:?set WAREHOUSE_ID to a SQL warehouse id}"
TARGET="${TARGET:-dev}"
APP_NAME="${APP_NAME:-dbgen-sdi-d849bb}"
LAKEBASE_PROJECT="${LAKEBASE_PROJECT:-sdi-d849bb}"   # created by the bundle

BUNDLE_ARGS=(-t "$TARGET"
    --var "warehouse_id=$WAREHOUSE_ID"
    --var "app_name=$APP_NAME"
    --var "lakebase_project_id=$LAKEBASE_PROJECT")
[[ -n "${CATALOG:-}" ]] && BUNDLE_ARGS+=(--var "catalog=$CATALOG")
[[ -n "${SCHEMA:-}" ]] && BUNDLE_ARGS+=(--var "schema=$SCHEMA")
true
