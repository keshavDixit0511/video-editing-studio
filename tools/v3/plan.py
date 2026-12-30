"""Portable templates contain measurements, never reference media or OCR copy."""

import json
import numpy as np
from .scan import ROOT
import creative
import vision

PROFILE = ROOT / "work/v3/preferences.json"
DEFAULT = dict(
    mask="person",
    readability=True,
    grade=None,
    fx=None,
    camera=True,
    transitions=True,
    titles=True,
    behind=False,
    beatSync=True,
    intensity=0.65,
    speed=False,
    soundEffects=False,
    graphic=None,
    animation="spring",
    font="InstrumentSerif-Italic",
    avoid=[],
    favorites=[],
)
LOOKS = {
    "cinematic": "cinematic-travel",
    "emotional": "dark",
    "energetic": "sports",
    "minimal": "documentary",
    "luxury": "luxury",
    "viral": "viral",
    "reference": None,
}


def preferences():
    return {**DEFAULT, **(json.loads(PROFILE.read_text()) if PROFILE.exists() else {})}


def template(d):
    # Estimate shot-relative camera trajectories. Exclude low-inlier motion.
    keys = []
    state = np.zeros(4)
    cuts = {v["frame"] for v in d["events"]}
    for i, (x, y, z, r, c) in enumerate(d["camera"]):
        if i in cuts:
            state[:] = 0
        elif c > 0.45 and 0.85 < z < 1.16:
            state = np.clip(
                state * 0.965 + [x, y, z - 1, r],
                [-0.11, -0.11, -0.12, -9],
                [0.11, 0.11, 0.18, 9],
            )
        if i % 3 == 0 or i in cuts or i + 1 in cuts:
            keys.append([i, *state.round(5).tolist()])
    titles = [
        {k: v for k, v in t.items() if k != "text"}
        for t in d["titles"]
        if t.get("layoutOnly")
        or (
            "@" not in t["text"]
            and "_" not in t["text"]
            and sum(v.isalpha() for v in t["text"]) >= 3
            and t["confidence"] > 0.68
            and t["box"][3] > 0.022
        )
    ]
    return dict(
        schema="studio-style/3",
        fps=d["fps"],
        frames=d["frames"],
        aspect=d["size"],
        cuts=d["events"],
        camera=keys,
        titles=titles,
        beats=d["audio"].get("seconds", []),
        accents=d["audio"].get("peaks", []),
        motion=d["motion"],
    )


def candidates(sources):
    pool = []
    for j, d in enumerate(sources):
        for s in d["samples"]:
            f = s["frame"]
            sig = int(d["hashes"][min(f // 3, len(d["hashes"]) - 1)][1], 16)
            if s["light"] < 0.035 or s["light"] > 0.96:
                continue
            scene = next(iter(s.get("scene", {})), "unknown")
            if scene == "text on a blank screen" and s["light"] < 0.095:
                continue
            if any((sig ^ r["hash"]).bit_count() <= 4 for r in pool):
                continue
            q = (
                min(s["sharp"] / 450, 1)
                + 1
                - abs(0.48 - s["light"])
                + min(0.5, s["person"])
            )
            pool.append(
                dict(
                    source=j,
                    frame=f,
                    scene=scene,
                    hash=sig,
                    quality=float(q),
                    energy=float(np.linalg.norm(d["camera"][f][:2])),
                    sample=s,
                )
            )
    return pool


def choose(pool, role, prior):
    def score(r):
        scene = r["scene"]
        bonus = {
            "hook": r["energy"] * 10,
            "build": 0.3 * (scene != prior),
            "peak": 0.8 * ("smiling" in scene or "friends" in scene) + r["energy"] * 12,
            "release": 0.8 * ("landscape" in scene or "temple" in scene)
            - r["energy"] * 8,
        }[role]
        return r["quality"] + bonus - 0.12 * r.get("uses", 0)

    r = max(pool, key=score)
    r["uses"] = r.get("uses", 0) + 1
    return r


def recommend(d):
    labels = " ".join(next(iter(s.get("scene", {})), "") for s in d["samples"])
    if "temple" in labels:
        return "emotional"
    if d["motion"] > 0.052:
        return "energetic"
    if "mountains" in labels or "landscape" in labels:
        return "cinematic"
    return "minimal"


def project(
    sources,
    refs=None,
    mode="match",
    seconds=None,
    look="reference",
    words=None,
    prefs=None,
    music=None,
):
    refs = refs or {}
    d = sources[0]
    fps = d["fps"]
    refs = {"base": template(d), **refs}
    base = refs["base"]
    timing = refs.get("timing", base)
    cam = refs.get("camera", base)
    type_ref = refs.get("titles", base)
    fx_ref = refs.get("effects", base)
    own = (
        not refs.keys() - {"base"}
        and base == template(d)
        and len(sources) == 1
        and mode != "director"
    )
    count = round(
        fps
        * (
            seconds
            or (
                d["frames"] / fps
                if own or mode != "match"
                else timing["frames"] / timing["fps"]
            )
        )
    )
    if count < 1:
        raise ValueError("Empty duration")
    opts = {**preferences(), **(prefs or {})}
    if look == "auto":
        look = next(
            (
                x
                for x in opts["favorites"] + [recommend(d), "minimal", *LOOKS]
                if x in LOOKS and x not in opts["avoid"]
            ),
            "minimal",
        )
    recipe = creative.recipe("edit", LOOKS[look]) if LOOKS[look] else {}
    if look == "minimal":
        recipe = {"transition": "dissolve"}
    if not opts["transitions"]:
        recipe.pop("transition", None)
    audio = music["audio"] if music else d["audio"]
    beats = [round(t * fps) for t in audio.get("seconds", []) if t * fps < count]
    peak = max(
        audio.get("peaks", []),
        key=lambda t: audio["energy_100ms"][round(t * 10)] if t < count / fps else -1,
        default=count * 0.77 / fps,
    )
    peak = float(np.clip(peak * fps / count, 0.55, 0.88))
    if mode == "director":
        step = round(
            fps
            * dict(energetic=1.1, viral=1.35, emotional=3.4, minimal=4).get(look, 2.4)
        )
        events = [
            dict(
                frame=i,
                kind=recipe.get("transition", "dissolve"),
                frames=round(fps * 0.26),
                confidence=0.5,
            )
            for i in range(step, count - step // 3, step)
        ]
    else:
        events = [
            dict(
                e,
                frame=round(e["frame"] * count / timing["frames"]),
                frames=round(e["frames"] * fps / timing["fps"]),
            )
            for e in timing["cuts"]
        ]
    bounds = [0]
    marks = {}
    for e in events:
        f = e["frame"]
        if mode != "match" and beats and opts["beatSync"]:
            beat = min(beats, key=lambda x: abs(f - x))
            if abs(beat - f) < fps * 0.17:
                f = beat
        gap = 1 if mode == "match" else max(2, round(fps * 0.32))
        if bounds[-1] + gap <= f <= count - gap:
            bounds.append(f)
            marks[f] = e
    bounds.append(count)
    pool = candidates(sources)
    prior = None
    shots = []
    titles = []
    warnings = []
    if own and count > d["frames"]:
        raise ValueError("Choose director mode for a longer montage")
    if not pool and not own:
        raise ValueError("No usable shots")
    for j, (a, b) in enumerate(zip(bounds, bounds[1:])):
        role = (
            "hook"
            if j == 0
            else (
                "release"
                if a / count > peak + 0.1
                else "peak" if a / count <= peak < b / count + 0.1 else "build"
            )
        )
        if own:
            sid = 0
            start = a
            s = min(d["samples"], key=lambda x: abs(x["frame"] - (a + b) / 2))
            prior = next(iter(s.get("scene", {})), "unknown")
        else:
            pick = choose(pool, role, prior)
            sid = pick["source"]
            s = pick["sample"]
            prior = pick["scene"]
            src = sources[sid]
            need = round((b - a) * src["fps"] / fps)
            start = max(0, min(src["frames"] - need, pick["frame"] - need // 2))
        src = sources[sid]
        available = src["frames"] - start
        length = min(available, max(1, round((b - a) * src["fps"] / fps)))
        if length < 1:
            raise ValueError("Requested duration exceeds source")
        if length < (b - a) * src["fps"] / fps - 1:
            warnings.append(f"Shot {j}: slowed to fit")
        e = marks.get(a, {})
        effect = e
        if fx_ref is not timing and fx_ref["cuts"]:
            effect = min(
                fx_ref["cuts"],
                key=lambda x: abs(x["frame"] / fx_ref["frames"] - a / count),
            )
        kind = recipe.get("transition", effect.get("kind", "cut"))
        if (own and look == "reference") or not a or not opts["transitions"]:
            kind = "cut"
        if (
            opts["transitions"]
            and mode == "director"
            and len(shots)
            and prior == shots[-1]["scene"]
            and not recipe
        ):
            kind = "match"

        shots.append(
            dict(
                start=a,
                end=b,
                source=sid,
                inFrame=start,
                length=length,
                role=role,
                scene=prior,
                transition=kind,
                overlap=(
                    0
                    if kind == "cut"
                    else min(b - a, max(2, int(effect.get("frames", 0) or fps * 0.24)))
                ),
                confidence=e.get("confidence", 1),
                ramp=recipe.get("ramp", "smooth") if opts["speed"] else None,
                camera=recipe.get("camera") if opts["camera"] else None,
                focus=s["center"],
            )
        )
    if opts["mask"] == "depth" and not (ROOT / ".runtime/depth.onnx").exists():
        warnings.append("Depth unavailable, using person masks")
    if not vision.MODEL.exists() and opts["behind"]:
        warnings.append("Person model missing, titles will appear in front")
    if not own and not music and d["audio"]:
        warnings.append(
            "First source audio remains continuous across re-edits. Supply a music bed for dialogue footage."
        )
    if any(b - a < fps for a, b in zip(bounds, bounds[5:])):
        warnings.append("Rapid transitions: review for flashes before publication")
    if words and len(words) > count:
        raise ValueError("More cues than frames")
    if words:
        anchors = [0]
        hits = type_ref["titles"]
        for j in range(1, len(words)):
            ideal = round(j * count / len(words))
            nearby = [round(h["frame"] * count / type_ref["frames"]) for h in hits]
            nearest = min(nearby, key=lambda x: abs(ideal - x), default=ideal)
            anchors.append(
                nearest
                if abs(ideal - nearest) < 0.22 * count / len(words)
                and anchors[-1] < nearest < count
                else ideal
            )
        anchors.append(count)
        for j, word in enumerate(words):
            if not word:
                continue
            a, b = anchors[j : j + 2]
            sh = next(x for x in shots if x["start"] <= a < x["end"])
            sample = min(
                sources[sh["source"]]["samples"],
                key=lambda x: abs(x["frame"] - sh["inFrame"]),
            )
            y = min([0.28, 0.68], key=lambda q: sample["bands"][int(5 * q)])
            hit = (
                min(
                    hits, key=lambda h: abs(h["frame"] / type_ref["frames"] - a / count)
                )
                if hits
                else None
            )
            if hit and hit["confidence"] > 0.68:
                x0, y0, w, h = hit["box"]
                y = y0 + h / 2
            else:
                hit = {}
            titles.append(
                dict(
                    start=a,
                    end=b,
                    text=word,
                    x=float(hit["box"][0] + hit["box"][2] / 2) if hit else 0.5,
                    y=float(y),
                    font=hit.get("font", opts["font"]),
                    size=float(
                        np.clip(
                            hit.get("box", [0, 0, 0, 0.07])[3]
                            * d["size"][1]
                            / d["size"][0],
                            0.098 if opts["readability"] else 0.055,
                            0.18,
                        )
                    ),
                    color=hit.get("color", "#fff9ec"),
                    behind=opts["behind"]
                    or (hit.get("behind", False) and mode == "match"),
                    animation=opts["animation"],
                    keys=[
                        [
                            round((k[0] - hit["frame"]) / type_ref["fps"] * fps)
                            + round(fps * 0.35),
                            *k[1:],
                        ]
                        for k in hit.get("keys", [])
                    ],
                    confidence=hit.get("confidence", 0),
                )
            )
    assets = [
        dict(
            path=x["path"],
            sha=x["sha"],
            fps=x["fps"],
            frames=x["frames"],
            size=x["size"],
        )
        for x in sources
    ]
    return dict(
        schema="studio/3",
        fps=fps,
        frames=count,
        size=d["size"],
        mode=mode,
        look=look,
        assets=assets,
        shots=shots,
        titles=titles,
        options=opts,
        tracks={
            "camera": (
                []
                if own or not opts["camera"]
                else [[k[0] * count / cam["frames"], *k[1:]] for k in cam["camera"]]
            ),
            "beats": beats,
            "peak": peak,
            "overlays": [],
        },
        audio=music["path"] if music else d["path"],
        warnings=warnings,
    )


def repair(p):
    if p["options"]["animation"] not in (
        "static",
        "spring",
        "curve",
        "orbit",
        "track",
        "flip",
        "letters",
        "recovered",
        *creative.CAT["type"],
    ):
        raise ValueError("Unknown title animation")
    if p["options"].get("mask", "person") not in ("person", "depth"):
        raise ValueError("Unknown mask mode")
    if not 0 <= p["options"]["intensity"] <= 1:
        raise ValueError("Intensity must be 0 to 1")
    for k in ("grade", "graphic", "fx"):
        if p["options"][k] and p["options"][k] not in creative.CAT[k]:
            raise ValueError(f"Unknown {k}")
    if p["schema"] != "studio/3" or not p["shots"] or p["fps"] <= 0:
        raise ValueError("Invalid project")
    edits = []
    last = 0
    for i, s in enumerate(p["shots"]):
        if (
            s["start"] != last
            or s["end"] <= last
            or s["transition"] not in ["cut", *creative.CAT["transition"]]
        ):
            raise ValueError("Invalid shot " + str(i))
        src = p["assets"][s["source"]]
        if not 0 <= s["inFrame"] < s["inFrame"] + s["length"] <= src["frames"]:
            raise ValueError("Source bounds")
        n = min(max(0, s["overlap"]), s["end"] - last, last)
        if n != s["overlap"]:
            edits.append(f"Clamped transition {i}")
            s["overlap"] = n
        last = s["end"]
    if last != p["frames"]:
        raise ValueError("Timeline gap")
    for t in p["titles"]:
        if not 0 <= t["start"] < t["end"] <= last:
            raise ValueError("Title bounds")
        for k, lo, hi in [("x", 0.12, 0.88), ("y", 0.14, 0.8), ("size", 0.025, 0.32)]:
            value = min(hi, max(lo, t[k]))
            if value != t[k]:
                edits.append(f'Adjusted title {k} at {t["start"]}')
                t[k] = value
    p["warnings"].extend(edits)
    return edits
