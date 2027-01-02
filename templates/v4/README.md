# Studio 4.0

Studio 4 builds a local, editable portrait or travel montage. Start with a reference, choose one or more takes and review the proposed timeline. The raw footage supplies every shot. A rendered reference cannot recover an original project, missing camera angles, hidden masks or exact speed keyframes.

## Install

Use the [base Studio setup](../../README.md#setup-on-linux-x86-64) on Linux x86-64 with Python 3.12. Install Tesseract with English, Noto Sans Devanagari for Hindi, FFmpeg, ffprobe, and the system EGL, GLES, GLVND and PortAudio libraries. From the repository root run

```sh
source ./activate
bash tools/setup-vision.sh
bash tools/setup-v3.sh
bash tools/setup-v4.sh
```

Studio reuses YuNet face detection, person segmentation, CLIP scene labels, Depth Anything V2 Small and Studio 3 title analysis. The [version 4 installer](../../tools/setup-v4.sh) isolates MediaPipe Python packages in `.runtime/vision4` to avoid replacing Studio's OpenCV. It checks SHA-256 for the [multiclass selfie segmenter](https://ai.google.dev/edge/mediapipe/solutions/vision/image_segmenter) and [hand landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker). If system GLES is unavailable, it extracts a verified Debian libgles2 package locally. Models remain in ignored storage. Consult [MediaPipe](https://github.com/google-ai-edge/mediapipe) and the [Studio 3 dependencies](../v3/README.md) for applicable upstream terms.

## Build a project

These examples use short, constant-frame-rate MP4 inputs. Use fresh output names. For a quick start, replace `reference.mp4` with a built-in style ID and skip extraction.

```sh
python tools/studio4.py extract reference.mp4 work/style.json
python tools/studio4.py plan work/trip.json work/style.json walk.mp4 ridge.mp4 \
  --audio soundtrack.m4a --aspect 9:16 --mode story --seconds 15 \
  --words "Morning light" "One last turn" "The view"
python tools/studio4.py edit work/trip.json
```

Open the loopback URL printed by the editor on the machine running Studio. Keep this terminal open. Click the shot list or drag the timeline to scrub. Adjust the source, trim, cut boundary, transition, colour strength, exposure, motion and depth. Select a cue to change the words, font, colour, placement, scale or animation. A project without cues opens with one empty editable cue. The green lane shows energy and drop candidates. Still previews update after a short pause. **Play preview** renders a small MP4 with sound. Rendering blocks the single-user server until it finishes.

**Review & refine** tries a second layout and keeps the better score in the editor. Save explicitly to write the current timeline to the open JSON. **Undo** is session-local. **Export MP4** writes a new file beside the project. Like and Dislike record local preferences immediately. Stop the editor with Ctrl+C.

## Signal Type for a single speaker

Use the [Signal Type template](signal-type/TEMPLATE.md) for the 13-scene kinetic typography reel. It generates a separate HyperFrames folder through the `signal` command. Rebuild the folder for each take so the speaker's masks and face fragments match.

```sh
mkdir -p work
cp templates/v4/signal-type/copy.json work/my-script.json
python tools/studio4.py signal speaker.mp4 work/pitch --copy work/my-script.json --render
```

## Choose an editing approach

| Mode | Decisions |
| --- | --- |
| `match` | Keep the relative cut schedule and estimated transition types of the reference. |
| `story` | Use longer shots around 2.3 seconds, adjusted toward beats, drops or subtitle starts. |
| `pulse` | Use faster cuts around 0.88 seconds with stronger motion and orbit titles. |
| `auto` | Default to match. Use recency-weighted votes to pick a mode once feedback exists. |

All modes rank candidate windows for opening, build, peak and release using semantic labels, light, sharpness, motion, available duration and repetition. Shot choices are heuristic, and the source footage may repeat or slow down. Review long reference shots against short takes. Exports run at 30 fps. Formats include 9:16, 4:5, 1:1 and 16:9.

| Included style | Typical use | Reference frames |
| --- | --- | ---: |
| [street-letter](styles/street-letter.json) | Turn and walk with a fast closing montage | 496 |
| [silver-echo](styles/silver-echo.json) | Longer takes with sparse changes | 622 |
| [street-type](styles/street-type.json) | Landscape sequence with prominent lettering | 715 |
| [amber-burn](styles/amber-burn.json) | Quick shifts in motion and brightness | 739 |
| [lunar-pair](styles/lunar-pair.json) | Rapid alternation, check for flashes | 381 |
| [velvet-close](styles/velvet-close.json) | Close portraits with changing colour | 376 |

The six files contain measurements only. They do not contain artwork, reference text or sound. Use the separate [Amber](../amber) and [Velvet Bloom](../velvet-bloom) renderers for their custom rising cutout and flower composites.

## Review, compare and deliver

```sh
python tools/studio4.py review work/trip.json work/reviewed.json
python tools/studio4.py variants work/reviewed.json work/choices --width 288
python tools/studio4.py feedback work/choices/pulse.json like
python tools/studio4.py render work/choices/pulse.json work/final.mp4
```

The variations command replans from the original sources with the same title cues and records scores in `reviews.json`. Review measures sampled composites for predicted text obstruction, face overlap, contrast, clipped pixels, tone error and visual change. It can move or brighten type, change a thin font, reduce grading or adjust exposure. Only a higher score replaces the input proposal. The score is a diagnostic, not a similarity percentage. Every export separately checks decoded frames, audio peak and duration drift.

Positive votes supply the average colour and motion strengths from the last five liked edits of the selected mode and the latest liked type treatment. Negative votes lower that mode's future selection weight. History lives in `work/v4/preferences.db`. Move that file aside to start fresh. No model is retrained.

## How the transfer works

1. **Frame measurements.** Each reference frame has an evidence row of horizontal and vertical motion, zoom change, roll, speed proxy, streak strength, streak direction, brightness pulse, motion energy and motion confidence. The colour track stores five Lab quantiles per frame. OCR, font matching and scene recognition use sampled frames. Inspect candidate cuts around end cards and rapid flashes.
2. **Subject layers.** Studio samples roughly four frames per second and cut boundaries. It detects faces, hair, body skin, face skin, clothing, accessories, hand landmarks and relative depth. It aligns nearby masks with optical flow. Hands may disappear with blur or occlusion. For a specific object, pass `--object 0.30 0.25 0.20 0.35` to plan. The four normalized values specify left, top, width and height. The tracker follows a rectangle from the first frame using feature motion, and can lose the object. Use a single continuous take for best results.
3. **Motion and colour.** Per-shot cumulative speed curves map to source frames. Fractional positions blend adjacent frames. Constrained camera transforms, directional streaks and limited light pulses approximate the reference. Lab transfer protects skin using class and chroma masks. Exposure uses a monotone curve with fixed black and white endpoints.
4. **Type.** Reference mode replays estimated lettering paths. The 3D options project a textured plane with yaw, pitch, perspective and a shallow extrusion. Orbit mode changes foreground depth along a circular trajectory. Occlusion is limited for readability. This is a camera model for type, not full 3D scene reconstruction.
5. **Sound.** Audio defaults to the first source at normal speed. Supply a local track or video with `--audio`, or use `--mute`. Short tracks pad with silence. Spectral changes estimate beats, bass rises and energy peaks. The reference rhythm is the timing fallback if no usable grid is found. Use `--srt lyrics.srt` for supplied timed lines or `--transcribe` for a local whisper.cpp pass using `WHISPER_MODEL`. Inspect transcription, especially over music. Energy is a proxy for emotional emphasis.

## Storage and limits

Project JSON includes local paths, title text, track data and style settings. Keep it under ignored `work/` with the local caches. Share extracted styles instead. For widths up to 360, large inputs use short-GOP preview proxies. Full-size exports decode originals. If sources move or tracking caches are deleted, rebuild the project. The server is designed for trusted local projects and one editor. Review rapid transitions for flashing and use only audio and media you can publish.

[Verification and reproduction](BENCHMARK.md)
