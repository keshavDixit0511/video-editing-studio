"""Check template wiring and optionally verify a local rendered Signal Type folder."""

import argparse
import itertools
import json
import re
import unittest
from pathlib import Path

import cv2 as cv
from v3.delivery import validate
from v3.scan import probe
from v4.signal import MARKS, TEMPLATE, check


class SignalTest(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((TEMPLATE / "copy.json").read_text())

    def test_landmarks(self):
        self.assertEqual(check(self.c), MARKS)
        script = (TEMPLATE / "motion.js").read_text()
        values = re.search(r"base\s*=\s*\[([\d,\s]+)\]", script)[1]
        self.assertEqual([int(t) for t in values.split(",") if t.strip()], MARKS)

    def test_custom_timing(self):
        self.c["frames"] = [round(t * 1.4) for t in MARKS]
        self.assertEqual(check(self.c)[-1], 1364)

    def test_overlapping_beats(self):
        self.c["frames"][3] = 68
        with self.assertRaises(ValueError):
            check(self.c)

    def test_missing_layer(self):
        self.c["words"]["cta"].pop()
        with self.assertRaises(ValueError):
            check(self.c)

    def test_logo_count(self):
        self.c["logos"] = ["test.png"]
        with self.assertRaises(ValueError):
            check(self.c)


def verify(folder):
    def config(name):
        return json.loads(
            (folder / name).read_text().split("=", 1)[1].strip().removesuffix(";")
        )

    c = config("copy.js")
    times = check(c)
    rows = config("track.js")
    assert len(rows) == times[11]
    assert all("paths" in rows[n] for n in range(times[9], times[10]))
    for row in rows:
        if "tile" in row:
            assert (folder / "assets" / f"crops{row['tile'] // 100}.jpg").exists()
    html = (folder / "index.html").read_text()
    assert "%%" not in html
    for file in re.findall(r'src="([^"]+)"', html):
        assert (folder / file).is_file(), file
    video = folder / "preview.mp4"
    result = validate(video)
    assert result["valid"] and result["frames"] == times[-1], result
    assert (result["drift"] is not None) == ("<audio " in html)
    stream = next(s for s in probe(str(video)) if s["codec_type"] == "video")
    assert stream["avg_frame_rate"] == "30/1"
    cap = cv.VideoCapture(str(video))
    try:
        for a, b in itertools.pairwise(times):
            cap.set(cv.CAP_PROP_POS_FRAMES, (a + b) // 2)
            ok, frame = cap.read()
            assert ok and frame.std() > 3, f"Empty scene at frame {a}"
    finally:
        cap.release()
    print("13 phases verified", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", type=Path)
    args = parser.parse_args()
    if args.folder:
        verify(args.folder)
    else:
        unittest.main()
