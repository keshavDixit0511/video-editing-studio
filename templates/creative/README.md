# Studio 2.0 · Creative presets

[Watch the 40-second catalog](preview.mp4) · [All 194 IDs and timestamps](INDEX.md) · [Example timeline](example.json)

![First twelve editing styles](edit.jpg)

## Render a reel

From the repository root, run the normal setup once. Existing installations can run `bash tools/setup-vision.sh` for the person mask. Use a fresh output path.

```bash
source ./activate
mkdir -p work
python tools/studio.py list
python tools/studio.py suggest input.mp4
python tools/studio.py render input.mp4 work/auto.mp4 --width 360
python tools/studio.py render input.mp4 work/travel.mp4 --preset edit/cinematic-travel --config templates/creative/example.json
python tools/studio.py render input.mp4 work/warm.mp4 --preset grade/golden
python tools/studio.py render input.mp4 work/iris.mp4 --preset transition/iris
```

Use a single input up to 180 seconds, with at least two shots for transitions. Detected cuts define shot boundaries. For the four-shot example use footage with at least four shots. For separate clips use the [reference engine](../reference/README.md) to assemble the sequence first. The renderer crops to vertical 9:16, renders at 30 fps and keeps the source soundtrack in real time as AAC. Widths are 180, 360, 540, 720 and 1080 (default). Start with a small preview.

## Pick a look

| Category | Count | Controls |
|---|---:|---|
| [edit](edit.json) | 25 | Grade, camera, speed, transition, effect, graphic and title IDs, in that order |
| [transition](transition.json) | 40 | Blend length in frames, limited to half the next shot |
| [graphic](graphic.json) | 30 | Foreground and accent RGB hex strings without # |
| [grade](grade.json) | 25 | Contrast, saturation, blue, green, red and exposure offsets |
| [camera](camera.json) | 20 | Zoom, horizontal and vertical offsets, roll in degrees |
| [fx](fx.json) | 20 | Effect-specific intensity, particle count or line thickness |
| [ramp](ramp.json) | 10 | Curve power or modulation amount depending on the speed function |
| [type](../type/README.md) | 24 | Font pair, palette and animated layout |

Use `category/id` for an individual preset. Edit the category files to tune the supplied presets. The renderer implements each effect in Python. New algorithms require corresponding code. The selector uses rules based on motion, brightness, channel averages, shot density and estimated BPM. It cannot infer story or emotion.

## Customize shots

Copy [example.json](example.json) to work/. Fields at the root apply across the video. Entries in `shots` replace those fields for the corresponding shot, starting at zero. Shorter lists are fine. A shot's overrides take precedence over the global ones.

- `label` sets graphic text. `title` accepts text, kicker, font, small and colors from the typography library. Use `y` for the title center, such as 0.3. Composite edits alternate typography and graphics by default. When using a shot list, specify title text on shots that need typography. Use `"clean":true` to skip both overlays on footage that has captions.
- `overrides` replaces individual layers, for example `{"camera":"breath","grade":"pastel","fx":null}`. A null ID disables that layer.
- `cuts` optionally supplies all source frame boundaries, including 0 and the exclusive end from suggest. `"snap":true` moves each eligible output cut by up to five frames toward a detected beat. Ramps sample the same shot at changing rates. They may repeat or skip frames. Check speech sync when retiming.
- `points` defines the animated route as normalized x,y pairs. `target` positions the arrow or fallback subject tag. The equalizer reads short-time audio levels. Person effects use the local PP-HumanSeg model. Review hair edges and subject changes.
- Camera moves and 3D-looking effects use image transforms. Match aligns edge centers, subject uses a mask reveal, and datamosh simulates block displacement. Transitions blend from the last outgoing frame. Fast movement, grain and stylized effects can affect compression and readability.

## Verify and rebuild

```bash
python tools/test_creative.py
python tools/test_creative.py work/reference-30s.mp4
python tools/preview_creative.py
```

The optional private test expects a 900-frame reference with a visible subject near 23 seconds. The public catalog uses only generated scenery. Each page shows up to 12 presets. Composite previews show the title followed by the graphic and transition in accelerated succession. Category JPGs show the first page.
