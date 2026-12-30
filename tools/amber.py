"""Render Amber's slow turn, rising portrait and fast cut sequence on a new take."""

import argparse
import json
import subprocess as sp
import warnings
from functools import cached_property, lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
import portrait
import vision
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.interpolate import PchipInterpolator
from v3.layers import Matte

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "templates/amber"
PROFILES = {"9:16": (1080, 1920), "4:5": (1080, 1350)}
SAMPLES = 144
FPS = 30
END = 368


def load_style(path):
    cfg = json.loads(path.read_text(encoding="utf8"))
    if (cfg["fps"], cfg["frames"], cfg["clean_frames"]) != (30, 387, 375):
        raise ValueError("Amber uses 30 fps and 387 frames (375 clean)")
    if not (0 <= cfg["grade_strength"] <= 1 and 0 <= cfg["blur_strength"] <= 2):
        raise ValueError("Grade must be in [0,1] and blur in [0,2]")
    for key, dims in PROFILES.items():
        p = cfg["aspects"][key]
        if tuple(p["size"]) != dims or not (
            0.3 <= p["width_scale"] <= 2
            and -0.3 <= p["face_offset"] <= 0.3
            and 0.15 <= p["caption_y"] <= 0.85
            and 0 < p["mask_end"] < 1
        ):
            raise ValueError(f"Invalid layout for {key}")
    for key, cols in [("intro", 6), ("shots", 11)]:
        rows = np.asarray(cfg[key], float)
        if (
            rows.ndim != 2
            or rows.shape[1] != cols
            or len(rows) < 2
            or not np.isfinite(rows).all()
        ):
            raise ValueError(f"Invalid {key} keyframes")
        times = rows[:, 0]
        if (np.diff(times) <= 0).any() or (times % 1).any():
            raise ValueError("Output frames must be increasing integers")
        if key == "intro":
            if times[0] != 0 or times[-1] != 155 or 142 not in times:
                raise ValueError("Intro spans 0 to 155 with a reveal at 142")
        elif times[0] != 156 or times[-1] >= END:
            raise ValueError("Montage must start at 156 and end before 368")
        for shot in (
            rows[:, 1:].reshape(len(rows), 5, -1).transpose(0, 2, 1).reshape(-1, 5)
        ):
            t, span, x, y, angle = shot
            if not (
                0 <= t <= SAMPLES - 1
                and 80 <= span <= 900
                and 0 <= x <= 1
                and 0 <= y <= 1
                and abs(angle) <= 30
            ):
                raise ValueError(f"Invalid source or camera setting in {key}")
    return cfg


def clip(x):
    return np.clip(x, 0, 1)


def smooth(x):
    x = clip(x)
    return x * x * (3 - 2 * x)


def lut(rows):
    levels = [0, 15, 28, 48, 75, 100, 130, 160, 190, 220, 240, 255]
    return np.stack(
        [np.interp(np.arange(256), levels, v) for v in rows[::-1]], 1
    ).astype("f")


BACKGROUND = lut(
    [
        [5, 10, 14, 21, 28, 36, 54, 84, 127, 175, 207, 236],
        [6, 11, 14, 20, 26, 32, 46, 69, 102, 143, 177, 218],
        [8, 12, 14, 18, 21, 24, 33, 48, 70, 103, 138, 190],
    ]
)
SUBJECT = lut(
    [
        [4, 10, 15, 27, 50, 76, 110, 143, 178, 209, 234, 251],
        [6, 11, 14, 24, 44, 65, 92, 119, 149, 177, 207, 236],
        [8, 13, 15, 22, 35, 49, 68, 86, 108, 133, 166, 211],
    ]
)


def blur(a, s):
    return cv.GaussianBlur(a, (0, 0), s)


def grade(frame, mask, strength):
    if not strength:
        return frame
    h, w = frame.shape[:2]
    unit = max(0.25, max(w, h) / 850)
    luma = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    light = luma.astype("f")
    # A guided mask follows hair and clothing edges while the background softens.
    radius = round(unit * 9) * 2 + 1

    def box(a):
        return cv.blur(a, (radius, radius))

    mean = box(light)
    mi = box(mask)
    a = (box(light * mask) - mean * mi) / (box(light * light) - mean**2 + 110)
    mask = blur(clip((box(a) * light + box(mi - a * mean) - 0.08) * 1.19), 1.15 * unit)
    bgr = frame.astype("f")
    chroma = bgr - light[..., None]
    red = clip((bgr[:, :, 2] - bgr[:, :, 1] - 28) / 42)
    subject = SUBJECT[luma] + chroma * (0.37 + 0.14 * red[..., None])
    subject += (light - blur(light, 1.2 * unit))[..., None] * 0.31
    mid = clip((light - 28) / 65) * clip((220 - light) / 90)
    subject += mid[..., None] * np.array([3, 5, 8], "f")
    other = BACKGROUND[luma] + chroma * 0.16
    x = np.arange(w, dtype="f") / w
    y = np.arange(h, dtype="f")[:, None] / h
    other *= (
        0.96 - 0.28 * clip((0.4 - y) / 0.318) - 0.14 * ((x - 0.513) / 0.513) ** 2
    )[..., None]
    k = 1 - 0.95 * mask
    back = blur(other * k[..., None], 3.25 * unit) / blur(k, 3.25 * unit)[..., None]
    other = back * 0.86 + other * 0.14
    combined = other + (subject - other) * mask[..., None]
    glow = cv.resize(
        np.maximum(combined - 133, 0),
        None,
        fx=0.25,
        fy=0.25,
        interpolation=cv.INTER_AREA,
    )
    combined += 0.3 * cv.resize(blur(glow, 4.25 * unit), (w, h))
    return np.clip(bgr + (combined - bgr) * strength + 0.5, 0, 255).astype("uint8")


class Take:
    """Fit a short source to the 144-sample score, interpolating each pair once per time."""

    def __init__(self, frames, points, cfg):
        self.frames = frames
        self.h, self.w = frames[0].shape[:2]
        # YuNet landmarks are eye positions. Anchor crops just below the eyes.
        points = points.copy()
        points[:, 1] += 0.105 * points[:, 2]
        self.centers, _ = portrait.track(points, self.w, self.h)
        self.heights = None
        valid = np.flatnonzero(np.isfinite(points).all(axis=1))
        if len(valid):
            self.heights = np.interp(np.arange(len(points)), valid, points[valid, 2])
        self.strength = cfg["grade_strength"]
        self.masks = []
        if vision.MODEL.exists():
            matte = Matte()
            for f in frames:
                self.masks.append((matte(f) * 255).astype("uint8"))
        else:
            warnings.warn(
                "No person model. Using a full-frame transition and uniform grade. Run bash tools/setup-vision.sh."
            )
        self.flow = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.flow.setFinestScale(0)
        self.flow.setVariationalRefinementIterations(3)
        y, x = np.mgrid[: self.h, : self.w].astype("f")
        self.grid = np.dstack([x, y])
        # Local caches bound memory even for larger phone footage.
        self.graded = lru_cache(5)(self._grade)
        self.motion = lru_cache(2)(self._motion)

    def index(self, t):
        return float(np.clip(t / 143, 0, 1)) * (len(self.frames) - 1)

    def _grade(self, i):
        mask = (
            self.masks[i].astype("f") / 255
            if self.masks
            else np.ones((self.h, self.w), "f")
        )
        return grade(self.frames[i], mask, self.strength)

    def _motion(self, i):
        a, b = [cv.cvtColor(f, cv.COLOR_BGR2GRAY) for f in self.frames[i : i + 2]]
        return self.flow.calc(a, b, None), self.flow.calc(b, a, None)

    def sample(self, t):
        pos = self.index(t)
        i = int(pos)
        a = pos - i
        if a < 0.035:
            return self.graded(i)
        if a > 0.965:
            return self.graded(i + 1)
        p, q = self.motion(i)

        def warp(b, coords):
            return cv.remap(
                b, coords, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE
            )

        u = self.grid - a * warp(p, self.grid - a * p)
        v = self.grid - (1 - a) * warp(q, self.grid - (1 - a) * q)
        return cv.addWeighted(
            warp(self.graded(i), u), 1 - a, warp(self.graded(i + 1), v), a, 0
        )

    def matrix(self, pose, layout):
        t, span, px, py, angle = pose
        pos = self.index(t)
        i = int(pos)
        center = self.centers[i] + (pos - i) * (
            self.centers[min(i + 1, len(self.frames) - 1)] - self.centers[i]
        )
        w, h = layout["size"]
        aspect = h / w
        # Recreate the virtual lens relative to the available portrait area.
        width = span / 478 * min(self.w, self.h * 9 / 16) * layout["width_scale"]
        py += layout["face_offset"]
        if self.heights is not None:
            height = np.interp(pos, np.arange(len(self.frames)), self.heights)
            width = max(width, 2.55 * height / aspect)
            py = max(py, 0.78 * height / (width * aspect) + 0.035)
        else:
            py = 0.5
        s, c = abs(np.sin(np.deg2rad(angle))), np.cos(np.deg2rad(angle))
        width = min(
            width, (self.w - 3) / (s * aspect + c), (self.h - 3) / (s + c * aspect)
        )
        rx, ry = width * (s * aspect + c) / 2, width * (s + c * aspect) / 2
        cx = np.clip(center[0] + (0.5 - px) * width, rx + 1, self.w - 2 - rx)
        cy = np.clip(center[1] + (0.5 - py) * width * aspect, ry + 1, self.h - 2 - ry)
        mat = cv.getRotationMatrix2D((float(cx), float(cy)), float(angle), w / width)
        mat[:, 2] += [w / 2 - cx, h / 2 - cy]
        return mat


class Timeline:
    def __init__(self, cfg):
        intro = np.array(cfg["intro"])
        self.intro = PchipInterpolator(intro[:, 0], intro[:, 1:])
        rows = np.array(cfg["shots"])
        self.starts = np.append(rows[:, 0], END)
        self.shots = rows[:, 1:].reshape(-1, 5, 2)

    def pose(self, n):
        if n < 156:
            return self.intro(n)
        i = np.searchsorted(self.starts, n, side="right") - 1
        a, b = self.starts[i : i + 2]
        u = (n - a) / (b - a)
        z = self.shots[i]
        out = z[:, 0] + (z[:, 1] - z[:, 0]) * (u * 0.80 + smooth(u) * 0.2)
        if i == 3:
            out[2] += 0.20 * (1 - u) ** 2
        return out


def title(lines, font_path, width):
    if (
        not isinstance(lines, list)
        or not 1 <= len(lines) <= 3
        or not all(isinstance(s, str) and s.strip() and "\n" not in s for s in lines)
    ):
        raise ValueError("Use one to three nonempty caption lines")
    im = Image.new("L", (3240, 978))
    d = ImageDraw.Draw(im)
    for size in range(59, 25, -1):
        font = ImageFont.truetype(str(font_path), 3 * size)
        if max(d.textlength(s, font=font) for s in lines) <= 2850:
            break
    else:
        raise ValueError("Caption too long. Split it across shorter lines.")
    for i, s in enumerate(lines):
        d.text(
            (1620, 528 + (i - (len(lines) - 1) / 2) * 213),
            s,
            font=font,
            fill=255,
            anchor="ms",
        )
    im = im.resize((width, round(326 * width / 1080)), Image.Resampling.LANCZOS)
    alpha = np.array(im, dtype="f")[..., None] / 255

    def shadow(radius):
        return (
            np.array(im.filter(ImageFilter.GaussianBlur(width * radius)), dtype="f")[
                ..., None
            ]
            / 255
        )

    shade = (
        np.roll(shadow(0.0048), round(width * 0.0028), 0) * 1.15 + shadow(0.013) * 1.19
    )
    return alpha, clip(shade)


class Layout:
    def __init__(self, take, timeline, profile, strength, caption):
        self.take = take
        self.timeline = timeline
        self.p = profile
        self.w, self.h = profile["size"]
        self.strength = strength
        self.caption = caption

    def crop(self, img, pose):
        return cv.warpAffine(
            img,
            self.take.matrix(pose, self.p),
            (self.w, self.h),
            flags=cv.INTER_CUBIC,
            borderMode=cv.BORDER_REFLECT_101,
        )

    def smear(self, f, r, vertical=False):
        k = int(r * self.w * self.strength + 0.5) // 2 * 2 + 1
        if k < 3:
            return f
        for n in (k, k // 2 | 1):
            f = cv.blur(f, (1, n) if vertical else (n, 1))
        return f

    @cached_property
    def reveal(self):
        pose = self.timeline.pose(142)
        i = round(self.take.index(pose[0]))
        z = self.crop(self.take.graded(i), pose)
        if not self.take.masks:
            return z, None
        mask = clip((self.crop(self.take.masks[i], pose).astype("f") - 95) / 85)
        if mask.mean() < 0.01:
            warnings.warn("No subject at reveal. Using a blurred transition.")
            return z, None
        return z, blur(mask, self.w * 0.0018)[..., None]

    def lift(self, f, n):
        z, mask = self.reveal
        p = (n - 121) / 21
        dy = round(self.h * 0.94 * (1 - 0.55 * p - 0.45 * p**2))
        blend = smooth((n - 136) / 6)
        if blend > 0:
            plate = (
                cv.copyMakeBorder(z[:-dy], dy, 0, 0, 0, cv.BORDER_REPLICATE)
                if mask is not None
                else z
            )
            f = cv.addWeighted(self.smear(f, 0.22 * blend), 1 - blend, plate, blend, 0)
        if mask is not None:
            f[dy:] = f[dy:] * (1 - mask[:-dy]) + z[:-dy] * mask[:-dy]
        return f, dy

    def lettering(self, f, n, dy):
        a, s = self.caption
        b = int(self.h * self.p["caption_y"] - len(a) * 0.5)
        z = f[b : b + len(a)]
        opacity = float(1 - smooth((n - 375) / 11))
        if dy and self.reveal[1] is not None:
            # Occlude only the part of the quote crossed by the rising head.
            rows = np.arange(b, b + len(a)) - dy
            mask = self.reveal[1][np.maximum(rows, 0)]
            ramp = clip((self.p["mask_end"] - rows.astype("f") / self.h) / 0.04)
            opacity = 1 - mask * (ramp * (rows >= 0))[:, None, None]
        z[:] = (
            z * (1 - s * opacity) * (1 - a * opacity)
            + np.array([239, 249, 255], dtype="f") * a * opacity
        )

    def draw(self, n, frame, pose):
        w, h = self.w, self.h
        dy = None
        if n >= END:
            f = np.zeros((h, w, 3), "uint8")
        else:
            f = self.crop(frame, pose)
            if 36 <= n <= 43 and self.strength:
                a = (44 - n) / 8
                st = self.smear(f, 0.214 * a, True)
                weight = (
                    clip((0.65 - np.linspace(0, 1, h, dtype="f")[:, None, None]) * 4)
                    * a
                )
                f = cv.convertScaleAbs(f + (st.astype("f") * 1.13 - f) * weight)
            if 122 <= n < 142:
                f, dy = self.lift(f, n)
            if n < 13:
                f = self.smear(f, 0.19 * ((13 - n) / 13) ** 2)
            if 68 <= n <= 82:
                f = self.smear(f, 0.118 * np.exp(-(((n - 75.5) / 3.5) ** 2)))
            if 142 <= n < 151:
                f = self.smear(f, 0.172 * ((151 - n) / 9) ** 1.3)
            if 207 <= n <= 222:
                f = self.smear(f, 0.041 * ((223 - n) / 16) ** 0.7)
            if 268 <= n <= 278:
                f = self.smear(f, 0.053 * np.exp(-(((n - 273) / 2.4) ** 2)))
            f = blur(f, w * 0.00112)
            if 357 <= n < END:
                a = np.exp(-(((n - 360) / 2.3) ** 2))
                f = cv.addWeighted(f, 1, blur(f, w * 0.014), 0.21 * a, 6 * a)
                f = cv.convertScaleAbs(f, alpha=1 - smooth((n - 360) / 8))
        if self.caption:
            self.lettering(f, n, dy)
        return f


def encoder(path, size, frames, audio, offset):
    w, h = size
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-filter_threads",
        "2",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{w}x{h}",
        "-r",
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
            "0:v",
            "-map",
            "1:a:0",
            "-af",
            "atrim=end=12.5,volume=-2.2dB,afade=t=out:st=12.12:d=0.36,apad",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    cmd += [
        "-t",
        str(frames / FPS),
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-threads",
        "2",
        "-movflags",
        "+faststart",
        str(path),
    ]
    return sp.Popen(cmd, stdin=sp.PIPE)


def render_files(args, cfg, targets):
    count = cfg["clean_frames" if args.clean else "frames"]
    if args.preview is not None and not 0 <= args.preview < count / FPS:
        raise ValueError(f"Preview time must be in [0, {count / FPS})")
    lines = args.caption.split("|") if args.caption else cfg["caption"]
    lettering = None if args.clean else title(lines, args.font, 1080)
    audio = None
    if not args.mute and args.preview is None:
        audio = (args.audio or args.input).resolve()
        if not portrait.has_audio(audio):
            if args.audio:
                raise ValueError("No audio stream in the replacement track")
            audio = None
    frames = portrait.decode(args.input.resolve(), args.start, FPS, SAMPLES, 960)
    if min(frames[0].shape[:2]) < 32:
        raise ValueError("Input dimensions too small")
    points = portrait.landmarks(frames, ROOT / ".runtime/yunet.onnx")
    print(
        f"{np.isfinite(points[:, 0]).sum()} / {len(frames)} frames with a face",
        flush=True,
    )
    take = Take(frames, points, cfg)
    timeline = Timeline(cfg)
    layouts = {
        r: Layout(take, timeline, cfg["aspects"][r], cfg["blur_strength"], lettering)
        for r in targets
    }
    procs = {}
    try:
        if args.preview is None:
            for ratio, path in targets.items():
                procs[ratio] = encoder(
                    path,
                    cfg["aspects"][ratio]["size"],
                    count,
                    audio,
                    0 if args.audio else args.start,
                )
        for n in range(count) if procs else [int(args.preview * FPS)]:
            pose = timeline.pose(n) if n < END else None
            frame = take.sample(pose[0]) if pose is not None else None
            for r, layout in layouts.items():
                out = layout.draw(n, frame, pose)
                if procs:
                    procs[r].stdin.write(out.tobytes())
                elif not cv.imwrite(str(targets[r]), out):
                    raise ValueError("Preview failed")
            if (n + 1) % 60 == 0:
                print(f"Frame {n + 1}/{count}", flush=True)
        for proc in procs.values():
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Encoder failed")
    finally:
        for proc in procs.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdin.close()


def render(args):
    cfg = load_style(args.config)
    targets = portrait.destinations(
        args.output.absolute(), args.aspect, args.preview, PROFILES
    )
    for path in targets.values():
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Refusing to overwrite {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.absolute().parent) as tmp:
        pending = {r: Path(tmp) / p.name for r, p in targets.items()}
        render_files(args, cfg, pending)
        for r, path in targets.items():
            path.hardlink_to(pending[r])
            print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--aspect", choices=[*PROFILES, "both"], default="9:16")
    parser.add_argument("--config", type=Path, default=PACK / "style.json")
    parser.add_argument(
        "--start", type=float, default=0, help="Start of the source take in seconds"
    )
    parser.add_argument(
        "--preview", type=float, help="Output time in seconds for a PNG or JPG"
    )
    parser.add_argument(
        "--font",
        default="LiberationSerif-Regular.ttf",
        help="Serif font filename or path",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--caption", help="One to three lines separated by |")
    group.add_argument(
        "--clean", action="store_true", help="Omit quote and shorten the outro"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--audio", type=Path, help="Local audio or video with soundtrack"
    )
    group.add_argument("--mute", action="store_true")
    args = parser.parse_args()
    if not np.isfinite(args.start) or args.start < 0:
        parser.error("Invalid start time")
    cv.setNumThreads(2)
    try:
        render(args)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RuntimeError,
        sp.CalledProcessError,
        cv.error,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
