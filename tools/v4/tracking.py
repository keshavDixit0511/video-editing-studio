"""Sample subject layers and propagate object boxes with sparse optical flow."""

import ctypes
import json
import os
import sys
from functools import lru_cache

import cv2 as cv
import numpy as np
from v3 import layers
from v3.scan import ROOT, save

CACHE = ROOT / "work/v4/tracks"
MODELS = ROOT / ".runtime/v4"


@lru_cache
def models():
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "work/v4/mpl"))
    sys.path.append(str(ROOT / ".runtime/vision4"))
    local = MODELS / "usr/lib/x86_64-linux-gnu/libGLESv2.so.2"
    if local.exists():
        ctypes.CDLL(str(local))
    import mediapipe as mp

    v = mp.tasks.vision
    segment = v.ImageSegmenter.create_from_options(
        v.ImageSegmenterOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(MODELS / "selfie_multiclass_256x256.tflite")
            ),
            output_category_mask=True,
            output_confidence_masks=False,
        )
    )
    hands = v.HandLandmarker.create_from_options(
        v.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(MODELS / "hand.task")
            ),
            num_hands=2,
            min_hand_detection_confidence=0.4,
        )
    )
    return mp, segment, hands


def follow(prev, gray, box):
    h, w = gray.shape
    x, y, a, b = box
    area = np.zeros_like(gray)
    area[int(y * h) : round((y + b) * h), int(x * w) : round((x + a) * w)] = 255
    pts = cv.goodFeaturesToTrack(prev, 64, 0.01, 3, mask=area)
    if pts is None:
        return box, 0
    nxt, ok, _ = cv.calcOpticalFlowPyrLK(prev, gray, pts, None)
    offsets = (nxt - pts)[ok.ravel() > 0].reshape(-1, 2)
    if len(offsets) < 3:
        return box, 0
    shift = np.median(offsets, axis=0)
    score = np.count_nonzero(np.linalg.norm(offsets - shift, axis=1) < 4) / len(pts)
    if score < 0.35:
        return box, 0
    return [
        float(np.clip(x + shift[0] / w, 0, 1 - a)),
        float(np.clip(y + shift[1] / h, 0, 1 - b)),
        a,
        b,
    ], round(score, 3)


def track(d, box=None):
    if box is not None:
        x, y, w, h = box
        if not (min(x, y) >= 0 and min(w, h) > 0 and x + w <= 1 and y + h <= 1):
            raise ValueError("Object box must fit the frame")
    key = d["sha"] + "-parts2-" + ("-".join(map(str, box)) if box else "auto")
    path = CACHE / key
    if (path / "index.json").exists():
        return json.loads((path / "index.json").read_text())
    mp, seg, hand = models()
    net = cv.FaceDetectorYN.create(
        str(ROOT / ".runtime/yunet.onnx"), "", (320, 320), 0.55
    )
    path.mkdir(parents=True, exist_ok=True)
    cap = cv.VideoCapture(d["path"])
    rows = []
    stride = max(1, round(d["fps"] / 4))
    cuts = {e["frame"] for e in d["events"]}
    prev = None
    try:
        for i in range(d["frames"]):
            if i % stride and i not in cuts and i != d["frames"] - 1:
                cap.grab()
                continue
            ok, b = cap.read()
            if not ok:
                raise ValueError(f"Frame {i} unavailable")
            h, w = b.shape[:2]
            sw, sh = [max(32, round(n * 448 / max(w, h))) for n in (w, h)]
            b = cv.resize(b, (sw, sh), interpolation=cv.INTER_AREA)
            gray = cv.cvtColor(b, cv.COLOR_BGR2GRAY)
            image = mp.Image(
                image_format=mp.ImageFormat.SRGB, data=cv.cvtColor(b, cv.COLOR_BGR2RGB)
            )
            result = seg.segment(image)
            labels = result.category_mask.numpy_view().squeeze().copy()
            z = layers.depth(b)
            hands = []
            for pts in hand.detect(image).hand_landmarks:
                xy = np.array([[p.x, p.y] for p in pts])
                hands.append(xy.round(4).tolist())
                cv.fillConvexPoly(labels, cv.convexHull(np.int32(xy * [sw, sh])), 6)
            net.setInputSize((sw, sh))
            faces = net.detect(b)[1]
            face = None
            if faces is not None and len(faces):
                face = (
                    (max(faces, key=lambda f: f[2] * f[3])[:4] / [sw, sh, sw, sh])
                    .round(4)
                    .tolist()
                )
            conf = 1
            if box and prev is not None:
                box, conf = follow(prev, gray, box) if i not in cuts else (box, 0)
            prev = gray
            where = np.argwhere(labels > 0)
            focus = [0.5, 0.5]
            if len(where):
                focus = (where.mean(0)[::-1] / [sw, sh]).round(4).tolist()
            if face:
                focus = [face[0] + face[2] / 2, face[1] + face[3] / 2]
            if box and conf:
                focus = [box[0] + box[2] / 2, box[1] + box[3] / 2]
            layers_img = np.dstack([labels, (z * 255).astype("uint8"), gray])
            if not cv.imwrite(str(path / f"{i}.png"), layers_img):
                raise OSError("Track cache write failed")
            rows.append(
                {
                    "frame": i,
                    "focus": focus,
                    "face": face,
                    "hands": hands,
                    "object": box,
                    "confidence": conf,
                    "area": (np.bincount(labels.ravel(), minlength=7) / labels.size)
                    .round(4)
                    .tolist(),
                }
            )
    finally:
        cap.release()
    index = {"key": key, "rows": rows}
    save(path / "index.json", index)
    return index


@lru_cache(20)
def read_layer(key, i):
    if not key or "/" in key or ".." in key:
        raise ValueError("Invalid tracking cache key")
    layer = cv.imread(str(CACHE / key / f"{i}.png"))
    if layer is None:
        raise ValueError("Rebuild the project to populate its tracking cache")
    return layer


def at(index, n):
    rows = index["rows"]
    j = int(np.searchsorted([r["frame"] for r in rows], n))
    a, b = rows[max(0, j - 1)], rows[min(len(rows) - 1, j)]
    u = np.clip((n - a["frame"]) / max(1, b["frame"] - a["frame"]), 0, 1)
    focus = np.array(a["focus"]) * (1 - u) + np.array(b["focus"]) * u
    row = a if u < 0.5 else b
    return focus, row, read_layer(index["key"], row["frame"])
