# Shukrana Carousel Edition

Use a pre-cut 9:16 video at least 45 seconds long. The renderer uses the first 45 seconds, preserves the source colours, and outputs 1080 × 1920 at 24 fps. It keeps the original scene at 11–16.6 seconds and places a moving strip of seven snapshots under the group at 33.85–41.19 seconds. There are no moon or flower overlays.

Run the studio setup and activate its Python environment. Install FFmpeg and Noto Color Emoji (Linux package `fonts-noto-color-emoji`). Run `bash tools/setup-vision.sh` for behind-person lettering. Without the person model, titles appear in front.

From the repository root, choose unused output paths.

```bash
cp templates/shukrana-carousel/style.json story.json
python tools/shukrana_carousel.py input.mp4 check.jpg --preview 39 --config story.json
python tools/shukrana_carousel.py input.mp4 reel.mp4 --config story.json
```

- Edit the 27 text slots in order. Keep similar phrase lengths and use emoji in slots 25 and 27. The caption timings and title boxes follow the original story.
- Set seven sample times in seconds. Crop uses left, top, width and height on the 1080 × 1920 canvas. Use a 4:3 crop for undistorted cards.
- Set start and end in seconds. With automatic placement enabled, center_y is the preferred row. Set auto_place to false for manual placement.
- Audio comes from the input when available. Pass `--audio soundtrack.m4a` to replace it. Use a track at least 45 seconds long for full coverage.
- The default light streak is generated. Pass `--burn-reference amber.mp4` with the original Amber Burn clip to use the same frame 46 crop as the delivered edit. No footage or soundtrack is bundled.

## Automatic placement

Run `bash tools/setup-vision.sh` to install OpenCV YuNet and the person model. Install Tesseract with English language data for embedded captions. Without YuNet the renderer uses OpenCV’s frontal face cascade. Without Tesseract it still protects the template caption layers.

Both previews and exports scan the entire carousel interval. Each output frame contributes face bounds and animated text boxes. Tesseract samples the source four times per second. The renderer reserves a single clear horizontal strip across the shot, moves it as little as possible, then tries smaller photos down to 60% if needed. If no strip fits, it warns and omits the row. Try a shorter interval in that case.

Detection can miss turned faces, brief subtitles and decorative lettering. Background signs may also count as text. Preview the shot after changing footage. Run `python tools/test_carousel_layout.py` to check the placement rules.
