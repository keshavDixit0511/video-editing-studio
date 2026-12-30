"""Optional offline CLIP scene cues. Scores are relative, not probabilities."""

import numpy as np
import cv2 as cv
import json
from functools import lru_cache
from .scan import ROOT, CACHE, save

BASE = ROOT / ".runtime/clip"
LABELS = [
    "friends laughing together",
    "temple and prayer bells",
    "hiking in mountains",
    "person walking on a city street",
    "portrait posing indoors",
    "night sky and moon",
    "a flower in close up",
    "text on a blank screen",
    "outdoor action and sports",
    "a quiet landscape",
    "a person smiling at camera",
    "a talking presenter",
    "a product advertisement",
]


def unit(x):
    return x / np.maximum(1e-9, np.linalg.norm(x, axis=-1, keepdims=True))


@lru_cache
def models():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.log_severity_level = 3

    def load(k):
        return ort.InferenceSession(
            str(BASE / (k + "_model_quantized.onnx")),
            opts,
            providers=[
                p
                for p in ("CUDAExecutionProvider", "CPUExecutionProvider")
                if p in ort.get_available_providers()
            ],
        )

    tok = Tokenizer.from_file(str(BASE / "tokenizer.json"))
    enc = load("text")
    vectors = np.vstack(
        [
            enc.run(
                None,
                {"input_ids": np.array([tok.encode("a photo of " + x).ids], np.int64)},
            )[0]
            for x in LABELS
        ]
    )
    return load("vision"), unit(vectors)


def tag(d):
    if not all(
        (BASE / k).exists()
        for k in (
            "vision_model_quantized.onnx",
            "text_model_quantized.onnx",
            "tokenizer.json",
        )
    ):
        return d
    key = CACHE / (d["sha"] + "-labels-v1.json")
    if not key.exists():
        model, vectors = models()
        v = cv.VideoCapture(d["path"])
        labels = []
        for s in d["samples"]:
            while v.get(1) < s["frame"]:
                if not v.grab():
                    raise ValueError("Cannot seek scene")
            ok, b = v.read()
            if not ok:
                raise ValueError("Cannot seek scene sample")
            rgb = (
                cv.resize(b, (224, 224), interpolation=cv.INTER_AREA)[:, :, ::-1] / 255
            )
            x = (rgb - [0.48145466, 0.4578275, 0.40821073]) / [
                0.26862954,
                0.26130258,
                0.27577711,
            ]
            vec = model.run(
                None, {"pixel_values": x.transpose(2, 0, 1)[None].astype("f")}
            )[0]
            pred = (unit(vec) @ vectors.T)[0]
            top = np.argsort(-pred)[:2]
            labels.append({LABELS[j]: round(float(pred[j]), 4) for j in top})
        v.release()
        save(key, labels)
    for s, k in zip(d["samples"], json.loads(key.read_text())):
        s["scene"] = k
    return d
