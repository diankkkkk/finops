#!/usr/bin/env bash
# Remove everything the demo created: run demo_teardown (supervisors, Knowledge Assistants, Genie spaces, tables,
# volumes, app grants, and the schema/catalog if setup created them), then destroy the bundle (jobs, dashboards,
# app). Keeps a pre-provisioned schema and the source_data volume.
# Safe to re-run: if the bundle is already destroyed, only the destroy step runs.
#
# Usage: bash setup/teardown.sh [-t <target>] [-p <profile>] [extra bundle args, e.g. --var catalog=my_catalog]
set -euo pipefail
cd "$(dirname "$0")/.."

target=dev
profile_args=()
while getopts "t:p:" opt; do
  case $opt in
    t) target=$OPTARG ;;
    p) profile_args=(--profile "$OPTARG") ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
args=(-t "$target" ${profile_args[@]+"${profile_args[@]}"} "$@")

# demo_teardown only exists while the bundle is deployed; it needs the jobs, so run it before destroying them.
if databricks bundle summary "${args[@]}" -o json \
    | python3 -c 'import json, sys; sys.exit(0 if json.load(sys.stdin)["resources"]["jobs"]["demo_teardown"].get("id") else 1)'; then
  databricks bundle run demo_teardown "${args[@]}"
else
  echo "demo_teardown job not deployed; skipping data teardown"
fi
databricks bundle destroy --auto-approve "${args[@]}"
