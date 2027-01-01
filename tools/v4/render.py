"""Random-access compositor shared by the timeline, review pass and exporter."""

import math
import subprocess as sp
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import creative
import cv2 as cv
import numpy as np
from v3.delivery import validate as inspect_video
from v3.render import Reader, composite, dimensions, encode, fit, geometry, lettering
from v3.scan import ROOT, digest, probe

from . import tracking
from .analysis import palette
from .director import validate


def match_color(b, labels, target, amount):
    if not amount:
        return b
    lab = cv.cvtColor(b, cv.COLOR_BGR2LAB)
    source = palette(cv.resize(b, (64, 64), interpolation=cv.INTER_AREA))
    out = lab.copy()
    for k in range(3):
        src, indices = np.unique(source[:, k], return_index=True)
        if len(src) < 2:
            continue
        diff = np.interp(
            np.arange(256), src, np.asarray(target)[indices, k]
        ) - np.arange(256)
        limit = 58 if k == 0 else 21
        lut = np.clip(
            np.arange(256) + amount * np.clip(diff, -limit, limit), 0, 255
        ).astype("uint8")
        out[:, :, k] = cv.LUT(lab[:, :, k], lut)
    # Use semantic face/body/hand masks plus a conservative chroma fallback.
    skin = np.isin(labels, [2, 3, 6]).astype("f")
    chroma = cv.inRange(
        cv.cvtColor(b, cv.COLOR_BGR2YCrCb), (35, 136, 78), (248, 174, 125)
    )
    weight = cv.GaussianBlur(
        np.maximum(skin * 0.88, chroma.astype("f") * 0.002), (0, 0), 1.4
    )
    out = (out + (lab.astype("f") - out) * weight[..., None]).astype("uint8")
    return cv.cvtColor(out, cv.COLOR_LAB2BGR)


def projected(t, i, w, h, kind, camera, subject):
    # Project the four corners of an extruded glyph plane through a pinhole camera.
    art = lettering(dict(t, x=0.5, y=0.5, animation="static"), i, w, h, 30)
    x, y, bw, bh = cv.boundingRect(art[:, :, 3])
    if not bw or not bh:
        return art, 0.0
    tex = art[y : y + bh, x : x + bw]
    age = (i - t["start"]) / 30
    orbit = kind == "orbit3d"
    angle = 2 * math.pi * age / 3.6
    yaw = 0.84 * math.sin(angle) if orbit else -0.48 + camera[0] * 3
    pitch = 0.24 * math.cos(angle) if orbit else 0.32 + camera[1] * 2
    z = 0.65 * math.cos(angle) if orbit else 0.18 + camera[2]
    x0 = (
        (0.5 + 0.18 * math.sin(angle) + 0.16 * (subject[0] - 0.5))
        if orbit
        else t["x"] + camera[0]
    )
    y0 = t["y"] + (0.05 * math.sin(2 * angle) if orbit else camera[1])
    plane = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], "f") * [bw / 2, bh / 2]
    X, Y = plane.T
    depth = X * np.sin(yaw) + Y * np.sin(pitch)
    f = 1.7 * w
    scale = f / (f + depth - z * 0.25 * w)
    xy = (
        np.stack([X * np.cos(yaw), Y * np.cos(pitch) + X * np.sin(yaw) * 0.16], axis=1)
        * scale[:, None]
    )
    xy *= min(1, 0.88 * w / max(1, np.ptp(xy[:, 0])))
    center = np.clip(
        [w * x0, h * y0],
        np.array([0.04 * w, 0.09 * h]) - xy.min(0),
        np.array([0.96 * w, 0.87 * h]) - xy.max(0),
    )
    m = cv.getPerspectiveTransform(
        np.float32([[0, 0], [bw, 0], [bw, bh], [0, bh]]), np.float32(xy + center)
    )
    face = cv.warpPerspective(tex, m, (w, h))
    out = face.copy()
    for step in range(1, max(2, w // 160 + 1)):
        layer = cv.warpAffine(face, np.float32([[1, 0, step], [0, 1, step]]), (w, h))
        layer[:, :, :3] //= 3
        behind = (layer[:, :, 3] > 0) & (out[:, :, 3] == 0)
        out[behind] = layer[behind]
    return out, z


def positions(s, ev, frames, intensity):
    times = np.arange(s["start"], s["end"])
    idx = np.minimum(len(ev) - 1, (times * len(ev) / frames).astype(int))
    rates = np.maximum(0.1, 1 + (ev[idx, 4] - 1) * intensity)
    path = np.cumsum(rates) - rates
    if len(times) > 1:
        path /= max(0.01, path[-1])
    return s["inFrame"] + path * (s["length"] - 1)


def preview_source(asset, width):
    """Short GOP proxies keep scrubbing and repeated review seeks affordable."""
    w, h = asset["size"]
    if width > 360 or max(w, h) <= 890:
        return asset["path"]
    key = asset["sha"]
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("Invalid source digest")
    proxy = ROOT / "work/v4/proxies" / (key + ".mp4")
    if not proxy.exists():
        if digest(asset["path"]) != key:
            raise ValueError("Source changed")
        proxy.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=proxy.parent) as tmp:
            movie = Path(tmp) / "proxy.mp4"
            sp.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    asset["path"],
                    "-map",
                    "0:v:0",
                    "-an",
                    "-vf",
                    "scale=720:-2" if w > h else "scale=-2:720",
                    "-fps_mode",
                    "passthrough",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-threads",
                    "3",
                    "-g",
                    "5",
                    "-crf",
                    "14",
                    str(movie),
                ],
                check=True,
            )
            stream = probe(movie)[0]
            if int(stream.get("nb_frames", 0)) != asset["frames"]:
                return asset["path"]
            movie.replace(proxy)
    return str(proxy)


def exposure(b, light):
    # Symmetric tone curve with fixed black and white points.
    x = np.arange(256, dtype="f") / 255
    return cv.LUT(
        b,
        np.rint((x + np.clip(4 * light, -0.88, 0.88) * x * (1 - x)) * 255).astype(
            "uint8"
        ),
    )


class Compositor:
    def __init__(self, p, width):
        self.p = validate(p)
        self.w, self.h = dimensions(p, width)
        if self.w < 32 or self.h < 32:
            raise ValueError("Preview too small")
        self.readers = [Reader(preview_source(a, self.w)) for a in p["assets"]]
        self.ev = np.asarray(p["style"]["evidence"])
        self.opts = p["settings"]
        self.positions = [
            positions(s, self.ev, p["frames"], self.opts["motion"]) for s in p["shots"]
        ]
        self.fetch = lru_cache(5)(self._fetch)
        self.last = lru_cache(2)(self._last)
        self.metrics = {}

    def close(self):
        for r in self.readers:
            r.close()
        self.fetch.cache_clear()
        self.last.cache_clear()

    def _fetch(self, sid, pos):
        focus, row, layer = tracking.at(self.p["tracking"][sid], pos)
        w, h = self.w, self.h
        full = self.readers[sid].get(pos)
        # Map segmentation and depth through exactly the same crop as the source.
        b = fit(full, w, h, focus)
        lh, lw = layer.shape[:2]
        k = min(lw / w, lh / h)
        u, v = round(k * w), round(k * h)
        x = int(np.clip(focus[0] * lw - u / 2, 0, lw - u))
        y = int(np.clip(focus[1] * lh - v / 2, 0, lh - v))
        data = cv.resize(
            layer[y : y + v, x : x + u], (w, h), interpolation=cv.INTER_NEAREST
        )
        labels = data[:, :, 0].copy()
        depth = data[:, :, 1].astype("f") / 255
        # Align the nearest semantic sample to this frame for edge occlusion.
        size = (min(w, 160), min(h, 220))
        now = cv.resize(cv.cvtColor(b, cv.COLOR_BGR2GRAY), size)
        old = cv.resize(data[:, :, 2], size)
        if np.mean(cv.absdiff(now, old)) < 40:
            flow = cv.calcOpticalFlowFarneback(now, old, None, 0.5, 3, 13, 2, 5, 1.1, 0)
            gx, gy = creative.grid(h, w)
            flow = cv.resize(flow, (w, h))
            mx = gx * w + flow[:, :, 0] * (w / size[0])
            my = gy * h + flow[:, :, 1] * (h / size[1])
            labels = cv.remap(labels, mx, my, cv.INTER_NEAREST)
            depth = cv.remap(depth, mx, my, cv.INTER_LINEAR)
        obj = row["object"]
        if obj and row["confidence"]:
            left, top, ow, oh = obj
            left, top = round((left * lw - x) * w / u), round((top * lh - y) * h / v)
            cv.rectangle(
                labels,
                (left, top),
                (left + round(ow * lw * w / u), top + round(oh * lh * h / v)),
                7,
                -1,
            )
        return b, labels, depth, ((focus[0] * lw - x) / u, (focus[1] * lh - y) / v)

    def _last(self, j):
        return self.base(j, self.p["shots"][j]["end"] - 1)[0]

    def base(self, j, i):
        s = self.p["shots"][j]
        pos = float(self.positions[j][i - s["start"]])
        sid = s["source"]
        b, labels, depth, focus = self.fetch(sid, round(pos))
        if 0.06 < pos % 1 < 0.94:
            a = self.fetch(sid, math.floor(pos))[0]
            c = self.fetch(sid, math.ceil(pos))[0]
            b = cv.addWeighted(a, 1 - pos % 1, c, pos % 1, 0)
        k = min(len(self.ev) - 1, int(i * len(self.ev) / self.p["frames"]))
        e = self.ev[k]
        strength = self.opts["motion"]
        b = match_color(b, labels, self.p["style"]["colors"][k], self.opts["grade"])
        cam = e[:4] * strength
        if np.any(cam):
            ctx = {
                "p": {
                    "options": {"intensity": 1, "camera": True},
                    "tracks": {"camera": [[0, *cam]]},
                },
                "s": {"camera": None},
                "i": i,
                "u": 0,
            }
            b = geometry(b, ctx)
            layers = geometry(np.dstack([labels.astype("f"), depth, depth]), ctx)
            labels = np.rint(layers[:, :, 0]).astype("uint8")
            depth = layers[:, :, 1]
        radius = round(e[5] * self.w * 0.145 * strength)
        if radius > 1:
            b = cv.blur(b, (1, radius) if e[6] else (radius, 1))
        light = self.opts["light"] + min(0.14, e[7] * 0.27 * strength)
        if light:
            b = exposure(b, light)
        return b, labels, depth, focus, cam

    def frame(self, i):
        if not 0 <= i < self.p["frames"]:
            raise ValueError("Frame outside timeline")
        j = next(j for j, s in enumerate(self.p["shots"]) if s["end"] > i)
        s = self.p["shots"][j]
        n = i - s["start"]
        b, labels, depth, focus, cam = self.base(j, i)
        if j and n < s["overlap"] and s["transition"] != "cut":
            b = creative.transition(
                self.last(j - 1), b, s["transition"], (n + 1) / (s["overlap"] + 1)
            )
        for t in self.p["titles"]:
            if not t["text"].strip() or not t["start"] <= i < t["end"]:
                continue
            kind = self.opts["type"]
            if kind in ("orbit3d", "plane"):
                art, z = projected(t, i, self.w, self.h, kind, cam, focus)
            else:
                art = lettering(dict(t, animation=kind), i, self.w, self.h, 30)
                z = -0.2
            a = art[:, :, 3].astype("f") / 255
            occlusion = np.zeros_like(a)
            if self.opts["behind"]:
                near = np.clip((depth - 0.64 - z * 0.3) * 6, 0, 1) * self.opts["depth"]
                fg = (labels > 0) * np.clip((0.35 - z) * 3, 0, 1)
                occlusion = cv.GaussianBlur(
                    np.maximum(near, fg).astype("f"), (0, 0), 0.8
                )
            coverage = float((a * occlusion).sum() / max(1, a.sum()))
            support = a > 0.5
            contrast = (
                float(
                    np.mean(
                        abs(
                            cv.cvtColor(b, cv.COLOR_BGR2GRAY)[support].astype("f")
                            - cv.cvtColor(art[:, :, :3], cv.COLOR_BGR2GRAY)[support]
                        )
                    )
                    / 255
                )
                if support.any()
                else 0.5
            )
            face = float((a * (labels == 3)).sum() / max(1, a.sum()))
            self.metrics[i] = (coverage, contrast, face)
            # Limit prolonged masking while retaining foreground interaction.
            if coverage > 0.24:
                occlusion *= 0.24 / coverage
            art[:, :, 3] = (a * 255 * (1 - occlusion)).astype("uint8")
            b = composite(b, art)
        return b


def render(p, out, width=None):
    out = Path(out)
    if out.exists() or out.suffix.lower() != ".mp4":
        raise ValueError("Use a new MP4 filename")
    for a in p["assets"]:
        if digest(a["path"]) != a["sha"]:
            raise ValueError("Source changed. Rebuild the project.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        temp = Path(tmp) / "video.mp4"
        comp = Compositor(p, width)
        try:
            encode(
                (comp.frame(i) for i in range(p["frames"])), temp, comp.w, comp.h, 30
            )
        finally:
            comp.close()
        audio = p["audio"]
        if audio and any(s["codec_type"] == "audio" for s in probe(audio)):
            mux = Path(tmp) / "mux.mp4"
            sp.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-n",
                    "-i",
                    str(temp),
                    "-i",
                    audio,
                    "-map",
                    "0:v",
                    "-map",
                    "1:a:0",
                    "-c:v",
                    "copy",
                    "-af",
                    "apad,alimiter=limit=0.84:level=0:latency=1",
                    "-t",
                    str(p["frames"] / 30),
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    str(mux),
                ],
                check=True,
            )
            temp = mux
        result = inspect_video(temp)
        if not result["valid"] or result["frames"] != p["frames"]:
            raise ValueError(result)
        out.hardlink_to(temp)
    return result
