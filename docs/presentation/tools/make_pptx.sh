#!/usr/bin/env bash
# deck HTML -> slide PNGs (image frames hidden) -> PPTX with empty frames + speaker notes.
# usage: tools/make_pptx.sh deck/cellpacktory-2c-v2.html deck/cellpacktory-2c-v3.pptx
# needs: Edge or Chrome, node, `npm install pptxgenjs` in this folder
set -e
HTML="$(cd "$(dirname "$1")" && pwd -W 2>/dev/null || pwd)/$(basename "$1")"; OUT="$2"
BROWSER="${BROWSER:-/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe}"
SHOTS="$(mktemp -d)"; N=$(grep -c '<section class="slide' "$1")
for i in $(seq 1 "$N"); do
  for try in 1 2 3; do
    [ -s "$SHOTS/c$i.png" ] && break
    "$BROWSER" --headless=new --disable-gpu --hide-scrollbars --window-size=1600,900 \
      --screenshot="$SHOTS/c$i.png" "file:///$HTML?s=$i&capture=1" >/dev/null 2>&1 || true
  done
done
node "$(dirname "$0")/build_pptx.js" "$1" "$SHOTS" "$OUT"
