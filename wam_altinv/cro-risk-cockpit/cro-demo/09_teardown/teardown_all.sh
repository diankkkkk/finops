#!/usr/bin/env bash
# teardown_all.sh — Full environment cleanup for the Global Risk Cockpit demo,
# in dependency order. Removes deployed code, ML assets, Genie spaces, and data.
#
# DRY-RUN by default (prints what each step would do, changes nothing).
# Pass --confirm to execute EVERY step. IRREVERSIBLE.
#
#   ./teardown_all.sh            # preview everything
#   ./teardown_all.sh --confirm  # tear the whole environment down
#
# All config comes from env vars with safe defaults — see each sub-script and
# README.md. Never point this at a shared/production workspace.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
FLAG="${1:-}"
MODE="${FLAG:-dry-run}"

echo "=============================================================="
echo " Global Risk Cockpit — FULL TEARDOWN  (mode: ${MODE})"
echo "=============================================================="

echo; echo "### 1/5  Code / deployed resources (DAB: app, pipeline, jobs) ###"
"$HERE/teardown_bundle.sh" $FLAG

echo; echo "### 2/5  UC registered models + Vector Search index ###"
python3 "$HERE/teardown_models.py" $FLAG

echo; echo "### 3/5  Serving + Vector Search endpoints ###"
python3 "$HERE/teardown_endpoints.py" $FLAG

echo; echo "### 4/5  Genie spaces ###"
python3 "$HERE/teardown_genie.py" $FLAG

echo; echo "### 5/5  Data: tables + schema (DROP SCHEMA CASCADE, incl. volumes) ###"
python3 "$HERE/teardown_data.py" $FLAG

echo; echo "=== teardown complete (mode: ${MODE}) ==="
[ "$FLAG" != "--confirm" ] && echo "This was a DRY RUN. Re-run with --confirm to actually delete everything."
