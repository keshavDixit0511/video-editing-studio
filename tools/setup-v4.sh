#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime/v4
# Keep MediaPipe's optional OpenCV wheel out of Studio's existing OpenCV environment.
uv pip install --no-deps --target .runtime/vision4 mediapipe==0.10.33 absl-py==2.5.1 sounddevice==0.5.6 matplotlib==3.10.8 kiwisolver==1.5.1 pyparsing==3.3.4 fonttools==4.69.1 contourpy==1.4.0 cycler==0.12.1 python-dateutil==4.0.0 six==1.17.0
fetch(){
  local file=".runtime/v4/$1" url="$2" sha="$3"
  if echo "$sha  $file" | sha256sum -c --status 2>/dev/null; then return; fi
  curl -fsSL --retry 2 "$url" -o "$file.part"
  echo "$sha  $file.part" | sha256sum -c -
  mv "$file.part" "$file"
}
base=https://storage.googleapis.com/mediapipe-models
fetch hand.task "$base/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task" fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1
fetch selfie_multiclass_256x256.tflite "$base/image_segmenter/selfie_multiclass_256x256/float32/1/selfie_multiclass_256x256.tflite" c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0
if ! python -c "import ctypes; ctypes.CDLL('libGLESv2.so.2')" 2>/dev/null; then
  fetch lib.deb https://deb.debian.org/debian/pool/main/libg/libglvnd/libgles2_1.7.0-1+b2_amd64.deb e12c18aa77939d122ee1dea520ba0440b97dc19200b7396e03dff03a3ece74c1
  dpkg-deb -x .runtime/v4/lib.deb .runtime/v4
fi
PYTHONPATH=tools python -c "from v4.tracking import models; models(); print('Studio 4 vision ready')"
