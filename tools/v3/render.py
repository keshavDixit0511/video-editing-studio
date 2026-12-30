"""Frame compositor and resumable FFmpeg delivery."""

import numpy as np
import cv2 as cv
import subprocess as sp
import json
import hashlib
import math
import os
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import creative
import vision
from .scan import CACHE, ROOT, digest, probe
from .plan import repair
from .layers import Matte

STAGES = {}


def plugin(name):
    def use(fn):
        STAGES[name] = fn
        return fn

    return use


class Reader:
    def __init__(self, path):
        self.v = cv.VideoCapture(str(path))
        self.at = -1
        if not self.v.isOpened():
            raise ValueError(path)

    def get(self, n):
        if n != self.at:
            if n != self.at + 1:
                if 0 < n - self.at < 9:
                    for _ in range(n - self.at - 1):
                        self.v.grab()
                else:
                    self.v.set(1, n)
            ok, self.raw = self.v.read()
            if not ok:
                raise ValueError(f"Failed decoding {n}")
            self.at = n
        return self.raw

    def close(self):
        self.v.release()


def fit(b, w, h, focus=(0.5, 0.5)):
    y, x = b.shape[:2]
    k = min(x / w, y / h)
    u, v = round(k * w), round(k * h)
    left = int(np.clip(x * focus[0] - u / 2, 0, x - u))
    top = int(np.clip(y * focus[1] - v / 2, 0, y - v))
    crop = b[top : top + v, left : left + u]
    return cv.resize(
        crop, (w, h), interpolation=cv.INTER_AREA if k >= 1 else cv.INTER_LINEAR
    )


def interpolate(keys, n):
    k = np.asarray(keys)
    return [np.interp(n, k[:, 0], col) for col in k.T[1:]]


@lru_cache(128)
def font(name, size):
    f = vision.FONTS / (Path(name).stem + ".ttf")
    if name == "NotoSansDevanagari-Bold":
        f = Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf")
    if not f.exists():
        f = vision.FONTS / "InstrumentSerif-Regular.ttf"
    return ImageFont.truetype(str(f), max(1, size))


def lettering(t, i, w, h, fps, subject=None):
    age = (i - t["start"]) / fps
    left = (t["end"] - i) / fps
    phase = min(1, age * 3.4 + 0.08)
    anim = t["animation"]
    x, y = t["x"], t["y"]
    scale = 1
    alpha = min(1, phase * 2, left * 6)
    angle = 0
    if anim == "spring":
        scale = 1 - 0.55 * math.exp(-4.8 * phase) * math.cos(9 * phase)
        y += 0.05 * (1 - phase) ** 3
    if anim == "track" and subject is not None:
        x, y = subject
    if anim == "recovered" and t.get("keys"):
        x, y, scale, conf = interpolate(t["keys"], i - t["start"])
        alpha *= min(1, conf * 1.5)
    if t.get("transform"):
        x, y, scale, angle, alpha = interpolate(t["transform"], i - t["start"])
    msg = t["text"]
    if anim in creative.CAT["type"] and anim != "orbit":
        cue = {"style": anim, "text": msg, "kicker": t.get("kicker", "")}
        asset = creative.ref.frame(
            cue, (i - t["start"]) / max(1, t["end"] - t["start"])
        )
        rh = min(h, round(w * asset.height / asset.width))
        frame = np.zeros((h, w, 4), np.uint8)
        top = int(np.clip(y * h - rh / 2, 0, h - rh))
        frame[top : top + rh] = cv.resize(
            np.array(asset.convert("RGBA"))[:, :, [2, 1, 0, 3]], (w, rh)
        )
        return frame
    name = (
        "NotoSansDevanagari-Bold"
        if any("\u0900" <= v <= "\u097f" for v in msg)
        else t["font"]
    )
    size = max(1, round(t["size"] * w * scale))
    ft = font(name, size)
    if ft.getlength(msg) > w * 0.85:
        ft = font(name, int(size * w * 0.85 / ft.getlength(msg)))
    width = ft.getlength(msg)
    x = np.clip(x, 0.06 + width / 2 / w, 0.94 - width / 2 / w)
    y = np.clip(y, 0.12, 0.81)
    out = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(out)

    def write(pt, s, p):
        draw.text(
            pt,
            s,
            font=ft,
            anchor="mm",
            fill=t["color"],
            stroke_width=max(1, w // 690),
            stroke_fill="#17151a",
        )

    if anim in ("curve", "orbit", "letters") and name != "NotoSansDevanagari-Bold":
        sx = x * w - width / 2
        for j, char in enumerate(msg):
            q = (j + 0.5) / len(msg)
            theta = q * math.pi * 1.4 + age * 2
            xx = sx + ft.getlength(char) / 2
            yy = y * h
            if anim == "curve":
                yy += w * 0.21 * ((q - 0.5) ** 2 - 0.11)
            if anim == "orbit":
                xx = x * w + 0.31 * w * math.cos(theta)
                yy += 0.09 * w * math.sin(theta)
            a = min(1, max(0, age * 6 - q * 2 + 0.15))
            if anim != "letters" or a > 0:
                write(
                    (xx, yy + (1 - a) * w * 0.05 if anim == "letters" else yy), char, a
                )
            sx += ft.getlength(char)
    else:
        write((x * w, y * h), msg, phase)
    if anim == "flip":
        # Simulate a hinged card by projecting its left and right edges.
        arr = np.asarray(out)
        ang = (1 - phase) ** 2 * 1.45
        offset = math.sin(ang) * 0.12 * h
        x0 = (1 - math.cos(ang)) * w * 0.5
        M = cv.getPerspectiveTransform(
            np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
            np.float32(
                [
                    [x0, offset],
                    [w - x0, -offset],
                    [w - x0, h + offset],
                    [x0, h - offset],
                ]
            ),
        )
        out = Image.fromarray(cv.warpPerspective(arr, M, (w, h)))
    if angle:
        out = out.rotate(
            angle, center=(x * w, y * h), resample=Image.Resampling.BICUBIC
        )
    art = np.array(out)[:, :, [2, 1, 0, 3]].copy()
    art[:, :, 3] = (art[:, :, 3] * np.clip(alpha, 0, 1)).astype("uint8")
    return art


def composite(b, art):
    a = cv.cvtColor(art[:, :, 3], cv.COLOR_GRAY2BGR)
    return cv.add(
        cv.multiply(art[:, :, :3], a, scale=1 / 255),
        cv.multiply(b, 255 - a, scale=1 / 255),
    )


@plugin("geometry")
def geometry(b, c):
    p, s, i, u = c["p"], c["s"], c["i"], c["u"]
    opts = p["options"]
    k = opts["intensity"]
    if s["camera"] and opts["camera"]:
        b = creative.camera(b, s["camera"], u)
    if p["tracks"]["camera"] and opts["camera"]:
        x, y, z, r = interpolate(p["tracks"]["camera"], i)
        # Expand the crop enough to keep rotated and translated corners inside the source.
        h, w = b.shape[:2]
        theta = abs(math.radians(r * k))
        dx, dy = 1 + 2 * abs(x * k), 1 + 2 * abs(y * k)
        guard = max(
            dx * math.cos(theta) + dy * h / w * math.sin(theta),
            dy * math.cos(theta) + dx * w / h * math.sin(theta),
        )
        b = creative.transform(b, max(guard, 1 + z * k), r * k, x * k, y * k)
    return b


@plugin("look")
def look(b, c):
    o = c["p"]["options"]
    if o["grade"]:
        b = creative.grade(b, o["grade"])
    if o["fx"]:
        b = creative.effect(b, o["fx"], c["u"])
    if o["graphic"]:
        b = creative.graphic(
            b, o["graphic"], c["u"], dict(label=c["s"]["role"].upper())
        )
    return b


@plugin("parallax")
def parallax(b, c):
    from .layers import depth, weights

    if not weights.exists():
        raise RuntimeError("Install depth with tools/setup-v3.sh")
    h, w = b.shape[:2]
    y, x = np.mgrid[:h, :w].astype("f")
    disparity = (
        (depth(b) - 0.5)
        * math.sin(c["u"] * math.pi)
        * w
        * 0.045
        * c["p"]["options"]["intensity"]
    )
    return cv.remap(
        b, x + disparity, y, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101
    )


class Overlay:
    """Consume a local pre-rendered graphics layer using source timestamps."""

    def __init__(self, spec):
        import av

        self.container = av.open(spec["path"])
        self.stream = self.container.streams.video[0]
        self.origin = self.stream.start_time or 0
        self.decoder = self.container.decode(self.stream)
        self.current = None
        self.following = next(self.decoder, None)
        self.alpha = spec.get("mode") == "alpha"

    def get(self, seconds):
        while (
            self.following is not None
            and (self.following.pts - self.origin) * self.stream.time_base
            <= seconds + 1e-6
        ):
            self.current = self.following
            self.following = next(self.decoder, None)
        if self.current is None:
            raise ValueError("Missing overlay frame")
        return self.current.to_ndarray(format="bgra" if self.alpha else "bgr24")

    def close(self):
        self.container.close()


def timeline(p, w, h, start=0, stop=None, overlay=False):
    readers = [Reader(a["path"]) for a in p["assets"]]
    extras = [Overlay(a) for a in p["tracks"]["overlays"]]
    prev = None
    person = None
    center = None
    try:
        for s in p["shots"]:
            if s["end"] <= start:
                continue
            if s["start"] >= (stop or p["frames"]):
                break
            person = None
            center = None
            redirects = {}
            matte = Matte(p["options"].get("mask", "person"))
            for i in range(max(start, s["start"]), min(s["end"], stop or p["frames"])):
                n = i - s["start"]
                u = n / max(1, s["end"] - s["start"] - 1)
                v = creative.ramp(s["ramp"], u) if s["ramp"] else u
                pos = s["inFrame"] + round(np.clip(v, 0, 1) * (s["length"] - 1))
                b = fit(readers[s["source"]].get(pos), w, h, s["focus"])
                ctx = dict(p=p, s=s, i=i, u=u)
                for stage in p.get("pipeline", ["geometry", "look"]):
                    b = STAGES[stage](b, ctx)
                if (
                    prev is not None
                    and n < s["overlap"]
                    and p["options"]["transitions"]
                ):
                    b = creative.transition(
                        prev, b, s["transition"], (n + 1) / (s["overlap"] + 1)
                    )
                if i == s["end"] - 1:
                    prev = b.copy()
                for reader, o in zip(extras, p["tracks"]["overlays"]):
                    if o["start"] <= i < o["end"]:
                        layer = fit(reader.get((i - o["start"]) / p["fps"]), w, h)
                        if o.get("mode") == "alpha":
                            layer = composite(b, layer)
                        if o.get("mode") == "screen":
                            layer = 255 - cv.multiply(
                                255 - b, 255 - layer, scale=1 / 255
                            )
                        b = cv.addWeighted(b, 1 - o["alpha"], layer, o["alpha"], 0)
                art = np.zeros((h, w, 4), np.uint8) if overlay else None
                for t in p["titles"] if p["options"]["titles"] else []:
                    if t["start"] <= i < t["end"]:
                        if (
                            t["behind"] or t["animation"] == "track"
                        ) and vision.MODEL.exists():
                            person = matte(b)
                            moments = cv.moments((person > 0.5).astype("uint8"))
                            if moments["m00"]:
                                aim = np.array(
                                    [
                                        moments["m10"] / moments["m00"] / w,
                                        moments["m01"] / moments["m00"] / h + 0.18,
                                    ]
                                )
                                center = (
                                    aim if center is None else 0.8 * center + 0.2 * aim
                                )
                        # Keep a repaired title stable for the rest of the shot.
                        key = t["start"]
                        active = redirects.get(key, t)
                        layer = lettering(active, i, w, h, p["fps"], center)
                        if active["behind"] and person is not None:
                            ink = layer[:, :, 3].astype("f")
                            coverage = float((ink * person).sum() / max(1, ink.sum()))
                            if coverage > 0.38 and p["options"].get(
                                "readability", True
                            ):

                                def clutter(y):
                                    return person[
                                        int(h * (y - 0.09)) : int(h * (y + 0.09))
                                    ].mean()

                                safe = min([0.23, 0.72], key=clutter)
                                active = dict(
                                    t,
                                    behind=False,
                                    y=safe,
                                    x=0.5,
                                    keys=[],
                                    animation="static",
                                    color="#fff9ec",
                                )
                                redirects[key] = active
                                layer = lettering(active, i, w, h, p["fps"])
                            else:
                                layer[:, :, 3] = (ink * (1 - person)).astype("uint8")
                        if overlay:
                            art = np.asarray(
                                Image.alpha_composite(
                                    Image.fromarray(art), Image.fromarray(layer)
                                )
                            ).copy()
                        else:
                            b = composite(b, layer)
                yield art if overlay else b
    finally:
        for v in readers + extras:
            v.close()


def dimensions(p, width):
    x, y = p["size"]
    width = width or x
    return round(width / 2) * 2, max(2, round(width * y / x / 2) * 2)


def encode(frames, target, w, h, fps, alpha=False, gpu=False):
    codec = (
        ["-c:v", "qtrle", "-pix_fmt", "argb"]
        if alpha
        else (
            ["-c:v", "h264_nvenc", "-cq", "18"]
            if gpu
            else [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-threads",
                "3",
                "-crf",
                "17",
            ]
        )
        + ["-pix_fmt", "yuv420p"]
    )
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgra" if alpha else "bgr24",
        "-s",
        f"{w}x{h}",
        "-r",
        str(fps),
        "-i",
        "-",
        *codec,
        str(target),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as proc:
        for b in frames:
            proc.stdin.write(b.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise ValueError("Encoder failed")


def whoosh(p, path):
    from scipy.io.wavfile import write

    rate = 48000
    y = np.zeros(round(p["frames"] / p["fps"] * rate), np.float32)
    rng = np.random.default_rng(37)
    for s in p["shots"][1:]:
        j = round(s["start"] / p["fps"] * rate)
        a = max(0, j - 7200)
        b = min(len(y), j + 5000)
        noise = np.convolve(rng.normal(size=b - a), np.ones(12) / 12, mode="same")
        y[a:b] += noise * np.hanning(b - a) * 0.24
    write(path, rate, np.clip(y, -0.7, 0.7))


def supported_gpu():
    return (
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=256x256",
                "-frames:v",
                "1",
                "-c:v",
                "h264_nvenc",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
        ).returncode
        == 0
    )


def render(p, output, width=None, alpha=False, gpu=False):
    repair(p)
    out = Path(output)
    out.parent.mkdir(exist_ok=True, parents=True)
    if out.exists():
        raise FileExistsError(out)
    for a in p["assets"]:
        if digest(a["path"]) != a["sha"]:
            raise ValueError("Source changed, reanalyse")
    w, h = dimensions(p, width)
    fps = p["fps"]
    if alpha:
        if out.suffix != ".mov":
            raise ValueError("Use .mov for alpha")
        return encode(timeline(p, w, h, overlay=True), out, w, h, fps, True)
    if w < 2 or h < 2:
        raise ValueError("Invalid canvas")
    if out.suffix != ".mp4":
        raise ValueError("Use .mp4")
    gpu = gpu and supported_gpu()
    cachekey = json.dumps(
        [
            p,
            w,
            h,
            gpu,
            [digest(a["path"]) for a in p["tracks"]["overlays"]],
            digest(__file__),
            digest(creative.__file__),
            digest(Path(__file__).with_name("layers.py")),
            vision.MODEL.exists(),
            (ROOT / ".runtime/depth.onnx").exists(),
        ],
        sort_keys=True,
    )
    cache = CACHE / hashlib.sha256(cachekey.encode()).hexdigest()
    cache.mkdir(exist_ok=True, parents=True)
    boundaries = [0]
    for s in p["shots"]:
        if s["start"] - boundaries[-1] >= 5 * fps and not s["overlap"]:
            boundaries.append(s["start"])
    boundaries.append(p["frames"])
    parts = []
    for a, b in zip(boundaries, boundaries[1:]):
        dest = cache / f"{a}.mp4"
        if not dest.exists():
            tmp = cache / f"{a}-{os.getpid()}.tmp.mp4"
            encode(timeline(p, w, h, a, b), tmp, w, h, fps, gpu=gpu)
            tmp.replace(dest)
        parts.append("file '" + dest.name + "'")
    listing = cache / f"concat-{os.getpid()}.txt"
    listing.write_text("\n".join(parts) + "\n")
    cmd = ["ffmpeg", "-v", "error", "-n", "-f", "concat", "-i", str(listing)]
    tracks = []
    if p["audio"] and any(s["codec_type"] == "audio" for s in probe(p["audio"])):
        tracks.append(p["audio"])
    if p["options"]["soundEffects"]:
        wav = cache / "whoosh.wav"
        whoosh(p, wav)
        tracks.append(str(wav))
    for f in tracks:
        cmd += ["-i", f]
    cmd += ["-map", "0:v", "-c:v", "copy"]
    if len(tracks) == 2:
        cmd += [
            "-filter_complex",
            "[1:a][2:a]amix=inputs=2:normalize=0,apad,alimiter=limit=0.94:level=0:latency=1[a]",
            "-map",
            "[a]",
        ]
    elif tracks:
        cmd += ["-map", "1:a:0", "-af", "apad,alimiter=limit=0.94:level=0:latency=1"]
    cmd += [
        "-t",
        str(p["frames"] / fps),
        "-c:a",
        "aac",
        "-b:a",
        "224k",
        "-movflags",
        "+faststart",
        str(out),
    ]
    sp.run(cmd, check=True)
