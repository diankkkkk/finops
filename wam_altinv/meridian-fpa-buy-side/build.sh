#!/usr/bin/env bash
# Thin bash wrapper around the canonical, idempotent setup orchestrator (setup/setup.py).
# Kept for convenience; setup/setup.py is the source of truth.
#
#   PROFILE=<profile> WAREHOUSE=<warehouse_id> ./build.sh
set -euo pipefail

PROFILE="${PROFILE:?set PROFILE to your Databricks CLI profile}"
WAREHOUSE="${WAREHOUSE:?set WAREHOUSE to your SQL warehouse id}"
CATALOG="${CATALOG:-wam_altinv}"
SCHEMA="${SCHEMA:-meridian_fpa_buy_side}"
APP_NAME="${APP_NAME:-meridian-fpa-buy-side}"
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="${PY:-$ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY="python3"

exec "$PY" "$ROOT/setup/setup.py" \
  --profile "$PROFILE" --warehouse-id "$WAREHOUSE" \
  --catalog "$CATALOG" --schema "$SCHEMA" --app-name "$APP_NAME" "$@"
