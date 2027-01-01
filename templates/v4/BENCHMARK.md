# Studio 4 verification

Six supplied references contained 3,329 frames. Four raw videos contained 2,258 frames across a travel reel, a devotional montage, a portrait and a turn outdoors. Each reference was paired with every raw video. All 24 projects were planned and reviewed. Each review sampled six evenly spaced frames for a secondary pairing or 16 for a primary pairing, plus title midpoints. The test used two generic words and each reference's local audio track.

## Full-duration renders

One primary pairing per style ran through the complete 30 fps export and decode check. All six matched the planned frame count and passed the audio checks. Drift measures the absolute difference between audio and video stream durations. It cannot measure whether a cut lands on the right beat.

| Style | Raw take | Dimensions | Frames | Seconds | Drift (ms) |
| --- | --- | --- | ---: | ---: | ---: |
| Street Letter | Turn | 180 × 320 | 496 | 16.533 | 0.000 |
| Silver Echo | Travel | 180 × 320 | 622 | 20.733 | 0.000 |
| Street Type | Wishes | 180 × 224 | 715 | 23.833 | 0.022 |
| Amber Burn | Travel | 180 × 320 | 739 | 24.633 | 0.000 |
| Lunar Pair | Wishes | 180 × 320 | 381 | 12.700 | 0.000 |
| Velvet Close | Portrait | 180 × 320 | 376 | 12.533 | 0.000 |

The small preview sizes round to even dimensions for encoding. A separate 1080 × 1920 pulse export passed with 108 frames over 3.6 seconds and zero measured duration drift. The other 18 pairings received sampled review only.

## Review and regression checks

- Review accepted a higher-scoring alternative for all 24 projects. The largest mean fraction of sampled pixels near black or white in any trial fell from 31.1% in the first run to 3.52% after revising the exposure curve and preview pipeline. The diagnostic counts grayscale values below 4 or above 251 on a 0–255 scale. Intentional black or white areas also count.
- Chromium exercised title and font changes, a transition change, seeking, saving, MP4 playback and review using a temporary project copy.
- A separate six-second 4:5 export exercised a user-specified object box and local transcription on a speech sample. Tracking accuracy and singing transcription accuracy were not scored.
- 51 automated tests passed across Studio 4, Studio 3, Amber, Velvet Bloom, carousel, vision, reference and motion tools. The catalog checks passed for 194 existing presets.

These results establish that the workflow runs on the supplied inputs. Visual similarity, creative preference and subject boundaries still need human review. A frame-count check cannot detect a poor shot choice or misplaced lettering.

## Repeat with local media

Follow the [setup guide](README.md) first. Supply six references and four raw takes in the order shown below, using a new output directory. The benchmark writes a local results file, six projects and six previews. Source media and rendered examples are excluded from this repository.

```sh
python tools/benchmark_studio4.py work/my-benchmark \
  --refs street-letter.mp4 silver-echo.mp4 street-type.mp4 amber-burn.mp4 lunar-pair.mp4 velvet-close.mp4 \
  --raw travel.mp4 wishes.mp4 portrait.mp4 turn.mp4
for suite in studio4 studio3 amber velvet_bloom carousel_layout vision creative reference reference_motion
do
  python "tools/test_${suite}.py" || exit 1
done
```

For the optional browser test, install Python Playwright and Chromium and pass a short project with a title cue.

```sh
python tools/test_editor4.py work/short-project.json
```
