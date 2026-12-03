#!/usr/bin/env bash
# setup_all.sh — Build the Global Risk Cockpit demo FROM SCRATCH, idempotently.
#
# Safe to re-run: seed scripts DELETE/CREATE-OR-REPLACE, seed_delta creates the
# schema (CREATE SCHEMA IF NOT EXISTS), provisioning scripts are upsert-style.
# No manual pre-steps required.
#
# DRY-RUN by default (prints each command, runs nothing). Pass --confirm to execute.
#
#   ./setup_all.sh            # preview the full setup
#   ./setup_all.sh --confirm  # actually build the environment
#
# Config (env-overridable — no hardcoded IDs):
#   TARGET             (default: dev)
#   DATABRICKS_PROFILE (default: fevm-serverless)
#   CATALOG / SCHEMA / DATABRICKS_WAREHOUSE_ID / WORKSPACE_USER  (see step scripts)
set -euo pipefail

TARGET="${TARGET:-dev}"
PROFILE="${DATABRICKS_PROFILE:-fevm-serverless}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIRM="${1:-}"

run() {
  echo "  \$ $*"
  if [ "$CONFIRM" = "--confirm" ]; then "$@"; fi
}

echo "=============================================================="
echo " Global Risk Cockpit — SETUP  (mode: ${CONFIRM:-dry-run})"
echo " Root: $ROOT   Target: $TARGET   Profile: $PROFILE"
echo "=============================================================="
cd "$ROOT"

echo; echo "### 1/7  Deploy bundle (app, ETF pipeline, jobs, data-gen job) ###"
run databricks bundle deploy --target "$TARGET" --profile "$PROFILE"

echo; echo "### 2/7  Seed data — schema + all Delta tables (data_generation_job) ###"
echo "        (seed_delta creates the schema from scratch; seeds are DELETE/REPLACE idempotent)"
run databricks bundle run data_generation_job --target "$TARGET" --profile "$PROFILE"

echo; echo "### 3/7  Liquidity pipeline + UC volumes ###"
run python3 03_setup_provisioning/setup_liquidity_pipeline.py

echo; echo "### 4/7  Op-risk AI — Vector Search endpoint + index ###"
run python3 03_setup_provisioning/setup_op_risk_ai.py

echo; echo "### 5/7  Register ML models (run in Databricks: serverless jobs / notebooks) ###"
echo "        CCAR, Monte Carlo, Risk Engine — publish to UC Model Registry + serving endpoints"
run python3 03_setup_provisioning/register_ccar_model.py
run python3 06_risk_engine/register_mc_model.py
run python3 06_risk_engine/register_risk_engine.py

echo; echo "### 6/7  Genie spaces (create-or-PATCH, idempotent) ###"
run python3 03_setup_provisioning/setup_genie_space.py

echo; echo "### 7/7  Upload workspace notebooks (--overwrite, idempotent) ###"
run python3 03_setup_provisioning/upload_notebooks.py

echo; echo "=== setup complete (mode: ${CONFIRM:-dry-run}) ==="
if [ "$CONFIRM" != "--confirm" ]; then
  echo "This was a DRY RUN. Re-run with --confirm to actually build the environment."
fi
