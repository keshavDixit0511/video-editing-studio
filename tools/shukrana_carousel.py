"""Render a pre-cut 45 second portrait reel with the Studio 3 compositing tools."""

import argparse, json, subprocess as sp
from math import pi, sin
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from v3.scan import ROOT
from v3.layers import Matte
from v3.render import composite
from creative import transform
from carousel_layout import analyze

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input")
parser.add_argument("output")
parser.add_argument("--audio", help="Optional replacement audio source")
parser.add_argument("--burn-reference", help="Original Amber Burn clip")
parser.add_argument("--config", default=ROOT / "templates/shukrana-carousel/style.json")
parser.add_argument(
    "--preview", type=float, help="Write one JPEG or PNG at this second"
)
args = parser.parse_args()
if Path(args.output).exists():
    parser.error("Choose a new output path")
cfg = json.loads(Path(args.config).read_text())
if (
    not 0 <= cfg["start"] < cfg["end"] <= 45
    or len(cfg["samples"]) != 7
    or len(cfg["text"]) != 27
):
    parser.error("Invalid timing or slot count")
if not 241 <= cfg["center_y"] <= 1690:
    parser.error("Carousel outside canvas")


def frame(v, sec):
    if not 0 <= sec < 45:
        parser.error("Sample outside 45 second timeline")
    v.set(1, round(sec * v.get(5)))
    ok, b = v.read()
    if not ok:
        parser.error(f"Cannot read frame at {sec}s")
    return cv.resize(b, (1080, 1920))


F = ROOT / "skills/short-editing/engine/fonts"
cv.setNumThreads(2)
matte = Matte()
if args.burn_reference:
    ref = cv.VideoCapture(args.burn_reference)
    ref.set(1, 46)
    ok, img = ref.read()
    ref.release()
    if not ok:
        parser.error("Missing reference frame 46")
    fire = cv.resize(cv.resize(img, (540, 960))[:, :145], (1380, 1920))
else:
    y, x = np.mgrid[:1920, :1380].astype("f")
    glow = np.exp(-(((x + 0.72 * y - 1830) / 480) ** 2))
    fire = np.stack([39 + 30 * glow, 10 + 120 * glow, 37 + 218 * glow], axis=-1).astype(
        "uint8"
    )
cards = []
v = cv.VideoCapture(args.input)
if not v.isOpened() or v.get(5) <= 0 or v.get(7) / v.get(5) < 44.99:
    parser.error("Supply at least 45 seconds of video")
if abs(v.get(3) / v.get(4) - 9 / 16) > 0.01:
    parser.error("Use 9:16 footage")
x, y, w, h = cfg["crop"]
if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1080 or y + h > 1920:
    parser.error("Invalid crop")
for sec in cfg["samples"]:
    pic = frame(v, sec)[y : y + h, x : x + w]
    card = cv.copyMakeBorder(
        cv.resize(pic, (352, 264), interpolation=cv.INTER_AREA),
        9,
        21,
        9,
        9,
        cv.BORDER_CONSTANT,
        value=(235, 249, 255),
    )
    cards.append(cv.cvtColor(card, cv.COLOR_BGR2BGRA))
v.release()


def album(b, t):
    u = (t - cfg["start"]) / (cfg["end"] - cfg["start"])
    fade = min(1, u * 10, (1 - u) * 10)
    if fade <= 0 or not card_scale:
        return
    pos = 5 * u - 0.098 * sin(10 * pi * u)
    for j in sorted(range(-2, 9), key=lambda j: -abs(j - pos)):
        dx = j - pos
        if abs(dx) > 2:
            continue
        x = 540 + dx * 379
        y = 1291 + 19 * min(1, dx**2) + (0 if auto else 90 * (1 - fade))
        m = cv.getRotationMatrix2D(
            (185, 147), -5 * dx, card_scale * (1.06 - 0.17 * min(1, dx**2))
        )
        m[:, 2] += [x - 185, y - 147 - 1050]
        layer = cv.warpAffine(cards[j % 7], m, (1080, 460))
        layer[:, :, 3] = (layer[:, :, 3] * fade).astype("uint8")
        region = b[center - 241 : center + 219]
        shadow = cv.GaussianBlur(
            cv.warpAffine(
                layer[:, :, 3], np.float32([[1, 0, 0], [0, 1, 9]]), (1080, 460)
            ),
            (29, 29),
            9,
        )
        region[:] = composite(
            cv.multiply(
                region, cv.cvtColor(255 - shadow // 2, cv.COLOR_GRAY2BGR), scale=1 / 255
            ),
            layer,
        )


R = "#dc1735"
W = "#fff9eb"
Y = "#ffdb54"


@lru_cache(None)
def label(s, w, h, c, font):
    im = Image.new("RGBA", (4500, 470))
    emoji = font == "e"
    f = ImageFont.truetype(
        (
            "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
            if emoji
            else str(F / (font + ".ttf"))
        ),
        109 if emoji else 270,
    )
    ImageDraw.Draw(im).text(
        (10, 5), s, font=f, fill=c, embedded_color=emoji, anchor="lt"
    )
    im = im.crop(im.getbbox()).resize((w, h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (w + 48, h + 48))
    shadow = Image.new("RGBA", canvas.size)
    shadow.paste((15, 6, 6, 225), (24, 32, w + 24, h + 32))
    mask = Image.new("L", canvas.size)
    mask.paste(im.getchannel("A"), (24, 32))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(7)))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(im, (24, 24))
    return cv.cvtColor(np.array(canvas), cv.COLOR_RGBA2BGRA)


def ramp(x):
    return 1 - (1 - min(1, max(0, x))) ** 3


S = "InstrumentSerif-Regular"
I = "InstrumentSerif-Italic"
A = "ArchivoBlack"


def shot(b, ctx):
    i = ctx["i"]
    t = i / 24
    if 1.85 < t < 5.3:
        j = int((t - 1.85) / 0.56)
        z = [1, 1.46, 1.2, 1.7, 1.14, 1.38, 1][j]
        b = transform(
            b, z + 0.04 * ((t - 1.85) % 0.56), 0, (z - 1) * 0.24 * (-1) ** j, 0
        )
    for at, scale in [
        (0, 0.21),
        (1.75, 0.26),
        (5.32, 0.37),
        (16.65, 0.16),
        (26.2, 0.28),
        (30, 0.15),
        (41.32, 0.23),
    ]:
        u = max(0, 1 - abs(t - at) / 0.28) ** 2
        if u:
            b = transform(b, 1 + scale * u, 0, scale * u * 0.34, 0)
    if 5.08 < t < 6.38:
        x = int(300 * (t - 5.08) / 1.3)
        a = sin(pi * (t - 5.08) / 1.3) ** 2
        b = cv.addWeighted(b, 1 - 0.94 * a, fire[:, x : x + 1080], a, 0)
    if "bounds" not in ctx and cfg["start"] < t < cfg["end"]:
        album(b, t)
    occ = None

    def line(s, y, w, h, c=W, font=S, start=0, back=False, x=540):
        nonlocal occ
        u = ramp((t - start + 0.045) / (0.21 if font == A else 0.31))
        if not u:
            return
        l = label(s, w, h, c, font).copy()
        if font == A:
            z = 1 + 0.24 * (1 - u)
            l = cv.resize(l, None, fx=z, fy=z)
        a = int(y + h / 2 - l.shape[0] / 2 + 45 * (1 - u))
        d = int(x - l.shape[1] / 2)
        r = max(0, a)
        q = max(0, d)
        roi = b[r : a + len(l), q : d + l.shape[1]]
        l = l[r - a : r - a + len(roi), q - d : q - d + roi.shape[1]]
        if "bounds" in ctx:
            ctx["bounds"].append((r, r + len(l)))
            return
        alpha = u
        if back:
            if occ is None:
                occ = cv.resize(matte(cv.resize(b, (270, 480))), (1080, 1920))
            alpha = u * (1 - occ[r : r + len(roi), q : q + roi.shape[1]])
        l[:, :, 3] = l[:, :, 3] * alpha
        roi[:] = composite(roi, l)

    if t < 1.5:
        line(cfg["text"][0], 184, 942, 216, R, A, 0, True)
        line(cfg["text"][1], 414, 946, 258, W, A, 0.22, True)
    elif t < 5.3:
        line(cfg["text"][2], 831, 306, 73, W, I, 1.5)
        line(cfg["text"][3], 928, 681, 98, W, S, 1.59)
    elif t < 11:
        line(cfg["text"][4], 840, 281, 100, W, S, 5.3)
        line(cfg["text"][5], 962, 358, 101, W if t < 6.4 else Y, I, 5.57)
    elif 16.6 <= t < 21:
        line(cfg["text"][6], 150, 192, 108, W, I, 16.6)
        line(cfg["text"][7], 288, 990, 325, R, A, 17.17, True)
        line(cfg["text"][8], 1006, 515, 99, W, S, 18.33)
    elif 21 <= t < 26.1:
        line(cfg["text"][9], 132, 336, 89, W, I, 21)
        line(cfg["text"][10], 251, 972, 356, W, A, 21.61, True)
        line(cfg["text"][11], 998, 179, 100, W, S, 22.54)
    elif 26.1 <= t < 30:
        line(cfg["text"][12], 143, 456, 107, W, I, 26.1)
        line(cfg["text"][13], 276, 984, 363, R, A, 26.42, True)
        line(cfg["text"][14], 1168, 711, 122, W, S, 27.42)
    elif 30 <= t < 33.6:
        line(cfg["text"][15], 158, 92, 87, W, I, 30)
        line(cfg["text"][16], 270, 1014, 287, W, A, 30.17, True)
        line(cfg["text"][17], 1125, 347, 116, W, I, 30.95)
    elif 33.6 <= t < 37:
        line(cfg["text"][18], 187, 242, 96, W, I, 33.6)
        line(cfg["text"][19], 311, 916, 275, R, A, 33.93, True)
        line(cfg["text"][20], 1512, 315, 124, W, I, 34.51)
    elif 37 <= t < 41.2:
        line(cfg["text"][21], 171, 423, 105, W, I, 37)
        line(cfg["text"][22], 296, 755, 312, W, A, 37.5, True)
        line(cfg["text"][23], 1500, 240, 108, W, I, 38.15, x=475)
        line(cfg["text"][24], 1516, 93, 89, W, "e", 38.24, x=678)
    elif t >= 41.2:
        line(cfg["text"][25], 348, 1004, 432, R, A, 41.2, True)
        line(cfg["text"][26], 211, 112, 112, W, "e", 41.5)
    if i > 1058 and "bounds" not in ctx:
        b = cv.convertScaleAbs(b, alpha=(1079 - i) / 21)
    return b


auto = cfg.get("auto_place", True)
center, card_scale = (
    analyze(args.input, cfg, shot, ROOT) if auto else (cfg["center_y"], 1)
)
if args.preview is not None:
    v = cv.VideoCapture(args.input)
    if not cv.imwrite(
        args.output, shot(frame(v, args.preview), {"i": round(args.preview * 24)})
    ):
        raise OSError(args.output)
    v.release()
else:
    decode = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        args.input,
        "-vf",
        "fps=24,scale=1080:1920",
        "-frames:v",
        "1080",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    encode = (
        "ffmpeg -v error -n -f rawvideo -s 1080x1920 -pix_fmt bgr24 -r 24 -i - -i".split()
        + [
            args.audio or args.input,
            "-map",
            "0:v",
            "-map",
            "1:a:0" if args.audio else "1:a:0?",
        ]
        + "-t 45 -c:a aac -b:a 192k -c:v libx264 -threads 4 -preset veryfast -crf 17 -maxrate 16M -bufsize 24M -pix_fmt yuv420p -movflags +faststart".split()
        + [args.output]
    )
    with sp.Popen(decode, stdout=sp.PIPE) as dec, sp.Popen(
        encode, stdin=sp.PIPE
    ) as enc:
        for i in range(1080):
            raw = dec.stdout.read(1080 * 1920 * 3)
            b = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3).copy()
            enc.stdin.write(shot(b, {"i": i}).tobytes())
    if dec.returncode or enc.returncode:
        raise RuntimeError("FFmpeg failed")
