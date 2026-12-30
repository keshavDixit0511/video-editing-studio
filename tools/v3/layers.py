"""Depth-aware, temporally aligned foreground layers."""

from functools import lru_cache
import numpy as np
import cv2 as cv
from .scan import ROOT, vision

weights = ROOT / ".runtime/depth.onnx"


@lru_cache(1)
def session():
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.log_severity_level = 3
    return ort.InferenceSession(
        str(weights),
        opts,
        providers=[
            p
            for p in ("CUDAExecutionProvider", "CPUExecutionProvider")
            if p in ort.get_available_providers()
        ],
    )


def depth(b):
    h, w = b.shape[:2]
    scale = 224 / max(w, h)
    x = cv.resize(
        b, (max(56, round(w * scale / 14) * 14), max(56, round(h * scale / 14) * 14))
    )[:, :, ::-1]
    x = (x / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    z = session().run(None, {"pixel_values": x.transpose(2, 0, 1)[None].astype("f")})[
        0
    ][0]
    low, high = np.percentile(z, [3, 97])
    return cv.resize(
        np.clip((z - low) / max(high - low, 0.001), 0, 1).astype("f"), (w, h)
    )


class Matte:
    def __init__(self, mode="person"):
        self.mode = mode
        self.last = None

    def __call__(self, b):
        h, w = b.shape[:2]
        gray = cv.resize(cv.cvtColor(b, cv.COLOR_BGR2GRAY), (160, 96))
        m = vision.person(b) if vision.MODEL.exists() else np.zeros((h, w), np.float32)
        if self.mode == "depth" and weights.exists():
            m = np.maximum(m, np.clip((depth(b) - 0.61) * 6, 0, 1))
        if self.last is not None:
            old, prev = self.last
            flow = cv.calcOpticalFlowFarneback(
                gray, old, None, 0.5, 3, 15, 3, 5, 1.2, 0
            )
            yy, xx = np.mgrid[:96, :160].astype("f")
            warped = cv.remap(
                prev, xx + flow[:, :, 0], yy + flow[:, :, 1], cv.INTER_LINEAR
            )
            prior = cv.resize(warped, (w, h))
            agree = np.clip(1 - abs(prior - m) * 2, 0, 1)
            m = m + 0.32 * agree * (prior - m)
        self.last = gray, cv.resize(m, (160, 96))
        return np.clip(m, 0, 1)


def isolate(path, out, width, mode):
    from .render import Reader, encode, fit

    reader = Reader(path)
    v = reader.v
    w = width or int(v.get(3))
    h = round(w * v.get(4) / v.get(3))
    if not str(out).endswith(".mov"):
        raise ValueError("Use .mov")
    if not vision.MODEL.exists():
        raise ValueError("Install the person model")
    if mode == "depth" and not weights.exists():
        raise ValueError("Install depth weights")
    matte = Matte(mode)

    def layers():
        for n in range(int(v.get(7))):
            b = fit(reader.get(n), w, h)
            yield np.dstack((b, (matte(b) * 255).astype("uint8")))

    try:
        encode(layers(), out, w, h, v.get(5), True)
    finally:
        reader.close()
