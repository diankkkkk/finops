#!/usr/bin/env bash
# Rehearsal bot (src/demo/rehearse.py): preflight, beats 1 to 3, waits for a person's Approve, then beat 4.
#   scripts/rehearse.sh [--dry-run] [--wait SECONDS] [--reset-after] [--with-genie] [--expect-sha SHA]
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=${FRAUD_DEMO_TARGET:-governed}
PROFILE=${FRAUD_DEMO_PROFILE:-fins-demo}
exec "${PYTHON:-.venv/bin/python}" scripts/rehearse.py --target "$TARGET" --profile "$PROFILE" "$@"
