# Shukrana Motion Edition

Use this preset on a pre-cut reel with no baked-in titles. It skips the original Shukrana colour grade, sharpening and light leaks. The gold particles, caption shadows, animated type and closing fade remain.

From the studio root, with the [Shukrana prerequisites](../../README.md#render-shukrana) installed, run

```sh
python tools/shukrana.py input.mp4 motion.mp4 --config templates/shukrana-motion/style.json
```

Use a fresh output path. The renderer centre crops to 1080 × 1920 at 24 fps. It takes audio from the input when available. Add `--music track.wav` to supply your own score. The template contains no footage or music.

Copy [style.json](style.json) and pass your copy to `--config` to customise the edit. Captions use seconds on a 45-second timeline. Motion settings use zero-based frames on the same timeline at 24 fps. Both scale with clip duration.

- Adjust the diagonal opening with `start` and `end`.
- Move zooms and white dissolves with `centres`. The radius sets the frames on either side of each peak. Remove an effect object to disable it.
- Set `panel` to two frames straddling a cut. The wipe uses those two stills in place of the intervening frames. The default spans frames 802–820, around 33.4–34.2 seconds. Set it to `null` to keep live motion throughout.
- Keep the `motion` object to bypass grading. Omitting the config flag selects the original Shukrana template.
