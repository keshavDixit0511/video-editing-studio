"""Pixel evidence for title layers, transitions and human occlusion."""

import functools
import hashlib
import subprocess
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "skills/short-editing/engine/fonts"
MODEL = ROOT / ".runtime/person.onnx"
SHA = "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24"


@functools.lru_cache(maxsize=1)
def segmenter():
    if not MODEL.exists() or hashlib.sha256(MODEL.read_bytes()).hexdigest() != SHA:
        raise RuntimeError(
            "Install verified segmentation weights with bash tools/setup-vision.sh"
        )
    return cv.dnn.readNetFromONNX(str(MODEL))


def person(img):
    net = segmenter()
    net.setInput(
        cv.dnn.blobFromImage(img, 1 / 127.5, (192, 192), (127.5,) * 3, swapRB=True)
    )
    return cv.resize(net.forward()[0, 1], (img.shape[1], img.shape[0]))


def transition(frames, i):
    if not i:
        return dict(kind="start", frames=0)
    # Compare the rate of progress toward the incoming image across the edit.
    window = np.array(
        [
            cv.resize(im, (32, 48), interpolation=cv.INTER_AREA)
            for im in frames[i - 7 : i + 8]
        ],
        dtype=np.float32,
    )
    vec = window[-1] - window[0]
    p = ((window - window[0]) * vec).sum(axis=(1, 2, 3)) / max(
        1, float((vec * vec).sum())
    )
    jumps = np.diff(p)
    if jumps.max() > 0.66 or (
        np.abs(window[7] - window[6]).mean() > 35 and jumps[6] > 0.42
    ):
        return dict(kind="cut", frames=0)
    width = int(np.sum((p > 0.06) & (p < 0.94)))
    return dict(kind="dissolve", frames=min(12, max(3, width + 1)))


def ocr(img, angle=0):
    matrix = cv.getRotationMatrix2D((270, 480), angle, 1)
    src = (
        cv.warpAffine(img, matrix, (540, 960), borderMode=cv.BORDER_REPLICATE)
        if angle
        else img
    )
    tsv = subprocess.check_output(
        ["tesseract", "stdin", "stdout", "--psm", "11", "tsv"],
        input=cv.imencode(".png", src)[1].tobytes(),
        stderr=subprocess.DEVNULL,
        timeout=15,
    )
    words = []
    for row in tsv.decode().splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) != 12:
            continue
        x, y, w, h = map(int, cells[6:10])
        text = cells[-1].strip()
        conf = float(cells[10])
        if h >= 14 and w >= 23 and sum(c.isalpha() for c in text) >= 2 and conf > 24:
            words.append((text, x, y, w, h, int(conf), angle))
    return words


@functools.lru_cache(maxsize=512)
def glyph(name, text):
    font = ImageFont.truetype(str(FONTS / name), 84)
    box = font.getbbox(text)
    canvas = Image.new("L", (box[2] - box[0] + 8, box[3] - box[1] + 8))
    ImageDraw.Draw(canvas).text((4 - box[0], 4 - box[1]), text, 255, font=font)
    return np.array(canvas.crop(canvas.getbbox()))


def font_match(crop, text):
    # Normalize candidate glyphs, compare both polarities and small baseline tilts.
    samples = []
    for angle in [0, -5, 5]:
        h, w = crop.shape[:2]
        rot = cv.warpAffine(
            crop,
            cv.getRotationMatrix2D((w / 2, h / 2), angle, 1),
            (w, h),
            borderMode=cv.BORDER_REPLICATE,
        )
        gray = cv.cvtColor(rot, cv.COLOR_BGR2GRAY)
        for src in (gray, rot[:, :, 2]):
            m = cv.threshold(src, 0, 255, cv.THRESH_OTSU)[1]
            for mask in (m, 255 - m):
                x, y, bw, bh = cv.boundingRect(mask)
                if bw < w * 0.65 or bh < h * 0.3:
                    continue
                samples.append(
                    (
                        cv.resize(
                            mask[y : y + bh, x : x + bw],
                            (112, 40),
                            interpolation=cv.INTER_AREA,
                        ).astype("f")
                        / 255,
                        bw / bh,
                    )
                )
    best = (0, None)
    for path in FONTS.glob("*.ttf"):
        g = glyph(path.name, text)
        if g is None or g.ndim != 2:
            continue
        ref = cv.resize(g, (112, 40), interpolation=cv.INTER_AREA).astype("f") / 255
        for target, ratio in samples:
            corr = float(cv.matchTemplate(target, ref, cv.TM_CCOEFF_NORMED)[0, 0])
            value = corr - 0.12 * abs(np.log(ratio * g.shape[0] / g.shape[1]))
            if value > best[0]:
                best = (round(float(value), 3), path.stem)
    return best


def read_title(img):
    # Repeat OCR with bright and saturated strokes isolated from the picture.
    b, g, r = cv.split(img.astype("f"))
    mask = (
        ((r - b > 80) & (r > 200))
        | ((r > 215) & (g > 210))
        | ((b - r > 32) & (r < 40) & (g > 32))
    )
    mono = 255 - mask.astype("uint8") * 255
    words = ocr(img) + ocr(mono) + ocr(mono, -5)
    options = []
    for text, x, y, w, h, conf, angle in words:
        if conf < 65 or not 40 < y < 875 or h > 130 or len(text) > 32:
            continue
        matrix = cv.getRotationMatrix2D((270, 480), angle, 1)
        crop = cv.warpAffine(img, matrix, (540, 960))[y : y + h, x : x + w]
        score, font = font_match(crop, text.strip("-"))
        if score < 0.36:
            continue
        _, cy = cv.invertAffineTransform(matrix) @ np.array([x + w / 2, y + h / 2, 1])
        options.append(
            (
                min(h, 80) * score + min(w, 300) * 0.05,
                dict(
                    word=text,
                    font=font,
                    similarity=score,
                    y=round(float(cy) / 960, 3),
                    height=h,
                ),
            )
        )
    return sorted(options, key=lambda o: -o[0])


def motion(seq, y):
    center = round(y * 960)
    lo = max(0, center - 46)
    hi = min(960, center + 46)
    edges = [cv.Canny(im, 75, 155) for im in seq]
    ref = edges[len(seq) // 2][lo:hi, 60:480]
    pos = []
    for e in edges:
        roi = e[max(0, lo - 85) : hi + 85]
        _, v, _, (x, dy) = cv.minMaxLoc(cv.matchTemplate(roi, ref, cv.TM_CCORR_NORMED))
        if v > 0.24:
            pos.append([x - 60, dy + max(0, lo - 85) - lo])
    if not pos:
        return "unknown"
    x, y = np.median(pos[:2], axis=0)
    if abs(x) > 13:
        return "slide-right" if x < 0 else "slide-left"
    if abs(y) > 7:
        return "rise" if y > 0 else "drop"
    # Relative edge coverage of left and right halves during entrance.
    cover = []
    for e in edges[: max(2, len(seq) // 4)]:
        hit = (cv.dilate(e[lo:hi, 60:480], np.ones((3, 3), np.uint8)) > 0) & (ref > 0)
        cover.append(
            [
                hit[:, s].sum() / max(1, (ref[:, s] > 0).sum())
                for s in [slice(0, 210), slice(210, 420)]
            ]
        )
    if max(a - b for a, b in cover) > 0.45:
        return "wipe"
    return "fade" if min(np.mean(cover, axis=1)) < 0.55 else "static"


def overlap(seq, y):
    # Find stable contours which vanish specifically under a passing silhouette.
    group = seq[round(len(seq) * 0.32) : round(len(seq) * 0.84)]
    sample = [
        group[i] for i in np.linspace(0, len(group) - 1, min(12, len(group)), dtype=int)
    ]
    masks = np.array([person(im) for im in sample])
    lo = max(0, int(y * 960) - 110)
    hi = min(960, int(y * 960) + 135)
    human = masks[:, lo:hi] > 0.55
    data = np.array([im[lo:hi] for im in sample])
    edges = np.array([cv.Canny(im, 90, 175) > 0 for im in data])
    free = ~human
    stable = (edges & free).sum(0) >= np.maximum(3, free.sum(0) * 0.65)
    changed = (
        stable & (human.sum(0) >= 2) & ((human & edges).sum(0) < human.sum(0) * 0.35)
    )
    # Exclude stable person contours and require a line of foreground strokes.
    visible = (data * free[..., None]).sum(0) / np.maximum(1, free.sum(0))[..., None]
    covered = (data * human[..., None]).sum(0) / np.maximum(1, human.sum(0))[..., None]
    changed &= abs(visible - covered).max(2) > 35
    return int(changed.sum()), int(stable.sum())


def recover(seq):
    # Pick the most chromatic observation of each pixel during the title hold.
    # This exposes lettering momentarily occluded by a moving subject.
    hold = np.array(seq[len(seq) // 3 : max(len(seq) // 3 + 1, 4 * len(seq) // 5) : 2])
    chroma = hold.max(3) - hold.min(3)
    peak = chroma.argmax(0)
    im = hold[peak, *np.indices(peak.shape)]
    mask = ((chroma.max(0) > 118) & (im.max(2) > 196)).astype("uint8") * 255
    found = []
    for angle in (-5, 0):
        for text, x, y, w, h, conf, _ in ocr(255 - mask, angle):
            if conf < 75 or w < 100 or h < 28 or len(text) > 30:
                continue
            mat = cv.getRotationMatrix2D((270, 480), angle, 1)
            crop = cv.warpAffine(mask, mat, (540, 960))[y : y + h, x : x + w]
            score, font = font_match(cv.cvtColor(crop, cv.COLOR_GRAY2BGR), text)
            _, cy = cv.invertAffineTransform(mat) @ np.array([x + w / 2, y + h / 2, 1])
            if score > 0.54:
                found.append(
                    (
                        score * min(80, h) + w * 0.05,
                        dict(
                            word=text,
                            font=font,
                            similarity=score,
                            y=round(float(cy) / 960, 3),
                            height=h,
                        ),
                    )
                )
    return found


def detect(seq):
    options = read_title(seq[len(seq) // 2])
    if not options or options[0][1]["height"] < 40 or options[0][1]["similarity"] < 0.8:
        options.extend(recover(seq))
    if options and max(o["height"] for _, o in options) < 40:
        # A small kicker may be easier to read than the headline.
        for fraction in (0.4, 0.65):
            options.extend(read_title(seq[int(len(seq) * fraction)]))
    if not options:
        return None
    options.sort(key=lambda item: -item[0])
    top = options[0][1]
    # Prefer longer reads of the same line when the OCR split a word.
    for _, candidate in options:
        if (
            abs(candidate["y"] - top["y"]) < 0.025
            and candidate["font"] == top["font"]
            and candidate["similarity"] >= top["similarity"] - 0.09
            and len(candidate["word"]) > len(top["word"])
        ):
            top = candidate
    y = top["y"]
    lost, stable = overlap(seq, y)
    top["occluded_edges"] = lost
    top["behind_body"] = lost >= 25 and lost >= 0.008 * stable
    top["animation"] = motion(seq, y)
    small = [
        o
        for _, o in options
        if 0.035 < y - o["y"] < 0.21 and o["height"] < top["height"] * 0.85
    ]
    if small:
        top["small"] = max(small, key=lambda o: o["similarity"])["font"]
    return top


def inspect_video(path, frames, shots):
    segmenter()

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-an",
        "-vf",
        "fps=30,scale=540:960:flags=area",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as dec:
        for shot in shots:
            a, b = shot["start"], shot["end"]
            fx = transition(frames, a)
            shot["transition"] = fx
            shot["dissolve"] = min(b - a, fx["frames"])
            seq = []
            for n in range(a, b):
                raw = dec.stdout.read(540 * 960 * 3)
                if not raw:
                    raise ValueError("Video changed during analysis")
                if n % 2 == 0 and (n - a < 30 or n % max(2, 2 * ((b - a) // 160)) == 0):
                    seq.append(np.frombuffer(raw, np.uint8).reshape(960, 540, 3))
            shot["typography"] = detect(seq) if len(seq) >= 5 else None
    if dec.returncode:
        raise RuntimeError("Vision decoding failed")


def animate(frame, cue, t):
    """Apply the measured entrance to a settled frame of the chosen preset."""
    kind = cue.get("animation")
    if not kind or kind == "unknown":
        return np.asarray(frame(cue, t))
    art = np.array(frame(cue, 0.5))
    p = 1 - (1 - min(1, t * 4)) ** 3
    if kind == "wipe":
        art[:, round(art.shape[1] * p) :, 3] = 0
    elif kind in ("slide-right", "slide-left", "rise", "drop"):
        dx, dy = {
            "slide-right": (-320, 0),
            "slide-left": (320, 0),
            "rise": (0, 100),
            "drop": (0, -100),
        }[kind]
        art = cv.warpAffine(
            art,
            np.float32([[1, 0, dx * (1 - p)], [0, 1, dy * (1 - p)]]),
            (art.shape[1], art.shape[0]),
        )
    elif kind not in ("fade", "static"):
        raise ValueError("Unsupported title animation")
    if kind != "static":
        art[:, :, 3] = (
            art[:, :, 3] * min(t * (5 if kind == "fade" else 12), 1, (1 - t) * 7)
        ).astype(np.uint8)
    return art
