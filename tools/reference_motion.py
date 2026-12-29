"""Time-based compositing without source colour transforms. Frame indices are zero based."""

import cv2 as cv
import numpy as np


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def pulse(i, centres, radius):
    return ease(1 - min(abs(i - p) for p in centres) / radius)


def compose(a, i, get, multiple, x, y):
    j = sum(i >= p for p in a["cuts"])
    t = i - ([0] + a["cuts"])[j] if multiple else i
    zoom = 1
    for e in a["effects"]:
        if e["kind"] == "zoom":
            zoom += pulse(i, e["centres"], e["radius"]) * e["amount"]
    b = get(j, t, zoom)
    h, w = b.shape[:2]
    for e in a["effects"]:
        kind = e["kind"]
        if kind == "alternate":
            # Each reference switch starts a blend. Thin out fast switches by default.
            switches = e["switches"][:: e["stride"]]
            k = sum(i >= p for p in switches)
            if k:
                u = ease((i - switches[k - 1] + 1) / max(1, e["blend"]))
                mix = u if k % 2 else 1 - u
                if mix:
                    b = cv.addWeighted(b, 1 - mix, get(1, i, 1), mix, 0)
        elif kind == "overlay":
            amount = e["opacity"] * pulse(i, e["peaks"], e["radius"])
            if i < e["radius"]:
                amount = 1 - ease(i / e["radius"])
            if amount:
                layer = get(1, i, 1)
                if i < e["radius"]:
                    b = cv.addWeighted(b, 1 - amount, layer, amount, 0)
                else:
                    # Screen a separately supplied flower or moving texture on black.
                    b = 255 - cv.multiply(
                        255 - b,
                        255 - cv.convertScaleAbs(layer, alpha=amount),
                        scale=1 / 255,
                    )
        elif kind == "white-dissolve":
            u = pulse(i, e["centres"], e["radius"]) * e["amount"]
            if u:
                b = cv.addWeighted(b, 1 - u, np.full_like(b, 255), u, 0)
        elif (
            kind in ("whip", "diagonal-open", "panel", "burn")
            and e["start"] <= i < e["end"]
        ):
            p = (i - e["start"]) / (e["end"] - e["start"])
            if kind == "whip":
                b = cv.warpAffine(
                    b,
                    np.float32([[1, 0, w * 0.35 * (1 - p) ** 3], [0, 1, 0]]),
                    (w, h),
                    borderMode=cv.BORDER_REFLECT_101,
                )
            elif kind == "diagonal-open":
                b[np.abs(y - 0.5 + 0.14 * (x - 0.5)) > 0.6 * ease(p)] = 0
            elif kind == "panel":
                u = ease(min(p * 4, (1 - p) * 4))
                b[(np.abs(x - 0.5) < 0.22 * u) & (np.abs(y - 0.5) < 0.45)] = 255
            else:
                # Synthetic moving light on a separate black leader, followed by a reveal.
                d = i - min(e["peaks"], key=lambda p: abs(p - i))
                u = d / e["radius"]
                alpha = ease((p - 0.86) / 0.14)
                field = np.exp(
                    -(
                        (
                            (
                                x
                                - 0.5
                                - u * 0.85
                                + 0.24 * (y - 0.5)
                                + 0.08 * np.sin(8 * y + i * 0.3)
                            )
                            / 0.31
                        )
                        ** 2
                    )
                ) * ease(1 - abs(u))
                leader = (field[:, :, None] * np.float32([92, 177, 252])).astype(
                    "uint8"
                )
                b = cv.addWeighted(leader, 1 - alpha, b, alpha, 0)
    return b


def envelope(a, i):
    return min(1, (i + 1) / max(1, a["intro"]), (a["frames"] - i) / max(1, a["outro"]))
