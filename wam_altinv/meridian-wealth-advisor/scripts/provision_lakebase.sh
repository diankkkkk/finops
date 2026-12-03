#!/usr/bin/env bash
# Idempotent: creates the Lakebase Postgres database for the isolated app instance.
# Re-runnable: skips creation if a database with the same resource name already exists.
#
# Required config vars:
#   DATABRICKS_PROFILE    — Databricks CLI profile
#   LAKEBASE_BRANCH       — branch resource name, e.g. projects/lakebase-demo/branches/production
#   LAKEBASE_DATABASE     — full database resource name,
#                           e.g. projects/lakebase-demo/branches/production/databases/wealth-advisor
#   LAKEBASE_PG_DATABASE  — Postgres logical database name, e.g. wealth_advisor
#   LAKEBASE_OWNER_ROLE   — role resource name to own the database,
#                           e.g. projects/lakebase-demo/branches/production/roles/rol-hwy2-9rc4o8p6na
#
# Usage: bash scripts/provision_lakebase.sh --config <deploy.config>
set -uo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/lib/config.sh"
CONFIG=""; while [ $# -gt 0 ]; do case "$1" in --config) CONFIG="$2"; shift 2;; *) shift;; esac; done
[ -n "$CONFIG" ] || { echo "ERROR: --config required"; exit 2; }
load_config "$CONFIG"
require_vars DATABRICKS_PROFILE LAKEBASE_BRANCH LAKEBASE_DATABASE LAKEBASE_PG_DATABASE LAKEBASE_OWNER_ROLE || exit 1

# Derive the database resource ID from the last path component of LAKEBASE_DATABASE.
DB_ID="${LAKEBASE_DATABASE##*/}"

# Idempotent: check if a database with this resource name already exists on the branch.
echo "== checking for existing Lakebase database: $LAKEBASE_DATABASE =="
existing=$(dbx postgres list-databases "$LAKEBASE_BRANCH" -o json 2>/dev/null | python3 -c "
import sys, json
raw = sys.stdin.read().strip()
d = json.loads(raw) if raw else {}
items = d.get('databases', d) if isinstance(d, dict) else d
if not isinstance(items, list): items = []
print(next((db.get('name', '') for db in items if isinstance(db, dict) and db.get('name') == '$LAKEBASE_DATABASE'), ''))" 2>/dev/null || true)

if [ -n "$existing" ]; then
  echo "== reusing existing Lakebase database: $existing =="
  exit 0
fi

echo "== creating Lakebase database: $LAKEBASE_DATABASE (branch=$LAKEBASE_BRANCH, id=$DB_ID) =="
# NOTE: build the JSON body into a local variable first. Passing the python3 command
# substitution directly as a --json argument trips bash 3.2's nested-quote-in-command-
# substitution parser (macOS /bin/bash) and yields an empty --json. Assignment-first
# is immune. Values are passed as argv to avoid any quoting issues in the Python literal.
BODY=$(python3 -c "import json,sys;print(json.dumps({'name':sys.argv[1],'spec':{'postgres_database':sys.argv[2],'role':sys.argv[3]}}))" \
  "$LAKEBASE_DATABASE" "$LAKEBASE_PG_DATABASE" "$LAKEBASE_OWNER_ROLE")
dbx postgres create-database "$LAKEBASE_BRANCH" --database-id "$DB_ID" --json "$BODY"
echo "== Lakebase database created: $LAKEBASE_DATABASE =="
