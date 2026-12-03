#!/usr/bin/env bash
# teardown.sh — remove everything setup.sh created for a target. Safe to re-run.
# Usage: ./setup/teardown.sh <target> <databricks-profile>
#
#   1. setup/teardown_data.py: revoke app grants, drop the seeded tables (and the schema,
#      unless teardown_drop_schema=false)
#   2. databricks bundle destroy: app (and its service principal), dashboards, Genie spaces,
#      seed job, and the bundle's workspace files/state
#   3. remove local build output
set -euo pipefail
cd "$(cd "$(dirname "$0")/.." && pwd)"

TARGET="${1:?usage: teardown.sh <target> <profile>}"
PROFILE="${2:?usage: teardown.sh <target> <profile>}"
B=(-t "$TARGET" -p "$PROFILE")

python3 setup/render_templates.py "$TARGET"   # the bundle config references build/

echo "=== Dropping Unity Catalog objects created by setup ==="
python3 setup/teardown_data.py "$TARGET" "$PROFILE"

echo "=== Destroying bundle resources ==="
databricks bundle destroy "${B[@]}" --auto-approve

# App deletion finishes asynchronously; the name can't be reused (409 on the next setup)
# until it is fully gone, so wait for it.
eval "$(python3 setup/bundle_vars.py "$TARGET" --shell)"
for _ in $(seq 1 60); do
    databricks apps get "$APP_NAME" -p "$PROFILE" >/dev/null 2>&1 || break
    echo "waiting for app $APP_NAME to finish deleting..."; sleep 10
done
if databricks apps get "$APP_NAME" -p "$PROFILE" >/dev/null 2>&1; then
    echo "ERROR: app $APP_NAME still exists after 10 minutes" >&2; exit 1
fi

rm -rf build
echo "Teardown complete: target=$TARGET profile=$PROFILE"
