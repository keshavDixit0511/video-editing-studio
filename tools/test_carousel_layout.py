import unittest
from carousel_layout import place


class PlacementTests(unittest.TestCase):
    def test_open_row(self):
        self.assertEqual(place([], 1291), (1291, 1))

    def test_face_and_caption(self):
        for preferred in (750, 1550):
            y, scale = place([(580, 930), (1476, 1650), (100, 580)], preferred)
            self.assertEqual(scale, 1)
            self.assertTrue(930 + 225 <= y <= 1476 - 225)

    def test_shrink(self):
        _, scale = place([(0, 900), (1220, 1920)], 1000)
        self.assertTrue(0 < scale < 1)

    def test_no_space(self):
        self.assertEqual(place([(0, 1920)], 1291)[1], 0)


if __name__ == "__main__":
    unittest.main()
