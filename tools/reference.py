"""Local reference video analysis, editable templates and 9:16 rendering."""

import argparse
import json
import shutil
import subprocess as sp
import sys
from pathlib import Path

import cv2 as cv
import numpy as np
import vision
from scipy.signal import correlate, find_peaks

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates/type"))
from render import STYLES, frame

cv.setNumThreads(2)
FPS = 30


def beats(path):
    audio = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(audio, "f")
    if len(x) < 16000:
        return {}
    windows = np.lib.stride_tricks.sliding_window_view(x, 512)[::80]
    spectrum = np.log1p(abs(np.fft.rfft(windows * np.hanning(512))))
    flux = np.maximum(0, np.diff(spectrum, axis=0)).sum(1)
    flux -= flux.mean()
    ac = correlate(flux, flux)[len(flux) - 1 :]
    if ac[0] < 1e-6 or max(ac[35:86]) < 0.08 * ac[0]:
        return {}
    bpm = max(
        range(70, 171),
        key=lambda b: sum(
            ac[round(6000 * i / b)] / i**0.5
            for i in range(1, min(6, len(ac) // 86 + 1))
        ),
    )
    period = 6000 / bpm
    phase = max(
        range(round(period)),
        key=lambda i: flux[
            np.arange(i, len(flux) - 1, period).round().astype(int)
        ].sum(),
    )
    return dict(
        bpm=bpm,
        seconds=np.round(np.arange(phase + 2, len(flux), period) / 100, 3).tolist(),
    )


def scan(path):
    proc = sp.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-an",
            "-vf",
            "fps=30,scale=144:256",
            "-pix_fmt",
            "bgr24",
            "-f",
            "rawvideo",
            "-",
        ],
        stdout=sp.PIPE,
    )
    frames, diff = [], []
    while data := proc.stdout.read(144 * 256 * 3):
        if len(frames) >= 5400:
            proc.stdout.close()
            proc.kill()
            proc.wait()
            raise ValueError("Trim inputs to 180 seconds or shorter")
        f = np.frombuffer(data, np.uint8).reshape(256, 144, 3)
        diff.append(cv.absdiff(f, frames[-1]).mean() if frames else 0)
        frames.append(f)
    proc.stdout.close()
    if proc.wait() or not frames:
        raise ValueError("No decodable video")
    return frames, diff


def scores(frames):
    hist = np.array(
        [
            cv.calcHist([f], [0, 1, 2], None, [8] * 3, [0, 256] * 3).ravel()
            for f in frames
        ]
    )
    hist /= hist.sum(axis=1, keepdims=True)
    delta = 0.5 * abs(hist[10:] - hist[:-10]).sum(axis=1)
    return np.convolve(np.pad(delta, 5), np.ones(5) / 5, "same")


def boundaries(frames, diff):
    cuts = [(0, 0)]
    for i in find_peaks(scores(frames), height=0.34, distance=16)[0]:
        if i < 12 or len(frames) - i < 12:
            continue
        j = int(i - 5 + np.argmax(diff[i - 5 : i + 6]))
        hard = diff[j] > max(15, 2.4 * np.median(diff[i - 8 : i + 9]))
        cuts.append((j if hard else int(i), 0 if hard else 6))
    return cuts


def analyze(path, advanced=False):
    frames, diff = scan(path)
    cuts = boundaries(frames, diff)
    audio = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "csv",
            str(path),
        ]
    )
    result = dict(
        version=1,
        fps=FPS,
        frames=len(frames),
        rhythm=beats(path) if audio.strip() else {},
        shots=[],
    )
    for (a, fade), (b, _) in zip(cuts, cuts[1:] + [(len(frames), 0)]):
        sample = np.array([frames[int(a + (b - a) * t)] for t in (0.34, 0.49, 0.64)])
        gray = [cv.cvtColor(f, cv.COLOR_BGR2GRAY) for f in sample]
        # Stationary, high-contrast strokes are a hint for baked-in titles.
        edges = np.mean([cv.Canny(g, 75, 155) > 0 for g in gray], axis=0)
        rows = np.convolve((edges[:, 15:-15] > 0.95).mean(1), np.ones(28) / 28, "same")
        y = int(np.argmax(rows[40:215]) + 40)
        band = sample[:, y - 14 : y + 14, 16:-16].reshape(-1, 3).astype(float)
        sat = band.max(1) - band.min(1)
        rgb = np.median(band[sat >= np.percentile(sat, 95)], axis=0)[::-1]
        motion = float(np.median(diff[a + 1 : b])) if b > a + 1 else 0
        result["shots"].append(
            dict(
                start=a,
                end=b,
                dissolve=fade,
                change=round(motion, 2),
                mean_bgr=sample.mean((0, 1, 2)).round(2).tolist(),
                title_y=round(y / 256, 3),
                edge_density=round(float(rows[y]), 3),
                brightness=int(band.mean()),
                accent="#%02x%02x%02x" % tuple(rgb.astype(int)),
            )
        )
    # Strong offbeats can outrank kicks. Use multiple cuts as independent evidence.
    rhythm = result["rhythm"]
    if rhythm and len(cuts) >= 5:
        period = 60 / rhythm["bpm"]
        phase = rhythm["seconds"][0] % period
        starts = np.array([a / FPS for a, _ in cuts[1:]])

        def error(offset):
            return np.median(abs((starts - offset + period / 2) % period - period / 2))

        other = (phase + period / 2) % period
        if error(other) + period * 0.12 < error(phase):
            rhythm["seconds"] = (
                np.arange(other, len(frames) / FPS, period).round(3).tolist()
            )
            rhythm["phase_adjusted"] = True
    if advanced:
        vision.inspect_video(path, frames, result["shots"])
    return result


def extract(report, snap=False):
    if report["version"] != 1 or report["fps"] != FPS:
        raise ValueError("Unsupported analysis")
    slots = []
    for i, s in enumerate(report["shots"]):
        style = (
            "race"
            if s["change"] > 7
            else "film"
            if s["brightness"] < 100
            else "editorial"
        )
        fg = "#fff8e2" if s["brightness"] < 145 else "#092439"
        slots.append(
            dict(
                start=s["start"],
                end=s["end"],
                dissolve=s["dissolve"],
                mean_bgr=s["mean_bgr"],
                zoom=1.03 if s["change"] > 7 else 1,
                titles=[
                    dict(
                        style=style,
                        text=f"Scene {i + 1:02}",
                        kicker="",
                        y=s["title_y"],
                        colors=[fg, s["accent"], "#171725"],
                        enabled=s["edge_density"] > 0.045,
                    )
                ],
            )
        )
        if "typography" in s:
            hit = s["typography"]
            if hit is None:
                slots[-1]["titles"] = []
                continue
            title = slots[-1]["titles"][0]
            title.update(
                enabled=True,
                font=hit["font"],
                y=max(0.125, min(0.875, hit["y"])),
                animation=hit["animation"],
                behind_body=hit["behind_body"],
            )
            title["style"] = {
                "slide-right": "race",
                "slide-left": "locator",
                "wipe": "editorial",
                "rise": "neon",
            }.get(hit["animation"], "film")
            if hit.get("small"):
                title["small"] = hit["small"]
    if snap and report["rhythm"]:
        grid = np.rint(np.array(report["rhythm"]["seconds"]) * FPS).astype(int)
        for left, right in zip(slots, slots[1:]):
            n = left["end"]
            nearest = int(min(grid, key=lambda p: abs(p - n), default=n))
            if (
                abs(nearest - n) <= 4
                and left["start"] + 8 <= nearest <= right["end"] - 8
            ):
                left["end"] = right["start"] = nearest
    return dict(version=1, fps=FPS, grade=0.25, rhythm=report["rhythm"], slots=slots)


def save(path, obj):
    with open(path, "x") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def apply(template, clips, output, width, music, no_titles):
    slots = template["slots"]
    if template["version"] != 1 or template["fps"] != FPS or not slots:
        raise ValueError("Expected a version 1 timeline at 30 fps")
    end = 0
    for slot in slots:
        if (
            slot["start"] != end
            or not isinstance(slot["end"], int)
            or slot["end"] <= end
        ):
            raise ValueError(
                "Slots must be contiguous positive frame ranges starting at zero"
            )
        end = slot["end"]
        if (
            not 1 <= slot["zoom"] <= 2
            or not 0 <= slot["dissolve"] <= end - slot["start"]
        ):
            raise ValueError("Invalid zoom or dissolve")
        last = 0
        for cue in slot["titles"]:
            start, stop = cue.get("in", 0), cue.get("out", 1)
            if not last <= start < stop <= 1:
                raise ValueError(
                    "Title intervals must be ordered fractions of the shot"
                )
            last = stop
            if not cue["enabled"] or no_titles:
                continue
            if not 0.125 <= cue["y"] <= 0.875 or cue["style"] not in STYLES:
                raise ValueError("Invalid title")
            scale = cue.get("scale", 1)
            if (
                not 0.2 <= scale <= 1
                or not scale / 2 <= cue.get("x", 0.5) <= 1 - scale / 2
            ):
                raise ValueError("Keep the title within the frame")
            for key in ("font", "small"):
                if key in cue and Path(cue[key]).name != cue[key]:
                    raise ValueError("Use a font basename")
            if cue.get("behind_body"):
                vision.segmenter()
            vision.animate(frame, cue, 0.5)
    if not 0 <= template["grade"] <= 1:
        raise ValueError("Grade strength must be between zero and one")
    if len(clips) not in (1, len(slots)):
        raise ValueError("Supply one video or one clip per slot")
    if Path(output).exists():
        raise FileExistsError(output)
    height = width * 16 // 9
    source = []
    for clip in clips:
        frames, diff = scan(clip)
        marks = [0]
        if len(clips) == 1:
            marks = [a for a, _ in boundaries(frames, diff)]
            if len(marks) != len(slots):
                marks = [round(i * len(frames) / len(slots)) for i in range(len(slots))]
        for a, b in zip(marks, marks[1:] + [len(frames)]):
            if b <= a:
                raise ValueError("Source too short")
            source.append((clip, a, b, frames[(a + b) // 2].mean((0, 1))))
        del frames
    audio = music or (clips[0] if len(clips) == 1 else None)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{width}x{height}",
        "-r",
        "30",
        "-i",
        "-",
    ]
    if audio:
        cmd += [
            "-i",
            audio,
            "-map",
            "0:v",
            "-map",
            "1:a:0?",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            "-af",
            f"apad,atrim=duration={end / FPS}",
        ]
    cmd += [
        "-t",
        str(end / FPS),
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        output,
    ]
    prev = None
    with sp.Popen(cmd, stdin=sp.PIPE) as encoder:
        for slot, (clip, a, b, mean) in zip(slots, source):
            count = slot["end"] - slot["start"]
            shift = (
                np.clip(np.array(slot["mean_bgr"]) - mean, -40, 40) * template["grade"]
            )
            filt = (
                f"fps=30,trim=end_frame={b - a},setpts=PTS*{count}/{b - a},"
                f"fps=30,scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},tpad=stop_mode=clone:stop={count}"
            )
            with sp.Popen(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    str(a / FPS),
                    "-i",
                    clip,
                    "-vf",
                    filt,
                    "-frames:v",
                    str(count),
                    "-an",
                    "-pix_fmt",
                    "bgr24",
                    "-f",
                    "rawvideo",
                    "-",
                ],
                stdout=sp.PIPE,
            ) as dec:
                for i in range(count):
                    data = dec.stdout.read(width * height * 3)
                    if len(data) != width * height * 3:
                        raise ValueError(f"Short read in {clip} at source frame {a}")
                    img = np.frombuffer(data, np.uint8).reshape(height, width, 3)
                    img = cv.add(img, tuple(shift.tolist()))
                    t = i / count
                    z = 1 + (slot["zoom"] - 1) * t
                    if z > 1:
                        dx, dy = (
                            int(width * (1 - 1 / z) / 2),
                            int(height * (1 - 1 / z) / 2),
                        )
                        img = cv.resize(
                            img[dy : height - dy, dx : width - dx], (width, height)
                        )
                    if prev is not None and i < slot["dissolve"]:
                        w = (i + 1) / (slot["dissolve"] + 1)
                        img = cv.addWeighted(prev, 1 - w, img, w, 0)
                    if i == count - 1:
                        prev = img.copy()
                    for cue in slot["titles"]:
                        lo, hi = cue.get("in", 0), cue.get("out", 1)
                        if no_titles or not cue["enabled"] or not lo <= t < hi:
                            continue
                        art = vision.animate(frame, cue, (t - lo) / (hi - lo))
                        scale = cue.get("scale", 1)
                        w, h = round(width * scale), round(height * scale / 4)
                        art = cv.resize(art, (w, h), interpolation=cv.INTER_AREA)
                        x = min(
                            width - w, max(0, round(cue.get("x", 0.5) * width - w / 2))
                        )
                        y = min(height - h, max(0, round(cue["y"] * height - h / 2)))
                        roi = img[y : y + h, x : x + w]
                        alpha = art[:, :, 3:].astype("float32") / 255
                        if cue.get("behind_body"):
                            alpha *= 1 - vision.person(img)[y : y + h, x : x + w, None]
                        roi[:] = art[:, :, 2::-1] * alpha + roi * (1 - alpha)
                    encoder.stdin.write(img.tobytes())
            if dec.returncode:
                raise RuntimeError("Input decoding failed")
    if encoder.returncode:
        raise RuntimeError("Encoding failed")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("analyze", "extract", "apply"):
        parser = commands.add_parser(name)
        parser.add_argument("input")
        parser.add_argument("output")
        if name == "analyze":
            parser.add_argument(
                "--vision",
                action=argparse.BooleanOptionalAction,
                default=vision.MODEL.exists() and shutil.which("tesseract") is not None,
            )
        if name == "extract":
            parser.add_argument("--snap", action="store_true")
    parser.add_argument("clips", nargs="+")
    parser.add_argument(
        "--width", type=int, choices=[360, 540, 720, 1080], default=1080
    )
    parser.add_argument("--music")
    parser.add_argument("--no-titles", action="store_true")
    args = cli.parse_args()
    if args.action == "analyze":
        save(args.output, analyze(args.input, args.vision))
    elif args.action == "extract":
        save(args.output, extract(json.loads(Path(args.input).read_text()), args.snap))
    else:
        apply(
            json.loads(Path(args.input).read_text()),
            args.clips,
            args.output,
            args.width,
            args.music,
            args.no_titles,
        )


if __name__ == "__main__":
    main()
