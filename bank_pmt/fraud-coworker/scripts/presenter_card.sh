#!/usr/bin/env bash
# Read-only presenter card (src/demo/presenter.py): live beat values with sources, preflight FAIL banner.
#   scripts/presenter_card.sh [--expect-sha SHA] [--out PATH]
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=${FRAUD_DEMO_TARGET:-disputes}
PROFILE=${FRAUD_DEMO_PROFILE:-disputes-demo}
exec "${PYTHON:-.venv/bin/python}" scripts/presenter_card.py --target "$TARGET" --profile "$PROFILE" "$@"
