#!/usr/bin/env bash
# Helix teardown: removes everything scripts/setup.sh and scripts/deploy.sh created for the install
# in helix.config.env (HELIX_CONFIG=<path> for another), then `databricks bundle destroy`.
#
#   scripts/teardown.sh          # asks for confirmation
#   scripts/teardown.sh --yes    # no prompt
#
# Removes: the app (+ its deploy folder), Genie spaces, dashboards, Vector Search indexes (and the
# endpoint only if nothing else uses it), Lakebase instance, the app's dashboard-embedding domain,
# every table/view in the demo schema, then the schema + seed volume (bundle destroy). Clears the
# recorded IDs from the config so a later setup starts clean. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."
eval "$(uv run -q scripts/helix_env.py exports)"
P=(--profile "${HELIX_PROFILE}")
BUNDLE=(-t dev -p "${HELIX_PROFILE}" --var "catalog=${HELIX_CATALOG}" --var "schema=${HELIX_SCHEMA}"
        --var "app_name=${HELIX_APP_NAME}")

echo "This deletes Helix install '${HELIX_APP_NAME}' on ${HELIX_HOST}:"
echo "  app ${HELIX_APP_NAME}, schema ${HELIX_CATALOG}.${HELIX_SCHEMA} (all tables), Genie spaces, dashboards,"
echo "  search indexes, Lakebase '${HELIX_LAKEBASE_INSTANCE:-none}'."
if [ "${1:-}" != "--yes" ]; then
  read -r -p "Type the app name to confirm: " ans
  [ "${ans}" = "${HELIX_APP_NAME}" ] || { echo "aborted"; exit 1; }
fi

echo "▶ 1/6 app, Lakebase, embedding domain"
uv run -q scripts/setup_workspace.py teardown
databricks workspace delete "/Workspace/Users/${HELIX_USER}/${HELIX_APP_NAME}" --recursive "${P[@]}" 2>/dev/null \
  && echo "  deploy folder removed" || echo "  deploy folder: already gone"

echo "▶ 2/6 Genie spaces + dashboards"
for uc in BOND_RISK EQUITY_MARKETS STRESS_TESTING RESEARCH; do
  g="HELIX_GENIE_${uc}"; d="HELIX_DASHBOARD_${uc}"
  if [ -n "${!g:-}" ]; then
    databricks api delete "/api/2.0/genie/spaces/${!g}" "${P[@]}" >/dev/null 2>&1 \
      && echo "  genie ${uc}: deleted" || echo "  genie ${uc}: already gone"
  fi
  if [ -n "${!d:-}" ]; then
    databricks lakeview trash "${!d}" "${P[@]}" >/dev/null 2>&1 \
      && echo "  dashboard ${uc}: trashed" || echo "  dashboard ${uc}: already gone"
  fi
  uv run -q scripts/helix_env.py set "${g}" ""
  uv run -q scripts/helix_env.py set "${d}" ""
done

echo "▶ 3/6 Vector Search"
for idx in analyst_reports_idx search_corpus_idx; do
  databricks vector-search-indexes delete-index "${HELIX_CATALOG}.${HELIX_SCHEMA}.${idx}" "${P[@]}" >/dev/null 2>&1 \
    && echo "  index ${idx}: deleted" || echo "  index ${idx}: already gone"
done
# The endpoint can be shared with other installs: only delete it once nothing is left on it.
# Index deletes finish in the background, so wait (up to ~3 min) for ours to drop off the list
# before counting what's left; otherwise they'd count as "other" indexes and keep the endpoint.
count_indexes() {  # $1 = "ours" (this install's indexes) or "all"
  databricks vector-search-indexes list-indexes "${HELIX_VS_ENDPOINT}" "${P[@]}" -o json 2>/dev/null \
    | python3 -c 'import json,sys; d=json.load(sys.stdin); d=d if isinstance(d,list) else d.get("vector_indexes",[]); pre=sys.argv[2]+"."; print(len([i for i in d if sys.argv[1]=="all" or i.get("name","").startswith(pre)]))' \
      "$1" "${HELIX_CATALOG}.${HELIX_SCHEMA}" 2>/dev/null || echo gone
}
for _ in $(seq 18); do
  OURS="$(count_indexes ours)"
  { [ "${OURS}" = "0" ] || [ "${OURS}" = "gone" ]; } && break
  sleep 10
done
LEFT="$(count_indexes all)"
if [ "${LEFT}" = "0" ]; then
  databricks vector-search-endpoints delete-endpoint "${HELIX_VS_ENDPOINT}" "${P[@]}" >/dev/null 2>&1 \
    && echo "  endpoint ${HELIX_VS_ENDPOINT}: deleted (no other indexes)"
else
  echo "  endpoint ${HELIX_VS_ENDPOINT}: kept (${LEFT} other index(es) or already gone)"
fi

echo "▶ 4/6 tables + views in ${HELIX_CATALOG}.${HELIX_SCHEMA}"
uv run -q --no-project --with databricks-sdk==0.146.0 python - <<'PY'
import os, time
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState
w = WorkspaceClient(profile=os.environ["HELIX_PROFILE"])
cat, sch, wh = os.environ["HELIX_CATALOG"], os.environ["HELIX_SCHEMA"], os.environ["HELIX_WAREHOUSE_ID"]
def run(s):
    r = w.statement_execution.execute_statement(warehouse_id=wh, statement=s, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1); r = w.statement_execution.get_statement(r.statement_id)
    return r
try:
    tables = list(w.tables.list(cat, sch))
except Exception:
    tables = []
# Views first (metric views depend on tables), then tables. FOREIGN = VS index mirrors, gone with step 3.
for t in sorted(tables, key=lambda t: 0 if "VIEW" in str(t.table_type) else 1):
    kind = "VIEW" if "VIEW" in str(t.table_type) else "TABLE"
    if "FOREIGN" in str(t.table_type):
        continue
    r = run(f"DROP {kind} IF EXISTS `{cat}`.`{sch}`.`{t.name}`")
    print(f"  {kind.lower()} {t.name}: {'dropped' if r.status.state == StatementState.SUCCEEDED else r.status.error.message[:80]}")
print(f"  {len(tables)} object(s) processed")
PY

echo "▶ 5/6 schema + seed volume (bundle destroy)"
databricks bundle destroy --auto-approve "${BUNDLE[@]}" 2>&1 | tail -3

echo "▶ 6/6 asset folder"
# Per-install folder (helix-assets/<app>) that held the Genie spaces + dashboards.
databricks workspace delete "${HELIX_ASSET_FOLDER}" --recursive "${P[@]}" >/dev/null 2>&1 \
  && echo "  ${HELIX_ASSET_FOLDER}: removed" || echo "  ${HELIX_ASSET_FOLDER}: already gone"

echo "✓ teardown done for ${HELIX_APP_NAME}"
