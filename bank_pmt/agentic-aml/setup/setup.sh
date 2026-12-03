#!/usr/bin/env bash
#
# setup.sh — Build the FINS-AML demo from scratch in a target workspace.
#
# Thin orchestrator over the two bundles' existing deploy.sh scripts, so a
# clean workspace can go from zero to a running demo in one command. Every
# underlying step is idempotent (notebooks use CREATE OR REPLACE / IF NOT
# EXISTS; provision_*.py find-by-name before creating), so this is safe to
# re-run and pairs with teardown.sh for a full setup -> teardown -> setup cycle.
#
# Steps:
#   1. Deploy the data bundle + run the data-generation pipeline
#      (generates tables/volumes, provisions the 3 KAs / 2 Genie spaces / MAS,
#       and builds the graph Vector Search endpoint + index).
#   2. Deploy the app bundle (the Databricks App).
#
# Usage:
#   ./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]
#
# Example:
#   ./setup/setup.sh my-profile fins_aml data_generation 9808cb1bbca5e1bb example
#
# To enable the optional You.com MCP sub-agent, export YOUCOM_SECRET_SCOPE and
# YOUCOM_SECRET_KEY before running (see fins-aml-data-bundle/deploy.sh header).
#
# Run from the repo root.

set -euo pipefail

PROFILE="${1:?Usage: ./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
CATALOG="${2:?Usage: ./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
SCHEMA="${3:?Usage: ./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
WAREHOUSE_ID="${4:?Usage: ./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]}"
APP_TARGET="${5:-example}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "=== FINS-AML setup (profile=$PROFILE catalog=$CATALOG schema=$SCHEMA) ==="

# Step 1: Data bundle — deploy then run the generation pipeline.
echo ""
echo "Step 1a: Deploying the data bundle..."
( cd fins-aml-data-bundle && ./deploy.sh "$PROFILE" "$CATALOG" "$SCHEMA" "$WAREHOUSE_ID" false )

echo ""
echo "Step 1b: Running the data-generation pipeline (generates data + provisions agents + VS)..."
databricks bundle run aml_data_generation_pipeline \
  --profile "$PROFILE" -t dev \
  --var "catalog=$CATALOG" --var "schema=$SCHEMA" \
  --var "warehouse_id=$WAREHOUSE_ID" --var "force_rebuild=false"

# Step 2: App bundle.
echo ""
echo "Step 2: Deploying the app bundle (target '$APP_TARGET')..."
( cd fins-aml-app-bundle && ./deploy.sh "$APP_TARGET" "$PROFILE" )

echo ""
echo "=== Setup complete. The demo should now be running. ==="
