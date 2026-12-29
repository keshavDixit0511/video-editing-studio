#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .runtime/{browser,bin}
uv venv --allow-existing --python 3.12 .venv
uv pip install --python .venv/bin/python -r packages.txt
npm ci --ignore-scripts
npm ci --ignore-scripts --prefix tools
npm ci --ignore-scripts --prefix skills/short-editing/engine
npm ci --ignore-scripts --prefix skills/video-editing/remotion-standup
npm install --prefix .runtime --ignore-scripts ffmpeg-skill@5.5.2
ln -sfn ../node_modules/.bin/ffmpeg-skill .runtime/bin/ffmpeg-skill
source ./activate
ln -sfn "$(python -c 'import imageio_ffmpeg as f;print(f.get_ffmpeg_exe())')" .runtime/bin/ffmpeg9
install -m755 tools/ffmpeg .runtime/bin/ffmpeg
(cd tools && TMPDIR="$studio_root/.runtime/browser" node --input-type=module -e "import c from '@sparticuz/chromium'; await c.executablePath()")
python tools/talking-head.py
bash tools/motionsites-assets.sh
bash tools/setup-vision.sh
uv sync --project skills/video-use
if ! command -v whisper-cli >/dev/null; then
  test -d .runtime/whisper || git clone --depth 1 --branch v1.8.2 https://github.com/ggml-org/whisper.cpp.git .runtime/whisper
  cmake -S .runtime/whisper -B .runtime/build -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_TESTS=OFF
  cmake --build .runtime/build --target whisper-cli -j 4
  cp .runtime/build/bin/whisper-cli .runtime/bin/
fi
if [ ! -f "$WHISPER_MODEL" ]; then
  curl -fL --retry 2 https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin -o "$WHISPER_MODEL.part"
  echo "e050f7970618a659205450ad97eb95a18d69c9ee  $WHISPER_MODEL.part" | sha1sum -c -
  mv "$WHISPER_MODEL.part" "$WHISPER_MODEL"
fi
ffmpeg-skill setup speech
node skills/short-editing/engine/setup.mjs --check
python tools/check.py
