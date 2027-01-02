"""Prepare portable, frame-locked Signal Type projects with local subject tracks."""

import itertools
import json
import shutil
import subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np
from v3.delivery import validate
from v3.scan import probe

from .tracking import ROOT, models

TEMPLATE = ROOT / "templates/v4/signal-type"
FPS = 30
# The canonical choreography uses these source-frame landmarks.
MARKS = [0, 26, 68, 160, 257, 286, 380, 424, 518, 578, 689, 786, 867, 974]


def check(c):
    timing = c["frames"]
    if (
        len(timing) != len(MARKS)
        or timing[0] != 0
        or not all(type(n) is int for n in timing)
        or any(b - a < 3 for a, b in itertools.pairwise(timing))
    ):
        raise ValueError(
            "Use 14 increasing frame marks, starting at zero and separated by at least 3 frames"
        )
    keys = json.loads((TEMPLATE / "copy.json").read_text())["words"]
    for name, words in keys.items():
        values = c["words"].get(name)
        if (
            not isinstance(values, list)
            or len(values) != len(words)
            or any(not isinstance(s, str) for s in values)
        ):
            raise ValueError(f"{name} needs {len(words)} text fields")
    if len(c["logos"]) != 4:
        raise ValueError("Use four card image slots")
    return timing


def mask(seg, mp, b):
    h, w = b.shape[:2]
    im = mp.Image(
        image_format=mp.ImageFormat.SRGB, data=cv.cvtColor(b, cv.COLOR_BGR2RGB)
    )
    res = seg.segment(im)
    pixels = (res.category_mask.numpy_view().squeeze() > 0).astype("uint8")
    contours, _ = cv.findContours(pixels, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    return [
        np.rint(cv.approxPolyDP(p, 0.85, True).reshape(-1, 2) * [1080 / w, 1920 / h])
        .astype(int)
        .tolist()
        for p in contours
        if cv.contourArea(p) > 100
    ]


def prepare_tracks(movie, timing, folder):
    cv.setNumThreads(2)
    mp, seg, _ = models()
    w, h = 288, 512
    detector = cv.FaceDetectorYN.create(
        str(ROOT / ".runtime/yunet.onnx"), "", (w, h), 0.54
    )
    capture = cv.VideoCapture(str(movie))
    data = []
    found = 0
    stable = None
    misses = 0
    tiles = []
    try:
        for i in range(timing[11]):
            ok, frame = capture.read()
            if not ok:
                raise ValueError(
                    "Input too short. Supply the full presenter take or explicitly enable --loop for testing."
                )
            small = cv.resize(frame, (w, h), interpolation=cv.INTER_AREA)
            faces = detector.detect(small)[1]
            if faces is not None and len(faces):
                face = max(faces, key=lambda f: f[2] * f[3])
                obs = face[:4] * [1080 / w, 1920 / h, 1080 / w, 1920 / h]
                stable = (
                    obs
                    if stable is None or np.linalg.norm(stable[:2] - obs[:2]) > 120
                    else stable * 0.55 + obs * 0.45
                )
                found += 1
                misses = 0
            else:
                misses += 1
                if misses > 5:
                    stable = None
            phase = np.searchsorted(timing, i, side="right") - 1
            row = {
                "face": None if stable is None else stable.round().astype(int).tolist()
            }
            # Extend only the top edge on close shots that lack title space.
            if phase in [1, 3, 7, 9, 10]:
                row["edge"] = cv.resize(
                    small[:3], (32, 1), interpolation=cv.INTER_AREA
                )[0, :, ::-1].tolist()
                row["paths"] = mask(seg, mp, small)
            if phase in [3, 8] and stable is not None:
                # A packed contact sheet keeps the three moving crops in sync on random seeks.
                x, y, a, b = stable
                left, top, right, bottom = np.rint(
                    np.array([max(x, 0), max(y, 0), min(x + a, 1080), min(y + b, 1920)])
                    * np.float64(frame.shape[1] / 1080)
                ).astype(int)
                if right > left and bottom > top:
                    row["tile"] = len(tiles)
                    tiles.append(cv.resize(frame[top:bottom, left:right], (192, 240)))
            data.append(row)
    finally:
        capture.release()
    for n in range(0, len(tiles), 100):
        sheet = np.zeros((2400, 1920, 3), np.uint8)
        for j, tile in enumerate(tiles[n : n + 100]):
            y, x = divmod(j, 10)
            sheet[y * 240 : y * 240 + 240, x * 192 : x * 192 + 192] = tile
        if not cv.imwrite(
            str(folder / f"crops{n // 100}.jpg"), sheet, [cv.IMWRITE_JPEG_QUALITY, 96]
        ):
            raise OSError("Failed to write face sheet")
    for start, stop, target in [
        (1, 2, 548),
        (3, 4, 428),
        (7, 8, 491),
        (9, 10, 676),
        (10, 11, 482),
    ]:
        part = data[timing[start] : timing[stop]]
        tops = [r["face"][1] - 0.34 * r["face"][3] for r in part if r["face"]]
        if tops:
            offset = int(np.clip(target - np.percentile(tops, 15), 0, 540))
            for r in part:
                r["lift"] = offset
    return data, (len(tiles) + 99) // 100, found


def build(args):
    dest = args.output.resolve()
    conf = args.copy or TEMPLATE / "copy.json"
    c = json.loads(conf.read_text())
    frames = check(c)
    w = args.width
    h = w * 16 // 9
    dur = frames[-1] / FPS
    streams = probe(str(args.input))
    sound = not args.mute and any(s["codec_type"] == "audio" for s in streams)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp) / "signal-type"
        assets = root / "assets"
        assets.mkdir(parents=True)
        hf = Path(
            shutil.which("hyperframes") or ROOT / "node_modules/.bin/hyperframes"
        ).resolve()
        gsap = sorted(
            (hf.parents[1] / "dist/vendor/npm").glob("gsap@*/dist/gsap.min.js")
        )
        if not gsap:
            raise RuntimeError(
                "Activate Studio's npm HyperFrames 0.9.86 installation first"
            )
        shutil.copyfile(gsap[-1], assets / "gsap.min.js")
        fonts = ROOT / "skills/hyperframes/assets/frame-presets/code-editorial/fonts"
        for f in ["Inter-400.woff2", "Inter-700.woff2", "OFL-inter.txt"]:
            shutil.copy(fonts / f, assets)
        for f in ["Anton.ttf", "Anton-OFL.txt"]:
            shutil.copy(TEMPLATE / f, assets)
        for f in ["TEMPLATE.md", "motion.js"]:
            shutil.copy(TEMPLATE / f, root)
        images = []

        def image(name, path):
            if not path:
                return ""
            origin = conf.parent / path
            if (
                origin.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
                or cv.imread(str(origin), -1) is None
            ):
                raise ValueError(f"Supply a readable raster logo for {name}")
            target = name + origin.suffix.lower()
            shutil.copyfile(origin, assets / target)
            images.append(f'<img hidden id="{name}" src="assets/{target}" alt="">')
            return "assets/" + target

        c["logos"] = [image(f"logo{i}", path) for i, path in enumerate(c["logos"])]
        c["mark"] = image("mark", c["mark"])
        src = (
            ["ffmpeg", "-v", "error", "-nostdin"]
            + (["-stream_loop", "-1"] if args.loop else [])
            + ["-i", str(args.input)]
        )
        movie = assets / "speaker.mp4"
        sp.run(
            src
            + [
                "-vf",
                f"fps=30,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1",
                "-frames:v",
                str(frames[11]),
                "-an",
                "-pix_fmt",
                "yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-g",
                "30",
                "-crf",
                "15",
                str(movie),
            ],
            check=True,
        )
        audio = ""
        if sound:
            sp.run(
                src
                + [
                    "-vn",
                    "-af",
                    "apad,alimiter=limit=0.89:level=0:latency=1",
                    "-t",
                    str(dur),
                    "-ar",
                    "48000",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    str(assets / "audio.m4a"),
                ],
                check=True,
            )
            audio = f'<audio class="clip" id="voice" data-start="0" data-duration="{dur}" data-track-index="2" src="assets/audio.m4a"></audio>'
        rows, count, found = prepare_tracks(movie, frames, assets)
        images.extend(
            f'<img hidden id="sheet{i}" src="assets/crops{i}.jpg" alt="">'
            for i in range(count)
        )
        (root / "track.js").write_text(
            "window.subject=" + json.dumps(rows, separators=(",", ":")) + ";"
        )
        (root / "copy.js").write_text(
            "window.signalCopy=" + json.dumps(c, ensure_ascii=False, indent=2) + ";"
        )
        html = (TEMPLATE / "index.html").read_text()
        for key, val in {
            "W": w,
            "H": h,
            "SECONDS": dur,
            "LIVE": frames[11] / FPS,
            "AUDIO": audio,
            "IMAGES": "\n".join(images),
        }.items():
            html = html.replace("%%" + key + "%%", str(val))
        (root / "index.html").write_text(html)
        print(
            f"Face detected on {found}/{frames[11]} frames. Face tiles are skipped if tracking is lost.",
            flush=True,
        )
        if dest.exists():
            raise FileExistsError(dest)
        root.rename(dest)
    if args.render:
        output = dest / "preview.mp4"
        sp.run(
            [
                str(hf),
                "render",
                ".",
                "-o",
                str(output),
                "--fps",
                "30",
                "--workers",
                "2",
                "--strict",
            ],
            cwd=dest,
            check=True,
        )
        result = validate(output)
        print(result)
        if (
            not result["valid"]
            or result["frames"] != frames[-1]
            or result["size"] != [w, h]
        ):
            raise RuntimeError("Export verification failed")
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str((frames[1] + frames[2]) / (2 * FPS)),
                "-i",
                str(output),
                "-frames:v",
                "1",
                str(dest / "poster.jpg"),
            ],
            check=True,
        )
