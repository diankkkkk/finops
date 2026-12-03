#!/usr/bin/env bash
# Post-deploy smoke test of the DEPLOYED app (uses helix.config.env; HELIX_CONFIG=<path> for another).
# Needs uv + a logged-in CLI profile. Details: scripts/smoke.py
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run -q scripts/smoke.py "$@"
