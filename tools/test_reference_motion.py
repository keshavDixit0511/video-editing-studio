"""Run with python tools/test_reference_motion.py from the studio root."""

import json
from pathlib import Path
import unittest
import numpy as np
import reference_motion as motion

root = Path(__file__).resolve().parents[1] / "templates/motion"


def load(name):
    return json.loads((root / (name + ".json")).read_text())


class TestMotion(unittest.TestCase):
    def setUp(self):
        self.y, self.x = np.mgrid[:32, :48].astype("float32")
        self.y /= 32
        self.x /= 48
        self.b = np.random.default_rng(42).integers(0, 256, (32, 48, 3), dtype="uint8")

    def frame(self, name, i, multiple=False):
        a = load(name)

        def get(j, t, z):
            return 255 - self.b if multiple and j % 2 else self.b.copy()

        return motion.compose(a, i, get, multiple, self.x, self.y) * motion.envelope(
            a, i
        )

    def test_neutral_holds(self):
        holds = {
            "street-letter": 30,
            "silver-echo": 100,
            "street-type": 120,
            "amber-burn": 230,
            "lunar-pair": 2,
            "velvet-close": 25,
        }
        for name, t in holds.items():
            np.testing.assert_array_equal(self.frame(name, t), self.b)

    def test_timelines(self):
        files = list(root.glob("*.json"))
        self.assertEqual(len(files), 6)
        for f in files:
            a = load(f.stem)
            self.assertEqual(a["style"], f.stem)
            for key in ("cuts", "cues"):
                self.assertEqual(a[key], sorted(set(a[key])))
                self.assertTrue(all(0 < t < a["frames"] for t in a[key]))
            for i in range(a["frames"]):
                frame = self.frame(f.stem, i, True)
                self.assertEqual(frame.shape, self.b.shape)
                self.assertTrue(0 <= frame.min() <= frame.max() <= 255)

    def test_transitions(self):
        np.testing.assert_array_equal(
            self.frame("street-letter", 156, True), 255 - self.b
        )
        np.testing.assert_array_equal(self.frame("lunar-pair", 30, True), 255 - self.b)
        for name, t in [
            ("street-type", 330),
            ("velvet-close", 89),
            ("amber-burn", 44),
            ("silver-echo", 20),
        ]:
            self.assertFalse(np.array_equal(self.frame(name, t, True), self.b))


if __name__ == "__main__":
    unittest.main()
