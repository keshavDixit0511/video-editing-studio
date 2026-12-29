"""Studio 2.0 command-line renderer for short videos."""

import argparse
import json
import subprocess as sp
from pathlib import Path

import numpy as np
from creative import CAT, paint, ramp, recipe, ref, transition


def analyze(video):
    frames, diff = ref.scan(video)
    cuts = [i for i, _ in ref.boundaries(frames, diff)] + [len(frames)]
    sample = np.mean(frames[::15], axis=(0, 1, 2))
    has_audio = sp.check_output(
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
            video,
        ]
    )
    rhythm = ref.beats(video) if has_audio else {}
    bpm = rhythm.get("bpm", 0)
    if sample.mean() < 65:
        style = "dark"
    elif np.median(diff) > 12:
        style = "sports"
    elif bpm >= 125 and sample[1] > sample[2]:
        style = "adventure"
    elif bpm >= 125:
        style = "music-video"
    elif len(cuts) > len(frames) / 32:
        style = "viral"
    elif sample[2] > sample[0] + 18:
        style = "romance"
    else:
        style = "cinematic-travel"
    return dict(
        style=style,
        bpm=bpm,
        cuts=cuts,
        beats=rhythm.get("seconds", []),
        brightness=round(float(sample.mean()), 2),
        motion=round(float(np.median(diff)), 2),
    )


def energy(path):
    raw = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-ar",
            "12000",
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ],
        stderr=sp.DEVNULL,
    )
    samples = np.frombuffer(raw, "f")
    levels = np.sqrt(
        np.mean(
            np.pad(samples, (0, 400 - len(samples) % 400)).reshape(-1, 400) ** 2, axis=1
        )
    )
    return np.minimum(1, levels / max(0.0001, np.percentile(levels, 96)))


def sync(cuts, beats):
    # Limit retiming so the cut never jumps into a different shot.
    aligned = cuts.copy()
    for i in range(1, len(cuts) - 1):
        source = cuts[i]
        near = min(
            (round(b * 30) for b in beats),
            key=lambda x: abs(source - x),
            default=source,
        )
        if abs(near - source) <= 5 and aligned[i - 1] + 8 <= near <= cuts[i + 1] - 8:
            aligned[i] = near
    return aligned


def render(video, out, name, config, width):
    if Path(out).exists():
        raise FileExistsError(out)
    info = analyze(video)
    if name == "auto":
        name = "edit/" + info["style"]
    plan = recipe(*name.split("/"))
    plan.update(config.get("overrides", {}))
    cuts = config.get("cuts", info["cuts"])
    if (
        len(cuts) < 2
        or cuts[0] != 0
        or cuts[-1] != info["cuts"][-1]
        or any(not isinstance(i, int) for i in cuts)
        or any(a >= b for a, b in zip(cuts, cuts[1:]))
    ):
        raise ValueError(
            "Supply increasing 30fps frame boundaries including zero and frame count"
        )
    timing = sync(cuts, info["beats"]) if config.get("snap", False) else cuts
    opts = config.get("shots", [])
    if len(opts) > len(cuts) - 1:
        raise ValueError("Too many shot settings")
    levels = []
    if "equalizer" in json.dumps([plan, opts]):
        try:
            levels = energy(video)
        except sp.CalledProcessError:
            raise ValueError("Equalizer requires audio")
    h = width * 16 // 9
    print("Rendering", name, "shots", len(cuts) - 1, flush=True)
    read = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        video,
        "-an",
        "-vf",
        f"fps=30,scale={width}:{h}:force_original_aspect_ratio=increase,crop={width}:{h}",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    hd = config.get("export") == "hd-copy"
    write = [
        "ffmpeg",
        "-n",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-s",
        f"{width}x{h}",
        "-pix_fmt",
        "bgr24",
        "-r",
        "30",
        "-i",
        "-",
        "-i",
        video,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0?",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-crf",
        "19" if hd else "16",
        *(["-maxrate", "19M", "-bufsize", "26M"] if hd else []),
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        *(["copy"] if hd else ["aac", "-b:a", "224k"]),
        "-t",
        str(cuts[-1] / 30),
        "-movflags",
        "+faststart",
        out,
    ]
    pos = -1
    previous = None
    with sp.Popen(read, stdout=sp.PIPE) as src, sp.Popen(write, stdin=sp.PIPE) as dest:
        for j, (a, b) in enumerate(zip(cuts, cuts[1:])):
            cfg = {**config, **(opts[j] if j < len(opts) else {})}
            chosen = {**plan, **cfg.get("overrides", {})}
            n = timing[j + 1] - timing[j]
            if name.startswith("edit/"):
                # Avoid superimposing two independent text designs.
                if (j % 2 and not opts and not cfg.get("title")) or (
                    opts and not cfg.get("title")
                ):
                    chosen.pop("type", None)
                else:
                    chosen.pop("graphic", None)
            if cfg.get("clean"):
                chosen.pop("graphic", None)
                chosen.pop("type", None)
            key = chosen.get("transition")
            length = min(n // 2, int(CAT["transition"][key][0])) if key else 0
            for i in range(n):
                t = i / max(n - 1, 1)
                want = a + round((b - a - 1) * ramp(chosen.get("ramp"), t))
                while pos < want:
                    data = src.stdout.read(width * h * 3)
                    if len(data) != width * h * 3:
                        raise ValueError("Short input")
                    pos += 1
                img = np.frombuffer(data, np.uint8).reshape(h, width, 3)
                if i == 0:
                    cfg["still"] = img
                if len(levels):
                    cfg["energy"] = levels[min(timing[j] + i, len(levels) - 1)]
                if chosen.get("type") and not cfg.get("title"):
                    cfg["title"] = dict(text=cfg.get("label", "ON THE ROAD"), kicker="")
                image = paint(img, t, chosen, cfg)
                if previous is not None and i < length:
                    image = transition(previous, image, key, (i + 1) / (length + 1))
                dest.stdin.write(image.tobytes())
            previous = image
    if src.returncode or dest.returncode:
        raise RuntimeError("FFmpeg failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("list")
    sub.add_parser("suggest").add_argument("video")
    cmd = sub.add_parser("render")
    cmd.add_argument("video")
    cmd.add_argument("output")
    cmd.add_argument("--preset", default="auto")
    cmd.add_argument("--config", type=Path)
    cmd.add_argument(
        "--width", type=int, choices=[180, 360, 540, 720, 1080], default=1080
    )
    args = parser.parse_args()
    if args.mode == "list":
        for cat, rows in CAT.items():
            print(cat, len(rows), " ".join(rows))
    elif args.mode == "suggest":
        print(json.dumps(analyze(args.video), indent=2))
    else:
        render(
            args.video,
            args.output,
            args.preset,
            json.loads(args.config.read_text()) if args.config else {},
            args.width,
        )
