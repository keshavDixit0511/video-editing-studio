"""Frame measurements at source cadence. All coordinates are fractions of the source."""

import hashlib
import json
import subprocess as sp
import shutil
import os
from pathlib import Path
import cv2 as cv
import numpy as np
from scipy.signal import find_peaks
import reference
import vision

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "work/v3/cache"
cv.setNumThreads(1)


def digest(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp" + str(os.getpid()))
    tmp.write_text(
        json.dumps(
            obj,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            default=lambda x: x.item(),
        )
        + "\n"
    )
    tmp.replace(p)


def probe(p):
    return json.loads(
        sp.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(p)]
        )
    )["streams"]


def sound(p):
    if not any(s["codec_type"] == "audio" for s in probe(p)):
        return {}
    raw = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(p),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(raw, "f")
    if not len(x):
        return {}
    energy = np.sqrt(
        np.mean(np.square(np.pad(x, (0, (-len(x)) % 800)).reshape(-1, 800)), 1)
    )
    beats = reference.beats(p) if len(x) > 24000 else {}
    beats.update(
        energy_100ms=energy.round(4).tolist(),
        peaks=(
            find_peaks(energy, distance=15, prominence=max(energy) * 0.18)[0] / 10
        ).tolist(),
        peak=float(abs(x).max()),
    )
    return beats


def flow(a, b):
    pts = cv.goodFeaturesToTrack(a, 120, 0.015, 6)
    if pts is None or len(pts) < 5:
        return [0, 0, 1, 0, 0]
    end, valid, _ = cv.calcOpticalFlowPyrLK(
        a, b, pts, None, winSize=(15, 15), maxLevel=2
    )
    use = valid.ravel() > 0
    if sum(use) < 5:
        return [0, 0, 1, 0, 0]
    mat, mask = cv.estimateAffinePartial2D(pts[use], end[use], ransacReprojThreshold=2)
    if mat is None:
        return [0, 0, 1, 0, 0]
    h, w = a.shape
    delta = (mat @ np.array([w / 2, h / 2, 1])) / [w, h] - 0.5
    return [
        *delta,
        np.linalg.norm(mat[0, :2]),
        np.degrees(np.arctan2(mat[0, 1], mat[0, 0])),
        mask.sum() / len(pts),
    ]


def events(features, fps):
    d, lum, conf, dx, dy, z, sharp = np.array(features).T
    base = np.median(d)
    peaks = (
        find_peaks(
            np.r_[0, d, 0],
            height=max(0.072, base * 1.7),
            prominence=0.036,
            distance=max(2, round(fps * 0.07)),
        )[0]
        - 1
    )
    out = []
    for i in peaks:
        if i <= 0 or i >= len(d) - 1:
            continue
        a = max(0, i - 4)
        b = min(len(d), i + 5)
        run = d[a:b]
        flash = lum[i] > 0.88 and lum[i] - lum[a] > 0.22
        kind = "cut"
        duration = 0
        if flash:
            kind = "dip-white"
        elif conf[i] > 0.48 and (abs(dx[i]) > 0.052 or abs(dy[i]) > 0.052):
            kind = "whip-left" if abs(dx[i]) > abs(dy[i]) else "whip-up"
        elif conf[i] > 0.5 and abs(z[i] - 1) > 0.06:
            kind = "zoom-in" if z[i] > 1 else "zoom-out"
        elif conf[i] > 0.56 and d[i] < 0.19:
            continue
        elif np.sum(run > 0.52 * d[i]) >= 4:
            kind = "dissolve"
        if kind != "cut":
            duration = min(int(np.sum(run > 0.35 * d[i])) + 2, round(0.35 * fps))
        out.append(
            dict(
                frame=int(i),
                kind=kind,
                frames=duration,
                confidence=round(
                    float(min(0.99, d[i] * 2 + (0.34 if conf[i] < 0.25 else 0.05))), 3
                ),
            )
        )
    return out


def ocr(b):
    if not shutil.which("tesseract"):
        return []
    h, w = b.shape[:2]
    results = []
    for lang in ["eng", "hin"]:
        cmd = ["tesseract", "stdin", "stdout", "--psm", "11", "-l", lang]
        if lang == "hin":
            if not (ROOT / ".runtime/hin.traineddata").exists():
                continue
            cmd += ["--tessdata-dir", str(ROOT / ".runtime")]
        r = sp.run(
            cmd + ["tsv"],
            input=cv.imencode(".png", b)[1].tobytes(),
            capture_output=True,
            env=dict(os.environ, OMP_THREAD_LIMIT="1"),
        )
        for line in r.stdout.decode().splitlines()[1:]:
            a = line.split("\t")
            if len(a) != 12:
                continue
            x, y, u, v = map(int, a[6:10])
            word = a[-1].strip()
            score = float(a[10])
            if (
                score < 52
                or len(word) < 2
                or v < h * 0.016
                or u < 0.04 * w
                or not any(k.isalpha() for k in word)
            ):
                continue
            if lang == "hin" and not any("\u0900" <= k <= "\u097f" for k in word):
                continue
            results.append((score, word, x, y, u, v, lang))
    if not results:
        return []
    score, word, x, y, u, v, lang = max(results, key=lambda r: r[0] * r[4] * r[5])
    crop = b[y : y + v, x : x + u]
    match, font = (
        vision.font_match(crop, word)
        if lang == "eng"
        else (0, "NotoSansDevanagari-Bold")
    )
    return [
        dict(
            text=word,
            confidence=score / 100,
            font=font or "InstrumentSerif-Regular",
            fontScore=match,
            box=[x / w, y / h, u / w, v / h],
        )
    ]


def track(seq, box, at):
    h, w = seq[0].shape
    x, y, u, v = np.rint(np.array(box) * [w, h, w, h]).astype(int)
    u = max(2, u)
    v = max(2, v)
    tpl = seq[at][y : y + v, x : x + u]
    if not tpl.size or tpl.std() < 4:
        return []
    keys = []
    for i in range(max(0, at - 12), min(len(seq), at + 13), 2):
        best = (-1, None)
        for scale in [0.85, 1.0, 1.15]:
            pat = cv.resize(tpl, None, fx=scale, fy=scale)
            if any(a > b for a, b in zip(pat.shape, (h, w))):
                continue
            _, score, _, pos = cv.minMaxLoc(
                cv.matchTemplate(seq[i], pat, cv.TM_CCOEFF_NORMED)
            )
            if score > best[0]:
                best = (
                    score,
                    [
                        i,
                        (pos[0] + pat.shape[1] / 2) / w,
                        (pos[1] + pat.shape[0] / 2) / h,
                        scale,
                        round(score, 3),
                    ],
                )
        if best[0] > 0.48:
            keys.append(best[1])
    return keys


def scan(path, detail=True):
    path = Path(path).resolve()
    sha = digest(path)
    key = f'{sha}-{detail}-{vision.MODEL.exists()}-{(ROOT/".runtime/hin.traineddata").exists()}-{(ROOT/".runtime/clip/text_model_quantized.onnx").exists()}-3'
    cache = CACHE / (key + ".json")
    if cache.exists():
        return dict(json.loads(cache.read_text()), path=str(path))
    cap = cv.VideoCapture(str(path))
    fps = cap.get(5)
    count = int(cap.get(7))
    if not fps:
        raise ValueError(path)
    seq = []
    features = []
    examples = {}
    hashes = []
    every = max(1, int(fps * 1.35))
    while True:
        ok, b = cap.read()
        if not ok:
            break
        h, w = b.shape[:2]
        i = len(seq)
        small = cv.resize(
            b,
            (round(w * 320 / max(w, h)), round(h * 320 / max(w, h))),
            interpolation=cv.INTER_AREA,
        )
        g = cv.cvtColor(small, cv.COLOR_BGR2GRAY)
        d = 0 if not seq else cv.absdiff(g, seq[-1]).mean() / 255
        dx, dy, z, r, conf = flow(seq[-1], g) if seq else [0, 0, 1, 0, 0]
        features.append(
            [d, g.mean() / 255, conf, dx, dy, z, cv.Laplacian(g, cv.CV_32F).var()]
        )
        seq.append(g)
        if i % every == every // 2 or i == min(count - 1, 3):
            ratio = min(1, 1080 / max(w, h))
            examples[i] = cv.resize(b, (round(w * ratio), round(h * ratio)))
        if i % 3 == 0:
            low = cv.resize(g, (9, 8))
            hashes.append([i, np.packbits(low[:, 1:] > low[:, :-1]).tobytes().hex()])
        features[-1].append(r)
    cap.release()
    if not seq:
        raise ValueError("Empty input")
    fs = np.array(features)
    cuts = events(fs[:, :7], fps)
    samples = []
    titles = []
    for i, b in examples.items():
        mask = vision.person(b) if vision.MODEL.exists() else np.zeros(b.shape[:2])
        m = cv.moments((mask > 0.55).astype("uint8"))
        area = m["m00"]
        center = (
            [m["m10"] / max(area, 1) / b.shape[1], m["m01"] / max(area, 1) / b.shape[0]]
            if area
            else [0.5, 0.5]
        )
        bands = [float(k.mean()) for k in np.array_split(mask, 5)]
        samples.append(
            dict(
                frame=i,
                person=round(area / mask.size, 4),
                center=center,
                bands=bands,
                sharp=features[i][6],
                light=features[i][1],
            )
        )
        if detail:
            for hit in ocr(b):
                hit.update(frame=i, keys=track(seq, hit["box"], i))
                titles.append(hit)
    camera = np.round(fs[:, [3, 4, 5, 7, 2]], 5).tolist()
    data = dict(
        version=3,
        sha=sha,
        path=str(path),
        size=[w, h],
        fps=fps,
        frames=len(seq),
        events=cuts,
        samples=samples,
        camera=camera,
        hashes=hashes,
        titles=titles,
        audio=sound(path),
        motion=float(np.median(fs[:, 0])),
        luma=fs[:, 1].round(4).tolist(),
    )
    save(cache, data)
    return data


def large_type(b):
    # Recover layout even when a foreground subject breaks OCR into partial words.
    h, w = b.shape[:2]
    blue, green, red = cv.split(b.astype("f"))
    mask = ((red > green + 47) & (red > blue + 37) & (green < 110)).astype("uint8")
    mask = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((4, 4), np.uint8))
    if not 0.025 < mask.mean() < 0.33:
        return None
    ys, xs = np.where(mask)
    x, r = np.percentile(xs, [1, 99])
    y, s = np.percentile(ys, [1, 99])
    if r - x < 0.28 * w or not 0.17 * h < s - y < 0.72 * h:
        return None
    rows = mask[int(y) : int(s)].sum(1)
    if rows.max() < 0.38 * (r - x):
        return None
    # A broad red wash or streak lacks repeated letter edges.
    region = mask[int(y) : int(s), int(x) : int(r)]
    if np.percentile(np.count_nonzero(region[:, 1:] != region[:, :-1], axis=1), 80) < 6:
        return None
    return dict(
        box=[x / w, y / h, (r - x) / w, (s - y) / h],
        font="ArchivoBlack",
        fontScore=0,
        confidence=0.69,
        text="",
        layoutOnly=True,
        color="#%02x%02x%02x" % tuple(np.median(b[mask > 0], axis=0)[::-1].astype(int)),
    )


def enrich(d):
    if d.get("layoutVersion"):
        return d
    cache = CACHE / (d["sha"] + "-layout2.json")
    if not cache.exists():
        v = cv.VideoCapture(d["path"])
        hits = []
        for sample in d["samples"]:
            i = sample["frame"]
            while v.get(1) < i:
                if not v.grab():
                    raise ValueError("Cannot seek frame")
            ok, b = v.read()
            if ok:
                a = large_type(b)
                if a:
                    x, y, w, h = a["box"]
                    behind = False
                    if vision.MODEL.exists():
                        r, c = b.shape[:2]
                        m = vision.person(b)[
                            int(y * r) : int((y + h) * r), int(x * c) : int((x + w) * c)
                        ]
                        behind = 0.05 < float((m > 0.5).mean()) < 0.8
                    hits.append(dict(a, frame=i, keys=[], behind=behind))
        v.release()
        save(cache, hits)
    d["titles"] += json.loads(cache.read_text())
    d["layoutVersion"] = 1
    return d


def gradual(d):
    if d.get("gradualVersion"):
        return d
    r = max(2, round(d["fps"] * 0.21))
    key = CACHE / (d["sha"] + "-tiny.npy")
    if not key.exists():
        raw = sp.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-threads",
                "2",
                "-i",
                d["path"],
                "-an",
                "-filter_threads",
                "1",
                "-vf",
                "scale=12:20:flags=area",
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "bgr24",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        np.save(key, np.frombuffer(raw, np.uint8).reshape(-1, 20, 12, 3))
    a = np.load(key).astype("f")
    if len(a) > 2 * r:
        run = abs(a[2 * r :] - a[: -2 * r]).mean((1, 2, 3))
        residual = abs(a[r:-r] - (a[2 * r :] + a[: -2 * r]) / 2).mean((1, 2, 3))
        q = run - 1.35 * residual
        for k in find_peaks(
            q, distance=round(0.65 * d["fps"]), height=18, prominence=7
        )[0]:
            i = int(k + r)
            if (
                i < 2 * r
                or i + 2 * r >= len(a)
                or any(abs(i - e["frame"]) < 3 * r for e in d["events"])
            ):
                continue
            d["events"].append(
                dict(
                    frame=i,
                    kind="dissolve",
                    frames=2 * r,
                    confidence=min(0.76, round(float(q[k]) / 55, 2)),
                )
            )
    d["events"].sort(key=lambda e: e["frame"])
    d["gradualVersion"] = 1
    return d
