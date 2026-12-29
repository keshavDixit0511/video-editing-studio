"""Render every catalog entry, optionally sampling a local video."""

import hashlib
import sys

from creative import CAT, cv, np, paint, ramp, recipe, transition


def landscape(i, w=180):
    h = w * 16 // 9
    x, y = np.meshgrid(np.arange(w) / w, np.arange(h) / h)
    a = np.array([95, 62, 30]) if i < 36 else np.array([115, 55, 75])
    b = np.array([172, 204, 255]) if i < 36 else np.array([112, 142, 250])
    im = (a + (b - a) * np.minimum(1, y[:, :, None] * 1.68)).astype("uint8")
    cv.circle(
        im,
        (int(w * (0.68 if i < 36 else 0.29)), int(h * 0.38)),
        int(0.105 * w),
        (170, 235, 255),
        -1,
    )
    for j in range(5):
        ridge = (
            0.49
            + 0.088 * j
            + 0.09 * np.sin(x * 4 + j * 3 + i * 0.012)
            + 0.025 * np.cos(x * 11 - j * 3 + i * 0.018)
        )
        im[y > ridge] = (
            np.array([130, 124, 86] if i < 36 else [120, 76, 117])
            - np.array([22, 25, 17]) * j
        )
    return im


def fixture(src):
    if not src:
        return [landscape(i) for i in range(72)]
    cap = cv.VideoCapture(str(src))
    frames = []
    for i in range(900):
        if not cap.grab():
            raise ValueError("Expected a 30s test reel")
        if 686 <= i < 722 or 546 <= i < 582:
            frames.append(
                cv.resize(cap.retrieve()[1], (180, 320), interpolation=cv.INTER_AREA)
            )
    return frames[36:] + frames[:36]


def sample(frames, cat, k, t):
    plan = recipe(cat, k)
    a = frames[round(35 * ramp(plan.get("ramp"), t))]
    b = frames[36 + round(35 * t)]
    if cat == "edit":
        if t < 0.38:
            plan.pop("graphic")
            progress = t / 0.38
        else:
            plan.pop("type")
            progress = min(1, (t - 0.38) / 0.41)
        im = paint(
            a, t, {k: v for k, v in plan.items() if k not in ("type", "graphic")}, {}
        )
        im = paint(
            im,
            progress,
            {k: v for k, v in plan.items() if k in ("type", "graphic")},
            dict(still=frames[0], energy=0.5 + 0.4 * np.sin(t * 20)),
        )
    else:
        im = paint(a, t, plan, dict(still=frames[0], energy=0.5 + 0.4 * np.sin(t * 20)))
    if "transition" in plan:
        u = t if cat == "transition" else np.clip((t - 0.68) * 3.125, 0, 1)
        im = transition(im, b, plan["transition"], float(u))
    return im


def check(src=None):
    frames = fixture(src)
    seen = {}
    assert {k: len(v) for k, v in CAT.items()} == dict(
        edit=25, grade=25, transition=40, ramp=10, camera=20, fx=20, graphic=30, type=24
    )
    for cat, rows in CAT.items():
        for name in rows:
            h = hashlib.sha256()
            changed = False
            for t in (0.08, 0.21, 0.39, 0.58, 0.74, 0.87):
                out = sample(frames, cat, name, t)
                assert out.shape == (320, 180, 3) and out.dtype == np.uint8
                h.update(out.tobytes())
                changed |= not np.array_equal(out, frames[round(35 * t)])
            key = h.hexdigest()
            assert changed, (cat, name, "unchanged")
            assert key not in seen, (cat, name, seen.get(key))
            seen[key] = [cat, name]
            if cat == "ramp":
                v = [ramp(name, x) for x in np.linspace(0, 1, 101)]
                assert np.allclose([v[0], v[-1]], [0, 1]) and min(np.diff(v)) >= -1e-7
            if cat == "transition":
                for t in [0, 1]:
                    assert np.array_equal(
                        sample(frames, cat, name, t), frames[71 if t else 0]
                    )
        print(cat, len(rows), "passed", flush=True)
    assert len(seen) == 194


if __name__ == "__main__":
    check(*sys.argv[1:])
