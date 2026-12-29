# Upstream revisions

- [maxazure/video-editing-skill](https://github.com/maxazure/video-editing-skill/tree/2a5fc0a7036088b1d40b47e19f70de9ff8804dd5)
- [Melvynx/video-agent-skills](https://github.com/Melvynx/video-agent-skills/tree/537c354e2429210a93b0dba8128624556362465a)
- [Jaycheng1103/chatgpt-video-editing-skills](https://github.com/Jaycheng1103/chatgpt-video-editing-skills/tree/ca2c5260ad1eea70f1ce4a64a204a4f660bb4fb2)
- [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill/tree/460e629b2ea5d05c994832a38bfd47029c813697)
- [vizance/codex-talking-head-video-editor](https://github.com/vizance/codex-talking-head-video-editor/tree/02b52d2db5ab7235d4460b0e5844bcf397e75328)
- [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes/tree/574b5e3d3bbf526809d268a6728f9c5ce52e18bb)
- [browser-use/video-use](https://github.com/browser-use/video-use/tree/43cfc566833548093455c9d4a46bd69913b7e552)

The upstream video-editing README declares MIT. The talking-head guide is fetched at setup because the repository has no explicit license. The other projects retain their license notices in licenses/. Noto emoji come from Google Fonts under Apache 2.0. The generated PNGs are rasterizations of the supplied SVGs. Fonts and example assets retain their respective upstream terms.

Local changes include inline caption cues and timeline initialization, restored icon aliases, generated instrumental tracks, a launch template, test exports and Linux tooling.

- [MotionSites Web Builder](https://github.com/Motionsites-AI/claude-skill/tree/325d8ba22464cd21de405968d17f7bf1e4ab22ac) • See licenses/motionsites.txt. Quoted the Walk-In description for valid YAML and added installed Chromium discovery in shoot.py. The restricted examples and media are excluded.
- [OpenMotion](https://github.com/nexu-io/openmotion/tree/9f0202d79525284e1bcec3d5465b6d14eefe70b1) • Apache 2.0. Six selected skill folders.

## Studio 2.0

Animation Principles, Motion Art Direction and Lower Thirds are vendored from [iart-ai/motion-skills](https://github.com/iart-ai/motion-skills/tree/eaa73411fc299ef205c89ada88f0d74f018378d1/skills). MIT license included in each directory. The lower-third example uses the studio's Inter font and configured Chromium. These skills provide guidance and verification tools. The Python preset engine runs independently.

Person-aware effects use the [PP-HumanSeg model from OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/human_segmentation_pphumanseg). The installer verifies the model checksum and stores it under ignored .runtime/.
