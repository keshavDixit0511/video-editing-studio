"""Export source-linked edit decisions. Rendered MP4 remains the composited master."""

import subprocess as sp
from pathlib import Path
import numpy as np
import cv2 as cv
from .scan import save, probe
from .render import render, whoosh


def stamp(t):
    ms = round(t * 1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def export(p, folder, alpha=False):
    import opentimelineio as otio

    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    save(folder / "timeline.json", p)
    rate = p["fps"]
    T = otio.opentime.RationalTime
    R = otio.opentime.TimeRange
    edit = otio.schema.Timeline(name="Studio 3")
    track = otio.schema.Track(name="Picture", kind=otio.schema.TrackKind.Video)
    edit.tracks.append(track)
    for s in p["shots"]:
        a = p["assets"][s["source"]]
        r = a["fps"]
        media = otio.schema.ExternalReference(
            target_url=Path(a["path"]).resolve().as_uri(),
            available_range=R(T(0, r), T(a["frames"], r)),
        )
        clip = otio.schema.Clip(
            name=s["role"],
            media_reference=media,
            source_range=R(T(s["inFrame"], r), T(s["end"] - s["start"], rate)),
            metadata={"studio": s},
        )
        track.append(clip)
    for adapter, file in [("otio_json", "edit.otio"), ("fcp_xml", "edit.xml")]:
        otio.adapters.write_to_file(edit, str(folder / file), adapter_name=adapter)
    (folder / "titles.srt").write_text(
        "".join(
            f"{i}\n{stamp(t['start']/rate)} --> {stamp(t['end']/rate)}\n{t['text']}\n\n"
            for i, t in enumerate(p["titles"], 1)
        )
    )
    if p["audio"] and any(a["codec_type"] == "audio" for a in probe(p["audio"])):
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                p["audio"],
                "-vn",
                "-t",
                str(p["frames"] / rate),
                str(folder / "audio.wav"),
            ],
            check=True,
        )
    if p["options"]["soundEffects"]:
        whoosh(p, folder / "effects.wav")
    if alpha:
        render(p, folder / "titles.mov", alpha=True)


def validate(path):
    streams = probe(path)
    v = next(s for s in streams if s["codec_type"] == "video")
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    cmd = ["ffmpeg", "-xerror", "-v", "error", "-i", str(path)]
    peak = None
    if a:
        x = np.frombuffer(sp.check_output(cmd + ["-vn", "-f", "f32le", "-"]), "f")
        peak = float(np.max(abs(x)))
    n = int(
        sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-count_frames",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=nb_read_frames",
                "-of",
                "csv=p=0",
                str(path),
            ]
        )
    )
    duration = float(v["duration"])
    drift = abs(duration - float(a["duration"])) if a else None
    return dict(
        size=[v["width"], v["height"]],
        frames=n,
        duration=duration,
        drift=drift,
        peak=peak,
        valid=n == int(v["nb_frames"])
        and (drift is None or drift < 0.05)
        and (peak is None or peak < 1.0),
    )


def compare(ref, output, folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    a, b = cv.VideoCapture(str(ref)), cv.VideoCapture(str(output))
    ra, rb = a.get(5), b.get(5)
    n = int(a.get(7))
    m = int(b.get(7))
    if min(n, m) <= 0:
        raise ValueError("Missing video")
    diffs = []
    motion = []
    prev = None
    rows = []
    h = max(8, round(180 * a.get(4) / a.get(3)))
    j = -1
    for i in range(n):
        ok, x = a.read()
        if not ok:
            break
        idx = min(m - 1, round(i * rb / ra))
        while j < idx:
            ok, y = b.read()
            j += 1
            if not ok:
                raise ValueError("Short output")
        x, y0 = [cv.resize(im, (180, h), interpolation=cv.INTER_AREA) for im in (x, y)]
        diff = cv.absdiff(x, y0)
        diffs.append(diff.mean() / 255)
        if prev is not None:
            motion.append(
                abs(cv.absdiff(x, prev[0]).mean() - cv.absdiff(y0, prev[1]).mean())
                / 255
            )
        prev = x, y0
        if i % max(1, n // 16) == 0:
            cv.imwrite(
                str(folder / f"{i}.jpg"),
                np.hstack((x, y0, cv.convertScaleAbs(diff, alpha=3))),
            )
            rows.append(
                f'<figure><img src="{i}.jpg"><figcaption>{i/ra:.2f}s · error {diffs[-1]:.3f}</figcaption></figure>'
            )
    a.release()
    b.release()
    result = dict(
        meanPixelError=float(np.mean(diffs)),
        worstFrame=int(np.argmax(diffs)),
        motionError=float(np.mean(motion or [0])),
        durationError=abs(n / ra - m / rb),
        compared=len(diffs),
    )
    save(folder / "metrics.json", result)
    (folder / "index.html").write_text(
        "<meta charset=utf-8><style>body{background:#121621;color:white;font:16px system-ui;margin:4%}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr))}img{width:100%}</style><h1>Reference / Render / Difference ×3</h1><p>Mean absolute channel error (0–1). Compare only identical source frames.</p><main>"
        + "".join(rows)
        + "</main>"
    )
    return result


def refine(plan, reference, folder, width=180):
    # Coordinate descent, restricted to matched source and equal framing.
    import copy
    from .plan import repair

    folder = Path(folder)
    folder.mkdir(exist_ok=False, parents=True)
    best = copy.deepcopy(plan)
    repair(best)
    history = []
    for idx, changes in enumerate(
        [
            {},
            dict(intensity=0.35),
            dict(camera=False),
            dict(fx=None, grade=None),
            dict(transitions=False),
        ]
    ):
        trial = copy.deepcopy(best)
        trial["options"].update(changes)
        out = folder / f"{idx}.mp4"
        render(trial, out, width)
        report = compare(reference, out, folder / str(idx))
        loss = report["meanPixelError"] + report["motionError"]
        if not history or loss < min(history):
            best = trial
            save(folder / "best.json", best)
        history.append(loss)
        if loss < 0.009:
            break
    save(folder / "loss.json", history)
    return history
