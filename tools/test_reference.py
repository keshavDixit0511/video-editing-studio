"""Offline regression checks using synthetic footage only."""

import unittest
import tempfile
import subprocess as sp
from pathlib import Path
import reference as r
import json


class Transfer(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            clips = []
            for color in ("red", "blue"):
                path = base / (color + ".mp4")
                sp.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-f",
                        "lavfi",
                        "-i",
                        f"color=c={color}:s=180x320:r=30:d=1",
                        "-c:v",
                        "libx264",
                        path,
                    ],
                    check=True,
                )
                clips.append(path)
            ref = base / "ref.mp4"
            sp.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-i",
                    clips[0],
                    "-i",
                    clips[1],
                    "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1:a=0",
                    ref,
                ],
                check=True,
            )
            report = r.analyze(ref)
            self.assertEqual([s["start"] for s in report["shots"]], [0, 30])
            self.assertEqual(report["rhythm"], {})
            spec = r.extract(report)
            self.assertNotIn(temp, json.dumps(spec))
            spec["slots"][0]["titles"][0]["enabled"] = True
            result = base / "test.mp4"
            r.apply(spec, clips[::-1], result, 360, None, False)
            frames, _ = r.scan(result)
            self.assertEqual(len(frames), 60)
            self.assertGreater(frames[12][0, 0, 0], 200)
            self.assertGreater(frames[42][0, 0, 2], 200)
            self.assertGreater(frames[12][:, :, 1].max(), 100)
            with self.assertRaises(FileExistsError):
                r.apply(spec, clips, result, 360, None, False)
            spec["slots"][0]["end"] = 35
            with self.assertRaises(ValueError):
                r.apply(spec, clips, result, 360, None, False)

    def test_snap(self):
        spec = json.loads((r.ROOT / "templates/reference/trail.json").read_text())
        shots = [
            dict(
                **{"start": i, "end": i + 30},
                dissolve=0,
                change=0,
                mean_bgr=[50] * 3,
                brightness=50,
                edge_density=0.1,
                title_y=0.4,
                accent="#ffeeaa",
            )
            for i in (0, 30)
        ]
        report = dict(version=1, fps=30, shots=shots, rhythm={"seconds": [1.1]})
        self.assertEqual(r.extract(report, True)["slots"][1]["start"], 33)
        self.assertEqual(spec["slots"][-1]["end"], 900)
        self.assertEqual(sum(len(s["titles"]) for s in spec["slots"]), 11)


if __name__ == "__main__":
    unittest.main()
