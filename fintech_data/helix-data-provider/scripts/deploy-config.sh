#!/usr/bin/env bash
# Fast path for app.yaml-only changes (~90s instead of ~4min): re-render app.yaml from
# app.yaml.template + helix.config.env, upload it, trigger an Apps deploy. No rebuild.
#
# Use for env var / command / resource tweaks. NOT for code changes, NEXT_PUBLIC_* changes
# (those are baked at build: use scripts/deploy.sh), or package.json changes.
#
# Usage: scripts/deploy-config.sh
set -euo pipefail
cd "$(dirname "$0")/.."
eval "$(uv run -q scripts/helix_env.py exports)"
WORKSPACE_PATH="/Workspace/Users/${HELIX_USER}/${HELIX_APP_NAME}"
TMP="$(mktemp -d)"; trap 'rm -rf "${TMP}"' EXIT

echo "▶ fast-deploying app.yaml only to: ${HELIX_APP_NAME}"
uv run -q scripts/helix_env.py app-yaml "${TMP}/app.yaml"

echo "▶ 1/2 uploading app.yaml (overwrite)"
databricks workspace import "${WORKSPACE_PATH}/app.yaml" \
  --file "${TMP}/app.yaml" --format AUTO --overwrite \
  --profile "${HELIX_PROFILE}" 2>&1 | tail -3 || true

echo "▶ 2/2 triggering Apps deploy"
databricks apps deploy "${HELIX_APP_NAME}" \
  --source-code-path "${WORKSPACE_PATH}" \
  --profile "${HELIX_PROFILE}" 2>&1 | tail -5

echo "▶ done. Refresh /debug to verify env state."
