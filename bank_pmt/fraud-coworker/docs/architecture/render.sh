#!/usr/bin/env bash
# Render every docs/architecture/*.mmd to SVG and a 3x PNG with the Databricks-brand theme (theme.json).
# Baseline tier (mmdc). Slide figures that need 16:9 or numbered callouts are hand-built SVGs instead.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
for f in "$DIR"/*.mmd; do
  base="${f%.mmd}"
  mmdc -i "$f" -o "$base.svg" -c "$DIR/theme.json" -b white
  mmdc -i "$f" -o "$base.png" -c "$DIR/theme.json" -b white -s 3
  echo "rendered $(basename "$base")"
done
