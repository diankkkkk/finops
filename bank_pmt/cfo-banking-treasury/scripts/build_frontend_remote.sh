#!/usr/bin/env bash
# Build the React frontend on serverless compute and stage the artifacts into
# static/ + templates/ — for machines without npm egress (the build itself runs
# in scripts/fe_build_notebook.py via the build_artifacts UC volume).
#
# Usage: ./scripts/build_frontend_remote.sh [databricks-cli-profile]
# Config (env, all optional):
#   DATABRICKS_CONFIG_PROFILE  CLI profile (or pass as $1)
#   TREASURY_CATALOG / TREASURY_SCHEMA  UC location of the build_artifacts volume
#   FE_BUILD_NOTEBOOK  workspace path of the build notebook
#                      (default: /Users/<current-user>/fe_build_cfo_treasury,
#                       imported from scripts/fe_build_notebook.py if missing)
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILE="${1:-${DATABRICKS_CONFIG_PROFILE:-fe-vm-naeem}}"
CATALOG="${TREASURY_CATALOG:-treasury_catalog}"
SCHEMA="${TREASURY_SCHEMA:-cfo_banking_treasury}"
VOL="/Volumes/$CATALOG/$SCHEMA/build_artifacts"

# Unity Catalog volume I/O goes through the Files API (no DBFS).
HOST="$(databricks auth describe --profile "$PROFILE" -o json \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["details"]["host"].rstrip("/"))')"
TOKEN="$(databricks auth token --profile "$PROFILE" \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
FILES_API="$HOST/api/2.0/fs/files"

if [ -z "${FE_BUILD_NOTEBOOK:-}" ]; then
  ME="$(databricks current-user me --profile "$PROFILE" -o json \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["userName"])')"
  FE_BUILD_NOTEBOOK="/Users/$ME/fe_build_cfo_treasury"
fi
NOTEBOOK="$FE_BUILD_NOTEBOOK"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "==> Ensuring build notebook exists ($NOTEBOOK)"
databricks workspace import "$NOTEBOOK" --file scripts/fe_build_notebook.py \
  --language PYTHON --format SOURCE --overwrite --profile "$PROFILE"

echo "==> Uploading frontend source to $VOL"
tar czf "$TMP/frontend_src.tar.gz" --exclude=node_modules --exclude=dist --exclude='*.tsbuildinfo' frontend
curl -sf -X PUT "$FILES_API$VOL/frontend_src.tar.gz?overwrite=true" \
  -H "Authorization: Bearer $TOKEN" --data-binary @"$TMP/frontend_src.tar.gz"

echo "==> Building on serverless ($NOTEBOOK)"
cat > "$TMP/job.json" <<JSON
{
  "run_name": "cfo-treasury-frontend-build",
  "timeout_seconds": 1800,
  "tasks": [
    { "task_key": "build", "notebook_task": { "notebook_path": "$NOTEBOOK" } }
  ]
}
JSON
databricks jobs submit --json @"$TMP/job.json" --profile "$PROFILE"

echo "==> Staging dist into static/ + templates/"
curl -sf "$FILES_API$VOL/frontend_dist.tar.gz" \
  -H "Authorization: Bearer $TOKEN" -o "$TMP/frontend_dist.tar.gz"
rm -rf frontend/dist static/assets
mkdir -p frontend/dist static/assets
tar xzf "$TMP/frontend_dist.tar.gz" -C frontend/dist
cp frontend/dist/assets/* static/assets/
cp frontend/dist/favicon.svg static/favicon.svg
sed 's|="/assets/|="/static/assets/|g; s|="/favicon.svg|="/static/favicon.svg|g' \
  frontend/dist/index.html > templates/dashboard.html
echo "==> Done: $(ls static/assets | wc -l | tr -d ' ') assets staged; commit static/ + templates/ before deploying"
