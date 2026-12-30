#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p .runtime
tmp=$(mktemp .runtime/person.XXXXXX)
trap 'rm -f "$tmp"' EXIT
curl -fsSL https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/human_segmentation_pphumanseg/human_segmentation_pphumanseg_2023mar.onnx -o "$tmp"
echo "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24  $tmp" | sha256sum -c -
mv "$tmp" .runtime/person.onnx
tmp=$(mktemp .runtime/yunet.XXXXXX)
curl -fsSL https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx -o "$tmp"
echo "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4  $tmp" | sha256sum -c -
mv "$tmp" .runtime/yunet.onnx
