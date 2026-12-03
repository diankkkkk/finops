#!/bin/bash
# Build React frontend and copy into Flask's static/ and templates/ folders.
# Run from the project root: ./build_frontend.sh
set -e

cd "$(dirname "$0")"

echo "==> Building React frontend..."
cd frontend
npm ci --silent
npm run build
cd ..

echo "==> Copying build to Flask static/ and templates/..."
rm -rf static/assets
mkdir -p static/assets
cp frontend/dist/assets/* static/assets/
cp frontend/dist/favicon.svg static/favicon.svg

# Rewrite index.html with /static/ prefix for all asset paths
sed 's|="/assets/|="/static/assets/|g; s|="/favicon.svg|="/static/favicon.svg|g' \
  frontend/dist/index.html > templates/dashboard.html

echo "==> Done. Files updated:"
echo "    templates/dashboard.html"
echo "    static/assets/ ($(ls static/assets/ | wc -l | tr -d ' ') files)"
echo "    static/favicon.svg"
echo ""
echo "Now sync and deploy:"
echo "    databricks sync . \$APP_WORKSPACE_PATH"
echo "    databricks apps deploy cfo-play-app --source-code-path \$APP_WORKSPACE_PATH"
