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
- Set start and end in seconds. Lower center_y to move the row up. Check faces and captions with previews before rendering. Placement is manual.
- Audio comes from the input when available. Pass `--audio soundtrack.m4a` to replace it. Use a track at least 45 seconds long for full coverage.
- The default light streak is generated. Pass `--burn-reference amber.mp4` with the original Amber Burn clip to use the same frame 46 crop as the delivered edit. No footage or soundtrack is bundled.
