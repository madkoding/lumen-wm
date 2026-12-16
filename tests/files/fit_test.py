import unittest

from lumen_files_side import _SIZES, fitting


class Fitting(unittest.TestCase):
    def test_full_size_when_there_is_room(self):
        self.assertEqual(fitting(12, 900), 0)

    def test_smaller_as_the_height_goes(self):
        sizes = [fitting(12, h) for h in (900, 450, 380, 300, 100)]
        self.assertEqual(sizes, sorted(sizes))
        self.assertEqual(sizes[-1], len(_SIZES) - 1)
        for h in (450, 380, 300):
            pixels, pad = _SIZES[fitting(12, h)]
            self.assertLessEqual(12 * (pixels + 2 * pad + 2) + 17, h)
