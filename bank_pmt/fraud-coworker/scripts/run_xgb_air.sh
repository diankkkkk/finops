#!/usr/bin/env bash
set -euo pipefail

# AI Runtime sets CODE_SOURCE_PATH to the archive root, or to its only top-level directory (src) when there is
# one: run 1082377652738010 (10/23) looked for $CODE_SOURCE_PATH/src/src/model/... and exited 2. Find the trainer
# either way; it puts the directory above src on sys.path itself.
TRAINER="$CODE_SOURCE_PATH/src/model/train_xgb_air.py"
[ -f "$TRAINER" ] || TRAINER="$CODE_SOURCE_PATH/model/train_xgb_air.py"

# The AI Runtime deployment spec takes no env. An empty warehouse id makes the trainer pick the workspace's serverless
# warehouse, so no workspace-specific id lives here (FINS Gateway, 10/27). The catalog default is the governed target's
# (fins_governed_bank, this branch): the spec cannot pass the bundle variable. Set FRAUD_DEMO_CATALOG to train elsewhere.
python "$TRAINER" \
  --catalog "${FRAUD_DEMO_CATALOG:-fins_governed_bank}" \
  --warehouse-id "${SQL_WAREHOUSE_ID:-}" \
  --git-sha "${GIT_SHA:-unknown}"
