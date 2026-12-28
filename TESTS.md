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
