"""Reproducible Velvet Bloom checks without the original portrait or soundtrack."""

import json
import subprocess
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import numpy as np
import velvet_bloom as vb


class BloomTests(unittest.TestCase):
    def setUp(self):
        self.cfg = vb.load_style(vb.PACK / "style.json")
        for ratio, p in self.cfg["aspects"].items():
            p["canvas"] = [90, 160] if ratio == "9:16" else [160, 120]

    def test_tracking_gaps_and_bounds(self):
        rows = np.array([[1.0, 12.0, 191.0], [np.nan] * 3, [170.0, 150.0, 191.0]])
        centers, scale = vb.track(rows, 180, 180)
        self.assertTrue(np.isfinite(centers).all())
        self.assertAlmostEqual(scale, 1)
        for p in self.cfg["aspects"].values():
            for center in [[0, 0], [179, 179], *centers]:
                x, y, width = vb.framing(214, p, center, scale, 180, 180)
                height = width * p["size"][1] / p["size"][0]
                self.assertTrue(width / 2 <= x <= 179 - width / 2)
                self.assertTrue(height / 2 <= y <= 179 - height / 2)

    def test_assets_timing_and_effects(self):
        plates = vb.flowers()
        self.assertEqual(len(plates), 10)
        self.assertTrue(all(p.max() > 80 for p in plates))
        flat = np.full((128, 96, 3), 95, np.uint8)
        points = np.full((2, 3), np.nan)
        with self.assertWarnsRegex(UserWarning, "No face"):
            shot = vb.Portrait([flat, flat], points, self.cfg)
        self.assertTrue(np.allclose(shot.centers, [48, 64]))
        self.assertAlmostEqual(shot.speed(264), 1)
        for ratio, p in self.cfg["aspects"].items():
            for t in self.cfg["cuts"][:-1]:
                frame = vb.edit(t, shot, self.cfg, ratio, plates)
                self.assertEqual(frame.shape, (*p["canvas"][::-1], 3))
            frame = vb.edit(49, shot, self.cfg, ratio, plates)
            disabled = vb.edit(49, shot, {**self.cfg, "strength": 0}, ratio, plates)
            self.assertGreater(frame.mean(), disabled.mean() + 2)
            self.assertEqual(vb.edit(263, shot, self.cfg, ratio, plates).max(), 0)

    def test_destinations(self):
        both = vb.destinations(Path("movie.mp4"), "both", None)
        self.assertEqual(
            both, {"9:16": Path("movie-9x16.mp4"), "4:3": Path("movie-4x3.mp4")}
        )
        with self.assertRaises(ValueError):
            vb.destinations(Path("clip.mp4"), "9:16", 2)

    def test_invalid_cut(self):
        self.cfg["cuts"][2] = self.cfg["cuts"][1]
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "style.json"
            cfg.write_text(json.dumps(self.cfg))
            with self.assertRaises(ValueError):
                vb.load_style(cfg)

    def test_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "shot.mp4"
            out.write_bytes(b"existing")
            args = Namespace(
                config=vb.PACK / "style.json", output=out, aspect="9:16", preview=None
            )
            with self.assertRaises(FileExistsError):
                vb.render(args)
            self.assertEqual(out.read_bytes(), b"existing")

    def test_silent_landscape(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "silent.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=gray:s=240x136:r=24:d=0.5",
                    "-c:v",
                    "libx264",
                    str(source),
                ],
                check=True,
            )
            self.assertFalse(vb.has_audio(source))
            frames = vb.decode(source, 0)
            self.assertEqual(len(frames), 12)
            with self.assertWarnsRegex(UserWarning, "YuNet"):
                points = vb.landmarks(frames, Path(tmp) / "missing.onnx")
            self.assertTrue(np.isnan(points).all())


if __name__ == "__main__":
    unittest.main()
