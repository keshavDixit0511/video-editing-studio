import cv2 as c, numpy as np, subprocess as sp
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from math import sin, cos, pi

c.setNumThreads(2)
import json, argparse
import reference_motion as motion
from pathlib import Path

root = Path(__file__).resolve().parents[1]
F = str(root / "skills/short-editing/engine/fonts") + "/"
parser = argparse.ArgumentParser(
    description="Apply Shukrana to a pre-cut reel. Timing scales to the video."
)
parser.add_argument("video")
parser.add_argument("output", type=Path)
parser.add_argument(
    "--config", type=Path, default=root / "templates/shukrana/style.json"
)
parser.add_argument("--music")
args = parser.parse_args()
if args.output.exists():
    parser.error("Choose an unused output path")
cfg = json.loads(args.config.read_text())
rows = []
for cue in cfg["captions"]:
    a, b, top, txt, y, s = [
        cue[k] for k in ("start", "end", "top", "text", "y", "size")
    ]
    if not (
        0 <= a < b <= 45
        and 270 <= y <= 1624
        and 20 <= s <= 165
        and (not rows or rows[-1][1] <= a)
    ):
        parser.error("Check caption order, times, size or position")
    rows.append((a, b, top, txt, y, s))
duration = float(
    sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=duration",
            "-of",
            "csv=p=0",
            args.video,
        ]
    )
)
count = max(1, round(duration * 24))


def prep(i, r):
    a, b, top, txt, y, s = r
    im = Image.new("RGBA", (1080, 540))
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(F + "InstrumentSerif-Italic.ttf", s)
    small = ImageFont.truetype(F + "InstrumentSerif-Regular.ttf", 73)
    gold = cfg["gold"]
    ivory = cfg["ivory"]
    sign = txt[-1] if txt.endswith(("🤍", "✨")) else ""
    if sign:
        txt = txt[:-1].rstrip()
    w = font.getlength(txt)
    if w > 890:
        font = font.font_variant(size=max(1, int(s * 890 / w)))
        w = font.getlength(txt)
    if small.getlength(top) > 890:
        small = small.font_variant(size=max(1, int(73 * 890 / small.getlength(top))))
    if not top and not txt and not sign:
        return np.array(im)
    if top:
        d.text(
            (540, 209),
            top,
            font=small,
            anchor="mm",
            fill=ivory,
            stroke_width=1,
            stroke_fill=ivory,
        )
    ty = 303 if top else 259
    d.text(
        (540 - (s * 0.37 if sign else 0), ty),
        txt,
        font=font,
        anchor="mm",
        fill=gold if top or i == 9 else ivory,
        stroke_width=1,
        stroke_fill=gold if top or i == 9 else ivory,
    )
    if sign:
        icon = Image.new("RGBA", (150, 150))
        ImageDraw.Draw(icon).text(
            (75, 75),
            sign,
            font=ImageFont.truetype(
                "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109
            ),
            anchor="mm",
            embedded_color=True,
        )
        im.alpha_composite(
            icon.resize((int(s * 0.74),) * 2),
            (int(540 + w / 2 - s * 0.28), int(ty - s * 0.37)),
        )
    if i in [0, 4, 9]:
        ly = ty + int(s * 0.79)
        for t in (-1, 1):
            d.line((540 + 18 * t, ly, 540 + 94 * t, ly), fill=gold, width=2)
        d.polygon([(540, ly - 10), (546, ly), (540, ly + 10), (534, ly)], fill=gold)
    mask = im.getchannel("A")
    shadow = Image.new("RGBA", im.size, (22, 8, 3))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(7)))
    layer = Image.new("RGBA", im.size)
    for j in range(3):
        layer.alpha_composite(shadow, (0, 4))
    layer.alpha_composite(im)
    return np.array(layer)[:, :, [2, 1, 0, 3]].copy()


layers = [prep(i, r) for i, r in enumerate(rows)]
Y, X = np.mgrid[:540, :1080].astype("float32")
fog = np.exp(-(((Y - 270) / 174) ** 2) - ((X - 540) / 510) ** 4) * 0.58


def ease(x):
    x = max(0, min(x, 1))
    return x * x * (3 - 2 * x)


def frame(b, n):
    t = n * 45 / count
    for i, (a, z, top, txt, y, s) in enumerate(rows):
        if a <= t < z:
            p = ease((t - a + 0.035) / (0.23 if i == 0 else 0.38))
            q = ease((z - t) / 0.25)
            y += round(26 * (1 - p))
            area = b[y - 270 : y + 270]
            lay = layers[i]
            alpha = c.multiply(lay[:, :, 3], p * q, dtype=c.CV_8U)
            dim = (fog * (p * q) * 255).astype("uint8")
            area[:] = c.multiply(
                area, c.cvtColor(255 - dim, c.COLOR_GRAY2BGR), scale=1 / 255
            )
            m = c.cvtColor(alpha, c.COLOR_GRAY2BGR)
            area[:] = c.add(
                c.multiply(area, 255 - m, scale=1 / 255),
                c.multiply(lay[:, :, :3], m, scale=1 / 255),
            )
    if 33.8 < t < 41.1:
        p = ease((t - 33.8) / 0.5) * ease((41.1 - t) / 0.6)
        for y in [441, 1477]:
            line = b[y : y + 3]
            line[:] = c.addWeighted(
                line, 1 - 0.79 * p, np.full_like(line, (157, 213, 251)), 0.79 * p, 0
            )
    for k, mid in enumerate(cfg["leaks"]):
        u = (t - mid) / 0.57
        if abs(u) < 1:
            yy, xx = np.mgrid[:192, :108].astype("float32")
            if k % 2:
                xx = 108 - xx
            glow = (
                np.exp(
                    -(((xx + 12 - u * 39 - yy * 0.15) / 34) ** 2)
                    - ((yy - 85) / 118) ** 2
                )
                * cos(u * pi / 2) ** 2
            )
            b = c.add(
                b,
                c.resize(
                    (glow[:, :, None] * [32, 66, 98]).astype("uint8"), (1080, 1920)
                ),
            )
    if t > 41.2 or 16.6 < t < 21:
        a = 41.2 if t > 41.2 else 16.6
        rng = np.random.default_rng(45)
        for x, y, ph in rng.random((27, 3)):
            amp = (
                sin((t - a) * 1.65 + ph * 10) ** 8
                * ease((t - a) / 0.6)
                * ease((a + 3.8 - t) / 0.5)
            )
            if amp < 0.05:
                continue
            xx = int(42 + x * 990 + 12 * sin(t + ph))
            yy = int(185 + y * 1400 - 28 * (t - a))
            tile = b[yy - 13 : yy + 14, xx - 13 : xx + 14]
            if tile.shape[:2] != (27, 27):
                continue
            g, h = np.mgrid[-13:14, -13:14]
            glow = np.exp(-(g * g + h * h) / 36) * 0.43 + np.exp(-(g * g + h * h) / 4)
            tile[:] = c.add(
                tile,
                np.clip(glow[:, :, None] * [104, 194, 250] * amp, 0, 255).astype(
                    "uint8"
                ),
            )
    return b


grade = "eq=contrast=1.035:saturation=0.94:brightness=-0.009,colorbalance=rs=-.012:bs=.022:rh=.035:bh=-.042,unsharp=5:5:0.22"
duration = count / 24
plan = cfg.get("motion")
panel_start = panel_end = -1
if plan is not None:
    plan = dict(plan, cuts=[])
    yy, xx = np.mgrid[:1920, :1080].astype("float32")
    xx /= 1080
    yy /= 1920
    if plan.get("panel"):
        start, end = plan["panel"]
        if not 0 <= start < end < 1080:
            parser.error("Panel frames must satisfy 0 <= start < end < 1080")
        panel_start, panel_end = [
            min(count - 1, round(v * count / 1080)) for v in (start, end)
        ]


def move(b, n):
    if plan is None:
        return b

    def get(j, t, z):
        if z == 1:
            return b
        return c.warpAffine(b, c.getRotationMatrix2D((540, 960), 0, z), (1080, 1920))

    return motion.compose(plan, n * 1080 / count, get, False, xx, yy)


def panel(left, right, n):
    u = motion.ease((n - panel_start) / (panel_end - panel_start))
    d = np.abs(xx - 0.5 + 0.13 * (yy - 0.5)) - 0.59 * u
    mask = c.cvtColor(np.clip(127 - d * 8000, 0, 255).astype("uint8"), c.COLOR_GRAY2BGR)
    img = c.add(
        c.multiply(left, 255 - mask, scale=1 / 255),
        c.multiply(right, mask, scale=1 / 255),
    )
    img[np.abs(d) < 0.0018] = [153, 218, 255]
    return img


grade = (
    "fps=24,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"
    + ("," + grade if plan is None else "")
)
decode = [
    "ffmpeg",
    "-v",
    "error",
    "-threads",
    "2",
    "-i",
    args.video,
    "-filter_threads",
    "2",
    "-vf",
    grade,
    "-f",
    "rawvideo",
    "-pix_fmt",
    "bgr24",
    "-",
]
encode = "ffmpeg -v error -n -f rawvideo -s 1080x1920 -pix_fmt bgr24 -r 24 -i -".split()
encode += [
    "-i",
    args.music or args.video,
    "-map",
    "0:v",
    "-map",
    "1:a:0" if args.music else "1:a:0?",
    "-filter_threads",
    "2",
    "-vf",
    f"fade=out:st={duration*.98444}:d={duration*.01533}",
]
encode += "-c:v libx264 -threads 4 -preset veryfast -crf 17 -maxrate 16M -bufsize 24M -pix_fmt yuv420p -c:a aac -b:a 256k -movflags +faststart".split()
encode += ["-t", str(duration), str(args.output)]
with sp.Popen(decode, stdout=sp.PIPE) as src, sp.Popen(encode, stdin=sp.PIPE) as dst:
    try:
        for n in range(count):
            data = src.stdout.read(1080 * 1920 * 3)
            if not data and n == count - 1 and n:
                data = prev
            if len(data) != 1080 * 1920 * 3:
                raise RuntimeError("Incomplete video frame")
            prev = data
            b = np.frombuffer(data, np.uint8).reshape(1920, 1080, 3).copy()
            if panel_start < panel_end:
                if n == panel_start:
                    left = b.copy()
                if panel_start < n < panel_end:
                    continue
                if n == panel_end:
                    for k in range(panel_start + 1, panel_end):
                        dst.stdin.write(frame(panel(left, b, k), k))
            dst.stdin.write(frame(move(b, n), n))
        dst.stdin.close()
        while src.stdout.read(65536):
            pass
        if dst.wait() or src.wait():
            raise RuntimeError("FFmpeg failed")
    finally:
        src.stdout.close()
