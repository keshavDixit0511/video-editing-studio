"""Rank and render the six saved reference edits."""

import argparse, json, subprocess as sp
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vision
import reference_motion as motion

cv.setNumThreads(2)
root = Path(__file__).resolve().parents[1] / "templates/six"


def profile(path, limit=None):
    v = cv.VideoCapture(str(path))
    rate = v.get(5)
    if not rate:
        raise ValueError(path)
    duration = min(limit or 1e6, v.get(7) / rate)
    samples = []
    for t in np.linspace(0.04, 0.94, 12):
        v.set(0, t * duration * 1000)
        ok, b = v.read()
        if not ok:
            continue
        h, w = b.shape[:2]
        b = cv.resize(b, (144, 144))
        mask = vision.person(b) > 0.55
        samples.append(
            [
                w / h,
                b.mean() / 255,
                mask.mean(),
                mask[28:105, 40:104].mean(),
                cv.cvtColor(b, cv.COLOR_BGR2HSV)[:, :, 1].mean() / 255,
            ]
        )
    v.release()
    if not samples:
        raise ValueError(path)
    return np.round(np.mean(samples, axis=0), 3).tolist()


def rank(paths):
    x = np.mean([profile(p) for p in paths], axis=0)
    scores = {}
    for file in root.glob("*.json"):
        a = json.loads(file.read_text())
        dist = np.abs(x - a["features"]) @ [0.65, 1, 1.3, 0.4, 0.35]
        if a["id"] == 5 and len(paths) < 2:
            dist += 1.5
        scores[file.stem] = round(float(dist), 3)
    return sorted(scores.items(), key=lambda p: p[1])


def render(a, paths, out, width, words):
    neutral = "effects" in a
    if neutral:
        effects = {e["kind"]: e for e in a["effects"]}
        if "overlay" in effects and len(paths) < 2:
            raise ValueError("Supply a portrait and a flower overlay on black")
        title = effects.get("masked-title", effects.get("word-rise", {}))
    n = a["id"]
    if n == 5 and len(paths) < 2:
        raise ValueError("Supply a detail and a portrait")
    h = round(width / a["ratio"] / 2) * 2
    size = (width, h)
    clips = [cv.VideoCapture(p) for p in paths]
    if any(not c.get(5) for c in clips):
        raise ValueError("Invalid clip")
    total = a["frames"]

    def get(j, t, z):
        v = clips[j % len(clips)]
        if neutral and len(paths) == 1 and a["cuts"]:
            # Distribute spare footage between jump cuts without retiming shots.
            spare = max(0, int(v.get(7) * 30 / v.get(5)) - total)
            t += j * spare // len(a["cuts"])
        pos = min(int(t * v.get(5) / 30), int(v.get(7)) - 1)
        if int(v.get(1)) != pos:
            v.set(1, pos)
        ok, b = v.read()
        if not ok:
            raise ValueError("Cannot decode clip")
        y, x = b.shape[:2]
        k = min(y / h, x / width) / z
        u, r = round(k * width / 2), round(k * h / 2)
        return cv.resize(b[y // 2 - r : y // 2 + r, x // 2 - u : x // 2 + u], size)

    enc = sp.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-n",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{width}x{h}",
            "-r",
            "30",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            out,
        ],
        stdin=sp.PIPE,
    )
    y, x = np.mgrid[:h, :width].astype("float32")
    x /= width
    y /= h
    shade = np.clip(1 - 0.55 * ((x - 0.5) ** 2 + (y - 0.5) ** 2), 0, 1)[:, :, None]
    for i in range(total):
        if neutral:
            b = motion.compose(a, i, get, len(paths) > 1, x, y)
        else:
            j = sum(i >= c for c in a["cuts"])
            start = ([0] + a["cuts"])[j]
            stop = (a["cuts"] + [total])[j]
            z = 1 + a["push"] * (i - start) / (stop - start)
            if n == 5:
                mix = 0.5 - 0.5 * np.cos(np.pi * i / 30)
                b = cv.addWeighted(get(0, i, z), 1 - mix, get(1, i, z), mix, 0)
            else:
                b = get(j, i - start if len(paths) > 1 else i, z)
            if n == 2:
                b = cv.cvtColor(cv.cvtColor(b, cv.COLOR_BGR2GRAY), cv.COLOR_GRAY2BGR)
            img = (
                b.astype("float32") * np.array(a["rgb"][::-1], dtype="float32") * shade
            )
            if n == 4:
                q = i / 30
                glow = np.exp(-(((x - (q * 0.6 % 1.5 - 0.25) + y * 0.17) / 0.24) ** 2))
                img = img * (0.14 if i < 188 else 1) + glow[:, :, None] * np.float32(
                    [38, 64, 235]
                ) * (1 if i < 188 else 0.21)
            b = np.clip(img, 0, 255).astype("uint8")
        k = sum(i >= c for c in a["cues"])
        if words and k < len(words) and words[k]:
            msg = words[k]
            fontfile = vision.FONTS / a["font"]
            if any("\u0900" <= c <= "\u097f" for c in msg):
                fontfile = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
            font = ImageFont.truetype(str(fontfile), int(width * a["size"]))
            font = font.font_variant(
                size=max(
                    1,
                    int(font.size * min(1, width * 0.91 / max(1, font.getlength(msg)))),
                )
            )
            layer = Image.fromarray(b[:, :, ::-1])
            phase = min(
                1,
                (i - ([0] + a["cues"])[k] + 1)
                / (max(1, title.get("duration", 1)) if neutral else 5),
            )
            ImageDraw.Draw(layer).text(
                (width / 2, h * (a["y"] + 0.035 * (1 - phase))),
                msg,
                fill=a["colors"][k % len(a["colors"])],
                font=font,
                anchor="mm",
                stroke_width=int(n != 3),
                stroke_fill="#231b1b",
            )
            alpha = phase * (
                1 - np.clip((vision.person(b) - 0.3) * 2.5, 0, 1)[:, :, None]
                if ("masked-title" in effects if neutral else n == 3)
                else 1
            )
            b = (b * (1 - alpha) + np.asarray(layer)[:, :, ::-1] * alpha).astype(
                "uint8"
            )
        fade = (
            motion.envelope(a, i)
            if neutral
            else min(1, (i + 1) / a["fade"], (total - i) / 7)
        )
        enc.stdin.write((b if fade == 1 else (b * fade).astype("uint8")).tobytes())
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError("Encoding failed")
    for v in clips:
        v.release()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("clips", nargs="+")
    p.add_argument(
        "--motion-only",
        action="store_true",
        help="Use timing and compositing without a grade or filter",
    )
    p.add_argument("--style", choices=sorted(f.stem for f in root.glob("*.json")))
    p.add_argument("--output")
    p.add_argument("--text", default="")
    p.add_argument(
        "--width", type=int, choices=[180, 360, 720, 1080, 1920], default=1080
    )
    args = p.parse_args()
    style = args.style
    if not style:
        choices = rank(args.clips)
        print(choices)
        if choices[0][1] > 0.5 or choices[1][1] - choices[0][1] < 0.05:
            print(
                "Review suggested: weak match or close tie. Check framing before final export."
            )
        style = choices[0][0]
    if args.output:
        config = json.loads((root / (style + ".json")).read_text())
        if args.motion_only:
            if (
                style in ("lunar-pair", "velvet-close")
                and len(args.clips) < 2
                and not args.style
            ):
                style = next(
                    name
                    for name, _ in choices
                    if name not in ("velvet-close", "lunar-pair")
                )
                print("Single clip fallback:", style)
                config = json.loads((root / (style + ".json")).read_text())
            config.update(
                json.loads((root.parent / "motion" / (style + ".json")).read_text())
            )
        render(
            config,
            args.clips,
            args.output,
            args.width,
            args.text.split("|"),
        )
