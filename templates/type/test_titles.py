import unittest
from render import frame, STYLES


class Titles(unittest.TestCase):
    def test_catalog(self):
        import json
        from render import HERE
        cues = json.loads((HERE / "demo.json").read_text())
        self.assertGreaterEqual(len(STYLES), 24)
        self.assertEqual([cue["style"] for cue in cues], list(STYLES))

    def test_presets(self):
        for style in STYLES:
            with self.subTest(style=style):
                cue = {"style": style}
                self.assertIsNone(frame(cue, 0).getbbox())
                self.assertIsNone(frame(cue, 1).getbbox())
                self.assertNotEqual(frame(cue, .1).tobytes(), frame(cue, .5).tobytes())
                for t in (.35, .5, .75):
                    x, y, right, bottom = frame(cue, t).getbbox()
                    self.assertTrue(0 < x < right < 1080 and 0 < y < bottom < 480)

    def test_overrides(self):
        cue = dict(style="film", text="Into the mountains", kicker="",
                   colors=["#ffff00", "#ff0000", "#000000"], font="ArchivoBlack")
        self.assertIn((255,255,0,255), frame(cue, .5).get_flattened_data())


if __name__ == "__main__":
    unittest.main()
