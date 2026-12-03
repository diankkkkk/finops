#!/usr/bin/env bash
# Render the hand-built 16:9 slide figure as-built-16x9.svg to a 2x PNG (3840x2160) with headless Chrome.
# Chrome, not mmdc or rsvg-convert: the SVG is hand-built and Inter is loaded so text metrics match the slide.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
WRAP="$(mktemp -t as-built-16x9).html"
cat > "$WRAP" <<HTML
<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>html,body{margin:0;padding:0;background:#fff} svg{display:block} text{font-family:'Inter',Helvetica,Arial,sans-serif !important}</style>
</head><body>$(cat "$DIR/as-built-16x9.svg")</body></html>
HTML
"$CHROME" --headless --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --virtual-time-budget=4000 \
  --window-size=1920,1080 --screenshot="$DIR/as-built-16x9.png" "file://$WRAP" 2>/dev/null
rm -f "$WRAP"
echo "rendered as-built-16x9.png (1920x1080 @2x)"
