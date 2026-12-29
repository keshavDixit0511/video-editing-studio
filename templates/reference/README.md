# Reference to template

Turn the pacing of a short reference into a reusable 9:16 edit. Analysis runs locally. The report contains measurements and may include recognized words. Keep it private. Extraction uses replacement text. Neither embeds frames, sound, file paths or a link to the original.

## Quick start

After studio setup, run from the repository root. Choose unused filenames. Reports, templates and renders refuse to overwrite files.

```bash
source ./activate
mkdir -p work
python tools/reference.py analyze reference.mp4 work/analysis.json
python tools/reference.py extract work/analysis.json work/edit.json --snap
python tools/reference.py apply work/edit.json work/preview.mp4 footage.mp4 --width 540
```

Review the JSON before rendering. Replace the numbered placeholders with your own words, or add `--no-titles`. Use upright footage with room around the subject for a centered portrait crop. Trim each input to at most 180 seconds. Analysis normalizes video to 30 fps and holds small frames in memory.

## Reuse the travel preset

```bash
python tools/reference.py apply templates/reference/trail.json work/trail.mp4 clean.mp4 --music soundtrack.wav
```

The included template started from a 30-second travel reference. The detector found 12 shots. The grass and temple share a continuous pan. We reviewed the placements, chose eight studio styles, supplied 11 titles and left two shots clear. The portrait uses the Orbit preset. Its star circles the title. The template does not include subject masks or the original music.

- One source video uses its detected shot boundaries if the shot count matches. Otherwise it splits the source into equal time ranges. Each range is retimed to the corresponding reference slot.
- For precise control give one clip per slot in order, separated by spaces. Each clip is retimed in full. Multi-clip edits default to silent. Single-source edits use the source audio in real time. Supply your own audio file or video with audio via `--music` to replace it. Audio is padded or trimmed to the timeline.
- Output is H.264 at 30 fps. Width choices are 360, 540, 720 and 1080 (default). A final render with no width flag is 1080 × 1920.

## What to edit

| Field | Meaning |
|---|---|
| rhythm | Estimated BPM and beat times from audio onsets. May be empty, half-time or double-time. Optional extract flag `--snap` moves cuts by up to four frames toward the nearest estimated beat. |
| slots | Contiguous integer frame ranges. Start included, end excluded. |
| dissolve | Frames of blending from the previous shot's last clean frame. Zero gives a cut. |
| zoom | End magnification from 1 to 2. High frame change suggests a gentle push. |
| mean_bgr, grade | Reference channel averages and global strength from 0 to 1. Bounded channel offsets approximate the palette. Use 0 to preserve source color. |
| titles | Ordered list per slot. Set enabled to false to hide a cue. Optional in and out are fractions of this slot, default 0 and 1. |
| x, y, scale | Normalized title center and relative width. Scale 0.2–1, x between half the scale and 1 minus half the scale. Keep y within 0.125–0.875. |
| style, text, kicker, colors, font, small | Pick from the [24 styles](../type/README.md). Colors are foreground, accent and ink. Use bundled font basenames. |

The detector compares color histograms across nearby frames and uses frame differences to estimate cuts versus blends. Static edges suggest title positions. Texture, camera motion and similar-colored shots can mislead it. The generated style is a starting suggestion based on brightness and motion. Review scene boundaries and text manually. Use the vision pass below to refine those suggestions.

Run `python tools/test_reference.py` for synthetic video transfer, timing, validation, beat snapping and preset checks.

## Automatic vision pass

On Linux install Tesseract with English data (Debian packages `tesseract-ocr` and `tesseract-ocr-eng`). From the repository root run:

```bash
source ./activate
bash tools/setup-vision.sh
python tools/reference.py analyze reference.mp4 work/vision.json --vision
python tools/reference.py extract work/vision.json work/layout.json
python tools/reference.py apply work/layout.json work/review.mp4 replacement.mp4 --width 540
```

Setup downloads the [OpenCV Zoo PP-HumanSeg model](https://github.com/opencv/opencv_zoo/tree/main/models/human_segmentation_pphumanseg) into ignored local storage and verifies its SHA-256 digest. No video leaves the machine. The CLI uses vision automatically when these weights exist. Use `--no-vision` for the original lightweight analysis. Old templates still work.

- **Fonts** — Tesseract reads sample words on the image and contrast masks. The detector compares normalized glyph shapes against bundled TTFs. The report includes a representative word, best match, similarity score, approximate vertical center and sometimes a smaller typeface. Similarity is correlation with an aspect penalty, not a probability. Check short, italic, outlined or partially hidden words. External fonts get the nearest available match.
- **Text motion** — Edge tracking and reveal coverage classify entrances. Edit `animation` on a cue to choose `slide-left`, `slide-right`, `rise`, `drop`, `wipe`, `fade` or `static`. Remove the property for the preset's native motion. Tracking estimates the dominant entrance, so secondary animated words and complex 3D paths may be missed.
- **Transitions** — At detected boundaries the engine measures progress between outgoing and incoming images over 15 frames. The report labels cuts and dissolves. Extraction passes the blend duration to the renderer. Whip pans, wipes and custom transitions can resemble either class.
- **Behind the body** — The detector counts stationary edges that disappear as a segmented person covers them. For `behind_body: true`, rendering recomputes a soft person mask on the new footage for every active title frame. Set false for foreground text. Static occlusion, busy backgrounds, hair and motion blur can cause mistakes.

Review placeholders before export. Automatic extraction chooses one dominant title per shot and leaves shots without recognized text clear. Add extra timed cues for caption changes within a shot. The detector works best on upright 9:16 footage with legible Latin lettering. Run `python tools/test_vision.py` for offline synthetic checks.
