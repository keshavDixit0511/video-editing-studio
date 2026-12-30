"""Offline integration suite. Supply the six references in upload order, Shukrana and the raw clip."""

import argparse
from pathlib import Path
from studio3 import load, template, project, render, save, compare, validate


def benchmark(clips, raw, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    target = load(raw)
    report = []
    for idx, path in enumerate(clips, 1):
        d = load(path)
        t = template(d)
        save(folder / f"style{idx}.json", t)
        row = {
            "reference": idx,
            "candidates": len(t["cuts"]),
            "titleSamples": len(t["titles"]),
        }
        for kind, p in [
            ("replay", project([d])),
            (
                "transfer",
                project(
                    [target],
                    {"base": t},
                    words=["Gratitude", "Home"],
                    prefs={"animation": "recovered"},
                ),
            ),
        ]:
            name = f"{idx}-{kind}"
            out = folder / (name + ".mp4")
            render(p, out, 180 if p["size"][0] < p["size"][1] else 320)
            save(folder / (name + ".json"), p)
            stats = validate(out)
            if not stats["valid"] or stats["frames"] != p["frames"]:
                raise RuntimeError((name, stats))
            row[kind] = stats
            if kind == "replay":
                row["roundTrip"] = compare(d["path"], out, folder / f"compare{idx}")
        report.append(row)
        save(folder / "report.json", report)
        print(row, flush=True)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output")
    p.add_argument("raw")
    p.add_argument("inputs", nargs=7)
    args = p.parse_args()
    benchmark(args.inputs, args.raw, args.output)
