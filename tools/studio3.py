"""Video Editing Studio 3.0 • offline timeline tools"""

import argparse
import json
import shutil
from pathlib import Path
from v3.scan import scan, save, probe, sound, vision, gradual, enrich
from v3.semantics import tag, BASE
from v3.plan import template, project, repair, preferences, PROFILE, DEFAULT, LOOKS
from v3.render import render, supported_gpu
from v3.delivery import export, compare, validate, refine


def read(p):
    return json.loads(Path(p).read_text())


def load(p):
    if str(p).endswith(".json"):
        return read(p)
    return gradual(enrich(tag(scan(p))))


def style(p):
    d = load(p)
    return d if d.get("schema") == "studio-style/3" else template(d)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("doctor")
    iso = subs.add_parser("isolate")
    iso.add_argument("input")
    iso.add_argument("output", type=Path)
    iso.add_argument("--mask", choices=["depth", "person"], default="person")
    iso.add_argument("--width", type=int)
    feedback = subs.add_parser("feedback")
    feedback.add_argument("decision", choices=["accept", "reject"])
    feedback.add_argument("look", choices=list(LOOKS))
    pf = subs.add_parser("preferences")
    pf.add_argument("--set", type=json.loads, default={})
    for name in [
        "scan",
        "extract",
        "render",
        "export",
        "check",
        "compare",
        "refine",
        "variants",
        "repair",
    ]:
        s = subs.add_parser(name)
        s.add_argument("input")
        if name in ["compare", "refine"]:
            s.add_argument("reference")
        if name != "check":
            s.add_argument("output")
        if name in ["render", "refine", "variants"]:
            s.add_argument(
                "--width", type=int, default=None if name == "render" else 180
            )
        if name == "render":
            s.add_argument("--gpu", action="store_true")
        if name == "export":
            s.add_argument("--alpha", action="store_true")
    pl = subs.add_parser("plan")
    pl.add_argument("output")
    pl.add_argument("clips", nargs="+")
    pl.add_argument(
        "--mode", choices=["match", "inspired", "director"], default="match"
    )
    pl.add_argument("--look", choices=["auto", *LOOKS], default="reference")
    for k in ["base", "timing", "camera", "titles", "effects", "music", "text"]:
        pl.add_argument("--" + k)
    pl.add_argument("--options", type=json.loads, default={})
    pl.add_argument("--seconds", type=float)
    pl.add_argument("--overlay", type=Path, action="append", default=[])
    pl.add_argument("--parallax", action="store_true")
    a = parser.parse_args()
    cmd = a.cmd
    if cmd == "isolate":
        from v3.layers import isolate

        if a.output.exists():
            raise FileExistsError(a.output)
        return isolate(a.input, a.output, a.width, a.mask)
    if cmd == "feedback":
        p = preferences()
        for k in ("avoid", "favorites"):
            p[k] = [x for x in p[k] if x != a.look]
        p["favorites" if a.decision == "accept" else "avoid"].insert(0, a.look)
        save(PROFILE, p)
        return p
    if cmd == "doctor":
        import onnxruntime as ort

        return dict(
            ffmpeg=shutil.which("ffmpeg"),
            ocr=shutil.which("tesseract"),
            mask=vision.MODEL.exists(),
            clip=(BASE / "vision_model_quantized.onnx").exists(),
            providers=ort.get_available_providers(),
            nvenc=supported_gpu(),
        )
    if cmd == "preferences":
        if set(a.set) - set(DEFAULT):
            parser.error("Unknown preference")
        p = {**preferences(), **a.set}
        if a.set:
            save(PROFILE, p)
        return p
    if cmd == "scan":
        save(a.output, load(a.input))
    elif cmd == "extract":
        save(a.output, style(a.input))
    elif cmd == "plan":
        if set(a.options) - set(DEFAULT):
            parser.error("Unknown preference")
        refs = {
            k: style(getattr(a, k))
            for k in ["base", "timing", "camera", "titles", "effects"]
            if getattr(a, k)
        }
        music = (
            dict(audio=sound(a.music), path=str(Path(a.music).resolve()))
            if a.music
            else None
        )
        p = project(
            [load(v) for v in a.clips],
            refs,
            a.mode,
            a.seconds,
            a.look,
            a.text.split("|") if a.text else None,
            a.options,
            music,
        )
        for asset in a.overlay:
            stream = next(x for x in probe(asset) if x["codec_type"] == "video")
            end = min(
                p["frames"],
                round(p["fps"] * float(stream.get("duration", p["frames"] / p["fps"]))),
            )
            p["tracks"]["overlays"].append(
                dict(path=str(asset.resolve()), mode="alpha", alpha=1, start=0, end=end)
            )
        if a.parallax:
            p["pipeline"] = ["geometry", "parallax", "look"]
        repair(p)
        save(a.output, p)
    elif cmd == "render":
        render(read(a.input), a.output, a.width, gpu=a.gpu)
    elif cmd == "export":
        export(read(a.input), a.output, a.alpha)
    elif cmd == "check":
        report = validate(a.input)
        if not report["valid"]:
            print(json.dumps(report, indent=2))
            raise SystemExit(1)
        return report
    elif cmd == "compare":
        return compare(a.reference, a.input, a.output)
    elif cmd == "refine":
        return refine(read(a.input), a.reference, a.output, a.width)
    elif cmd == "repair":
        p = read(a.input)
        changes = repair(p)
        save(a.output, p)
        return changes
    elif cmd == "variants":
        d = load(a.input)
        for look in LOOKS:
            p = project([d], look=look)
            path = Path(a.output) / look
            save(path.with_suffix(".json"), p)
            render(p, path.with_suffix(".mp4"), a.width)


if __name__ == "__main__":
    result = main()
    if result is not None:
        print(json.dumps(result, indent=2))
