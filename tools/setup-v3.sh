#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime/clip
fetch(){
 local url=$1 target=$2 sha=$3
 if echo "$sha  $target" | sha256sum -c --status 2>/dev/null; then return; fi
 curl -fSL --retry 2 "$url" -o "$target.part"
 echo "$sha  $target.part" | sha256sum -c -
 mv "$target.part" "$target"
}
base=https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main
fetch "$base/tokenizer.json" .runtime/clip/tokenizer.json f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd
fetch "$base/onnx/vision_model_quantized.onnx" .runtime/clip/vision_model_quantized.onnx 583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299
fetch "$base/onnx/text_model_quantized.onnx" .runtime/clip/text_model_quantized.onnx 73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a
fetch https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/hin.traineddata .runtime/hin.traineddata 4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825
fetch https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx .runtime/depth.onnx fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d
