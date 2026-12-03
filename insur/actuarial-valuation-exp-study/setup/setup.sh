#!/usr/bin/env bash
# Build the whole demo from scratch: deploy the bundle (jobs, dashboards, app), run demo_setup (schema, volumes,
# tables, Genie spaces, Knowledge Assistants, supervisors, grants), then start the app. Safe to re-run.
#
# Usage: bash setup/setup.sh [-t <target>] [-p <profile>] [extra bundle args, e.g. --var catalog=my_catalog]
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

databricks bundle validate "${args[@]}"
databricks bundle deploy "${args[@]}"
databricks bundle run demo_setup "${args[@]}"
databricks bundle run actuarial_app "${args[@]}"
