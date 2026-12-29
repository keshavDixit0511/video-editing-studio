# Motion-only reference library

Run from the studio root in the studio environment. Use this pack for transitions, timing or motion without an overall look. The renderer reads framing and optional text styling from the corresponding six reference files and bypasses all channel gains, monochrome conversion and vignettes. Light effects are temporary composites. Output is silent H.264 at 30 fps. Source audio, reference footage, logos and branded end cards are excluded.

|Upload order|Style|Input and behaviour|
|---|---|---|
|1|street-letter|Walking takes. Opening horizontal whip, sustained quote and rapid jump cuts after frame 156.|
|2|silver-echo|One still portrait. Two-second fade from black and timed word entrances. Use original colour.|
|3|street-type|Wide action. Diagonal aperture, cuts, moving white panel, zoom pulses and short white dissolves. Optional titles use the person mask.|
|4|amber-burn|One portrait. Animated light streaks on a black leader resolve into footage by frame 188. The camera clip runs underneath from frame zero.|
|5|lunar-pair|Two synchronised clips. Alternate a detail and portrait. The measured switches are stored separately from the slower playback defaults.|
|6|velvet-close|Portrait first, moving flowers on black second. Opening dissolve followed by repeated screen overlays. Supply your own overlay asset.|

## Usage

```sh
python tools/reference_pack.py walk.mp4 turn.mp4 --motion-only --style street-type --width 1920 --text 'HERE|WE|GO' --output walk-edit.mp4
python tools/reference_pack.py detail.mp4 portrait.mp4 --motion-only --style lunar-pair --output pair.mp4
python tools/reference_pack.py portrait.mp4 flowers.mp4 --motion-only --style velvet-close --output bloom.mp4
python tools/reference_pack.py portrait.mp4 --motion-only --output automatic.mp4
python tools/test_reference_motion.py
```

Use a fresh output path. Automatic selection estimates visual similarity. Check input roles yourself, especially the second layer. Explicit styles are preferable for overlays. See [setup and fonts](../six). Use 1080 width for vertical and 1920 for wide. Centre cropping, resizing and lossy output compression can affect pixels.

## Timing and reuse

Each file uses zero-based frames. Divide frame indices by 30 for seconds. Edit the matching JSON to adjust the following controls.

- `frames` sets the total length. `cuts` switches between pre-trimmed takes in order, cycling back to the first as needed. One long take skips excess footage evenly between cuts. A take exactly as long as the timeline stays continuous. Short clips hold their final frame.
- `intro` and `outro` control fade lengths. `cues` switches the optional pipe-separated text. Use an empty segment to leave a gap.
- `effects` defines the timed operations. Windows include start and exclude end. Pulses decay smoothly over the radius in frames on each side of a centre or peak. Adjust amount for zoom or white transitions and opacity for screen overlays.
- Lunar Pair stores the observed rapid A/B changes. The default uses every sixth switch and blends over 24 frames to reduce flashing. Keep the slower defaults for general audiences and check the result on the intended footage. The new clips determine actual luminance changes.

The six delivered videos are flattened. Cuts and effect windows were estimated from frame changes and visual inspection. Masks, camera movements, text entrances, light shapes and curves are reconstructions. Short white bursts are softened. No source layers or proprietary editor settings are required.
