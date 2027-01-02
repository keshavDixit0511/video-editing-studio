# Video Editing Studio 4.0

[Studio 4 guide](templates/v4/README.md) · [Test results](templates/v4/BENCHMARK.md) · [Command line](tools/studio4.py) · [Six reference styles](templates/v4/styles)

**Start with a reference video or one of six built-in styles.** Studio chooses source shots, transfers motion and colour, and gives you a local timeline for adjusting the cut. Review the result, compare three variations and export an MP4. The previous tools remain available.

After [base setup](#setup-on-linux-x86-64), run the following from the repository root. The first three scripts install local models. Use an unused project filename.

```bash
source ./activate
bash tools/setup-vision.sh
bash tools/setup-v3.sh
bash tools/setup-v4.sh
python tools/studio4.py plan work/story.json street-letter raw.mp4 --words "On the road" "Home again"
python tools/studio4.py edit work/story.json
```

### Signal Type for talking-head reels

[Signal Type](templates/v4/signal-type/TEMPLATE.md) rebuilds a speaker's face tiles, behind-body titles, curved captions, focus transitions and logo cards from a new vertical take. Edit the [script and timing](templates/v4/signal-type/copy.json) and render with `python tools/studio4.py signal speaker.mp4 work/pitch --copy work/my-script.json --render`. Use the Studio 4 installation above.

## Studio 3 and earlier

[Studio 3 guide](templates/v3/README.md) · [Test results](templates/v3/BENCHMARK.md) · [CLI](tools/studio3.py)

Build an editable timeline from reference footage, mix timing, motion and lettering from different clips, and export a preview or an editing handoff. The existing Studio 2 tools and templates remain available.

[194 creative presets](templates/creative/README.md) · [Watch the catalog](templates/creative/preview.mp4) · [Preset IDs](templates/creative/INDEX.md)

![Editing styles](templates/creative/edit.jpg)

A Codex toolbox for cutting footage, transcribing speech, animating captions and rendering vertical shorts. [Watch the six-second launch demo](examples/short-editing-test.mp4) or inspect the [caption overlay](examples/captions-verified.webm).

## Reference to template

[Analyze a reel, extract its timing and apply it to new footage](templates/reference/README.md) or start from the [30-second travel preset](templates/reference/trail.json).

Enable [automatic font matching, title motion, transition and person masking](templates/reference/README.md#automatic-vision-pass) with `bash tools/setup-vision.sh` after installing Tesseract.

## Animated titles

[Browse 24 editable presets](templates/type/README.md) · [Watch the motion preview](templates/type/preview.mp4)

![Title styles](templates/type/gallery.png)

## Setup on Linux x86-64

Install Git, curl, Node.js 24 with npm, uv, a C++ compiler, make, FFmpeg 7 with ffprobe, Chromium, ImageMagick and librsvg2-bin. The browser also needs the usual Chromium system libraries. Allow several GB for dependencies and speech models.

```bash
bash setup.sh
source ./activate
bash tools/demo.sh
```

The demo creates a fresh directory in work/ and prints the final MP4 path. Run `source ./activate` in each new shell. The local FFmpeg wrapper uses software encoding when Intel hardware is unavailable. HyperFrames uses a dedicated headless Chromium binary and a local cache.

To expose the skills to Codex, run the following from the checkout after setup. Existing skills are left untouched. Keep the checkout in place and start a new session.

```bash
mkdir -p "$HOME/.agents/skills"
for dir in "$PWD"/skills/*; do
  target="$HOME/.agents/skills/$(basename "$dir")"
  if [ ! -e "$target" ] && [ ! -L "$target" ]; then ln -s "$dir" "$target"; fi
done
```

## Contents and tests

- 20 primary skills from five projects, plus six HyperFrames integrations, Video Use, four MotionSites skills and six OpenMotion skills. Setup extracts the talking-head skill from a pinned upstream guide. The other 36 top-level skill folders ship here.
- [Soundtrack catalog](skills/short-editing/assets/music/tracks.json) with 16 locally generated instrumentals. Eight additional instrumentals replace the unavailable commercial songs. The template collection includes the [launch card](skills/short-editing/engine/templates/orbit.js), 337 Noto icons and their legacy aliases.
- [Verification notes](TESTS.md) cover the original Cloud tests. Run `python tools/check.py` for the packaged assets and `python -m pytest -q skills/video-editing/tests` for the full editing suite.
- [Upstream sources and revisions](SOURCES.md) and [license notices](licenses/). Each component retains its own terms.

## Caption test

Supply a local Source Han Sans TW Bold font. The generated HTML uses GSAP from jsDelivr. For offline rendering, copy the matching local GSAP file into the overlay assets and replace the script URL.

```bash
mkdir -p work
python skills/chatgpt-short-video-editor/scripts/build_effects.py --captions examples/captions.json --duration 6 --out work/overlay --font /path/to/SourceHanSansTW-Bold.otf
hyperframes lint work/overlay --json
hyperframes render work/overlay --strict -w 1 -f 30 --format webm -o "$PWD/work/captions.webm"
```

Local editing works without social credentials. ElevenLabs dubbing and publishing require separate account configuration. Optional tools such as Treg and Agent Reach are described in the corresponding skill guides. Do not commit credentials, private footage or generated work directories.

## MotionSites and OpenMotion

MotionSites includes the web builder, 3D builder, cinematic scroll and walk-in workflows. Setup downloads the web builder’s restricted example prompts and media directly from the pinned publisher revision. Keep those folders out of Git. See [the license](licenses/motionsites.txt).

OpenMotion includes its entry skill, direction, production, reference analysis, template extraction and template rendering. The local analysis scripts run without cloud login. For hosted tools, inspect `codex mcp list` first. If no OpenMotion entry exists, register it with `codex mcp add openmotion --url https://apps.open-design.ai/mcp`. If prompted, complete OAuth. Otherwise use `codex mcp login openmotion` and restart Codex. Do not commit credentials.

Run `python tools/test-motion.py` after setup and activation. It analyzes the sample video and runs the MotionSites screenshot tool against a temporary local page in desktop and mobile Chromium.

### Adventure Full HD export

For a vertical reel with existing captions and MP4-compatible audio such as AAC, run

```sh
python tools/studio.py render input.mp4 adventure.mp4 --preset edit/adventure --width 1080 --config examples/adventure-hd.json
```

The example skips extra graphics and uses the optional `hd-copy` export profile (H.264 CRF 19, 19 Mbps maximum rate, 26 Mb buffer). It copies the first audio stream unchanged. Remove the `export` key to use the default AAC encoder and CRF 16.

## Reusable reference edits

- [Shukrana](templates/shukrana) applies ivory and gold captions, light leaks and floating highlights to a pre-cut vertical reel. Select it explicitly for a reflective story.
- [Shukrana Motion Edition](templates/shukrana-motion) keeps the captions and particles, with an ungraded diagonal opening, zooms, white dissolves and a split-panel reveal.
- [Shukrana Carousel Edition](templates/shukrana-carousel) pairs oversized masked titles with seven moving photo cards automatically placed clear of detected faces and captions.
- [Amber](templates/amber) renders a warm portrait with a rising subject cutout, masked serif quote and 13 quick shots in 9:16 and 4:5.
- [Velvet Bloom](templates/velvet-bloom) renders a face-tracked floral double exposure with separate 9:16 Reel and 4:3 close-up layouts.
- [Six visual references](templates/six) includes Street Letter, Silver Echo, Street Type, Amber Burn, Lunar Pair and Velvet Close. Run `python tools/reference_pack.py clip.mp4` to rank these six by visual similarity.

### Render Amber

Choose a portrait take of about five seconds. Run `bash tools/setup-vision.sh` once for face tracking and the cutout. Use `--clean` to omit the quote.

```sh
python tools/amber.py portrait.mp4 work/amber.mp4 --aspect both --audio soundtrack.m4a
```

### Render Velvet Bloom

Run `bash tools/setup-vision.sh` for face tracking. Supply a portrait clip and optionally replace its audio with a local track.

```sh
python tools/velvet_bloom.py portrait.mp4 work/bloom.mp4 --aspect both --audio soundtrack.m4a
```

### Render Shukrana

Use the studio Python environment with FFmpeg and ffprobe. Install Noto Color Emoji at `/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf` for the heart and sparkle icons (Debian package `fonts-noto-color-emoji`), or remove the icons in your copy.

```sh
cp templates/shukrana/style.json my-story.json
# Edit the captions in my-story.json before rendering.
python tools/shukrana.py input.mp4 output.mp4 --config my-story.json
```

The default config contains the original ten Roman Hindi cues and a text-free pause from 11 to 16.6 seconds. Change the upper line in `top`, italic line in `text`, centre height in `y` (270–1624 pixels) and italic font size in `size` (20–165). Keep both lines empty to hide a cue. Adjust the gold and ivory colours and the light leak times in `leaks`.

Use a 45-second design timeline for all cue times. A 30-second video plays a cue at 30 seconds at the 20-second mark. The renderer preserves footage speed, centre crops to 1080 × 1920 at 24 fps and scales the effects with the timeline. Review face placement, particularly the upper captions near the end. Use MP4 input with a known video duration and a fresh output filename.

Source audio is retained when present. Append `--music track.wav` to replace it with a track trimmed to the video length. Short tracks do not loop. No personal footage or soundtrack is included.

### Transitions and effects only

Add `--motion-only` to `tools/reference_pack.py` for [six editable motion timelines](templates/motion). Use this mode when asked for the reference transitions without filters or grading. Omit `--text` for footage only. Existing full-look presets remain available without this flag.

```sh
python tools/reference_pack.py walk.mp4 turn.mp4 --style street-letter --motion-only --output cuts.mp4
```
