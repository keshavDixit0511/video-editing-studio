# Signal Type · Studio 4.0

Turn a vertical presenter take into a kinetic typography reel. The generator prepares a portable HyperFrames folder with an editable motion script, local fonts, a 30 fps video, optional source audio, subject outlines and tracked face crops. The published source includes no speaker footage, customer logos, face tracks or sound.

## Build a new project

From the Studio repository, finish the Studio 4 setup first. Use the npm HyperFrames version in Studio (tested on 0.9.86) and the local vision weights. Record a single clearly visible speaker in 9:16 with generous space above the head. The default timing needs 26.2 seconds of picture. The remaining 6.27 seconds show the brand and handle.

```sh
source ./activate
mkdir -p work
cp templates/v4/signal-type/copy.json work/my-script.json
# Edit work/my-script.json before running this command.
python tools/studio4.py signal speaker.mp4 work/my-signal --copy work/my-script.json --render
```

Use a new destination each time. The command writes a native project with index.html, preview.mp4 and poster.jpg. Default output is 1080 × 1920. Add `--width 360` to test a smaller rendering. Omit `--render` to build only. Use `--mute` for silent graphics review. The explicit `--loop` option repeats shorter footage and sound for tests. The generator crops to fill the portrait canvas. Audio stays at its original speed, with silence added for short tracks and a limiter before AAC encoding.

## Edit a built folder

In a generated project, change words, handle, brand, suffix and colours in `copy.js`. Keep each text array the same length. The words share a design box and stretch to fit. Short replacements usually look best. Modify `motion.js` for individual curves, positions, animation offsets and transitions. Re-render from the folder with a fresh filename.

```sh
hyperframes lint
hyperframes render . -o revision.mp4 --fps 30 --workers 2 --strict
```

For new footage, different timing or other logo files, rebuild from Studio using an edited copy of `copy.json`. A video swap alone would leave the old face crops and masks in place. A generated folder contains identifiable footage and face details. Keep it private.

- Set `logos` to four PNG, WebP or JPEG paths relative to your JSON file, in reading order. Empty strings use the corresponding card names. A transparent white mark works well. Set `mark` to an outro logo or leave it empty for the typographic treatment.
- Set `brand`, `suffix`, `handle`, `words.orbit[1]`, `words.motto` and the script fields independently. `accent`, `highlight` and `ink` set the key colours. Warm highlights on the badge and cards are authored separately.
- Set `frames` to the 13 scene starts and the exclusive end frame, in order. Multiply the desired seconds by 30 and round. Start at zero and keep at least three frames between marks. These timings scale the choreography inside each scene. To align text with another voice, move marks to the speaker's pauses and edit the word offsets in `motion.js`. There is no automatic transcription in this preset.

## Reference map

The supplied portrait reference measured 1080 × 1920 at 30 fps. Its 974 picture frames span 32.467 seconds. The 32.614-second audio stream continues briefly past picture. The preset uses the picture endpoint. The original audio and watermark stay out of the template. The table records observed landmarks and approximate animation timing.

| Frames | Copy group | Reconstructed action |
| --- | --- | --- |
| 0–25 | hook | Punch out, slight camera roll, defocus and stacked white type rushing forward |
| 26–67 | eyes | Three small words, dashed frame, huge gold letters and a sweep along the bottom arc |
| 68–159 | care | Head-following arch, side titles, square-to-star badge, curved baseline and orange trail |
| 160–256 | offer | Stepped small type, opposing headline layers, two inverted strips and curved foreground text |
| 257–285 | fold | Slanted, foreshortened stack followed by a white flash near frame 283 |
| 286–379 | orbit | Tight reframe, curved brand line, depth blur, ribbon and angled type |
| 380–423 | beam | Pan up along an expanding cone of dots with a diagonal caption |
| 424–517 | growth | Rolling title behind hair, vertical reframe and front headline |
| 518–577 | trust | Two eye panels and a mouth panel, sweeping text, curved trails and flash near 575 |
| 578–688 | cards | Four rounded logo cards, animated focus, pointer and flash near 686 |
| 689–785 | cta | Small staggered lines, rising individual letters and a five-line closing stack |
| 786–866 | motto | Dark cut, oversized logo settling into place, light sweep and two-line tagline |
| 867–973 | handle | Dimmed logo and a centred social handle with colour pulse |

## How close is it?

The animation paths and camera moves are reconstructed from the rendered reference. Anton and Inter substitute for unidentified original fonts. The independent badge, dotted beam, strip textures and logo reveal approximate the reference artwork. The reference's custom logos are replaceable slots. The graphic brief calls for brief bright flashes. Preview before publishing.

Studio uses YuNet face detection, MediaPipe subject outlines and crops of the current video frame. Face crops are rectangular estimates. After sustained tracking loss the tiles disappear. Loose hair, a moving camera, a crowded scene or a tight close-up may cause edge artifacts or hide type. On close shots, Studio extends the top edge using sampled colours to give titles more room. A plain wall works best.

## Checks

```sh
python tools/test_signal.py
python tools/test_studio4.py
python tools/test_signal.py work/my-signal
```

The last command checks local dependencies, crop references, subject-track length, 30 fps playback, all 13 scene midpoints, decoded frame count and audio duration. Run it on an exported folder. Visual agreement with a new speaker still requires review.

The development preview used a looped, muted 5.6-second portrait take at 360 × 640. A separate 150-frame test exercised alternate timing, audio, blue lettering and substituted card and outro images. The brief test is intentionally compressed. Fonts ship with their Open Font Licenses. Anton comes from [Google Fonts](https://github.com/google/fonts/tree/main/ofl/anton). Inter comes from Studio's bundled HyperFrames assets. Each build copies the installed GSAP runtime with its license notice.
