# Six reference edits · Studio 2.0

Use the studio Python environment with FFmpeg, Pillow, NumPy, OpenCV, the bundled fonts and tools/vision.py. Run bash tools/setup-vision.sh if .runtime/person.onnx is missing. Install Noto Sans Devanagari Bold for Hindi text on Linux.

|Upload order|Style|Length|Best material|
|---|---|---|---|
|1 · 13 PM|street-letter|12.2 s|Night movement, one short centred line, sepia shadows|
|2 · 37 PM (1)|silver-echo|16.8 s|Still portrait, monochrome, gold opening and changing words|
|3 · 19 PM|street-type|19.9 s|Wide walking shots, large crimson and ivory text behind a person|
|4 · 37 PM|amber-burn|20.6 s|Portrait reveal after a moving warm light leak|
|5 · 38 PM (1)|lunar-pair|8.7 s|Supply a bright detail on dark, then a face. A smooth two-second cycle replaces rapid flashing.|
|6 · 38 PM|velvet-close|8.2 s|Expressive 4:3 beauty close-ups, deep warm reds|

## Choose and render

Run from the studio root. The first command ranks only. Lower distance means a closer visual match. Treat a close tie or a top distance above 0.5 as a manual review. For scenery without people consider Studio's cinematic-travel instead.

```sh
python tools/reference_pack.py raw.mp4
python tools/reference_pack.py raw.mp4 --output draft.mp4 --width 360
python tools/reference_pack.py walk.mp4 run.mp4 --style street-type --text 'GO|FURTHER|TOGETHER' --width 1920 --output type.mp4
python tools/reference_pack.py detail.mp4 portrait.mp4 --style lunar-pair --output pair.mp4
```

Outputs are silent. No music, source images, logos or social end cards are packaged. Use a new output name. Centre crop follows the reference aspect. One input plays continuously with framing resets. With multiple inputs, shots cycle from the start of each clip. Provide enough footage for the longest assigned shot or the last frame holds. Use pre-trimmed clips for different takes. The pair uses just the first two inputs.

Each JSON uses 30 fps. Cuts and word cues are frame offsets. The first word starts at frame zero. Separate short phrases with | and leave empty slots for silence. No text appears by default. Edit rgb channel gains, colours, font, relative size, y position, fade frames and push amount in JSON. Masking uses the studio person model. Check hair and fast movements. The renderer approximates flattened effects and type. It does not recover original layers or exact fonts.

The five features are aspect, brightness, person coverage, central person coverage and saturation. Matching uses twelve samples per clip and favours pairs only with multiple inputs. It cannot identify a moon, mood or story. Review the suggested framing and supply text for your own footage.
