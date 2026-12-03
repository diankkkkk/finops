#!/usr/bin/env bash
#
# teardown.sh — Fully tear down the FINS-AML demo from a target workspace.
#
# Removes everything setup.sh creates, in dependency order:
#   1. REST / Vector Search / UC resources that `bundle destroy` can't reach
#      (MAS, KAs, Genie spaces, MCP connection, VS index+endpoint, the UC
#      schema and all its tables/views/volumes) — via teardown.py.
#   2. The app bundle's DAB resources (the App) — via `bundle destroy`.
#   3. The data bundle's DAB resources (the Job + Dashboard) — via `bundle destroy`.
#
# Safe to re-run: teardown.py logs anything already gone as [skip], and
# `bundle destroy` is a no-op when nothing is deployed.
#
# Usage:
#   ./setup/teardown.sh <profile> <catalog> <schema> <warehouse_id> [app_target]
#
# Example:
#   ./setup/teardown.sh my-profile fins_aml data_generation 9808cb1bbca5e1bb example
#
# Run from the repo root.

set -euo pipefail

PROFILE="${1:?Usage: ./setup/teardown.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
CATALOG="${2:?Usage: ./setup/teardown.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
SCHEMA="${3:?Usage: ./setup/teardown.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
WAREHOUSE_ID="${4:?Usage: ./setup/teardown.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
APP_TARGET="${5:-example}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "=== FINS-AML teardown (profile=$PROFILE catalog=$CATALOG schema=$SCHEMA) ==="

# Step 1: REST / VS / UC resources. This is the data bundle's teardown script,
# also runnable in-workspace as the `aml_teardown` job (see its databricks.yml).
echo ""
echo "Step 1: Removing agents, vector search, and the UC schema..."
python3 fins-aml-data-bundle/teardown.py \
  --profile "$PROFILE" \
  --catalog "$CATALOG" \
  --schema "$SCHEMA" \
  --warehouse-id "$WAREHOUSE_ID" \
  --apply

# Step 2: App bundle (removes the App).
echo ""
echo "Step 2: Destroying the app bundle..."
( cd fins-aml-app-bundle && databricks bundle destroy -t "$APP_TARGET" --profile "$PROFILE" --auto-approve ) \
  || echo "  (app bundle destroy skipped/failed — nothing deployed for target '$APP_TARGET'?)"

# Step 3: Data bundle (removes the Job + Dashboard).
echo ""
echo "Step 3: Destroying the data bundle (Job + Dashboard)..."
( cd fins-aml-data-bundle && databricks bundle destroy -t dev --profile "$PROFILE" \
    --var "catalog=$CATALOG" --var "schema=$SCHEMA" --var "warehouse_id=$WAREHOUSE_ID" \
    --var "force_rebuild=false" --auto-approve ) \
  || echo "  (data bundle destroy skipped/failed — nothing deployed?)"

echo ""
echo "=== Teardown complete. Workspace should be back to a clean state. ==="
