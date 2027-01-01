"""Sample actual composites and accept only measured improvements."""

from copy import deepcopy

import cv2 as cv
import numpy as np

from .render import Compositor


def evaluate(p, width=144, samples=20):
    indices = set(np.linspace(0, p["frames"] - 1, min(samples, p["frames"]), dtype=int))
    indices.update((t["start"] + t["end"]) // 2 for t in p["titles"])
    comp = Compositor(p, width)
    light = []
    clipping = []
    residual = []
    changes = []
    prev = None
    try:
        for n in sorted(indices):
            gray = cv.cvtColor(comp.frame(n), cv.COLOR_BGR2GRAY)
            target = p["style"]["colors"][int(n * len(comp.ev) / p["frames"])][2][0]
            residual.append((target - np.median(gray)) / 255)
            light.append(gray.mean() / 255)
            clipping.append(np.mean((gray < 4) | (gray > 251)))
            if prev is not None:
                changes.append(cv.absdiff(prev, gray).mean() / 255)
            prev = gray
    finally:
        comp.close()
    cover, contrast, face = np.mean(list(comp.metrics.values()) or [(0, 0.5, 0)], 0)
    dark = np.mean(np.abs(residual))
    clipped = np.mean(clipping)
    static = np.mean(np.array(changes) < 0.005)
    score = (
        100
        - 32 * cover
        - 28 * face
        - 40 * max(0, 0.36 - contrast)
        - 32 * dark
        - 20 * clipped
        - 12 * static
    )
    return {
        k: round(float(v), 4)
        for k, v in {
            "score": score,
            "maskRisk": cover,
            "contrast": contrast,
            "face": face,
            "clipping": clipped,
            "exposure": np.mean(light),
            "bias": np.mean(residual),
            "toneError": dark,
            "static": static,
            "samples": len(indices),
        }.items()
    }


def refine(p, width=144, samples=20):
    before = evaluate(p, width, samples)
    alt = deepcopy(p)
    opt = alt["settings"]
    if before["maskRisk"] > 0.13 or before["face"] > 0.06:
        opt["behind"] = False
        for t in alt["titles"]:
            t.update(y=0.745, x=0.5, keys=[])
    if before["contrast"] < 0.36:
        for t in alt["titles"]:
            t.update(color="#fff9ed")
            # Some bundled variable fonts default to hairline weight.
            if t.get("font") in {
                "Montserrat",
                "Inter",
                "DMSans",
                "GeistMono",
                "Nunito",
            }:
                t["font"] = "Poppins-SemiBold"
    opt["light"] = float(np.clip(opt["light"] + before["bias"] * 0.55, -0.12, 0.12))
    if before["clipping"] > 0.14:
        opt["grade"] *= 0.8
    after = evaluate(alt, width, samples)
    improved = after["score"] > before["score"]
    return (alt if improved else p), {
        "before": before,
        "trial": after,
        "accepted": improved,
    }
