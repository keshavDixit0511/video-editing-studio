# Studio 3 verification

Seven local MP4 inputs, in original upload order. The last input was the finished Shukrana Motion Edition. Each reference was scanned and replayed at proxy resolution with its own audio. Each measured style was also applied to a separate, silent 180 × 320 proxy of the original ungraded Wishes footage with two replacement title cues. No private media is included.

|Input|Source frames|Event candidates|Title samples after screening|Replay channel error|Transfer frames at 24 fps|
|---|---:|---:|---:|---:|---:|
|Street Letter|496|15|9|0.0132|397|
|Silver Echo|622|1|6|0.0083|498|
|Street Type|715|21|7|0.0137|572|
|Amber Burn|739|27|4|0.0078|591|
|Lunar Pair|381|51|0|0.0070|305|
|Velvet Close|376|14|2|0.0107|301|
|Shukrana Motion|1080|11|23|0.0175|1080|

The first six inputs were decoded at 30 fps and Shukrana at 24. Event candidates include changes near platform end cards. Counts are estimates. The 50 previously recorded Lunar Pair switch frames were all present, plus a candidate at frame 257. This comparison shares the same footage with the earlier measurements and is not an independent accuracy benchmark. Street Type yielded seven red lettering layout candidates without reliable transcription. Amber Burn illustrated how light streaks can be mistaken for text. Screening for repeated letter edges reduced its candidate count from 12 to four.

All seven replay files and seven transfer files decoded with the planned frame counts. Replay audio duration differed by less than one millisecond from video duration. Replay error is mean absolute channel difference divided by 255, after resizing and encoding. The source already contains the edit. This measures round-trip distortion only. No numerical style fidelity score was established. The transfers were rerendered after checking framing and adding the title readability guard.

## Additional checks

- 12 Studio 3 regression tests, 10 earlier reference, motion and vision tests, and 194 catalog entries passed.
- A four-second mixed-reference edit passed with 96 frames, separate score and effect tracks, alpha titles and editing handoff. The OTIO and XML adapters read back a two-shot synthetic fixture.
- Seven variant renders, a depth-assisted foreground export and a parallax and overlay composite ran on a half-second excerpt. Full HD and vertical 4K encoding were tested on 12 upscaled frames each. Full-length tests used proxies.
- Tested CPU execution and software encoding. No NVIDIA device was available. GPU speed and professional editor import fidelity have not been verified.

## Repeat locally

Run in a clean studio environment with the models installed and default preferences. Use an unused output directory. The integration script accepts seven paths or stored scan JSON files in the order above. Supply the same silent raw proxy to reproduce the transfer dimensions. Validate all asset rights before sharing results.

```sh
python tools/test_studio3.py -v
python tools/test_reference.py
python tools/test_reference_motion.py
python tools/test_vision.py
python tools/test_creative.py shukrana.mp4
python tools/benchmark_studio3.py work/validation raw-proxy.mp4 1.mp4 2.mp4 3.mp4 4.mp4 5.mp4 6.mp4 shukrana.mp4
```
