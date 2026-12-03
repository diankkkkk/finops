#!/bin/bash
# Build the React frontend and copy it into Flask's static/ and templates/.
set -e
cd "$(dirname "$0")"

echo "==> Building React frontend..."
cd frontend
npm install --silent
npm run build
cd ..

echo "==> Copying build into static/ and templates/..."
rm -rf static/assets
mkdir -p static/assets
cp frontend/dist/assets/* static/assets/
[ -f frontend/dist/favicon.svg ] && cp frontend/dist/favicon.svg static/favicon.svg || true

# Rewrite asset paths to the /static/ prefix Flask serves.
sed 's|="/assets/|="/static/assets/|g; s|="/favicon.svg|="/static/favicon.svg|g' \
  frontend/dist/index.html > templates/dashboard.html

echo "==> Done: templates/dashboard.html + static/assets/ ($(ls static/assets/ | wc -l | tr -d ' ') files)"
