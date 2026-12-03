#!/usr/bin/env bash
# Helix setup: takes a workspace from empty to everything the app needs. Idempotent: re-run any
# time (it updates in place; Genie spaces and dashboards are reused via the IDs in the config).
#
#   cp helix.config.example.env helix.config.env   # fill it in (HELIX_CONFIG=<path> for another)
#   scripts/setup.sh                               # ~10 min on an empty workspace (measured 2026-10-05)
#   scripts/deploy.sh                              # build + deploy the app
#   scripts/smoke.sh                               # verify
#
# Needs: databricks CLI (logged in to HELIX_PROFILE) and uv. Re-running reloads the committed
# snapshot and then tops it up again (step 12), so data always ends yesterday.
# Undo everything: scripts/teardown.sh
set -euo pipefail
cd "$(dirname "$0")/.."
for c in databricks uv; do
  command -v "$c" >/dev/null || { echo "✗ $c not found on PATH"; exit 1; }
done

PY=(uv run -q --no-project --with databricks-sdk==0.146.0 python)
WS=(uv run -q scripts/setup_workspace.py)
load_env() { eval "$(uv run -q scripts/helix_env.py exports)"; }
step() { echo; echo "▶ $*"; }
load_env
export HELIX_SEED_CATALOG="${HELIX_CATALOG}" HELIX_SEED_SCHEMA="${HELIX_SCHEMA}"
P=(--profile "${HELIX_PROFILE}")
W=(--warehouse "${HELIX_WAREHOUSE_ID}")
BUNDLE=(-t dev -p "${HELIX_PROFILE}" --var "catalog=${HELIX_CATALOG}" --var "schema=${HELIX_SCHEMA}"
        --var "app_name=${HELIX_APP_NAME}")
TMP="$(mktemp -d)"; trap 'rm -rf "${TMP}"' EXIT

# key=id,... for genie_spaces.py / dashboards.py --ensure, from HELIX_<KIND>_<USE_CASE> in the config.
ids_arg() {
  local kind="$1" out="" uc var
  for uc in bond-risk equity-markets stress-testing research; do
    var="HELIX_${kind}_$(echo "${uc}" | tr 'a-z-' 'A-Z_')"
    out+="${uc}=${!var:-},"
  done
  echo "${out%,}"
}
# Write the {use-case: id} JSON a seed script produced back into the config.
record_ids() {
  local kind="$1" file="$2"
  python3 - "$kind" "$file" <<'PY' | while read -r k v; do uv run -q scripts/helix_env.py set "$k" "$v"; done
import json, sys
kind, path = sys.argv[1], sys.argv[2]
for uc, i in json.load(open(path)).items():
    print(f"HELIX_{kind}_{uc.upper().replace('-', '_')} {i}")
PY
}

echo "Helix setup -> ${HELIX_CATALOG}.${HELIX_SCHEMA}, app ${HELIX_APP_NAME}, on ${HELIX_HOST} (profile ${HELIX_PROFILE})"

step "1/12 catalog check"
databricks catalogs get "${HELIX_CATALOG}" "${P[@]}" >/dev/null 2>&1 \
  || { echo "✗ catalog ${HELIX_CATALOG} doesn't exist (or you can't see it). Create it or pick another."; exit 1; }
echo "  catalog ${HELIX_CATALOG}: ok"

step "2/12 schema + seed volume (bundle)"
# The FINS gateway pre-creates the schema. A bundle can't create what already exists, so adopt
# (bind) existing objects that this install's bundle state doesn't track yet.
SUMMARY="$(databricks bundle summary "${BUNDLE[@]}" -o json 2>/dev/null || echo '{}')"
tracked() { python3 -c "import json,sys; r=json.loads(sys.argv[1]).get('resources',{}); print('yes' if (r.get('$1',{}).get('$2') or {}).get('id') else 'no')" "${SUMMARY}"; }
if databricks schemas get "${HELIX_CATALOG}.${HELIX_SCHEMA}" "${P[@]}" >/dev/null 2>&1 && [ "$(tracked schemas helix_schema)" = no ]; then
  echo "  schema exists: binding it to the bundle"
  databricks bundle deployment bind helix_schema "${HELIX_CATALOG}.${HELIX_SCHEMA}" --auto-approve "${BUNDLE[@]}"
fi
if databricks volumes read "${HELIX_CATALOG}.${HELIX_SCHEMA}.seed" "${P[@]}" >/dev/null 2>&1 && [ "$(tracked volumes helix_seed)" = no ]; then
  echo "  seed volume exists: binding it to the bundle"
  databricks bundle deployment bind helix_seed "${HELIX_CATALOG}.${HELIX_SCHEMA}.seed" --auto-approve "${BUNDLE[@]}"
fi
databricks bundle deploy "${BUNDLE[@]}"

step "3/12 Databricks App (+ warehouse / Lakebase resources)"
"${WS[@]}" app
load_env
[ -n "${HELIX_APP_SP}" ] || { echo "✗ app service principal not found after create"; exit 1; }

step "4/12 Unity Catalog grants for the app service principal"
"${WS[@]}" grants

step "5/12 seed data (committed parquet -> ${HELIX_CATALOG}.${HELIX_SCHEMA})"
"${PY[@]}" bundle/seed/seed_data.py "${P[@]}" "${W[@]}"

step "6/12 metric views"
"${PY[@]}" bundle/seed/run_sql.py docs/bundle/metric-views.sql "${P[@]}" "${W[@]}"

step "7/12 Genie spaces (create or update, full curation, grant app SP)"
databricks workspace mkdirs "${HELIX_ASSET_FOLDER}" "${P[@]}"  # per-install folder
"${PY[@]}" bundle/seed/genie_spaces.py --ensure --parent "${HELIX_ASSET_FOLDER}" --ids "$(ids_arg GENIE)" --out "${TMP}/genie.json" \
  "${P[@]}" "${W[@]}" --app-sp "${HELIX_APP_SP}"
record_ids GENIE "${TMP}/genie.json"

step "8/12 Vector Search endpoint + research index"
"${PY[@]}" bundle/seed/vector_search.py "${P[@]}" "${W[@]}" --endpoint "${HELIX_VS_ENDPOINT}" --app-sp "${HELIX_APP_SP}"

step "9/12 unified search corpus + index (topbar AI search)"
"${PY[@]}" bundle/seed/search_corpus.py "${P[@]}" "${W[@]}" --endpoint "${HELIX_VS_ENDPOINT}" --app-sp "${HELIX_APP_SP}"
"${PY[@]}" bundle/seed/vector_search.py "${P[@]}" "${W[@]}" --app-sp "${HELIX_APP_SP}" --wait-ready

step "10/12 AI/BI dashboards (create or update, publish, grant app SP)"
"${PY[@]}" bundle/seed/dashboards.py --ensure --ids "$(ids_arg DASHBOARD)" --out "${TMP}/dash.json" \
  "${P[@]}" "${W[@]}" --app-sp "${HELIX_APP_SP}" --parent "${HELIX_ASSET_FOLDER}"
record_ids DASHBOARD "${TMP}/dash.json"

step "11/12 Lakebase chat history + dashboard embedding"
"${WS[@]}" lakebase
"${WS[@]}" embedding

step "12/12 data refresh (real market data up to yesterday)"
scripts/refresh-data.sh

echo
echo "✓ setup done. IDs recorded in ${HELIX_CONFIG:-helix.config.env}. Next: scripts/deploy.sh, then scripts/smoke.sh"
