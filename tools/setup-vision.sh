#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p .runtime
command -v tesseract >/dev/null || { echo 'Install tesseract-ocr and English trained data first.' >&2; exit 1; }
tmp=$(mktemp .runtime/person.XXXXXX)
trap 'rm -f "$tmp"' EXIT
curl -fsSL https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/human_segmentation_pphumanseg/human_segmentation_pphumanseg_2023mar.onnx -o "$tmp"
echo "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24  $tmp" | sha256sum -c -
mv "$tmp" .runtime/person.onnx
