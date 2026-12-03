#!/usr/bin/env bash
# Print the ID of a SQL warehouse to use, discovered at run time (no ID is hard-coded anywhere).
#
#   export BUNDLE_VAR_warehouse_id=$(scripts/resolve_warehouse.sh --profile <profile>)
#
# Order of preference:
#   1. $WAREHOUSE_ID, if already set
#   2. the CLI's default warehouse (`databricks experimental aitools tools get-default-warehouse`)
#   3. the best entry from `databricks warehouses list`: running serverless > running > serverless > first
# Diagnostics go to stderr; stdout is only the ID. Exits 1 if no warehouse can be found.
# The profile comes from --profile <name> or $DATABRICKS_PROFILE; if neither is set the CLI's own
# resolution applies.

set -euo pipefail

if [[ -n "${WAREHOUSE_ID:-}" ]]; then echo "$WAREHOUSE_ID"; exit 0; fi

PROFILE_ARGS=()
if [[ "${1:-}" == "--profile" && -n "${2:-}" ]]; then PROFILE_ARGS=(--profile "$2")
elif [[ -n "${DATABRICKS_PROFILE:-}" ]]; then PROFILE_ARGS=(--profile "$DATABRICKS_PROFILE"); fi
dbx() { databricks "$@" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"}; }

# 1. The CLI's default warehouse. Output may be JSON or text, so accept either an id field or a bare id.
out=$(dbx experimental aitools tools get-default-warehouse -o json 2>/dev/null || true)
id=$(printf '%s' "$out" | python3 -c '
import sys, json, re
raw = sys.stdin.read()
try:
    d = json.loads(raw)
    d = d[0] if isinstance(d, list) and d else d
    for k in ("id", "warehouse_id", "warehouseId"):
        if isinstance(d, dict) and d.get(k):
            print(d[k]); sys.exit()
except Exception:
    pass
m = re.search(r"\b[0-9a-f]{16}\b", raw)
print(m.group(0) if m else "")
' 2>/dev/null || true)
if [[ -n "$id" ]]; then echo "resolve_warehouse: using the default warehouse $id" >&2; echo "$id"; exit 0; fi

# 2. Fall back to ranking the warehouses visible to the caller.
out=$(dbx warehouses list -o json 2>/dev/null || true)
id=$(printf '%s' "$out" | python3 -c '
import sys, json
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit()
ws = d.get("warehouses", []) if isinstance(d, dict) else d
def rank(w):
    running = str(w.get("state", "")).upper().endswith("RUNNING")
    serverless = bool(w.get("enable_serverless_compute"))
    return (not (running and serverless), not running, not serverless)
if ws:
    best = sorted(ws, key=rank)[0]
    print(best.get("id", ""))
' 2>/dev/null || true)
if [[ -n "$id" ]]; then echo "resolve_warehouse: no default warehouse; using $id" >&2; echo "$id"; exit 0; fi

echo "resolve_warehouse: could not find a SQL warehouse. Set WAREHOUSE_ID, or pass --profile <name>." >&2
exit 1
