"""Studio 4 • reference transfer, creative direction and local editing."""

import argparse
import json
from pathlib import Path

from v3.scan import save
from v4 import analysis, director, editor, render, review


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    cmd = ap.add_subparsers(dest="action", required=True)
    signal = cmd.add_parser(
        "signal", help="Build a tracked Signal Type HyperFrames project"
    )
    signal.add_argument("input", type=Path)
    signal.add_argument("output", type=Path)
    signal.add_argument("--copy", type=Path, help="Edited Signal Type copy.json")
    signal.add_argument(
        "--width", type=int, choices=[360, 540, 720, 1080], default=1080
    )
    signal.add_argument("--mute", action="store_true")
    signal.add_argument(
        "--loop", action="store_true", help="Repeat short material for tests"
    )
    signal.add_argument("--render", action="store_true")
    extract = cmd.add_parser("extract")
    extract.add_argument("reference")
    extract.add_argument("output", type=Path)
    plan = cmd.add_parser("plan")
    plan.add_argument("output", type=Path)
    plan.add_argument("reference")
    plan.add_argument("clips", nargs="+")
    plan.add_argument("--mode", choices=["auto", *director.MODES], default="auto")
    plan.add_argument("--aspect", choices=director.ASPECTS, default="9:16")
    plan.add_argument("--seconds", type=float)
    plan.add_argument("--object", type=float, nargs=4, metavar=("X", "Y", "W", "H"))
    group = plan.add_mutually_exclusive_group()
    group.add_argument("--audio", help="Local file with soundtrack")
    group.add_argument("--mute", action="store_true")
    text = plan.add_mutually_exclusive_group()
    text.add_argument("--words", nargs="+")
    text.add_argument("--srt")
    text.add_argument("--transcribe", action="store_true")
    for action in ("render", "edit", "review", "feedback", "variants"):
        parser = cmd.add_parser(action)
        parser.add_argument("project", type=Path)
        if action == "feedback":
            parser.add_argument("vote", choices=["like", "dislike"])
        elif action == "edit":
            parser.add_argument("--port", type=int, default=0)
        else:
            parser.add_argument("output", type=Path)
            if action != "review":
                parser.add_argument(
                    "--width", type=int, default=180 if action == "variants" else None
                )
    args = ap.parse_args()
    if getattr(args, "output", None) and args.output.exists():
        ap.error("Choose a new output path")
    if args.action in ("plan", "extract", "review") and args.output.suffix != ".json":
        ap.error("Use a JSON output")
    if args.action == "signal":
        from v4.signal import build

        return build(args)
    if args.action == "extract":
        return save(args.output, analysis.extract(args.reference))
    if args.action == "plan":
        audio = None if args.mute else args.audio or args.clips[0]
        if args.transcribe and not audio:
            ap.error("Transcription needs audio")
        cues = (
            analysis.lyrics(args.srt)
            if args.srt
            else analysis.transcribe(audio)
            if args.transcribe
            else None
        )
        p = director.prepare(
            args.clips,
            args.reference,
            args.mode,
            audio,
            args.words,
            cues,
            args.seconds,
            args.aspect,
            args.object,
        )
        return save(args.output, p)
    p = director.validate(json.loads(args.project.read_text()))
    if args.action == "render":
        print(render.render(p, args.output, args.width))
    if args.action == "review":
        best, report = review.refine(p)
        save(args.output, best)
        print(json.dumps(report, indent=2))
    if args.action == "edit":
        editor.serve(args.project, args.port)
    if args.action == "feedback":
        director.memory((p["settings"], 1 if args.vote == "like" else -1))
    if args.action == "variants":
        args.output.mkdir(parents=True)
        results = {}
        for mode in director.MODES:
            sources = [director.load(a["path"]) for a in p["assets"]]
            new = director.make(
                sources,
                p["style"],
                director.preferences(mode, director.memory()),
                p["audio"],
                [t["text"] for t in p["titles"]],
                seconds=p["frames"] / 30,
                aspect=next(k for k, v in director.ASPECTS.items() if v == p["size"]),
            )
            new["tracking"] = p["tracking"]
            new["titles"] = p["titles"]
            best, report = review.refine(new)
            results[mode] = report
            save(args.output / (mode + ".json"), best)
            render.render(best, args.output / (mode + ".mp4"), args.width)
        save(args.output / "reviews.json", results)


if __name__ == "__main__":
    main()
