#!/usr/bin/env bash
# setup.sh — build the demo for a target from zero and start the app. Safe to re-run.
# Usage: ./setup/setup.sh <target> <databricks-profile> [--seed]
# Undo with ./setup/teardown.sh <target> <databricks-profile>.
#
# All per-target values (host, catalog, schema, warehouse, suffix) live in databricks.yml.
# Dashboard/Genie IDs are wired into the app by the bundle — nothing is pinned here.
#
# If any seeded table is missing (first run, or after teardown) this is detected
# automatically: Genie spaces are created without tables, the seed job loads the data,
# then the bundle is redeployed with the full Genie config. Pass --seed to force a reload.
set -euo pipefail
cd "$(cd "$(dirname "$0")/.." && pwd)"

TARGET="${1:?usage: setup.sh <target> <profile> [--seed]}"
PROFILE="${2:?usage: setup.sh <target> <profile> [--seed]}"
SEED="${3:-}"
B=(-t "$TARGET" -p "$PROFILE")

eval "$(python3 setup/bundle_vars.py "$TARGET" --shell)"

tables_missing() {
    for t in $(cd data/ddl && ls *.sql | sed 's/\.sql$//'); do
        databricks tables get "${CATALOG_NAME}.${SCHEMA_NAME}.${t}${TABLE_SUFFIX}" -p "$PROFILE" >/dev/null 2>&1 || return 0
    done
    return 1
}

deploy() {
    python3 setup/render_templates.py "$TARGET"
    # The Apps API rejects env vars with an empty value; fail before deploying instead.
    databricks bundle validate "${B[@]}" -o json | python3 -c '
import json, sys
env = json.load(sys.stdin)["resources"]["apps"]["ins_distribution"]["config"]["env"]
empty = [e["name"] for e in env if not e.get("value") and not e.get("value_from")]
sys.exit(f"app env vars resolve to empty values: {empty}" if empty else 0)'
    databricks bundle deploy "${B[@]}"
}

if tables_missing; then
    echo "=== Seed tables missing in ${CATALOG_NAME}.${SCHEMA_NAME}: bootstrapping (deploy without Genie tables -> seed -> redeploy) ==="
    GENIE_EMPTY_TABLES=true deploy
    databricks bundle run seed_data "${B[@]}"
    deploy
elif [ "$SEED" = "--seed" ]; then
    deploy
    databricks bundle run seed_data "${B[@]}"
else
    deploy
fi

# `bundle deploy` uploads source and updates the app resource; `bundle run` creates the app
# deployment (applying the command/env from resources/app.yml) and starts the app.
echo "=== Deploying and starting app ==="
databricks bundle run ins_distribution "${B[@]}"
echo "Deployed target=$TARGET profile=$PROFILE tables=${CATALOG_NAME}.${SCHEMA_NAME}.*${TABLE_SUFFIX}"
