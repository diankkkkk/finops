#!/usr/bin/env bash
# K6: run after each deploy of fraud-ffd-ui, from the deployed checkout (HEAD = the deployed sha).
# Smoke, K1 manifest from that sha's fraud_ops.gate_run rows, K4 docs, certify-coworker at the highest level the
# evidence supports. Results land in docs/coworker/. Read-only toward the workspace except the gate_run SELECT.
# Usage: scripts/kit_live.sh <deployed sha> [--app-wheel <wheel>] [--data-mode mock] [--profile <cli profile>]
set -euo pipefail
if [[ $# -lt 1 || "$1" == -* ]]; then
  echo "usage: scripts/kit_live.sh <deployed sha> [kit_live.py options]" >&2
  exit 2
fi
cd "$(dirname "$0")/../app"
exec uv run --quiet python certification/kit_live.py "$@"
