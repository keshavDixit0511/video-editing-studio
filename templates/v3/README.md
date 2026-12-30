# Video Editing Studio 3.0 · Reference workflow

The seven JSON files here are portable measurement templates. They contain estimated cut times, transition types, normalised camera paths, title boxes, type candidates, tracked title points, beat grids and accent times. No footage, account handles, OCR wording, soundtrack or absolute paths are needed to use these templates.

## Setup

Use Python 3.12 with the studio's pinned packages, FFmpeg, ffprobe, Tesseract with English, and Noto Sans Devanagari for Hindi. From the studio root, run the normal setup on a new machine. For an existing installation update its environment and download the optional verified weights.

```sh
uv pip install --python .venv/bin/python -r packages.txt
source ./activate
bash tools/setup-vision.sh
bash tools/setup-v3.sh
python tools/studio3.py doctor
```

The optional downloads are [CLIP ViT-B/32](https://huggingface.co/Xenova/clip-vit-base-patch32), [Depth Anything V2 Small](https://huggingface.co/onnx-community/depth-anything-v2-small), [Hindi Tesseract data](https://github.com/tesseract-ocr/tessdata_fast) and the existing OpenCV Zoo person model. See upstream terms for each. Models live in ignored .runtime. The CLI processes media locally. Missing CLIP disables scene tags, missing Tesseract disables OCR, missing person weights disable occlusion. Depth masking falls back to person masking. Explicit depth extraction and parallax need the depth model.

## First edit

Use new output names. Prefer short constant-frame-rate clips and review your material for rights and flashing. The timing of Lunar Pair is especially fast. Use inspired mode for a gentler pace.

```sh
mkdir -p work/story
python tools/studio3.py scan raw.mp4 work/story/source.json
python tools/studio3.py extract reference.mp4 work/story/style.json
python tools/studio3.py plan work/story/edit.json work/story/source.json \
  --mode inspired --timing work/story/style.json \
  --camera templates/v3/shukrana-motion.json \
  --titles templates/v3/street-type.json --effects templates/v3/street-letter.json \
  --text 'Kabhi kabhi...|Shukrana.' --options '{"animation":"recovered","behind":true}'
python tools/studio3.py render work/story/edit.json work/story/preview.mp4 --width 360
python tools/studio3.py render work/story/edit.json work/story/master.mp4 --width 1080
python tools/studio3.py check work/story/master.mp4
python tools/studio3.py export work/story/edit.json work/story/handoff --alpha
```

Use a second or third clip after the first source for additional material. Set --base to apply one style to every role. Each role accepts a video, scan JSON, or Studio 3 style. The output uses the first source's aspect and nominal frame rate. Width 1080 gives Full HD for a 9:16 source. Use 1920 for landscape HD or 2160 for vertical UHD. Omit width for native output. --gpu attempts NVENC with CPU fallback. The available ONNX provider determines CLIP acceleration.

## Five phases

1. **3.0 / Timeline.** A studio/3 project holds assets with SHA-256, ordered shots, frame intervals [start,end), source ranges, tracks, controls and warnings. Geometry, look and optional parallax are registered compositor stages. Register trusted Python functions with the plugin decorator in tools/v3/render.py and list stage names in the project's pipeline. No dynamic code imports from templates. Existing renderers can provide transparent footage via --overlay layer.mov. Source colour adjustments are off by default.
2. **3.1 / Reconstruction.** Analyse every decoded frame at the source cadence with a 320-pixel long edge, estimate sparse optical flow and robust affine changes, then look for longer dissolves on tiny proxies. Sample larger frames for people, language and typography. Inspect camera samples as horizontal displacement, vertical displacement, relative scale, angle and inlier fraction. The portable camera path integrates trusted increments and resets at detected cuts. OCR and large red letter shapes are complementary signals. Confidence values are heuristics. The editor never imports detected text as the new script.
3. **3.2 / Compositing.** Supply --text with short phrases separated by |. Empty phrases reserve gaps. Edit title frames, x, y, size, colour, fonts, masks and keyframes directly. Transform rows use local frame, x, y, scale, angle and opacity. The built-in animations include static, spring, letters, orbit, curve, flip, track and recovered. Recovered mode samples detected position and scale, with correlation as an opacity proxy. Other named Studio 2 type presets are also supported. For heavy occlusion the default readability guard moves the title above or below the subject. Set readability false to retain the mask. The mask option accepts person or depth. Run `python tools/studio3.py isolate input.mp4 person.mov --mask depth` for an ARGB foreground. --parallax adds estimated depth movement. Transparent overlay inputs are synchronised by timestamp and centre-cropped. Use screen mode in the overlay track for material on black.
4. **3.3 / Planning.** Match preserves reference spacing and duration. A single input without another style preserves source order. Inspired uses target duration with beat snapping. Director chooses shots from sharpness, exposure, duplicates, motion, optional scene cues and a hook/build/peak/release score. Use --mode director --look auto --seconds 15. Add --music local.wav for a music bed. The first source's continuous audio is used otherwise, even when shots change. For dialogue review alignment or supply a separate mix. The soundEffects switch adds synthesised transition whooshes. Try `python tools/studio3.py variants input.mp4 work/looks` to render seven looks at proxy resolution. Short or static inputs may yield similar versions.
5. **3.4 / Feedback and handoff.** Run `python tools/studio3.py feedback accept cinematic` or `feedback reject viral` to change auto selection locally. Use `preferences --set '{"speed":true,"beatSync":true,"intensity":0.6}'` to persist controls. --options overrides them per job. Other switches include camera, transitions, titles and behind. Use grade, fx or graphic IDs from templates/creative to opt into additional effects. Null disables each. Analysis and completed video chunks at eligible hard cuts are cached under work/v3/cache. Editing a project invalidates its video cache. Export writes JSON, SRT, OpenTimelineIO and Final Cut Pro XML source cut lists plus available WAV tracks and optional alpha titles. Use JSON or the rendered master for exact effects. External editors may require relinking, conforming retimes and rebuilding effects.

## Review and limits

```sh
python tools/studio3.py repair work/story/edit.json work/story/repaired.json
python tools/studio3.py compare work/story/preview.mp4 same-source.mp4 work/review
python tools/studio3.py refine work/story/repaired.json same-source.mp4 work/refined
```

Repair clamps positions and transition lengths, rejects invalid shot ranges and records adjustments. Compare writes an HTML contact sheet and pixel and motion errors. Refine tries bounded changes to camera intensity, camera use, look and transitions and saves best.json and the loss trace. Only compare aligned footage of the same subject and framing. These errors cannot measure style transfer across different people or locations.

The scanner cannot identify every effect, depth boundary, exact font, original keyframe or concealed layer. Camera and subject movement can be confused. CLIP uses a small fixed label set. Person masks combine people, with no persistent identity or hair-level ground truth. Input clips with variable timing should be conformed before use. Transitions use the held outgoing picture. The original eight templates, motion-only engine, HyperFrames and OpenMotion continue to have their own workflows. Studio 3 accepts their rendered layers rather than translating every native project. No automatic cloud publishing.

Keep raw scans, projects, reviews, feedback, weights, media and source-linked handoffs private under work/ or .runtime/. Only use trusted local projects. Remove cached work when using revised external weights or changing plugins.
