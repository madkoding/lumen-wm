import unittest

import cairo

from lumen_files_dust import BUDGET, LASTS, paint, specks, step_for


def square(colour, size=30):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(s)
    cr.set_source_rgba(*colour)
    cr.rectangle(0, 0, size // 2, size)     # the left half only
    cr.fill()
    return s


def alphas(age, dust):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 200)
    paint(cairo.Context(s), dust, 3, age)
    s.flush()
    return sum(bytes(s.get_data())[3::4])


class Dust(unittest.TestCase):
    def test_only_what_is_there_turns_into_dust_in_its_colour(self):
        dust = specks(square((1, 0, 0, 1)), 50, 50, 3)
        self.assertEqual(len(dust), 5 * 10)
        self.assertTrue(all(p[2:6] == (1.0, 0.0, 0.0, 1.0) and p[0] < 50 + 15 for p in dust))

    def test_whole_at_first_and_gone_at_the_end(self):
        dust = specks(square((0, 1, 0, 1)), 50, 50, 3)
        self.assertEqual(alphas(0, dust), 15 * 30 * 255)
        self.assertLess(alphas(0.8, dust), alphas(0, dust))
        self.assertEqual(alphas(LASTS, dust), 0)

    def test_big_or_many_pictures_break_into_bigger_squares(self):
        self.assertEqual(step_for(112, 112, 1), 3)
        for width, height, many in ((900, 40, 30), (112, 130, 100)):
            step = step_for(width, height, many)
            self.assertLessEqual(width * height * many / step ** 2, BUDGET * 2)
