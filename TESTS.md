# Video skill tests

All 20 installed skill definitions matched their source copies. Their metadata parsed and the bundled Python scripts passed syntax checks. Tests used generated patterns and a six-second excerpt of the public speech sample bundled with whisper.cpp. No user footage, account connections, posts or paid calls were involved.


| Skill | Check and result |
|---|---|
| ffmpeg-skill | Whisper Small produced an SRT with three timed cues. |
| short-editing | Whisper.cpp returned nine words. Prepared 105 frames, rendered two stills and a 3.53-second rough cut. The updated engine verified 16 original instrumentals, including eight alternatives to unavailable commercial songs. All 337 legacy glyph paths were restored. The launch template rendered 180 frames at 1080 × 1920 and 30 fps with AAC audio at −14 LUFS. |
| clips | Initialized a local source and exported a three-second clip. |
| youtube-editing | Initialized the two-track project using the same sample for both tracks and extracted a screen frame. Real camera sync was not measured. |
| talking-head-short-video | Passed the bundled installation verifier and exported a six-second 1080 × 1920 video using supplied captions. Use the configured project at the original Cloud workspace/talking. |
| chatgpt-short-video-editor | Converted Whisper word timings to four caption cards, passed the caption checker and built an HTML overlay. The corrected generator passed lint with zero findings. |
| chatgpt-video-editing-setup | Ran the environment checker. All six core HyperFrames skills match v0.9.86. Figma, Remotion conversion and slideshow workflows are optional. ElevenLabs MCP and a key remain unconfigured. |
| video-editing | Built the Remotion bundle and ran the Python tests. See the suite result below. |
| vox | Tested headless Chromium frame capture and produced an RGBA cutout with rembg. No complete animation rendered. |
| broll | Created a six-frame contact sheet. Automated tagging was not run. |
| steal | Generated a spectrogram and contact sheet for local style analysis. No third-party video used. |
| short-translate | Tested the rough-cut input stage. Dubbing requires ElevenLabs. |
| publish | Encoded and probed a vertical H.264/AAC file. No upload. |
| insta-audit | Verified Treg runs and checked score, hold and engagement arithmetic with synthetic data. No live analytics. |
| outliers | Verified a synthetic 800-view item scored 4× against a 200-view median. No live retrieval. |
| editing | Checked four example routes in its instructions against installed target names. |
| studio-script | Created a local sample script using the weekly format. |
| studio-setup | Checked Node, FFmpeg, browser, speech, icons, yt-dlp, Deno and Treg. Soundtrack checks passed. Account login excluded. |
| codex-images | Verified CLI availability and command help only. No live image request. |
| pourquoi-acheter-editing-ia-pro | Checked the informational skill and its free-versus-paid section. It has no executable editor. |

The workspace FFmpeg wrapper adapts the legacy filter-script flag, uses CPU encoding when the Intel device is absent, and uses system FFmpeg 7 for the frame-grid parser's showinfo format. Run `source ./activate` before `hyperframes render` to use the configured writable cache and dedicated headless browser. The activation script points Chromium and the local models at their tested paths.

## Suite result

The editing suite passed all 1,437 tests in the original Cloud environment.

## Caption smoke test

I initialized the animation timeline in the generated test HTML and used local copies of GSAP and the font. I captured 36 transparent frames in Chromium, confirmed that the alpha channel alternated between visible captions and blank gaps, and composited the overlay with the editor. FFprobe confirmed six seconds of H.264 video at 1080 × 1920 with AAC audio. The sample tests the rendering pipeline with synthetic imagery. It does not assess caption accuracy or editorial quality.

## HyperFrames retest

The stall reproduced with system Chromium 156. The native CLI succeeded with the dedicated Chromium 158 headless shell at 6 and 30 fps. The six-second transparent WebM contains all 180 expected frames at 1080 × 1920. Decoded alpha transitions matched the caption schedule within one frame. The composited H.264 MP4 retained the source rate of 25 fps and six seconds of AAC audio. Both streams decoded without errors. The updated caption track passed strict rendering. All 180 decoded frames including alpha matched the earlier render exactly.


## Motion integration checks

The expanded inventory contains 37 top-level skills after setup. MotionSites loaded two local stills in the scroll fallback and checked the stage interpolation helper at desktop and mobile widths. The screenshot report showed no failed requests, overflow, broken images or console errors. OpenMotion measured frames at 0.5, 2 and 4 seconds of the launch demo. These checks exclude hosted generation, OAuth, WebCodecs streaming and full 3D rendering.

## Reference vision benchmark

Ran analyze with vision enabled on the 30-second Ilahi Trail edit, extracted the JSON without manual corrections, and applied it to clean footage. Ground truth comes from the original shot list and title render settings. No project metadata was supplied to the analyzer.

| Check | Observed result |
|---|---|
| Scene boundaries | 11 of 11 found within one frame of the original cut or dissolve center |
| Transition type | 7 dissolves and 4 cuts correctly distinguished. Blend lengths are estimates. |
| Title presence | 10 captioned shots detected and 2 clear shots left clear |
| Main font | 9 of 10 captioned shots. The final kicker won over the headline. |
| Main entrance | 8 of 10 by direction or reveal type. Two horizontal entrances were labeled rises. |
| Subject overlap | All 3 shots that used person masking were flagged. No other shots flagged. |

These counts describe one reel made with bundled fonts. Two consecutive titles in the continuous pan count as one shot. The detector samples the dominant line and does not recover both. The overlap comparison measures shot flags, not per-pixel mask accuracy.

Run the portable checks from the activated repository root with `python tools/test_reference.py` and `python tools/test_vision.py`. The tests generate synthetic images and clips locally. The private reel, OCR report, model and renders are excluded.

## Studio 2.0

Tested the 194 presets at six time positions each on both synthetic scenery and two excerpts of the 30-second Ilahi Trail reel (portrait and ridge). Checked frame dimensions, byte format, visible changes and distinct output sequences, plus transition endpoints and monotonic ramp endpoints. The preview generator separately rendered all presets to a 40-second 1200 × 810 silent catalog at 8 fps.

The selector chose Adventure and estimated 132 BPM. Rendered the 900-frame reel at 540 × 960 with overlays disabled to preserve existing captions, and verified decoding and the flash scan. Rendered the example timeline on the clean reel at 180 × 320. These are integration checks, not 194 full-length exports.

Used Animation Principles to probe the source, Motion Art Direction to inspect a three-frame contact sheet, and the Lower Thirds renderer to check transparency, bounds and timing on its standalone example. The reference, vision and typography regression suites passed. Private media and test output stay outside version control.
