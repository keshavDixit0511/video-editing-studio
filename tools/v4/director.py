"""Plan an edit against a reference while retaining editable source decisions."""

import itertools
import sqlite3
from pathlib import Path

import creative
import numpy as np
from studio3 import load
from v3.plan import project
from v3.scan import ROOT, probe

from . import analysis, tracking

MEMORY = ROOT / "work/v4/preferences.db"
MODES = ("match", "story", "pulse")
TYPES = ("orbit3d", "plane", "recovered", "static")
DEFAULTS = {
    "match": (0.74, 0.82, "recovered"),
    "story": (0.36, 0.38, "plane"),
    "pulse": (0.55, 0.97, "orbit3d"),
}
ASPECTS = {
    "9:16": [1080, 1920],
    "4:5": [1080, 1350],
    "16:9": [1920, 1080],
    "1:1": [1080, 1080],
}


def memory(vote=None, db=None):
    db = Path(db or MEMORY)
    db.parent.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(db)
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS votes (mode TEXT, grade REAL, motion REAL, lettering TEXT, rating INT)"
        )
        if vote:
            settings, rating = vote
            if rating not in (-1, 1):
                raise ValueError("Rating must be +1 or -1")
            con.execute(
                "INSERT INTO votes VALUES(?,?,?,?,?)",
                (
                    settings["mode"],
                    settings["grade"],
                    settings["motion"],
                    settings["type"],
                    rating,
                ),
            )
            con.commit()
        return con.execute(
            "SELECT * FROM votes ORDER BY rowid DESC LIMIT 100"
        ).fetchall()
    finally:
        con.close()


def preferences(mode, history):
    def score(k):
        return sum(v * 0.96**i for i, (m, _, _, _, v) in enumerate(history) if m == k)

    if mode == "auto":
        mode = max(MODES, key=score)
    grade, motion, kind = DEFAULTS[mode]
    liked = [(g, m, t) for k, g, m, t, v in history if k == mode and v > 0]
    if liked:
        grade, motion = np.mean([r[:2] for r in liked[:5]], axis=0)
        kind = liked[0][2]
    return {
        "mode": mode,
        "grade": float(grade),
        "motion": float(motion),
        "type": kind,
        "behind": True,
        "depth": 0.65,
        "light": 0.0,
    }


def role(t, peak, first):
    if first:
        return "hook"
    if t > peak + 0.14:
        return "release"
    if t >= peak - 0.12:
        return "peak"
    return "build"


def select(sources, shots, style, rhythm, fps, count, mode):
    # Collect candidate windows confined to individual raw shots.
    pool = []
    for sid, d in enumerate(sources):
        bounds = [0] + [e["frame"] for e in d["events"]] + [d["frames"]]
        for a, b in itertools.pairwise(bounds):
            if b - a < max(3, d["fps"] * 0.15):
                continue
            rows = [s for s in d["samples"] if a <= s["frame"] < b]
            if not rows:
                rows = [min(d["samples"], key=lambda s: abs(s["frame"] - (a + b) / 2))]
            for s in rows:
                f = int(np.clip(s["frame"], a, b - 1))
                energy = min(
                    1,
                    np.mean(
                        [
                            np.hypot(*x[:2])
                            for x in d["camera"][max(a, f - 5) : min(b, f + 6)]
                        ]
                    )
                    * 30,
                )
                label = next(iter(s.get("scene", {})), "unknown")
                quality = (
                    0.35 * min(s["sharp"] / 440, 1)
                    + 0.65 * (1 - abs(s["light"] - 0.48))
                    - 0.8 * (s["light"] < 0.05)
                )
                pool.append((sid, a, b, f, energy, label, quality))
    if not pool:
        raise ValueError("No usable source intervals")
    peaks = [
        i
        for i in rhythm["drops"] + rhythm["peaks"]
        if 0.38 * count <= i * fps < 0.9 * count
    ]
    peak = (
        min(peaks, key=lambda t: abs(t * fps / count - 0.72), default=0.7 * count / fps)
        * fps
        / count
    )
    prior = []
    ev = np.asarray(style["evidence"])
    for j, s in enumerate(shots):
        a, b = s["start"], s["end"]
        t = (a + b) / 2 / count
        job = role(t, peak, j == 0)
        target = ev[min(len(ev) - 1, int(t * len(ev))), 8]
        if mode == "story":
            target = {"hook": 0.68, "build": 0.36, "peak": 0.95, "release": 0.12}[job]
        if mode == "pulse":
            target = min(1, target + 0.24)

        def rank(row, a=a, b=b, job=job, target=target):
            sid, lo, hi, frame, motion, label, q = row
            rate = sources[sid]["fps"]
            duration = min(1, (hi - lo) / rate / ((b - a) / fps))
            repeat = sum(
                1 for k, f, _ in prior if k == sid and abs(f - frame) < 0.5 * rate
            )
            continuity = 0.24 * (bool(prior) and label == prior[-1][2])
            emotion = 0.55 * (
                (job == "peak" and ("friends" in label or "smiling" in label))
                or (job == "release" and ("landscape" in label or "temple" in label))
            )
            return float(
                q
                + 0.45 * duration
                - 0.7 * abs(motion - target)
                - repeat * 0.43
                - continuity
                + emotion
            )

        chosen = max(pool, key=rank)
        sid, lo, hi, frame, energy, label, _ = chosen
        src = sources[sid]
        length = min(hi - lo, max(1, round((b - a) * src["fps"] / fps)))
        start = int(np.clip(frame - length // 2, lo, hi - length))
        s.update(
            role=job,
            source=sid,
            scene=label,
            length=length,
            inFrame=start,
            score=round(rank(chosen), 3),
        )
        prior.append((sid, frame, label))
        if mode != "match" and j:
            s["transition"] = (
                "whip-left"
                if mode == "pulse" and energy > 0.1
                else "dissolve"
                if job in ("build", "release")
                else "cut"
            )
        s["overlap"] = (
            0
            if s["transition"] == "cut"
            else min(b - a - 1, round(0.20 * fps), s["overlap"] or round(0.16 * fps))
        )


def make(
    sources,
    style,
    settings,
    audio,
    words=None,
    cues=None,
    seconds=None,
    aspect="9:16",
    box=None,
):
    count = round((seconds or style["frames"] / style["fps"]) * 30)
    if count < 3:
        raise ValueError("Duration too short")
    mode = settings["mode"]
    beat = analysis.music(audio)
    if not beat["beats"]:
        beat = style["music"]
    refs = dict(style, camera=[])
    if mode != "match":
        target = 2.3 if mode == "story" else 0.88
        anchors = sorted(beat["beats"] + beat["drops"] + [v[0] for v in cues or []])
        cuts = []
        for x in np.arange(target, count / 30 - 0.22, target):
            near = min(anchors, key=lambda t: abs(t - x), default=x)
            moment = near if abs(near - x) < target * 0.34 else x
            cuts.append(
                {
                    "frame": round(moment * 30),
                    "kind": "dissolve",
                    "frames": 5,
                    "confidence": 0.7,
                }
            )
        refs.update(cuts=cuts, frames=count, fps=30)
    # Reuse V3 type matching and anchor extraction, then recast each source interval.
    base = dict(sources[0], fps=30)
    p = project(
        [base, *sources[1:]],
        {"base": refs, "titles": dict(style, camera=[])},
        seconds=count / 30,
        words=words,
        prefs={"animation": "recovered", "beatSync": False},
    )
    select(sources, p["shots"], style, beat, 30, count, mode)
    p["assets"][0]["fps"] = sources[0]["fps"]
    if cues:
        if not p["titles"]:
            raise ValueError("Provide title text for the subtitle track")
        p["titles"] = [
            dict(
                p["titles"][0],
                start=round(a * 30),
                end=min(count, round(b * 30)),
                text=text,
                keys=[],
            )
            for a, b, text in cues
            if round(a * 30) < min(count, round(b * 30))
        ]
    for t in p["titles"]:
        t["x"] = float(np.clip(t["x"], 0.23, 0.77))
        t["y"] = float(np.clip(t["y"], 0.16, 0.78))
    p.update(
        schema="studio/4",
        size=ASPECTS[aspect],
        audio=str(audio) if audio else None,
        style=style,
        settings=settings,
        music=beat,
        tracking=[tracking.track(d, box) for d in sources],
        warnings=[
            "Source windows may repeat when the reference is longer than the take."
        ]
        if sum(x["frames"] / x["fps"] for x in sources) < count / 30
        else [],
    )
    p.pop("tracks")
    p.pop("options")
    p.pop("look")
    p.pop("mode")
    validate(p)
    return p


def validate(p):
    if p["schema"] != "studio/4" or p["fps"] != 30 or p["size"] not in ASPECTS.values():
        raise ValueError("Invalid project")
    s = p["settings"]
    if (
        s["mode"] not in MODES
        or s["type"] not in TYPES
        or any(not 0 <= s[k] <= 1 for k in ("grade", "motion", "depth"))
        or not -0.2 <= s["light"] <= 0.2
    ):
        raise ValueError("Invalid controls")
    tail = 0
    for shot in p["shots"]:
        if (
            shot["start"] != tail
            or not tail < shot["end"] <= p["frames"]
            or shot["source"] not in range(len(p["assets"]))
        ):
            raise ValueError("Invalid shot bounds")
        if not 0 <= shot["overlap"] <= p["frames"]:
            raise ValueError("Invalid overlap")
        if shot["transition"] not in ["cut", *creative.CAT["transition"]]:
            raise ValueError("Invalid transition")
        if (
            not 0
            <= shot["inFrame"]
            < shot["inFrame"] + shot["length"]
            <= p["assets"][shot["source"]]["frames"]
        ):
            raise ValueError("Trim exceeds source")
        tail = shot["end"]
    if tail != p["frames"]:
        raise ValueError("Timeline gap")
    for t in p["titles"]:
        if (
            not 0 <= t["start"] < t["end"] <= tail
            or not 0 <= t["y"] <= 1
            or not 0.02 <= t["size"] <= 0.32
            or len(t["text"]) > 220
        ):
            raise ValueError("Invalid title")
    return p


def prepare(
    paths,
    reference,
    mode="auto",
    audio=None,
    words=None,
    cues=None,
    seconds=None,
    aspect="9:16",
    box=None,
):
    style = analysis.extract(reference)
    settings = preferences(mode, memory())
    if cues:
        words = ["Subtitle"]
    if audio and not any(s["codec_type"] == "audio" for s in probe(audio)):
        raise ValueError("Missing soundtrack stream")
    return make(
        [load(p) for p in paths],
        style,
        settings,
        Path(audio).resolve() if audio else None,
        words,
        cues,
        seconds,
        aspect,
        box,
    )
