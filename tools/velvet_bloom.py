"""Render the Velvet Bloom floral double exposure on a new portrait."""

import argparse
import json
import subprocess as sp
import warnings
from functools import lru_cache as cache
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as c
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "templates/velvet-bloom"
PROFILES = {"9:16": (1080, 1920), "4:3": (1440, 1080)}
SAMPLES = 123
FPS = 30
FRAMES = 264


def load_style(path):
    cfg = json.loads(path.read_text())
    cuts = cfg["cuts"]
    if (
        (cfg["fps"], cfg["frames"]) != (FPS, FRAMES)
        or len(cuts) != 25
        or cuts[0] != 0
        or cuts[-1] != FRAMES
        or not all(isinstance(i, int) for i in cuts)
        or min(np.diff(cuts)) <= 0
    ):
        raise ValueError("Expected 24 increasing shot intervals covering frames 0–264")
    timing = np.array(cfg["retime"], float)
    if (
        timing.ndim != 2
        or timing.shape[0] < 2
        or timing.shape[1] != 2
        or not np.isfinite(timing).all()
        or not np.array_equal(timing[[0, -1]], [[0, 0], [264, 122]])
        or (np.diff(timing, axis=0) <= 0).any()
    ):
        raise ValueError("Retime must increase from [0,0] to [264,122]")
    if not 0 <= cfg["strength"] <= 2:
        raise ValueError("Strength must be between 0 and 2")
    for ratio, size in PROFILES.items():
        p = cfg["aspects"][ratio]
        w, h = p["canvas"]
        if tuple(p["size"]) != size or w * size[1] != h * size[0] or min(w, h) < 64:
            raise ValueError("Incorrect output size or canvas for " + ratio)
        for row in [p["x"], p["y"], p["scale"], cfg["intensity"]]:
            if len(row) != 10 or not np.isfinite(row).all():
                raise ValueError("Expected ten finite values per flower parameter")
        if (
            min(p["scale"]) <= 0
            or min(cfg["intensity"]) < 0
            or not 0 < p["eye_height"] < 1
        ):
            raise ValueError("Invalid placement or intensity")
    return cfg


def flowers():
    atlas = c.imread(str(PACK / "flowers.png"))
    if atlas is None or atlas.shape != (2880, 1536, 3):
        raise ValueError("Expected ten 768 × 576 flowers in flowers.png")
    return [
        tile.astype("f") for row in np.split(atlas, 5) for tile in np.hsplit(row, 2)
    ]


def decode(path, start):
    # FFmpeg applies phone rotation and samples variable-rate input on a fixed grid.
    capture = c.VideoCapture(str(path))
    ok, im = capture.read()
    capture.release()
    if not ok:
        raise ValueError("Cannot read input video")
    h, w = im.shape[:2]
    scale = min(1, 1280 / max(w, h))
    w, h = round(w * scale), round(h * scale)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-ss",
        str(start),
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-vf",
        f"fps=24,scale={w}:{h}",
        "-frames:v",
        str(SAMPLES),
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    frames = []
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        while block := proc.stdout.read(h * w * 3):
            frames.append(np.frombuffer(block, np.uint8).reshape(h, w, 3))
        if proc.wait():
            raise ValueError("Video decode failed")
    if len(frames) < 2:
        raise ValueError("Choose a start time with at least two frames remaining")
    return frames


def landmarks(frames, model):
    h, w = frames[0].shape[:2]
    scale = min(1, 848 / max(w, h))
    sw, sh = round(w * scale), round(h * scale)
    pw, ph = (-sw) % 32, (-sh) % 32
    points = np.full((len(frames), 3), np.nan)
    if not model.is_file():
        warnings.warn(
            "Install YuNet with bash tools/setup-vision.sh for face tracking."
        )
        return points
    net = c.FaceDetectorYN.create(str(model), "", (sw + pw, sh + ph), 0.55)
    previous = None
    for i, im in enumerate(frames):
        small = c.resize(im, (sw, sh), interpolation=c.INTER_AREA)
        boxes = net.detect(c.copyMakeBorder(small, 0, ph, 0, pw, c.BORDER_REPLICATE))[1]
        if boxes is None or not len(boxes):
            continue
        # Prefer the largest portrait, then favour continuity through a second face.
        centers = boxes[:, :2] + boxes[:, 2:4] / 2
        score = boxes[:, 2] * boxes[:, 3]
        if previous is not None:
            score = score / (
                1
                + (
                    np.linalg.norm(centers - previous, axis=1)
                    / max(1, boxes[:, 3].max())
                )
                ** 2
            )
        choice = score.argmax()
        previous = centers[choice]
        box = boxes[choice]
        fh = box[3]
        eyes = (box[4:6] + box[6:8]) / 2
        mouth = (box[10:12] + box[12:14]) / 2
        pos = 0.7 * eyes + 0.3 * (mouth - [0, 0.367 * fh])
        points[i] = [*pos, fh]
    return points / scale


def track(points, w, h):
    valid = np.flatnonzero(np.isfinite(points).all(axis=1))
    if not len(valid):
        warnings.warn("No face detected. Using centered framing.")
        return np.tile([w / 2, h / 2], (len(points), 1)), None
    xy = np.column_stack(
        [
            np.interp(np.arange(len(points)), valid, col[valid])
            for col in points[:, :2].T
        ]
    )
    base = gaussian_filter1d(xy, 0.88, axis=0)
    return 0.79 * base + 0.21 * gaussian_filter1d(base, 4.1, axis=0), float(
        np.median(points[valid, 2])
    ) / 191


def framing(t, p, center, scale, w, h):
    # Match the original face scale, reducing the field of view at source edges.
    aspect = p["size"][1] / p["size"][0]
    end = ease((t - 95) / 133)
    initial, push, pull = p["crop_width"]
    span = initial + push * ease(t / 100) + pull * end
    limit = min(w - 1, (h - 1) / aspect)
    if scale is None:
        span = limit
        x, y = center
    else:
        span = min(limit, span * scale)
        offset, drift = p["center_offset"]
        x = center[0] + (offset + drift * end) * scale
        y = center[1] + (0.5 - p["eye_height"]) * span * aspect
    half = span * 0.5
    return (
        float(np.clip(x, half, w - 1 - half)),
        float(np.clip(y, half * aspect, h - 1 - half * aspect)),
        float(span),
    )


class Portrait:
    def __init__(self, frames, points, cfg):
        self.frames = frames
        self.h, self.w = frames[0].shape[:2]
        self.centers, self.scale = track(points, self.w, self.h)
        output, source = np.array(cfg["retime"]).T
        self.speed = PchipInterpolator(output, source * (len(frames) - 1) / 122)
        self.dis = c.DISOpticalFlow_create(c.DISOPTICAL_FLOW_PRESET_MEDIUM)
        # Cache just the neighbouring frames, including during two-aspect renders.
        self.flow = cache(2)(self.flow)

    def flow(self, i):
        gray = []
        for im in self.frames[i : i + 2]:
            gray.append(c.cvtColor(im, c.COLOR_BGR2GRAY))
        f = self.dis.calc(gray[0], gray[1], None)
        b = self.dis.calc(gray[1], gray[0], None)
        return c.addWeighted(f, 0.5, b, -0.5, 0)

    def sample(self, t, x, y, p):
        pos = float(self.speed(t))
        i = min(int(pos), len(self.frames) - 2)
        a = pos - i
        center = (1 - a) * self.centers[i] + a * self.centers[i + 1]
        cx, cy, span = framing(t, p, center, self.scale, self.w, self.h)
        xx = x * span + cx
        yy = y * (span * y.shape[0] / y.shape[1]) + cy

        def read(k, X, Y):
            return c.remap(
                self.frames[k], X, Y, c.INTER_CUBIC, borderMode=c.BORDER_REPLICATE
            )

        if 0.035 < a < 0.965:
            u, v = c.split(c.remap(self.flow(i), xx, yy, c.INTER_LINEAR))
            return c.addWeighted(
                read(i, xx - u * a, yy - v * a),
                1 - a,
                read(i + 1, xx + u * (1 - a), yy + v * (1 - a)),
                a,
                0,
            )
        return read(round(pos), xx, yy)


def clamp(x):
    return float(np.clip(x, 0, 1)) if np.isscalar(x) else np.clip(x, 0, 1)


def ease(x):
    a = clamp(x)
    return a * a * (3 - 2 * a)


def blur(im, r):
    return c.GaussianBlur(im, (0, 0), r)


@cache(6)
def coords(w, h):
    y, x = np.mgrid[:h, :w].astype("f")
    x = (x + 0.5) / w - 0.5
    y = (y + 0.5) / h - 0.5
    rad = (x / 0.56) ** 2 + ((y + 0.035) / 0.63) ** 2
    vign = 1 - 0.39 * clamp(rad) ** 1.4 - 0.17 * clamp(rad - 1)
    return x, y, vign


@cache(3)
def curve(j):
    xp = [0, 16, 32, 60, 90, 128, 160, 190, 220, 245, 255]
    ys = [
        [6, 12, 18, 30, 44, 70, 99, 130, 164, 194, 208],
        [6, 12, 18, 32, 52, 86, 116, 151, 187, 215, 228],
        [9, 16, 23, 40, 69, 114, 153, 192, 225, 246, 253],
    ]
    return np.interp(np.arange(256), xp, ys[j]).astype(np.uint8)


def grade(pic, x, y, vig, v):
    # window rolloff / diffuse falloff
    w = pic.shape[1]
    b, g, r = c.split(pic)
    key = clamp((b.astype("f") - 173) / 80) * clamp((g.astype("f") - 196) / 46)
    key *= clamp((x * x + ((y + 0.05) * (1.08 if v else 0.52)) ** 2 - 0.045) * 13)
    key = blur(c.resize(key, (180, 180)), 3)
    gain = vig * (1 - 0.14 * c.resize(key, (w, pic.shape[0])))
    # warm split-tone
    img = c.merge([c.LUT(ch, curve(j)) for j, ch in enumerate([b, g, r])])
    sh = c.resize(img, (w // 3, pic.shape[0] // 3), interpolation=c.INTER_AREA)
    sm = c.resize(blur(sh, 1.9), (w, pic.shape[0]))
    img = c.addWeighted(img, 1.39, sm, -0.39, 0)
    img = img.astype("f") * gain[:, :, None]
    return img


def overlay(k, t, x, y, v, cfg, preset, blooms):
    cuts = cfg["cuts"]
    j = k % 10
    phase = float(clamp((t - cuts[k]) / (cuts[k + 1] - cuts[k])))
    p = phase - 0.5
    wx = preset["scale"][j]
    dx = preset["x"][j]
    dy = preset["y"][j]
    if v:
        if k > 9:
            dx -= 0.06
        if k == 21:
            dx += 0.26
            dy += 0.04
    wx *= 1 + 0.09 * p
    theta = p * 0.062 * (-1 if j % 2 else 1)
    xx = (x - dx - 0.017 * p) * (768 / wx)
    yy = (y - dy + 0.024 * p) * ((768 * 16 / 9 if v else 576) / wx)
    fx = xx + theta * yy + 384
    fy = yy - theta * xx + 288
    f = c.remap(blooms[j], fx, fy, c.INTER_LINEAR)
    if v:
        edge = ease((288 - np.abs(fy - 288)) / 64) * ease((384 - np.abs(fx - 384)) / 36)
        f *= edge[:, :, None]
    if j in (3, 4, 5, 7, 8, 9) and phase < 0.18:
        coef = 0.58 * (1 - phase / 0.18)
        f = c.addWeighted(
            f,
            1 - coef,
            c.resize(blur(c.resize(f, (120, 120)), 3), (x.shape[1], x.shape[0])),
            coef,
            0,
        )
    amp = cfg["intensity"][j]
    if k == 0:
        amp = 0.74 + 0.51 * phase
    if k == 9 or k == 19:
        amp *= 1 - ease((phase - 0.47) / 0.48)
    if k == 20:
        amp *= 0.7
    if k == 23:
        amp *= 1 - ease((phase + 0.07) / 0.75)
    # negative space across eyes
    eye = np.exp(
        -(((x - 0.032) / (0.245 if v else 0.228)) ** 2)
        - ((y + 0.135) / (0.052 if v else 0.078)) ** 2
    )
    if v and j == 0 and k == 0:
        amp *= 1.26
    lip = np.exp(
        -(((x - 0.022) / (0.195 if v else 0.159)) ** 2)
        - ((y - (0.047 if v else 0.158)) / (0.069 if v else 0.096)) ** 2
    )
    protect = 1 - (0.53 if v else 0.49) * eye - (0.35 if v else 0.25) * lip
    return f * (cfg["strength"] * amp * protect)[:, :, None]


dust = [
    np.outer(a, a).astype("f")[:, :, None]
    for a in [np.exp(-((np.arange(-8, 9) / d) ** 2)) for d in (0.82, 1.25, 1.65, 2.55)]
]


def edit(t, portrait, cfg, ratio, blooms):
    p = cfg["aspects"][ratio]
    w, h = p["canvas"]
    x, y, vig = coords(w, h)
    v = ratio == "9:16"
    face = portrait.sample(t, x, y, p)
    cuts = cfg["cuts"]
    img = grade(face, x, y, vig, v)
    reveal = float(ease((t - 3) / 19))
    img = img * reveal + np.array([11, 11, 12], dtype="f") * (1 - reveal)
    k = np.searchsorted(cuts, t, side="right") - 1
    f = overlay(k, t, x, y, v, cfg, p, blooms)
    # Screen against softly crushed negative
    out = img + (1 - img / 263) * f
    # halation
    low = c.resize(out, (128, 160 if v else 96), interpolation=c.INTER_AREA)
    glow = blur(np.maximum(low - 147, 0), 3)
    out += c.resize(glow, (w, h)) * 0.14
    # sparse film dust, drifting below the surface
    seed = np.random.default_rng(108 + t // 4)
    for j in range(13):
        px, py, op, sz = seed.random(4)
        if 0.24 < px < 0.76 and 0.18 < py < 0.72:
            continue
        xc = int(w * px + (t % 4) * 0.71)
        yc = int(h * py - (t % 4) * 0.42)
        if 9 < xc < w - 10 and 9 < yc < h - 10:
            out[yc - 8 : yc + 9, xc - 8 : xc + 9] += (
                dust[int(sz * 4)]
                * (op * 48 + 7)
                * (0.63 + 0.35 * np.sin((t % 4) * 1.04))
            )
    out *= 1 - ease((t - 246) / 17)
    return np.clip(out, 0, 255).astype("uint8")


def has_audio(path):
    return bool(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(path),
            ]
        ).strip()
    )


def encoder(path, p, audio, offset):
    w, h = p["canvas"]
    ow, oh = p["size"]
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-filter_threads",
        "2",
        "-f",
        "rawvideo",
        "-pixel_format",
        "bgr24",
        "-video_size",
        f"{w}x{h}",
        "-framerate",
        str(FPS),
        "-i",
        "-",
    ]
    if audio:
        cmd += [
            "-ss",
            str(offset),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-af",
            "apad,atrim=end=8.8,volume=-1.15dB,afade=t=in:d=0.02,afade=t=out:st=8.16:d=0.64",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
        ]
    cmd += [
        "-t",
        "8.8",
        "-vf",
        f"scale={ow}:{oh}:flags=lanczos:out_color_matrix=bt709,format=yuv420p,noise=c0s=5:c0f=t+u,setsar=1",
        "-colorspace",
        "bt709",
        "-color_range",
        "tv",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libx264",
        "-crf",
        "15",
        "-preset",
        "fast",
        "-threads",
        "3",
        "-movflags",
        "+faststart",
        "-metadata",
        "title=Velvet Bloom",
        str(path),
    ]
    return sp.Popen(cmd, stdin=sp.PIPE)


def destinations(out, aspect, preview):
    suffixes = {".jpg", ".png"} if preview is not None else {".mp4"}
    if out.suffix.lower() not in suffixes:
        raise ValueError("Expected " + "/".join(sorted(suffixes)) + " output")
    if aspect == "both":
        return {
            key: out.with_name(out.stem + "-" + key.replace(":", "x") + out.suffix)
            for key in PROFILES
        }
    return {aspect: out}


def render(args):
    cfg = load_style(args.config)
    targets = destinations(args.output.resolve(), args.aspect, args.preview)
    for path in targets.values():
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}")
        path.parent.mkdir(exist_ok=True, parents=True)
    # Publish only after every encoder finishes. Keep failed renders out of the way.
    with TemporaryDirectory(dir=args.output.resolve().parent) as tmp:
        pending = {ratio: Path(tmp) / path.name for ratio, path in targets.items()}
        render_files(args, cfg, pending)
        for ratio, path in targets.items():
            path.hardlink_to(pending[ratio])
            print(path)


def render_files(args, cfg, targets):
    blooms = flowers()
    frames = decode(args.input.resolve(), args.start)
    points = landmarks(frames, ROOT / ".runtime/yunet.onnx")
    portrait = Portrait(frames, points, cfg)
    print(
        f"{np.isfinite(points[:, 0]).sum()} / {len(frames)} source frames with face detections",
        flush=True,
    )
    if args.preview is not None:
        for ratio, path in targets.items():
            im = edit(int(args.preview * FPS), portrait, cfg, ratio, blooms)
            if not c.imwrite(
                str(path),
                c.resize(
                    im, cfg["aspects"][ratio]["size"], interpolation=c.INTER_LANCZOS4
                ),
            ):
                raise ValueError("Cannot save preview")
        return
    audio = None if args.mute else (args.audio or args.input).resolve()
    if audio and not has_audio(audio):
        if args.audio:
            raise ValueError("The selected soundtrack has no audio stream")
        audio = None
    procs = {}
    try:
        for ratio, path in targets.items():
            procs[ratio] = encoder(
                path, cfg["aspects"][ratio], audio, 0 if args.audio else args.start
            )
        for t in range(FRAMES):
            for ratio, proc in procs.items():
                proc.stdin.write(edit(t, portrait, cfg, ratio, blooms))
            if (t + 1) % 48 == 0:
                print(f"Frame {t + 1}/{FRAMES}", flush=True)
        for proc in procs.values():
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("FFmpeg failed")
    except BaseException:
        for proc in procs.values():
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        raise


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--aspect", choices=[*PROFILES, "both"], default="9:16")
    ap.add_argument(
        "--start", type=float, default=0, help="Start of the portrait shot in seconds"
    )
    ap.add_argument(
        "--preview", type=float, help="Output time in seconds for a JPG or PNG still"
    )
    ap.add_argument("--config", type=Path, default=PACK / "style.json")
    group = ap.add_mutually_exclusive_group()
    group.add_argument(
        "--audio", type=Path, help="Replacement audio or video with soundtrack"
    )
    group.add_argument("--mute", action="store_true")
    args = ap.parse_args()
    if (
        not np.isfinite(args.start)
        or args.start < 0
        or (args.preview is not None and not 0 <= args.preview < 8.8)
    ):
        ap.error("Start must be nonnegative and preview time in [0,8.8)")
    c.setNumThreads(2)
    try:
        render(args)
    except (ValueError, KeyError, OSError, RuntimeError, sp.CalledProcessError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
