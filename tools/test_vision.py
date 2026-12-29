"""Synthetic fixtures. No reference video or online services needed."""

import unittest
from unittest.mock import patch

import numpy as np
import reference
import vision
from render import label


class VisionTests(unittest.TestCase):
    def test_font(self):
        image = np.array(label("SUMMIT", "ArchivoBlack", 93, 820, "white"))
        mask = image[:, :, 3]
        x, y, w, h = vision.cv.boundingRect(mask)
        score, name = vision.font_match(
            vision.cv.cvtColor(mask[y : y + h, x : x + w], vision.cv.COLOR_GRAY2BGR),
            "SUMMIT",
        )
        self.assertEqual(name, "ArchivoBlack")
        self.assertGreater(score, 0.85)

    def test_transition(self):
        frames = [np.full((64, 64, 3), n, np.uint8) for n in [20] * 9 + [230] * 9]
        self.assertEqual(vision.transition(frames, 9)["kind"], "cut")
        frames[6:12] = [np.full_like(frames[0], v) for v in range(50, 230, 30)]
        self.assertEqual(vision.transition(frames, 9)["kind"], "dissolve")

    def test_slide(self):
        frames = []
        for shift in (-50, -32, -12, 0, 0, 0, 0, 0):
            img = np.zeros((960, 540, 3), np.uint8)
            vision.cv.putText(
                img, "TRAVEL", (140 + shift, 495), 0, 2, (255, 255, 255), 5
            )
            frames.append(img)
        self.assertEqual(vision.motion(frames, 0.5), "slide-right")

    def test_mask_crossing(self):
        images = []
        for n in range(30):
            img = np.full((960, 540, 3), 210, np.uint8)
            vision.cv.putText(img, "HIGH", (60, 500), 0, 3, (0, 0, 0), 8)
            if n >= 16:
                img[400:570, 100:250] = (255, 0, 0)
            images.append(img)
        with patch.object(vision, "person", side_effect=lambda f: f[:, :, 0] == 255):
            self.assertGreater(vision.overlap(images, 0.5)[0], 25)
            self.assertEqual(vision.overlap(images[:15], 0.5)[0], 0)

    def test_transfer(self):
        hit = dict(font="ArchivoBlack", animation="wipe", behind_body=True, y=0.4)
        shot = dict(
            start=0,
            end=30,
            change=0,
            brightness=200,
            dissolve=0,
            mean_bgr=[100] * 3,
            title_y=0.2,
            edge_density=0.1,
            accent="#eecc00",
            typography=hit,
        )
        spec = reference.extract(dict(version=1, fps=30, shots=[shot], rhythm={}))
        cue = spec["slots"][0]["titles"][0]
        for k, v in hit.items():
            self.assertEqual(cue[k], v)
        early = vision.animate(reference.frame, cue, 0.04)
        settled = vision.animate(reference.frame, cue, 0.5)
        self.assertLess(early[:, :, 3].sum(), settled[:, :, 3].sum())
        self.assertEqual(early[:, 800:, 3].max(), 0)


if __name__ == "__main__":
    unittest.main()
