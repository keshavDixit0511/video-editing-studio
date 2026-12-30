# Velvet Bloom

Use this for a single close-up with a small expression change. Red lilies open against near-black, then the portrait fades through a sequence of ten moving flowers. The edit uses warm shadows, softened highlights, fine grain, drifting dust and a fade to black. It keeps the original 24 shot intervals, 30 fps timing and 8.8-second duration.

| Aspect | Output | Framing |
| --- | --- | --- |
| `9:16` (default) | 1080 × 1920 | Portrait with more room for the shoulders and petals moving across the frame |
| `4:3` | 1440 × 1080 | Tight, slightly off-centre close-up with wider flowers |

## Render

From the Studio root, activate the environment after setup. Install YuNet once for face tracking. The renderer uses NumPy, SciPy, OpenCV, FFmpeg and ffprobe.

```bash
source ./activate
bash tools/setup-vision.sh
python tools/velvet_bloom.py portrait.mp4 work/cover.jpg --aspect both --preview 4.63
python tools/velvet_bloom.py portrait.mp4 work/bloom.mp4 --aspect both --audio soundtrack.m4a
```

The second command produces `work/bloom-9x16.mp4` and `work/bloom-4x3.mp4`. Each format uses its own crop, flower scale, motion and placement. Choose unused filenames. To render either individually, use the exact path you want.

```bash
python tools/velvet_bloom.py portrait.mp4 work/reel.mp4 --aspect 9:16 --start 2.0
python tools/velvet_bloom.py portrait.mp4 work/close.mp4 --aspect 4:3 --mute
```

- **Shot selection.** Choose about five seconds without a cut. Starting at `--start` seconds, Studio samples up to 123 frames at 24 fps and fits that motion to the 8.8-second edit using optical flow. Shorter clips stretch more. Large movements can produce interpolation artifacts.
- **Tracking.** Studio follows the dominant face, smooths its path and interpolates gaps. With no face or no YuNet model it uses a centered crop. Several faces or a face at the edge can affect placement. Check a still with `--preview` at an output time from 0 to just under 8.8 seconds.
- **Sound.** By default the source audio starts at the selected offset and plays at normal speed. Silent inputs remain silent. Use `--audio` with a local sound file or video to use its first audio stream from the beginning. Short tracks end in silence. Use the supplied reference video locally as the audio input to match the original edit. The motion cues stay fixed when the track changes.
- **Artwork.** The bundled [flower sheet](flowers.png) contains ten isolated, recoloured floral layers from the supplied Velvet Bloom edit, arranged in five rows of two, in playback order. The original portrait clips, personal photos and audio stay out of the repository. The raw clip's existing hair flower is part of that clip.

## Customize

Copy [style.json](style.json) and pass the edited file with `--config`. The packaged flower sheet works from any config location.

- Set `strength` from 0 to 2 to adjust all overlays. The ten `intensity` values control individual blooms after the opening reveal.
- In each aspect, adjust the ten `x` and `y` offsets as fractions of frame width and height. Positive values move right and down. Increase `scale` to enlarge a flower. The renderer softens the light around the expected eye and lip positions.
- `eye_height` is measured from the top. `crop_width` contains the initial span, push-in adjustment and final pullback in units normalized to a face height of 191. `center_offset` gives the initial horizontal offset and its change during the pullback.
- Keep 25 strictly increasing `cuts` boundaries from 0 to 264. `retime` maps output frame to source sample and must increase from `[0, 0]` to `[264, 122]`. These boundaries include the end of the edit.

Run `python tools/test_velvet_bloom.py` for local checks with synthetic footage.
