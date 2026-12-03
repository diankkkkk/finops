#!/usr/bin/env bash
# Grant access to the Acme Mutual Genie Ontology Databricks App.
#
# Configuration (environment; nothing is hard-coded):
#   DEMO_CATALOG / DEMO_SCHEMA   required  the provisioned catalog and schema
#   WAREHOUSE_ID                 optional  the SQL warehouse the app uses (default: resolved at run time)
#   APP_NAME                     optional  Databricks App name (default: insurance-genie-ontology)
#   APP_GROUP                    optional  group to create/use  (default: <APP_NAME>-users)
#   DATABRICKS_PROFILE           optional  CLI profile
#
# Usage:
#   First time:  ./scripts/grant_app_access.sh --setup
#   Add users:   ./scripts/grant_app_access.sh user@example.com [user2@...]
#   Both:        ./scripts/grant_app_access.sh --setup user@example.com
#
# --setup creates the app-specific group and grants it the minimum permissions
# needed (warehouse, Genie spaces, UC schemas). Run once; idempotent.
#
# Adding a user email adds them to the workspace (if not already there) and
# to the app group. They inherit only this app's permissions — nothing else.

set -euo pipefail

PROFILE="${DATABRICKS_PROFILE:-}"
APP_NAME="${APP_NAME:-insurance-genie-ontology}"
APP_GROUP="${APP_GROUP:-${APP_NAME}-users}"
WAREHOUSE_ID="${WAREHOUSE_ID:-$("$(dirname "$0")/resolve_warehouse.sh")}"
CATALOG="${DEMO_CATALOG:?DEMO_CATALOG is required (the provisioned catalog)}"
SCHEMA="${DEMO_SCHEMA:?DEMO_SCHEMA is required (the provisioned schema)}"

GENIE_NAMES=(
  "Acme P&C — Actuarial"
  "Acme P&C — Underwriting"
  "Acme P&C — Claims"
  "Acme Catastrophe Response"
  "Acme P&C — Raw Tables (No Semantics)"
)

dbx() { databricks "$@" ${PROFILE:+--profile "$PROFILE"}; }

# Resolves a Genie space ID from its display name. Fails closed: if a name is missing or
# ambiguous we stop rather than grant on a guess. (Untested against a live workspace.)
get_space_id() {
  local name="$1"
  dbx genie list-spaces -o json 2>/dev/null | NAME="$name" python3 -c "
import os, sys, json
d = json.load(sys.stdin)
spaces = d.get('spaces', d) if isinstance(d, dict) else d
hits = [s.get('space_id') or s.get('id') for s in spaces if (s.get('title') or s.get('display_name')) == os.environ['NAME']]
print(hits[0] if len(hits) == 1 else '')
"
}

# ── Helpers ───────────────────────────────────────────────────────────────────

# Returns the group ID for APP_GROUP, or empty string if it doesn't exist.
get_group_id() {
  dbx groups list --filter "displayName eq \"${APP_GROUP}\"" -o json 2>/dev/null \
    | python3 -c "import sys,json; groups=json.load(sys.stdin); print(groups[0]['id'] if groups else '')" 2>/dev/null || echo ""
}

# Returns the workspace user ID for a given email, or empty string if not found.
get_user_id() {
  local email="$1"
  dbx users list --filter "userName eq \"${email}\"" -o json 2>/dev/null \
    | python3 -c "import sys,json; users=json.load(sys.stdin); print(users[0]['id'] if users else '')" 2>/dev/null || echo ""
}

# ── Setup ─────────────────────────────────────────────────────────────────────

setup() {
  echo "=== [1/4] App group: ensuring '${APP_GROUP}' exists ==="
  GROUP_ID=$(get_group_id)
  if [[ -z "$GROUP_ID" ]]; then
    GROUP_ID=$(dbx groups create --display-name "$APP_GROUP" -o json | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
    echo "  ✓ Created group '${APP_GROUP}' (id: ${GROUP_ID})"
  else
    echo "  ✓ Group already exists (id: ${GROUP_ID})"
  fi

  echo ""
  echo "=== [2/4] Warehouse: granting '${APP_GROUP}' CAN_USE ==="
  dbx warehouses update-permissions "$WAREHOUSE_ID" \
    --json "{\"access_control_list\": [{\"group_name\": \"${APP_GROUP}\", \"permission_level\": \"CAN_USE\"}]}"
  echo "  ✓ Done"

  echo ""
  echo "=== [3/4] Genie spaces: granting '${APP_GROUP}' CAN_RUN ==="
  for NAME in "${GENIE_NAMES[@]}"; do
    SPACE_ID=$(get_space_id "$NAME")
    if [[ -z "$SPACE_ID" ]]; then
      echo "ERROR: Genie space '${NAME}' not found (or not unique). Run notebook 07 first."
      exit 1
    fi
    echo "  → ${NAME} (${SPACE_ID})"
    dbx api patch "/api/2.0/permissions/genie/${SPACE_ID}" \
      --json "{\"access_control_list\": [{\"group_name\": \"${APP_GROUP}\", \"permission_level\": \"CAN_RUN\"}]}"
  done

  echo ""
  echo "=== [4/4] Unity Catalog ==="
  echo "  NOTE: UC does not support workspace-local groups — permissions are"
  echo "  granted per-user when you run: $0 user@example.com"

  echo ""
  echo "=== Setup complete ==="
  echo "  Group '${APP_GROUP}' (warehouse + Genie spaces) is ready."
  echo "  Run: $0 user@example.com  to add someone (also grants their UC access)."
}

# ── Add users ─────────────────────────────────────────────────────────────────

add_users() {
  # Resolve the group ID (setup must have run first)
  GROUP_ID=$(get_group_id)
  if [[ -z "$GROUP_ID" ]]; then
    echo "ERROR: Group '${APP_GROUP}' not found. Run '$0 --setup' first."
    exit 1
  fi

  echo "=== Adding users to '${APP_GROUP}' ==="
  for EMAIL in "$@"; do
    echo "  → ${EMAIL}"

    # Create workspace account if not present
    USER_ID=$(get_user_id "$EMAIL")
    if [[ -z "$USER_ID" ]]; then
      USER_ID=$(dbx users create --user-name "$EMAIL" -o json | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
      echo "    ✓ Added to workspace"
    else
      echo "    ✓ Already in workspace (id: ${USER_ID})"
    fi

    # Add to app group (SCIM PATCH requires the schemas field)
    dbx groups patch "$GROUP_ID" --json \
      "{\"schemas\": [\"urn:ietf:params:scim:api:messages:2.0:PatchOp\"], \"Operations\": [{\"op\": \"add\", \"path\": \"members\", \"value\": [{\"value\": \"${USER_ID}\"}]}]}"
    echo "    ✓ Added to group '${APP_GROUP}'"

    # UC grants per-user (workspace-local groups are not supported in Unity Catalog)
    dbx api patch "/api/2.0/unity-catalog/permissions/catalog/${CATALOG}" \
      --json "{\"changes\": [{\"principal\": \"${EMAIL}\", \"add\": [\"USE_CATALOG\"]}]}" > /dev/null
    # One schema holds the governed tables and the raw_ twin alike.
    dbx api patch "/api/2.0/unity-catalog/permissions/schema/${CATALOG}.${SCHEMA}" \
      --json "{\"changes\": [{\"principal\": \"${EMAIL}\", \"add\": [\"USE_SCHEMA\", \"SELECT\"]}]}" > /dev/null
    echo "    ✓ UC schema access granted (${CATALOG}.${SCHEMA})"
  done

  echo ""
  echo "=== Done. The listed users can now use: ==="
  echo "    $(dbx apps get "$APP_NAME" -o json 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('url',''))" 2>/dev/null || true)"
}

# ── Argument parsing ──────────────────────────────────────────────────────────

RUN_SETUP=false
EMAILS=()

for arg in "$@"; do
  if [[ "$arg" == "--setup" ]]; then
    RUN_SETUP=true
  else
    EMAILS+=("$arg")
  fi
done

if [[ "$RUN_SETUP" == false && ${#EMAILS[@]} -eq 0 ]]; then
  echo "Usage:"
  echo "  First time:  $0 --setup"
  echo "  Add a user:  $0 user@example.com [user2@...]"
  echo "  Both:        $0 --setup user@example.com"
  exit 1
fi

[[ "$RUN_SETUP" == true ]]   && setup
[[ ${#EMAILS[@]} -gt 0 ]]    && add_users "${EMAILS[@]}"
