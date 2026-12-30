"""Offline Amber regression checks with synthetic input."""

import json
import subprocess as sp
import tempfile
import unittest
import warnings
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import amber
import cv2 as cv
import numpy as np
import portrait


class AmberTests(unittest.TestCase):
    def setUp(self):
        cv.setNumThreads(1)
        self.style = amber.PACK / "style.json"
        self.cfg = amber.load_style(self.style)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_timing(self):
        t = amber.Timeline(self.cfg)
        self.assertEqual(len(self.cfg["shots"]), 13)
        for row in self.cfg["shots"]:
            expected = row[1::2]
            if row[0] == 207:
                # The fourth shot whips in from the right.
                expected[2] += 0.20
            np.testing.assert_allclose(t.pose(row[0]), expected)
        np.testing.assert_allclose(t.pose(142), [126, 319, 0.641, 0.264, 1.4])
        self.assertTrue(all(0 <= t.pose(i)[0] <= 143 for i in range(amber.END)))

    def test_bad_config(self):
        p = self.root / "style.json"
        for col, val in [(0, 156), (1, 144), (4, -1), (8, 2)]:
            cfg = amber.load_style(self.style)
            cfg["shots"][1][col] = val
            p.write_text(json.dumps(cfg))
            with self.assertRaises(ValueError):
                amber.load_style(p)

    def test_output_protection(self):
        paths = portrait.destinations(
            self.root / "out.mp4", "both", None, amber.PROFILES
        )
        self.assertEqual(
            [p.name for p in paths.values()], ["out-9x16.mp4", "out-4x5.mp4"]
        )
        paths["4:5"].write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            amber.render(
                Namespace(
                    output=self.root / "out.mp4",
                    config=self.style,
                    aspect="both",
                    preview=None,
                )
            )
        self.assertEqual(paths["4:5"].read_bytes(), b"keep")
        self.assertFalse(paths["9:16"].exists())

    def test_grade(self):
        f = np.full((100, 100, 3), 160, np.uint8)
        m = np.zeros((100, 100), "f")
        m[:, :50] = 1
        out = amber.grade(f, m, 1)
        self.assertGreater(out[50, 25, 2], out[50, 25, 0])
        self.assertGreater(out[50, 25].mean(), out[50, 75].mean())
        np.testing.assert_array_equal(amber.grade(f, m, 0), f)

    def test_tall_and_wide(self):
        timeline = amber.Timeline(self.cfg)
        for w, h in [(96, 180), (176, 96)]:
            frames = [np.full((h, w, 3), i, np.uint8) for i in (90, 140, 180)]
            points = np.array(
                [[1.0, 1.0, 48.0], [np.nan] * 3, [w - 1.0, h - 1.0, 48.0]]
            )
            with (
                patch.object(amber.vision, "MODEL", self.root / "absent"),
                self.assertWarnsRegex(UserWarning, "person model"),
            ):
                take = amber.Take(frames, points, self.cfg)
            self.assertEqual(take.index(143), 2)
            self.assertTrue(np.isfinite(take.sample(42)).all())
            for ratio, p in self.cfg["aspects"].items():
                size = (144, 256) if ratio == "9:16" else (144, 180)
                profile = dict(p, size=size)
                layout = amber.Layout(take, timeline, profile, 1, None)
                for n in [0, 75, 135, 141, 156, 354]:
                    pose = timeline.pose(n)
                    mat = cv.invertAffineTransform(take.matrix(pose, profile))
                    corners = (
                        np.array(
                            [[0, 0, 1], [0, size[1], 1], [size[0], 0, 1], [*size, 1]]
                        )
                        @ mat.T
                    )
                    self.assertTrue(((corners >= 0) & (corners < [w, h])).all())
                    out = layout.draw(n, frames[0], pose)
                    self.assertEqual(out.shape, (*size[::-1], 3))
                self.assertFalse(layout.draw(374, None, None).any())

    def test_quote_mask_and_fade(self):
        with self.assertRaises(ValueError):
            amber.title(["one"] * 4, "unused", 144)
        alpha = np.ones((30, 144, 1), "f")
        layout = amber.Layout(
            None,
            None,
            dict(self.cfg["aspects"]["4:5"], size=(144, 180)),
            1,
            (alpha, alpha * 0),
        )
        mask = np.zeros((180, 144, 1), "f")
        mask[:, 60:90] = 1
        layout.reveal = (None, mask)
        f = np.zeros((180, 144, 3), np.uint8)
        layout.lettering(f, 136, 60)
        self.assertEqual(f[90, 70].max(), 0)
        self.assertGreater(f[90, 20].max(), 200)
        self.assertGreater(layout.draw(374, None, None).max(), 200)
        self.assertEqual(layout.draw(386, None, None).max(), 0)

    def test_silent_clip(self):
        source = self.root / "src.mp4"
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=160x96:r=30:d=0.4",
                "-c:v",
                "libx264",
                str(source),
            ],
            check=True,
        )
        self.assertFalse(portrait.has_audio(source))
        args = Namespace(
            input=source,
            output=self.root / "test.png",
            aspect="both",
            config=self.style,
            preview=4.5,
            clean=True,
            caption=None,
            start=0,
            audio=None,
            mute=False,
        )
        with (
            patch.object(amber.vision, "MODEL", self.root / "absent"),
            warnings.catch_warnings(),
        ):
            warnings.simplefilter("ignore", UserWarning)
            amber.render(args)
        for ratio, size in amber.PROFILES.items():
            path = self.root / ("test-" + ratio.replace(":", "x") + ".png")
            self.assertEqual(cv.imread(str(path)).shape[:2], size[::-1])


if __name__ == "__main__":
    unittest.main()
