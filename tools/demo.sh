#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
engine=skills/short-editing/engine
mkdir -p work
demo=$(mktemp -d "$PWD/work/launch-XXXXXX")
node "$engine/short.mjs" init "$demo"
cp "$engine/templates/orbit.js" "$demo/source/spec.js"
mkdir -p "$demo/assets/icons/glyph"
cp skills/short-editing/assets/icons/star.png "$demo/assets/icons/"
cp skills/short-editing/assets/icons/glyph/rocket.png "$demo/assets/icons/glyph/"
node "$engine/short.mjs" prepare "$demo"
node "$engine/short.mjs" all "$demo" --workers 1
