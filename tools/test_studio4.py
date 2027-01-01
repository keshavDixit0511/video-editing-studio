"""Regression tests using packaged measurements and synthetic media only."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import cv2 as cv
import numpy as np
from v4 import analysis, director, editor, render, review, tracking


class Studio4(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_portable_six(self):
        for key, n in zip(
            [
                "street-letter",
                "silver-echo",
                "street-type",
                "amber-burn",
                "lunar-pair",
                "velvet-close",
            ],
            (496, 622, 715, 739, 381, 376),
            strict=True,
        ):
            d = analysis.extract(key)
            self.assertEqual(d["frames"], n)
            self.assertEqual(np.shape(d["evidence"]), (n, 10))
            self.assertEqual(np.shape(d["colors"]), (n, 5, 3))
            self.assertTrue(np.isfinite(d["evidence"]).all())
            self.assertFalse(any("text" in t for t in d["titles"]))
            self.assertNotIn("path", d)

    def test_beats_and_silence(self):
        x = np.zeros(64000)
        self.assertEqual(analysis.rhythm(x)["beats"], [])
        for i in range(800, 64000, 4000):
            x[i : i + 200] = np.hanning(200)
        d = analysis.rhythm(x)
        self.assertAlmostEqual(d["bpm"], 120, delta=5)
        self.assertGreater(len(d["beats"]), 12)

    def test_subtitle_import(self):
        f = self.root / "test.srt"
        f.write_text(
            "1\n00:00:00,120 --> 00:00:01,490\nHello\nthere\n\n2\n00:00:01,500 --> 00:00:03,000\nAgain\n"
        )
        self.assertEqual(
            analysis.lyrics(f), [[0.12, 1.49, "Hello there"], [1.5, 3, "Again"]]
        )

    def test_local_preferences(self):
        db = self.root / "scores.db"
        settings = director.preferences("story", [])
        settings.update(grade=0.24, type="static")
        director.memory((settings, 1), db)
        self.assertEqual(director.preferences("auto", director.memory(db=db)), settings)
        with self.assertRaises(ValueError):
            director.memory((settings, 8), db)

    def test_object_shift(self):
        gray = np.zeros((128, 128), "uint8")
        for x in range(22, 75, 10):
            for y in range(20, 72, 10):
                cv.circle(gray, (x, y), 2, 255, -1)
        shifted = np.roll(gray, 4, 1)
        box, quality = tracking.follow(gray, shifted, [0.12, 0.12, 0.55, 0.55])
        self.assertGreater(quality, 0.5)
        self.assertAlmostEqual(box[0], 0.12 + 4 / 128, delta=0.01)
        with self.assertRaises(ValueError):
            tracking.track({}, [0, 0, 1.2, 0.5])

    def test_exposure_preserves_endpoints(self):
        ramp = np.arange(256, dtype="uint8").reshape(16, 16)
        for change in (-0.16, 0.16):
            out = render.exposure(ramp, change).flatten()
            self.assertEqual((out[0], out[-1]), (0, 255))
            self.assertTrue((np.diff(out.astype(float)) >= 0).all())
            self.assertGreater(out[20], 0)
            self.assertLess(out[235], 255)

    def test_skin_limits(self):
        b = np.full((90, 120, 3), 145, "uint8")
        m = np.zeros((90, 120), "uint8")
        m[:, :60] = 3
        target = [[0, 160, 180]] * 5
        b += np.arange(120, dtype="uint8")[None, :, None] % 20
        out = render.match_color(b, m, target, 1)
        error = cv.absdiff(out, b)
        self.assertLess(error[:, :55].mean(), error[:, 65:].mean() * 0.5)
        np.testing.assert_array_equal(b, render.match_color(b, m, target, 0))

    def test_ramp(self):
        shot = {"start": 0, "end": 40, "inFrame": 10, "length": 17}
        ev = np.ones((40, 10))
        ev[:20, 4] = 0.4
        r = render.positions(shot, ev, 40, 1)
        self.assertEqual((r[0], r[-1]), (10, 26))
        self.assertTrue((np.diff(r) > 0).all())
        self.assertLess(r[20], 18)

    def test_projection(self):
        t = {
            "text": "Rise",
            "start": 0,
            "end": 90,
            "x": 0.5,
            "y": 0.56,
            "size": 0.14,
            "font": "InstrumentSerif-Regular",
            "color": "#ffffff",
        }
        a, x = render.projected(t, 9, 216, 384, "orbit3d", [0, 0, 0, 0], [0.5, 0.5])
        b, y = render.projected(t, 56, 216, 384, "orbit3d", [0, 0, 0, 0], [0.5, 0.5])
        self.assertGreater(x, 0)
        self.assertLess(y, 0)
        self.assertGreater(cv.absdiff(a, b).sum(), 1000)
        self.assertGreater(a[:, :, 3].max(), 100)

    def project(self):
        return {
            "schema": "studio/4",
            "fps": 30,
            "frames": 5,
            "size": [1080, 1920],
            "settings": director.preferences("pulse", []),
            "music": {},
            "assets": [{"path": "/private/src.mp4", "frames": 5}],
            "shots": [
                {
                    "source": 0,
                    "start": 0,
                    "end": 5,
                    "length": 5,
                    "inFrame": 0,
                    "transition": "cut",
                    "overlap": 0,
                }
            ],
            "titles": [],
        }

    def test_editor_isolation(self):
        p = self.project()
        view = deepcopy(editor.public(p))
        self.assertNotIn("path", view["assets"][0])
        view.update(audio="file", assets=[{"path": "other"}])
        view["settings"]["grade"] = 0.2
        q = editor.edited(p, view)
        self.assertEqual(q["assets"], p["assets"])
        self.assertNotIn("audio", q)
        self.assertEqual(q["settings"]["grade"], 0.2)
        view["shots"][0]["inFrame"] = 1
        with self.assertRaises(ValueError):
            editor.edited(p, view)

    def test_review_only_improves(self):
        p = self.project()
        before = {
            "score": 70,
            "maskRisk": 0.8,
            "face": 0.4,
            "contrast": 0.3,
            "bias": 0.1,
            "clipping": 0.2,
        }
        for score in (40, 80):
            with patch.object(
                review, "evaluate", side_effect=[before, {"score": score}]
            ):
                best, report = review.refine(p)
                self.assertEqual(report["accepted"], score > 70)
                self.assertEqual(best["settings"]["behind"], score < 70)

    def test_multisource(self):
        rows = [
            {
                "frame": 3,
                "person": 0.2,
                "center": [0.5, 0.5],
                "sharp": 400,
                "light": 0.6,
                "bands": [0] * 5,
            }
        ]
        src = {
            "fps": 30,
            "frames": 100,
            "path": "unused",
            "size": [96, 160],
            "sha": "unused",
            "camera": [[0, 0, 1, 0, 1]] * 100,
            "events": [],
            "samples": rows,
            "hashes": [[0, "ff"]],
            "titles": [],
            "audio": {},
            "motion": 0.1,
        }
        with patch.object(tracking, "track", return_value={}):
            p = director.make(
                [src, src],
                analysis.extract("street-letter"),
                director.preferences("story", []),
                None,
                words=["Here"],
                cues=[[1, 2, "Here"]],
                seconds=6,
            )
        self.assertEqual(p["titles"][0]["start"], 30)
        self.assertEqual({s["source"] for s in p["shots"]}, {0, 1})
        self.assertEqual(p["shots"][-1]["end"], 180)


if __name__ == "__main__":
    unittest.main()
