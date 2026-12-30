"""Offline Studio 3 regression tests. No user media or model downloads."""

import unittest
import tempfile
import subprocess as sp
import json
from pathlib import Path
import numpy as np
from unittest.mock import patch
from v3 import scan, plan, render, delivery
import opentimelineio as otio


class Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.src = cls.root / "fixture.mp4"
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=192x108:rate=24:duration=2",
                "-c:v",
                "libx264",
                str(cls.src),
            ],
            check=True,
        )
        with patch.object(scan, "CACHE", cls.root / "cache"):
            cls.d = scan.scan(cls.src, False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.patch = patch.object(plan, "PROFILE", self.root / "profile.json")
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_boundaries(self):
        a = np.zeros((30, 7))
        a[[3, 8, 13, 18, 23], 0] = 0.45
        self.assertEqual([e["frame"] for e in scan.events(a, 30)], [3, 8, 13, 18, 23])

    def test_flow(self):
        a = np.random.default_rng(53).integers(0, 255, (160, 230), dtype=np.uint8)
        x, y, *_ = scan.flow(a, np.roll(a, 3, axis=1))
        self.assertAlmostEqual(x * 230, 3, delta=0.5)

    def test_repair(self):
        p = plan.project([self.d], words=["hello"])
        p["titles"][0]["y"] = 2
        self.assertTrue(plan.repair(p))
        self.assertEqual(p["titles"][0]["y"], 0.8)
        p["shots"][0]["start"] = 1
        self.assertRaises(ValueError, plan.repair, p)

    def test_assets(self):
        t = plan.template(self.d)
        self.assertNotIn(str(self.src), json.dumps(t))
        p = plan.project([self.d])
        p["assets"][0]["sha"] = "bad"
        self.assertRaises(ValueError, render.render, p, self.root / "bad.mp4")

    def test_typography(self):
        p = plan.project([self.d], words=["TEST"])
        t = p["titles"][0]
        for name in (
            "curve",
            "track",
            "orbit",
            "letters",
            "spring",
            "flip",
            "recovered",
            "editorial",
        ):
            img = render.lettering(dict(t, animation=name), 8, 360, 204, 24)
            self.assertGreater(img[:, :, 3].max(), 0, name)

    def test_transfer(self):
        t = plan.template(self.d)
        t["cuts"] = [dict(frame=24, kind="zoom-in", frames=4, confidence=0.9)]
        p = plan.project([self.d], {"timing": t}, words=["Test", "Again"])
        self.assertEqual([s["start"] for s in p["shots"]], [0, 24])
        self.assertEqual(p["shots"][1]["transition"], "zoom-in")
        p["options"]["soundEffects"] = True
        out = self.root / "transfer.mp4"
        render.render(p, out, 192)
        self.assertTrue(delivery.validate(out)["valid"])
        delivery.export(p, self.root / "export", True)
        for name in ("edit.xml", "edit.otio"):
            t = otio.adapters.read_from_file(str(self.root / "export" / name))
            self.assertEqual(len(t.tracks[0]), 2)
        self.assertEqual(
            scan.probe(self.root / "export/titles.mov")[0]["pix_fmt"], "argb"
        )

    def test_modes(self):
        for mode in ["director", "match", "inspired"]:
            for look in plan.LOOKS:
                p = plan.project([self.d], mode=mode, look=look)
                plan.repair(p)
                self.assertEqual(
                    next(render.timeline(p, 192, 108)).shape, (108, 192, 3)
                )

    def test_refine(self):
        p = plan.project([self.d], prefs={"grade": "kodak"})
        losses = delivery.refine(p, self.src, self.root / "refine", 192)
        self.assertLess(min(losses), losses[0])

    def test_catalog_and_fusion(self):
        styles = []
        for path in (scan.ROOT / "templates/v3").glob("*.json"):
            t = json.loads(path.read_text())
            self.assertEqual(t["schema"], "studio-style/3")
            self.assertFalse(any(k in t for k in ("path", "sha", "audio")))
            self.assertTrue(all("text" not in item for item in t["titles"]))
            styles.append(t)
        self.assertEqual(len(styles), 7)
        p = plan.project(
            [self.d],
            dict(zip(("base", "camera", "timing", "titles", "effects"), styles)),
            mode="inspired",
            words=["Hello"],
        )
        plan.repair(p)
        self.assertEqual(len(p["tracks"]["camera"]), len(styles[1]["camera"]))
        self.assertEqual(p["frames"], 48)

    def test_preference_override(self):
        scan.save(
            plan.PROFILE, {"favorites": ["luxury"], "avoid": ["viral"], "camera": False}
        )
        try:
            p = plan.project([self.d], look="auto", prefs={"camera": True})
            self.assertEqual(p["look"], "luxury")
            self.assertTrue(p["options"]["camera"])
        finally:
            plan.PROFILE.unlink()

    def test_mask_repair(self):
        p = plan.project([self.d], words=["Home"], prefs={"behind": True})
        with patch.object(render.vision, "MODEL") as model, patch.object(
            render, "Matte", return_value=lambda b: np.ones(b.shape[:2], np.float32)
        ):
            model.exists.return_value = True
            rgba = next(render.timeline(p, 192, 108, start=12, stop=13, overlay=True))
            self.assertGreater(rgba[:, :, 3].max(), 0)

    def test_replay(self):
        p = plan.project([self.d])
        out = self.root / "test.mp4"
        render.render(p, out, 192)
        self.assertEqual(delivery.validate(out)["frames"], 48)
        self.assertLess(
            delivery.compare(self.src, out, self.root / "review")["meanPixelError"],
            0.03,
        )


if __name__ == "__main__":
    unittest.main()
