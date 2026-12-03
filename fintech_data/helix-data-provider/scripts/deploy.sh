#!/usr/bin/env bash
# Helix → Databricks Apps deploy.
#
# Why this script exists: the deploy path has FOUR distinct things that bite
# if you do them by hand:
#   1. The standalone bundle has Mac native binaries (sharp / libvips) that
#      exceed Apps' 10MB file-size limit. We strip them after build.
#   2. The standalone bundle includes 9MB+ of TypeScript / caniuse-lite /
#      source-maps / dev-mode React that are useless at runtime.
#   3. `databricks sync --full` only UPLOADS — it never deletes server-side
#      files. So if a prior deploy had `foo.dylib` and you remove it locally,
#      the workspace KEEPS the stale `foo.dylib`, and Apps still tries to
#      pull it in. We wipe the workspace dir first to guarantee a clean
#      slate.
#   4. Apps' npm install runs against whatever package.json it sees. The
#      project's real package.json has ~30 direct + ~600 transitive deps
#      that hang on the platform's flaky npm proxy. We swap to a stub
#      package.json with ZERO deps so install is a no-op; the standalone
#      bundle ships its own self-contained node_modules.
#
# Usage:
#   scripts/deploy.sh            # everything comes from helix.config.env (HELIX_CONFIG=<path> to pick another)
#
# Builds the app itself (NEXT_PUBLIC_* must be baked at build time), so no separate build step.

set -euo pipefail
cd "$(dirname "$0")/.."

# Config + workspace facts (host, workspace id, user, app SP, Lakebase host) resolved from the CLI
# profile by scripts/helix_env.py: nothing workspace-specific is hardcoded in the repo.
eval "$(uv run -q scripts/helix_env.py exports)"
APP_NAME="${HELIX_APP_NAME}"
PROFILE="${HELIX_PROFILE}"
WORKSPACE_PATH="/Workspace/Users/${HELIX_USER}/${APP_NAME}"

echo "▶ deploying to app: ${APP_NAME} (${HELIX_HOST})"
echo "▶ workspace path:   ${WORKSPACE_PATH}"
if [ -z "${HELIX_APP_SP}" ]; then
  echo "✗ app ${APP_NAME} doesn't exist yet. Run scripts/setup.sh first."; exit 1
fi

# CRITICAL: NEXT_PUBLIC_* vars are inlined into the CLIENT bundle at BUILD time (Next.js does not
# read app.yaml at runtime for them). helix_env.py exported the target workspace's values above;
# shell-exported vars win over .env*, so a local .env.local can't leak into the deploy build.
echo "▶ building with NEXT_PUBLIC_* for ${HELIX_HOST} (workspace ${HELIX_WORKSPACE_ID})"
pnpm run build || { echo "✗ build failed"; exit 1; }

if [ ! -f app-server/standalone/server.js ]; then
  echo "✗ app-server/standalone/server.js not found after build"
  exit 1
fi

# Bake the git SHA so /api/debug/diag can confirm "the deploy I just ran
# is what's actually running". If we're not in a git repo, fall back to a
# timestamp so the field is never empty.
BUILD_SHA="$(git rev-parse --short HEAD 2>/dev/null || date +%s)"
echo "▶ build sha:        ${BUILD_SHA}"

echo "▶ 1/5 stripping native binaries + dev-only weight from standalone bundle"
# Mac/Linux/Win arch-specific native binaries — none of these run on Apps'
# Linux container; the largest ones (16MB libvips dylib) exceed the 10MB
# file-size limit and break the deploy.
find app-server/standalone/node_modules -type d -name "sharp-libvips-*" -exec rm -rf {} + 2>/dev/null || true
find app-server/standalone/node_modules -type d -name "sharp" -exec rm -rf {} + 2>/dev/null || true
find app-server/standalone/node_modules/.pnpm -maxdepth 1 -type d \
  \( -name "@img+sharp-*" -o -name "sharp@*" \) \
  -exec rm -rf {} + 2>/dev/null || true
# TypeScript compiler (9MB) — runtime doesn't need it.
rm -rf app-server/standalone/node_modules/.pnpm/typescript@* 2>/dev/null || true
# caniuse-lite (2MB) — pure build-time CSS detection.
rm -rf app-server/standalone/node_modules/.pnpm/caniuse-lite@* 2>/dev/null || true
# .development.js variants + source maps — irrelevant in production.
find app-server/standalone -name "*.development.js" -delete 2>/dev/null || true
find app-server/standalone -name "*.map" -delete 2>/dev/null || true
# Outer app-server/server/, build/, cache/, diagnostics/, types/ — Next
# duplicates these inside app-server/standalone/. The outer copies are
# only used by `next start`, which we don't run. Drop ~750 files —
# essential to fit under Apps' 2000-file deploy cap.
rm -rf app-server/server app-server/build app-server/cache \
  app-server/diagnostics app-server/types 2>/dev/null || true

# Copy static assets + public/ next to standalone server.js. Next.js's
# standalone build does NOT do this automatically — server.js expects
# `static/` and `public/` siblings, and without them the CSS/JS chunks
# all 404 and the page renders unstyled. The distDir is "app-server",
# so we copy into the matching inner path.
#
# IMPORTANT: rm the target FIRST. Without this, repeat runs nest the
# source dir INSIDE the destination — `cp -r app-server/static
# app-server/standalone/app-server/static` (when the target already
# exists from a prior build) creates `app-server/standalone/app-server/
# static/static/`, duplicating the entire static tree. Same for public.
# This bug grew the bundle.tar.gz past Apps' 10MB per-file limit and
# broke deploys.
if [ -d app-server/static ]; then
  mkdir -p app-server/standalone/app-server
  rm -rf app-server/standalone/app-server/static
  cp -r app-server/static app-server/standalone/app-server/static
fi
if [ -d public ]; then
  rm -rf app-server/standalone/public
  cp -r public app-server/standalone/public
fi

# Tarball the standalone's node_modules. Apps caps deploys at 2000 files
# total; standalone's node_modules tree has ~1300 files of its own. We
# collapse it to a single .tar.gz, and app.yaml's command extracts it
# at startup before invoking server.js. Net: ~1300 files → 1 file.
if [ -d app-server/standalone/node_modules ]; then
  echo "  tarballing app-server/standalone/node_modules..."
  ( cd app-server/standalone && \
    tar czf node_modules.tar.gz node_modules && \
    rm -rf node_modules )
fi
echo "  bundle size: $(du -sh app-server/standalone 2>/dev/null | cut -f1)"
echo "  file count:  $(find app-server -type f 2>/dev/null | wc -l | tr -d ' ') (Apps cap: 2000)"

echo "▶ 2/5 wiping workspace dir clean (sync --full UPLOADS but doesn't DELETE)"
databricks workspace delete "${WORKSPACE_PATH}" --recursive --profile "${PROFILE}" 2>&1 \
  | grep -v "^$" | head -3 || true

echo "▶ 3/5 building deploy staging dir (3 files: app.yaml + package.json + bundle.tar.gz)"
# CRITICAL: \`databricks sync\` only reads .gitignore, NOT .databricksignore.
# Without staging, sync uploads the ENTIRE repo. Even with staging only
# runtime files, app-server/standalone has ~1100 Next.js chunks — Apps'
# "Downloading source code" phase walks every one. So we tarball the
# whole bundle into bundle.tar.gz and let the Apps command extract it at
# startup (same trick we already use for node_modules.tar.gz). Final
# workspace = 3 files. Apps source download is ~instant.
STAGE="$(pwd)/.deploy-staging"
rm -rf "${STAGE}"
mkdir -p "${STAGE}"
cp package.deploy.json "${STAGE}/package.json"
# Render app.yaml from app.yaml.template + config, then tag BUILD_SHA (working tree untouched).
# /api/debug/diag reads NEXT_PUBLIC_BUILD_SHA at runtime.
uv run -q scripts/helix_env.py app-yaml "${STAGE}/app.yaml"
cat >> "${STAGE}/app.yaml" <<EOF

  - name: NEXT_PUBLIC_BUILD_SHA
    value: "${BUILD_SHA}"
EOF
# Tarball the entire standalone bundle (~24MB → ~10MB compressed). Tar
# preserves the `app-server/standalone/` path prefix so the Apps command
# in app.yaml (`cd app-server/standalone`) still resolves after extract.
tar czf "${STAGE}/bundle.tar.gz" app-server/standalone
echo "  staged files: $(find "${STAGE}" -type f | wc -l | tr -d ' ') (down from ~1100 before tarball)"
echo "  bundle size:  $(du -sh "${STAGE}/bundle.tar.gz" 2>/dev/null | cut -f1)"
# Apps rejects any single file over 10 MB; this bundle sits close to it, so fail loudly here
# instead of with an opaque Apps error.
BUNDLE_BYTES=$(wc -c < "${STAGE}/bundle.tar.gz" | tr -d ' ')
if [ "${BUNDLE_BYTES}" -gt 10485760 ]; then
  echo "✗ bundle.tar.gz is ${BUNDLE_BYTES} bytes, over the 10 MB Apps per-file limit. Trim public/ or deps."; exit 1
fi

# Restore step is a no-op for the working tree — we never modified it.
# We DO clean up the staging dir on exit.
trap 'rm -rf "${STAGE}"' EXIT

echo "▶ 4/5 syncing staging dir to workspace"
databricks sync "${STAGE}" "${WORKSPACE_PATH}" --full --profile "${PROFILE}" 2>&1 | tail -3

echo "▶ 5/5 triggering deploy"
databricks apps deploy "${APP_NAME}" \
  --source-code-path "${WORKSPACE_PATH}" \
  --profile "${PROFILE}" 2>&1 | tail -5

APP_URL="$(databricks apps get "${APP_NAME}" --profile "${PROFILE}" -o json | python3 -c 'import json,sys; print(json.load(sys.stdin).get("url",""))')"
echo "▶ done. URL: ${APP_URL}"
echo
echo "▶ next: scripts/smoke.sh"
