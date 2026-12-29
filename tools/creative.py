"""Frame operations for the 9:16 preset engine. All times are normalized."""

import json
import math
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np
import reference as ref
import vision

DIR = Path(__file__).resolve().parents[1] / "templates/creative"
CAT = {
    p.stem: json.loads(p.read_text())
    for p in sorted(DIR.glob("*.json"))
    if p.stem in {"camera", "edit", "fx", "grade", "graphic", "ramp", "transition"}
}
CAT["type"] = ref.STYLES
TAU = math.tau
sin, cos = math.sin, math.cos


def mix(a, b, t):
    return cv.addWeighted(a, 1 - t, b, t, 0)


def byte(a):
    return np.clip(a, 0, 255).astype(np.uint8)


@lru_cache(maxsize=4)
def grid(h, w):
    y, x = np.ogrid[:h, :w]
    return x.astype("f") / w, y.astype("f") / h


def warp(f, x, y):
    h, w = f.shape[:2]
    u, v = np.broadcast_arrays(x * w, y * h)
    return cv.remap(
        f,
        u.astype("f"),
        v.astype("f"),
        cv.INTER_LINEAR,
        borderMode=cv.BORDER_REFLECT_101,
    )


def transform(f, z, angle=0, x=0, y=0):
    h, w = f.shape[:2]
    m = cv.getRotationMatrix2D((w / 2, h / 2), angle, z)
    m[:, 2] += [x * w, y * h]
    return cv.warpAffine(f, m, (w, h), borderMode=cv.BORDER_REFLECT_101)


def ramp(k, t):
    if not k:
        return t
    a = CAT["ramp"][k][0]
    if k in ("accelerate", "late-kick"):
        return t**a
    if k == "brake":
        return 1 - (1 - t) ** a
    if k == "smooth":
        return t * t * (3 - 2 * t)
    n = {"coast": 1, "surge": 1, "bullet": 2, "sprint": 2, "waves": 3, "triple": 4}[k]
    return t + (-1 if k in ("surge", "sprint") else 1) * a * sin(TAU * n * t) / (
        TAU * n
    )


def camera(f, k, t):
    z, x, y, r = CAT["camera"][k]
    q = t * t * (3 - 2 * t)
    s = 2 * q - 1
    if k in ("sway", "orbit-pan"):
        s = sin(TAU * t)
    if k == "orbit-pan":
        y *= cos(TAU * t)
        return transform(f, 1 + z, s * r, x * s, y)
    if k in ("handheld", "quake"):
        m = TAU * (3 if k == "handheld" else 7) * t
        return transform(f, 1 + z, r * sin(m * 0.79), x * sin(m), y * cos(m * 1.38))
    if k == "punch":
        q = math.exp(-55 * (t - 0.37) ** 2)
    if k == "breath":
        q = sin(math.pi * t) ** 2
    if k == "snap-back":
        q = math.exp(-6 * t)
    return transform(
        f,
        1 + abs(z) * (0.82 + 0.18 * q if x or y or r else q if z > 0 else 1 - q),
        s * r,
        s * x,
        s * y,
    )


@lru_cache(maxsize=64)
def matrix(params):
    c, s, b, g, r, l = params
    m = c * (s * np.eye(3) + (1 - s) * np.tile([0.114, 0.587, 0.299], (3, 1)))
    return np.column_stack((m, np.array([b, g, r]) + l + 128 * (1 - c))).astype("f")


def grade(f, k):
    out = cv.transform(f, matrix(tuple(CAT["grade"][k])))
    if k == "teal-orange":
        v = cv.cvtColor(f, cv.COLOR_BGR2GRAY)
        tone = np.arange(256, dtype="f") / 255
        lut = np.column_stack((24 - 48 * tone, 14 - 18 * tone, 40 * tone - 20)).astype(
            "int16"
        )
        out = byte(out.astype("int16") + lut[v])
    return out


def blur(f, s):
    return cv.GaussianBlur(f, (0, 0), max(0.25, s))


def transition(a, b, k, t):
    if t <= 0:
        return a
    if t >= 1:
        return b
    h, w = a.shape[:2]
    x, y = grid(h, w)
    u = x - 0.5
    v = y - 0.5
    m = sin(math.pi * t)
    f = a if t < 0.5 else b
    if k == "dissolve":
        return mix(a, b, t)
    if k.startswith("dip"):
        return mix(f, np.full_like(f, 255 if k == "dip-white" else 0), m * m)
    if k == "blur":
        return blur(mix(a, b, t), m * w * 0.025)
    if k.startswith("whip"):
        q = t * t * (3 - 2 * t)
        axis = int(k == "whip-left")
        out = np.roll(
            np.concatenate([a, b], axis), -round(q * (w if axis else h)), axis
        )[:h, :w]
        n = 1 + int(w * m * 0.09)
        return cv.blur(out, (n, 1) if axis else (1, n))
    if k == "roll":
        return transform(mix(a, b, t), 1 + m * 0.65, 180 * (t if t < 0.5 else t - 1))
    if k.startswith("zoom"):
        q = t if k == "zoom-in" else 1 - t
        return mix(transform(a, 1 + q * 0.65), transform(b, 1 + (1 - q) * 0.65), t)
    if k == "swirl":
        ang = m * 3 * np.exp(-7 * (u * u + v * v))
        c = np.cos(ang)
        s = np.sin(ang)
        return warp(mix(a, b, t), 0.5 + u * c - v * s, 0.5 + u * s + v * c)
    if k == "slide-right":
        n = round(t * w)
        return np.hstack([b[:, w - n :], a[:, : w - n]])
    if k == "slide-down":
        n = round(t * h)
        return np.vstack([b[h - n :], a[: h - n]])
    if k == "cube":
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        seam = w * (1 - t)
        d = h * 0.145 * m

        def face(im, pts):
            return cv.warpPerspective(
                im, cv.getPerspectiveTransform(src, np.float32(pts)), (w, h)
            )

        return cv.max(
            face(a, [[0, d], [seam, 0], [seam, h], [0, h - d]]),
            face(b, [[seam, 0], [w, d], [w, h - d], [seam, h]]),
        )
    if k == "glitch":
        return warp(f, x + 0.085 * m * np.sin(np.floor(y * 26) * 39 + t * 30), y)
    if k == "rgb":
        out = mix(a, b, t)
        for j in (0, 2):
            out[:, :, j] = np.roll(out[:, :, j], int((j - 1) * w * m * 0.05), 1)
        return out
    if k == "pixelate":
        n = 1 + int(m * min(w, h) / 24)
        return cv.resize(
            cv.resize(mix(a, b, t), (w // n, h // n)),
            (w, h),
            interpolation=cv.INTER_NEAREST,
        )
    if k in ("leak", "burn"):
        q = np.exp(
            -((x - t + (y - 0.5) * 0.45) ** 2) / (0.018 if k == "burn" else 0.15)
        )
        return byte(mix(a, b, t) + m * q[:, :, None] * [33, 110, 210])
    if k == "liquid":
        return warp(
            mix(a, b, t),
            x + 0.05 * m * np.sin(y * 23 + t * 13),
            y + 0.03 * m * np.sin(x * 21),
        )
    if k == "match":
        # Match the incoming edge centroid to the outgoing subject for a short overlap.
        def point(im):
            moments = cv.moments(cv.Canny(im, 60, 150))
            mass = moments["m00"] or 1
            return np.array([moments["m10"] / mass / w, moments["m01"] / mass / h])

        dx, dy = np.clip(point(a) - point(b), -0.18, 0.18) * (1 - t)
        return mix(a, transform(b, 1, 0, dx, dy), t * t)
    if k == "wipe":
        field = x
    elif k == "diagonal-wipe":
        field = (x + y) / 2
    elif k == "curtain":
        field = abs(u) * 2
    elif k == "iris":
        field = np.hypot(u, v) * 1.414
    elif k == "diamond":
        field = abs(u) + abs(v)
    elif k == "blinds":
        field = (y * 10) % 1
    elif k == "tiles":
        field = (np.floor(x * 6) + np.floor(y * 9) + (x * 6) % 1) / 14
    elif k == "luma":
        field = cv.cvtColor(b, cv.COLOR_BGR2GRAY) / 255
    elif k == "ink":
        field = (
            np.hypot(u, v) * 1.32
            + 0.07 * np.sin(x * 42) * np.cos(y * 37)
            + 0.04 * np.sin((x + y) * 70)
        )
    elif k == "tear":
        field = x + 0.04 * np.sin(y * 74) + 0.017 * np.cos(y * 220)
    elif k == "wave-wipe":
        field = y + 0.09 * np.sin(x * 9 + t * 8)
    elif k == "clock":
        field = (np.arctan2(u, -v) / TAU) % 1
    elif k == "hourglass":
        field = abs(u) * 2 - abs(v) + 0.25
    elif k == "checker":
        field = ((np.floor(x * 6) + np.floor(y * 10)) % 2 + (y * 10) % 1) / 2
    elif k == "heart":
        field = np.hypot(u, v - 0.23 * np.sqrt(abs(u)) + 0.1) * 1.18
    elif k == "star":
        field = np.hypot(u, v) * (1.13 + 0.38 * np.sin(5 * np.arctan2(v, u)))
    elif k == "shutter":
        field = abs(v) * 2
    elif k == "split-door":
        return np.where(
            (abs(u) < t * 0.5)[:, :, None], b, warp(a, x - np.sign(u) * t * 0.5, y)
        )
    elif k == "edge-blur":
        field = x
        b = blur(b, m * w * 0.012)
    elif k == "subject":
        field = 0.45 * x + 0.55 * (1 - vision.person(b))
    else:
        raise KeyError(k)
    alpha = np.clip((t * 1.08 - 0.04 - field) * 18 + 0.5, 0, 1)[:, :, None]
    return byte(a + (b.astype("f") - a) * alpha)


def effect(f, k, t):
    h, w = f.shape[:2]
    x, y = grid(h, w)
    a = CAT["fx"][k][0]
    out = f.copy()
    rng = np.random.default_rng(81)
    if k == "grain":
        return byte(f + np.random.default_rng(int(t * 900)).normal(0, a, (h, w, 1)))
    if k == "vignette":
        return byte(f * (1 - a * ((x - 0.5) ** 2 + (y - 0.5) ** 2) * 2)[:, :, None])
    if k == "bloom":
        return cv.addWeighted(
            f, 1, blur(cv.subtract(f, (120, 120, 120, 0)), w * 0.019), a, 0
        )
    if k == "chroma":
        for j in (0, 2):
            out[:, :, j] = np.roll(f[:, :, j], round(w * a * (j - 1)), 1)
    elif k == "scanlines":
        out[::3] = byte(out[::3] * (1 - a))
    elif k in ("dust", "rain", "snow"):
        for i in range(int(a)):
            px, py, z = rng.random(3)
            p = (
                int(w * ((px + 0.045 * sin(i + t * 6)) % 1)),
                int(h * ((py + t * (1.4 if k == "rain" else 0.22) * (0.5 + z)) % 1)),
            )
            if k == "rain":
                cv.line(
                    out,
                    p,
                    (p[0] - w // 35, p[1] + h // 23),
                    (250, 230, 210),
                    max(1, w // 480),
                )
            else:
                cv.circle(
                    out,
                    p,
                    max(1, int(w * z / (110 if k == "snow" else 240))),
                    (255, 255, 255),
                    -1,
                )
        return mix(f, out, 0.38 if k != "snow" else 0.82)
    elif k == "light-leak":
        return byte(
            f
            + a
            * np.exp(-((x - 0.16 * sin(t * 6)) ** 2 + y * 0.06) * 10)[:, :, None]
            * [23, 137, 245]
        )
    elif k == "letterbox":
        out[: int(h * a)] = 0
        out[-int(h * a) :] = 0
    elif k == "poster":
        return (f // int(a)) * int(a)
    elif k == "sketch":
        g = cv.cvtColor(f, cv.COLOR_BGR2GRAY)
        return cv.cvtColor(
            cv.divide(g, blur(g, w * 0.017), scale=248), cv.COLOR_GRAY2BGR
        )
    elif k == "comic":
        out = cv.bilateralFilter(f, 7, 55, 55) // int(a) * int(a)
        out[cv.Canny(f, 65, 150) > 0] = 0
    elif k == "kaleidoscope":
        return warp(f, 0.5 + abs(x - 0.5), 0.5 - abs(y - 0.5))
    elif k == "tilt-shift":
        alpha = np.clip((abs(y - 0.5) - 0.1) / a, 0, 1)[:, :, None]
        return byte(f * (1 - alpha) + blur(f, w * 0.015) * alpha)
    elif k == "prism-trail":
        return mix(f, transform(f, 1.17, 6, 0.05), a)
    elif k == "datamosh":
        return warp(
            f,
            x
            + a
            * np.sin(np.floor(y * 28) * 43 + t * 16)
            * (np.sin(y * 19 + t * 5) > 0.5),
            y,
        )
    elif k == "halftone":
        return byte(
            f
            * (1 - a * (np.cos(x * TAU * 45) + np.cos(y * TAU * 80) > 0.5))[:, :, None]
        )
    elif k == "fisheye":
        q = 1 - a * np.exp(-8 * ((x - 0.5) ** 2 + (y - 0.5) ** 2))
        return warp(f, 0.5 + (x - 0.5) * q, 0.5 + (y - 0.5) * q)
    elif k == "outline":
        mask = vision.person(f)
        contours = cv.findContours(
            (mask > 0.5).astype("uint8"), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE
        )[0]
        if not contours:
            out[cv.Canny(f, 60, 145) > 0] = (60, 220, 255)
        cv.drawContours(
            out, contours, -1, (60, 220, 255), max(1, int(w * a / 360)), cv.LINE_AA
        )
    else:
        raise KeyError(k)
    return out


def overlay(f, art, x, y, mask=None):
    h, w = f.shape[:2]
    ah, aw = art.shape[:2]
    l = round(x * w - aw / 2)
    top = round(y * h - ah / 2)
    x0, y0 = max(l, 0), max(top, 0)
    x1, y1 = min(l + aw, w), min(top + ah, h)
    if x0 >= x1 or y0 >= y1:
        return
    a = art[y0 - top : y1 - top, x0 - l : x1 - l]
    opacity = a[:, :, 3:].astype("f") / 255
    if mask is not None:
        opacity *= 1 - mask[y0:y1, x0:x1, None]
    roi = f[y0:y1, x0:x1]
    roi[:] = roi * (1 - opacity) + a[:, :, 2::-1] * opacity


def title(f, k, t, config):
    out = f.copy()
    h, w = f.shape[:2]
    art = ref.frame(dict(style=k, **config.get("title", {})), t)
    overlay(
        out,
        cv.resize(np.array(art), (w, h // 4), interpolation=cv.INTER_AREA),
        0.5,
        config.get("y", 0.34),
    )
    return out


@lru_cache(maxsize=128)
def lettering(text, font, size, width, color):
    from render import label

    return np.array(label(text, font, size, width, color, "#121522", 1))


def graphic(f, k, t, config):
    out = f.copy()
    h, w = f.shape[:2]
    colors = CAT["graphic"][k]
    fg, ac = [tuple(bytes.fromhex(v)[::-1]) for v in colors]
    text = config.get("label", "ON THE ROAD")
    p = 1 - (1 - min(1, t * 4)) ** 3

    def pt(x, y):
        return round(x * w), round(y * h)

    def line(a, b, col=ac, n=0.007):
        cv.line(out, pt(*a), pt(*b), col, max(1, round(w * n)), cv.LINE_AA)

    def box(a, b, col):
        cv.rectangle(out, pt(*a), pt(*b), col, -1)

    def dot(x, y, r, col=ac):
        cv.circle(out, pt(x, y), max(1, round(w * r)), col, -1, cv.LINE_AA)

    def ring(x, y, r, col=fg):
        cv.circle(
            out, pt(x, y), max(1, round(w * r)), col, max(1, w // 240), cv.LINE_AA
        )

    def words(x, y, size=0.08, i=0, s=text, mask=None, font="ArchivoBlack"):
        overlay(
            out,
            lettering(
                str(s), font, max(10, int(w * size)), int(0.79 * w), "#" + colors[i]
            ),
            x,
            y,
            mask,
        )

    def path(points, col=ac):
        for a, b in zip(points, points[1:]):
            line(a, b, col)

    if k in ("route", "pin"):
        pts = config.get(
            "points",
            [[0.13, 0.68], [0.32, 0.58], [0.21, 0.47], [0.58, 0.42], [0.74, 0.25]],
        )
        if k == "route":
            q = min(1, t * 1.5) * (len(pts) - 1)
            j = int(q)
            x, y = np.array(pts[j]) + (
                np.array(pts[min(j + 1, len(pts) - 1)]) - pts[j]
            ) * (q - j)
            path(pts[: j + 1] + [(x, y)])
            dot(*pts[0], 0.016, fg)
        else:
            x, y = pts[-1]
            y += 0.025 * sin(TAU * t)
        dot(x, y, 0.046)
        dot(x, y, 0.019, fg)
        line((x, y + 0.02), (x, y + 0.058))
        words(np.clip(x, 0.4, 0.6), y - 0.06, 0.061)
    elif k in ("compass", "radar", "reticle"):
        for r in [0.12, 0.22]:
            ring(0.5, 0.5, r)
        for i in range(32):
            a = TAU * i / 32
            line(
                (0.5 + 0.22 * cos(a), 0.5 + 0.124 * sin(a)),
                (0.5 + 0.24 * cos(a), 0.5 + 0.135 * sin(a)),
                fg,
                0.003,
            )
        a = TAU * t if k == "radar" else -1.6 + sin(t * 5) * 0.6
        if k == "reticle":
            line((0.44, 0.5), (0.56, 0.5))
            line((0.5, 0.465), (0.5, 0.535))
            ring(0.5, 0.5, 0.05 * p)
        else:
            line((0.5, 0.5), (0.5 + 0.22 * cos(a), 0.5 + 0.124 * sin(a)), ac, 0.012)
            if k == "compass":
                words(0.5, 0.32, 0.09, s="N")
                line((0.5, 0.5), (0.5 - 0.18 * cos(a), 0.5 - 0.101 * sin(a)), fg)
            else:
                dot(0.59, 0.54, 0.015)
                dot(0.36, 0.46, 0.012)
    elif k == "lower-third":
        box((0.06, 0.68), (0.06 + 0.88 * p, 0.78), (31, 23, 21))
        box((0.06, 0.68), (0.08, 0.78), ac)
        words(0.5 - (1 - p), 0.73)
    elif k == "postcard":
        cv.rectangle(out, pt(0.05, 0.09), pt(0.95, 0.89), fg, max(1, w // 60))
        words(0.5, 0.8, 0.14, font="InstrumentSerif-Italic")
        line((0.25, 0.85), (0.25 + 0.5 * p, 0.85))
    elif k == "viewfinder":
        for a in [0.1, 0.9]:
            for b in [0.12, 0.83]:
                line((a, b), (a + 0.16 * (0.5 - a), b), fg)
                line((a, b), (a, b + 0.12 * (0.5 - b)), fg)
        dot(0.17, 0.17, 0.014 + 0.004 * sin(t * 7))
        words(0.27, 0.17, 0.052, s="REC")
    elif k == "orbit-text":
        for j, ch in enumerate(text[:28]):
            a = TAU * (t + j / max(12, len(text)))
            words(0.5 + 0.37 * cos(a), 0.47 + 0.18 * sin(a), 0.073, s=ch)
    elif k == "behind":
        words(0.5, 0.39 + 0.05 * (1 - p), 0.185, mask=vision.person(f))
    elif k == "extrude":
        for n in range(8, 0, -1):
            words(0.5 + n * 0.004, 0.5 + n * 0.004, 0.16, 1)
        words(0.5, 0.5, 0.16)
    elif k in ("sticker", "speech"):
        if k == "speech":
            box((0.06, 0.23), (0.94, 0.37), ac)
            path([(0.14, 0.36), (0.14, 0.41), (0.23, 0.35)])
        else:
            cv.ellipse(out, pt(0.5, 0.3), pt(0.45, 0.092), 0, 0, 360, ac, -1)
        words(0.5, 0.3, 0.088)
    elif k == "arrow":
        x, y = config.get("target", [0.68, 0.48])
        path([(0.18, 0.28), (0.36, 0.29), (x, y)])
        path([(x - 0.11, y), (x, y), (x, y - 0.06)])
    elif k in ("scribble", "stamp-ring"):
        path(
            [
                (0.5 + 0.38 * cos(i), 0.5 + 0.1 * sin(i) - 0.03 * cos(i))
                for i in np.linspace(0, TAU * 1.1 * p, 90)
            ]
        )
        if k == "stamp-ring":
            words(0.5, 0.5)
            ring(0.5, 0.5, 0.285, ac)
    elif k == "tape":
        cv.fillConvexPoly(
            out,
            np.int32([pt(0.09, 0.56), pt(0.91, 0.52), pt(0.93, 0.63), pt(0.07, 0.66)]),
            ac,
        )
        words(0.5, 0.59, 0.078)
    elif k == "ticker":
        box((0, 0.69), (1, 0.775), ac)
        words(1.3 - 1.6 * t, 0.73, 0.09)
    elif k == "countdown":
        ring(0.5, 0.5, 0.27)
        words(0.5, 0.5, 0.26, s=str(max(1, 3 - int(3 * t))))
    elif k == "equalizer":
        for i in range(36):
            x = 0.1 + i * 0.023
            d = 0.012 + config.get("energy", 0.65) * 0.09 * abs(sin(i * 0.45 + t * 16))
            line((x, 0.72 - d), (x, 0.72 + d), ac if i % 3 else fg, 0.013)
    elif k in ("particles", "sparkles"):
        for x, y, z in np.random.default_rng(32).random((32, 3)):
            y = (y - 0.24 * t) % 1
            r = 0.005 + z * 0.008
            if k == "particles":
                dot(x, y, r, fg)
            else:
                line((x - r, y), (x + r, y), ac, 0.004)
                line((x, y - r), (x, y + r), fg, 0.004)
    elif k in ("speed-lines", "sunburst"):
        for i in range(44):
            a = i * TAU / 44
            d = 0.38 + 0.075 * sin(t * 14 + i * 32) if k == "speed-lines" else 0.22
            line(
                (0.5 + d * cos(a), 0.5 + d * sin(a)),
                (0.5 + 0.82 * cos(a), 0.5 + 0.82 * sin(a)),
                ac if i % 4 else fg,
                0.004 if k == "speed-lines" else 0.017,
            )
        out = mix(f, out, 0.55)
    elif k in ("progress", "chapters"):
        line((0.1, 0.77), (0.9, 0.77), fg, 0.012)
        line((0.1, 0.77), (0.1 + t * 0.8, 0.77), ac, 0.016)
        if k == "chapters":
            for x in [0.1, 0.37, 0.64, 0.9]:
                dot(x, 0.77, 0.018)
            words(0.5, 0.705, 0.07, s="CHAPTER %02d" % (1 + int(t * 3)))
        else:
            words(0.5, 0.72, 0.056, s="%d%%" % (t * 100))
    elif k == "filmstrip":
        for x in [0, 0.923]:
            box((x, 0), (x + 0.078, 1), (12, 12, 12))
            for n in range(15):
                y = (n / 15 + t * 0.12) % 1
                box((x + 0.018, y), (x + 0.06, y + 0.032), fg)
    elif k in ("polaroid", "freeze"):
        still = config.get("still", f)
        if k == "polaroid":
            box((0.17, 0.23), (0.83, 0.73), fg)
            out[int(0.25 * h) : int(0.63 * h), int(0.2 * w) : int(0.8 * w)] = cv.resize(
                still, (int(0.8 * w) - int(0.2 * w), int(0.63 * h) - int(0.25 * h))
            )
            words(0.5, 0.68, 0.06, 1)
        else:
            out = still.copy()
            line((0.33, 0.56), (0.65, 0.44))
            words(0.5, 0.64, 0.11)
    elif k == "subject-tag":
        human = vision.person(f) > 0.55
        if human.mean() > 0.01:
            ys, xs = np.where(human)
            x, y = float(np.median(xs)) / w, float(np.percentile(ys, 2)) / h
        else:
            x, y = config.get("target", [0.5, 0.46])
        tag = max(0.13, y - 0.12)
        line((x, y), (x, tag))
        dot(x, y, 0.012)
        words(np.clip(x, 0.4, 0.6), tag, 0.06)
    else:
        raise KeyError(k)
    return mix(f, out, min(p, 1, (1 - t) * 6))


def recipe(category, name):
    if category == "edit":
        return dict(
            zip(
                ["grade", "camera", "ramp", "transition", "fx", "graphic", "type"],
                CAT[category][name],
                strict=True,
            )
        )
    if name not in CAT[category]:
        raise KeyError(name)
    return {category: name}


def paint(f, t, plan, context):
    if plan.get("grade"):
        f = grade(f, plan["grade"])
    if plan.get("camera"):
        f = camera(f, plan["camera"], t)
    if plan.get("fx"):
        f = effect(f, plan["fx"], t)
    if plan.get("graphic"):
        f = graphic(f, plan["graphic"], t, context)
    if plan.get("type"):
        f = title(f, plan["type"], t, context)
    return f
