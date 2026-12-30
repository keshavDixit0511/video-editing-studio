# Amber

Choose Amber for a single portrait take with a turn, a gesture and a closer view near the end. The opening slows the turn and adds a horizontal whip and a vertical streak. A cutout rises through the quote at about four seconds. Thirteen quick shots alternate wider views and close-ups before the picture fades to black. Amber gives the subject warm highlights and softens and darkens the background.

| Layout | Export | Composition |
| --- | --- | --- |
| `9:16` (default) | 1080 × 1920 | Narrower crop with the quote at 55.3% of frame height |
| `4:5` | 1080 × 1350 | Wider portrait with the quote at 52.7% of frame height |

Both formats use the original Amber timing at 30 fps. The captioned edit runs 12.9 seconds. The clean version drops the final text hold and runs 12.5 seconds.

## Render a new take

After Studio setup, run these commands from the repository root. The renderer uses the Studio Python environment, FFmpeg, ffprobe and Liberation Serif Regular (Debian package `fonts-liberation`). To use another font, pass `--font /path/to/font.ttf`. Run the vision setup once to install the two tracking and segmentation models.

```bash
source ./activate
bash tools/setup-vision.sh
python tools/amber.py portrait.mp4 work/check.png --aspect both --preview 4.5
python tools/amber.py portrait.mp4 work/amber.mp4 --aspect both --audio soundtrack.m4a
```

The render creates `work/amber-9x16.mp4` and `work/amber-4x5.mp4`. Choose unused filenames. A single layout uses the output name exactly as given.

```bash
python tools/amber.py portrait.mp4 work/reel.mp4 --aspect 9:16 --start 2 --caption "One turn.|One smile.|A day to remember."
python tools/amber.py portrait.mp4 work/post.mp4 --aspect 4:5 --clean --mute
```

- **Source.** Start with about 4.8 seconds of continuous movement. Studio samples up to 144 frames from `--start` seconds at 30 fps, then maps the take to the shot sequence with optical flow. Shorter clips stretch further. Fast movement and existing cuts may introduce artifacts. Processing uses a proxy up to 960 pixels on the long edge.
- **Framing.** The renderer tracks the dominant face and smooths gaps between detections. If tracking fails, it centers the crop. Without a usable person mask at the reveal, it uses a blurred transition. Review the rise at 4.5 seconds and the close-up at 5 seconds with `--preview`. A different face size or several people can change the crop.
- **Text.** Keep the default Amber quote, supply one to three lines separated by `|` or use `--clean`. The renderer shrinks long lines within limits. Quote the entire argument in the shell.
- **Audio.** Source audio starts at the selected offset and plays at normal speed. Silent sources stay silent. Use `--audio` with a local audio or video file to replace it from the beginning, or `--mute` to omit audio. For the original sync, supply the reference video as the audio input. Short tracks end in silence. Changing the track keeps the original cut times. The template contains no personal footage or music.

## Adjust the style

Copy [style.json](style.json) and pass the copy with `--config`. Set `grade_strength` between 0 and 1 and `blur_strength` between 0 and 2 for the directional transitions. Each layout has independent crop width, vertical face offset, caption height and mask cutoff settings. Fractions of frame height are measured from the top.

Each `intro` row holds an output frame, source sample, crop width, horizontal and vertical face positions and rotation in degrees. The pose at frame 142 supplies the incoming portrait for the lift. Each `shots` row starts with its output frame followed by start and end pairs for those five values. The fourth shot adds a horizontal sweep. Source samples run from 0 to 143 across the selected take. Width 478 represents the full available 9:16 crop before layout adjustments. Keep the intro endpoints at 0 and 155 and the first montage shot at 156. The picture ends at frame 368.

Run `python tools/test_amber.py` for offline checks using synthetic footage.
