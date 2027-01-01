"""Render all six transfers and sample the complete six-by-four matrix."""

import argparse
from pathlib import Path

from studio3 import load
from v3.scan import save
from v4.analysis import extract
from v4.director import make, preferences
from v4.render import render
from v4.review import refine


def run(refs, raw, out, width):
    out.mkdir(parents=True, exist_ok=False)
    sources = [load(p) for p in raw]
    report = []
    for i, ref in enumerate(refs):
        style = extract(ref)
        row = {
            "reference": i + 1,
            "frames": style["frames"],
            "cuts": len(style["cuts"]),
            "titles": len(style["titles"]),
            "matrix": [],
        }
        for j, src in enumerate(sources):
            primary = j == [3, 0, 1, 0, 1, 2][i]
            mode = "match" if primary else ["match", "story", "pulse"][(i + j) % 3]
            opts = preferences(mode, [])
            if primary:
                opts["type"] = ["recovered", "plane", "orbit3d"][i % 3]
            p = make(
                [src],
                style,
                opts,
                ref,
                words=["Afterglow", "Remember"],
                aspect="4:5" if i == 2 else "9:16",
            )
            p, qa = refine(p, width, 16 if primary else 6)
            row["matrix"].append(
                {"source": j + 1, "mode": mode, "shots": len(p["shots"]), "review": qa}
            )
            if primary:
                save(out / f"edit{i + 1}.json", p)
                row["render"] = render(p, out / f"preview{i + 1}.mp4", width)
            print(i + 1, j + 1, mode, qa["accepted"], flush=True)
        report.append(row)
        save(out / "results.json", report)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--refs", nargs=6, required=True)
    ap.add_argument("--raw", nargs=4, required=True)
    ap.add_argument("--width", type=int, default=180)
    a = ap.parse_args()
    run(a.refs, a.raw, a.folder, a.width)
