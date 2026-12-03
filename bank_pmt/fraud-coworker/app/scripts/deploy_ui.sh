#!/usr/bin/env bash
# Redeploy the mock-mode UI app (fraud-ffd-ui) from a clean committed checkout (parent recipe, 10/21).
# This is not the bundle app: the live app `fraud-false-decline-demo` deploys only from the root
# bundle (databricks bundle deploy -t demo). This script never runs `bundle deploy`.
#
#   app/scripts/deploy_ui.sh                 # APP=fraud-ffd-ui PROFILE=fraud-demo
#   APP=fraud-ffd-ui PROFILE=fraud-demo app/scripts/deploy_ui.sh
#   DRY_RUN=1 app/scripts/deploy_ui.sh       # build and check only, no sync or deploy
#
# A plain `apx build` leaves out the kit wheel and the deploy fails at pip install, so this runs
# `apx build` then scripts/stage_vendor.py (SHA-256 checked against the lockfile), checks that
# .build/requirements.txt lists the kit wheel first, and only then syncs and deploys.
set -euo pipefail

APP="${APP:-fraud-ffd-ui}"
PROFILE="${PROFILE:-fraud-demo}"
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(git -C "$APP_DIR" rev-parse --show-toplevel)"

if [[ "$APP" == "fraud-false-decline-demo" ]]; then
  echo "deploy_ui: $APP is the bundle app; deploy it with 'databricks bundle deploy -t demo' from the repo root" >&2
  exit 2
fi

# Refuse uncommitted source changes under app/ (state files and the build test's lockfile bumps aside).
dirty="$(git -C "$REPO" status --porcelain -- app ':!app/bun.lock' ':!app/package.json')"
if [[ -n "$dirty" ]]; then
  echo "deploy_ui: uncommitted changes under app/, commit or discard them first:" >&2
  echo "$dirty" >&2
  exit 1
fi

cd "$APP_DIR"
apx build
uv run python scripts/stage_vendor.py

kit="$(python3 -c 'import json; print(json.load(open("vendor/fins-coworker-kit.lock.json"))["wheel_filename"])')"
first="$(grep -v '^[[:space:]]*\(#\|$\)' .build/requirements.txt | head -n 1)"
if [[ "$first" != "./$kit" && "$first" != "$kit" ]]; then
  echo "deploy_ui: .build/requirements.txt must list $kit first, found '$first'" >&2
  exit 1
fi

if [[ -n "${DRY_RUN:-}" ]]; then
  echo "deploy_ui: DRY_RUN, built and checked $(git -C "$REPO" rev-parse --short HEAD); not deployed"
  exit 0
fi

user="$(databricks current-user me -p "$PROFILE" -o json | python3 -c 'import json, sys; print(json.load(sys.stdin)["userName"])')"
dest="/Workspace/Users/$user/apps/$APP"
echo "deploy_ui: $APP at $(git -C "$REPO" rev-parse --short HEAD) -> $dest"
databricks sync --full .build "$dest" -p "$PROFILE"
databricks apps deploy "$APP" --source-code-path "$dest" -p "$PROFILE"
