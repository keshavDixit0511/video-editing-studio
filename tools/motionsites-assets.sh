#!/usr/bin/env bash
# Get the non-redistributable prompt and media library directly from MotionSites.
set -euo pipefail
cd "$(dirname "$0")/.."
target=skills/motionsites-web-builder
repo=.runtime/motionsites
rev=325d8ba22464cd21de405968d17f7bf1e4ab22ac
if [[ ! -d "$repo/.git" ]]; then
  git init -q "$repo"
fi
git -C "$repo" fetch --quiet --depth 1 https://github.com/Motionsites-AI/claude-skill.git "$rev"
git -C "$repo" archive "$rev" "plugins/motionsites-web-builder/$target/examples" "plugins/motionsites-web-builder/$target/media" |
  tar -x --strip-components=4 -C "$target"
test -s "$target/examples/INDEX.md"
test -s "$target/media/MEDIA.md"
