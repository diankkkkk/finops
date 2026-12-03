#!/usr/bin/env bash
# Read-only demo preflight (src/demo/preflight.py): PASS/FAIL per beat, non-zero exit on any FAIL.
#   scripts/preflight.sh [--skip-grants] [--skip-genie] [--wait-feed SECONDS] [--expect-sha SHA]
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=${FRAUD_DEMO_TARGET:-governed}
PROFILE=${FRAUD_DEMO_PROFILE:-fins-demo}
exec "${PYTHON:-.venv/bin/python}" -m src.demo.preflight --target "$TARGET" --profile "$PROFILE" "$@"
