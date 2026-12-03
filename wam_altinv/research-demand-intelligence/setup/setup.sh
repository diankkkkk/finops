#!/usr/bin/env bash
# Investment Research & Demand Intelligence — one-command, idempotent foundation build.
#
# Builds the Unity Catalog objects + synthetic data + real SEC ingestion +
# Vector Search + doc-intelligence + Genie spaces, in order, against ANY
# workspace. Safe to re-run: every .sql uses CREATE ... IF NOT EXISTS / OR
# REPLACE, and the Python steps create-if-missing. Pairs with ./teardown.sh.
#
# Every environment-specific value is read from the environment; the .sql files
# are catalog-agnostic (build/run_sql.py substitutes ${catalog}).
#
# Prereqs (see ../README.md "Prerequisites"):
#   - a Databricks CLI profile with rights to the target workspace
#   - an EXISTING Unity Catalog you can create schemas in (APP_CATALOG)
#   - a serverless SQL warehouse (APP_WAREHOUSE_ID) — REQUIRED, no default
#   - Foundation Model endpoints available in-region (claude-*, gte-large-en)
#   - outbound internet on THIS machine (SEC EDGAR download)
#   - for Genie steps: the fe-vibe genie_space_builder on GENIE_BUILDER_PATH
#
# Usage:
#   APP_PROFILE=myprofile APP_CATALOG=main APP_WAREHOUSE_ID=abc123 \
#     ./setup/setup.sh
#
# Options (env toggles):
#   APP_VS_ENDPOINT=<name>   Vector Search endpoint (default: research-vs-endpoint)
#   RUN_GENIE=0   skip the two Genie-space build steps
#   RUN_SEC=0     skip the live SEC ingestion + Vector Search steps
#   APP_SP=<app-sp-id>   also apply UDP grants (run AFTER `bundle deploy`)
set -euo pipefail

# Run from the repo root regardless of where this script lives.
cd "$(dirname "$0")/.."

: "${APP_PROFILE:=DEFAULT}"
: "${APP_CATALOG:=ray_serverless_catalog}"
: "${APP_SCHEMA:=research_demand_intelligence}"
: "${APP_WAREHOUSE_ID:=}"
: "${APP_VS_ENDPOINT:=research-vs-endpoint}"
: "${RUN_GENIE:=1}"
: "${RUN_SEC:=1}"

if [ -z "${APP_WAREHOUSE_ID}" ]; then
  echo "ERROR: APP_WAREHOUSE_ID is required (a serverless SQL warehouse id in the" >&2
  echo "       target workspace). Re-run, e.g.:" >&2
  echo "       APP_CATALOG=main APP_WAREHOUSE_ID=<id> ./setup/setup.sh" >&2
  exit 2
fi
export APP_PROFILE APP_CATALOG APP_SCHEMA APP_WAREHOUSE_ID APP_VS_ENDPOINT

echo "== Investment Research & Demand Intelligence foundation build =="
echo "   profile=$APP_PROFILE  catalog=$APP_CATALOG  schema=$APP_SCHEMA  warehouse=$APP_WAREHOUSE_ID"
echo "   vs_endpoint=$APP_VS_ENDPOINT  run_sec=$RUN_SEC  run_genie=$RUN_GENIE"
echo

sql() { echo ">> SQL  $1"; python3 build/run_sql.py "$1"; }
py()  { echo ">> PY   $1"; python3 "$1"; }

# ---- 00_foundation: schemas, tables, silver seed ----
sql build/00_foundation/01_catalog_schemas_volumes.sql
sql build/00_foundation/02_tables.sql
sql build/00_foundation/03_seed_silver.sql
sql build/00_foundation/04_filing_chunks.sql

if [ "$RUN_SEC" = "1" ]; then
  py  build/00_foundation/05_ingest_sec.py         # live SEC EDGAR download
  sql build/00_foundation/06_load_chunks.sql
  py  build/00_foundation/07_create_vs_index.py    # creates VS endpoint + index if missing
  py  build/00_foundation/08_wait_and_test_vs.py
else
  echo ">> skipping SEC ingestion + Vector Search (RUN_SEC=0)"
fi

# ---- 01_demo1: gold seed, doc intelligence, notes/alerts, scorecards ----
sql build/01_demo1/01_seed_gold.sql
if [ "$RUN_SEC" = "1" ]; then
  py  build/01_demo1/02_doc_intelligence.py
  sql build/01_demo1/03_load_doc_intelligence.sql
fi
py  build/01_demo1/04_draft_and_alert.py
sql build/01_demo1/05_load_notes_alerts.sql
if [ "$RUN_GENIE" = "1" ]; then
  py  build/01_demo1/06_build_genie_space.py
else
  echo ">> skipping Market Research Genie (RUN_GENIE=0)"
fi
sql build/01_demo1/07_coverage_scorecard.sql       # AI Functions (ai_query)
if [ "$RUN_SEC" = "1" ]; then
  sql build/01_demo1/08_doc_intelligence_all.sql
fi

# ---- 02_pivot: UDP star schema, dims/facts, forecasts ----
sql build/02_pivot/01_star_schema.sql
sql build/02_pivot/02_seed_dims.sql
sql build/02_pivot/03_seed_facts.sql
sql build/02_pivot/04_crosssell_scorecard.sql
sql build/02_pivot/05_demand_forecast.sql
if [ "$RUN_GENIE" = "1" ]; then
  py  build/02_pivot/06_build_demand_genie.py
else
  echo ">> skipping Demand Intelligence Genie (RUN_GENIE=0)"
fi

# ---- governance + grants: need the app service principal, which only exists
#      AFTER `bundle deploy`. Run these once APP_SP is set. ----
if [ -n "${APP_SP:-}" ]; then
  sql build/02_pivot/07_brief_library.sql          # briefs volume + library + grants
  sql build/02_pivot/08_governance.sql             # masking/RLS + grants (admin defaults to you)
  sql build/02_pivot/00_grants.sql                 # UDP schema grants
  echo
  echo "== Foundation build complete (incl. governance + grants) =="
else
  echo
  echo "== Foundation data build complete =="
  echo
  echo "Governance + grants were SKIPPED — they grant the app's service principal,"
  echo "which only exists after the app is deployed. Finish with:"
  echo "  1) databricks bundle deploy -t <target> -p \$APP_PROFILE"
  echo "  2) databricks bundle run research_workspace -t <target> -p \$APP_PROFILE"
  echo "     (deploy syncs source but does NOT roll the app onto new code — run does)"
  echo "  3) APP_SP=<app-sp-id> ./setup/setup.sh   # re-run: data steps are idempotent"
  echo "     (or run just the 3 files: 07_brief_library, 08_governance, 00_grants)"
fi
