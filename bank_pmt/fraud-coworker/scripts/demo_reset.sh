#!/usr/bin/env bash
# One-command demo reset (DEMO-OPS): runs the demo_reset job (src/demo/reset.py has the order and the guards),
# then the read-only preflight. Run from the deployed checkout (gate-2) after `bundle deploy`.
#   scripts/demo_reset.sh            # target governed, profile fins-demo
#   FRAUD_DEMO_TARGET=disputes FRAUD_DEMO_PROFILE=disputes-demo scripts/demo_reset.sh
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=${FRAUD_DEMO_TARGET:-governed}
PROFILE=${FRAUD_DEMO_PROFILE:-fins-demo}
databricks bundle run demo_reset -t "$TARGET" -p "$PROFILE"
exec scripts/preflight.sh --wait-feed 240 "$@"
