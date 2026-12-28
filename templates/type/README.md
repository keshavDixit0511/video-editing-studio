# Animated titles for reels

![24 title styles](gallery.png)

[Watch the silent motion preview](preview.mp4) · [Edit the example timeline](demo.json) · [Browse colors and fonts](styles.json)

Run from the studio root after setup. Use an upright 9:16 MP4 at least 24 seconds long for the full demo.

```bash
source ./activate
mkdir -p work
python templates/type/render.py --render input.mp4 templates/type/demo.json work/titled.mp4
```

The renderer creates a new 1080 × 1920 MP4, copies compatible audio streams and leaves the rest of the footage clear after the last cue. Use clean footage to avoid doubling existing titles. Choose a fresh output filename each time.

## Make your own timeline

Save this as `work/my-titles.json` and substitute it for `templates/type/demo.json` above.

```json
[
  {"start":0,"end":2,"style":"race","text":"RIDGE RUN","kicker":"DAY 01","y":0.28},
  {"start":3,"end":6,"style":"film","text":"After the rain","kicker":"WESTERN GHATS","y":0.66,
   "font":"InstrumentSerif-Italic","colors":["#fffbea","#ffc660","#132924"]}
]
```

Times are seconds. Order cues without overlaps. The vertical center `y` ranges from 0.125 to 0.875. Keep words short for mobile. Set `kicker` to an empty string to hide the small line. Use a bundled TTF basename for `font` or `small`. Each styles.json row contains title font, small font, main color, accent, ink, example title and example kicker. Ink controls outlines or detail colors on selected designs and the catalog background. Titles render over your video with transparent surroundings.

| Style | Treatment |
|---|---|
| editorial | Wiped italic headline with a fine rule |
| race | Slanted lime lettering and speed lines |
| bubble | Pink outlined lettering with a spring entrance |
| neon | Cyan glow and upward slide |
| ticket | Amber ticket with a perforated divider |
| echo | Two outline copies behind a rising title |
| film | Italic serif reveal between fine rules |
| orbit | A gold star circles the title |
| cutout | Layered paper shapes and a scale bounce |
| terminal | Type-on console with a blinking cursor |
| split | Sliced letters slide together |
| vinyl | Spinning record label beside the title |
| stamp | Rotating double-border passport stamp |
| wave | Letters ripple like a swell |
| prism | Pink and cyan channels converge |
| marquee | Chasing theater lights |
| locator | Sliding location marker and underline |
| sunset | Rising striped sun behind italic lettering |
| focus | Camera framing brackets pull inward |
| subway | Route marker travels between stations |
| flip | Split-flap departure board |
| marker | Three animated highlighter strokes |
| pulse | Moving equalizer bars |
| chat | Swinging message bubble with a read receipt |

## Refresh the catalog

From this directory run the following with the studio environment active.

```bash
python test_titles.py
python render.py --gallery gallery.png
python preview.py | ffmpeg -y -f rawvideo -pix_fmt rgb24 -s 1350x540 -r 24 -i - -pix_fmt yuv420p -crf 16 -movflags +faststart preview.mp4
```
