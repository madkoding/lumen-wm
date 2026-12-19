#!/usr/bin/python3
"""The geometry of lumen-files' grid and list: columns, group heads, what is visible, what is under the pointer."""
import time, unittest

from lumen_files_layout import ZOOMS, clamp_zoom, hit, layout, neighbor, visible
from lumen_files_model import Entry, Group


def e(name):
    return Entry(uri="file:///x/" + name, name=name, is_dir=False, size=0, mtime=0, created=None,
                 content_type="text/plain", hidden=False, is_link=False)


def group(gid, n, title=None):
    return Group(gid, gid.title() if title is None else title, [e("%s%d" % (gid, i)) for i in range(n)])


def items(lay):
    return [b for b in lay.boxes if b.kind == "item"]


def heads(lay):
    return [b for b in lay.boxes if b.kind == "head"]


def columns(lay):
    return len({b.x for b in items(lay)})


class Layout(unittest.TestCase):
    def test_columns_follow_width(self):
        groups = [group("all", 40, "")]
        narrow, wide = layout(groups, set(), 400, "grid", 1), layout(groups, set(), 1200, "grid", 1)
        self.assertGreater(columns(wide), columns(narrow))
        self.assertGreaterEqual(columns(narrow), 2)
        self.assertGreater(narrow.height, wide.height)
        for b in items(wide):
            self.assertLessEqual(b.x + b.w, 1200)
        self.assertEqual(columns(layout(groups, set(), 10, "grid", 1)), 1)

    def test_list_is_one_column_as_wide_as_the_view(self):
        lay = layout([group("all", 5, "")], set(), 800, "list", 1)
        self.assertEqual(columns(lay), 1)
        self.assertEqual([b.index for b in items(lay)], list(range(5)))
        self.assertGreater(items(lay)[0].w, 700)

    def test_untitled_group_has_no_head(self):
        self.assertEqual(heads(layout([group("all", 3, "")], set(), 800, "grid", 1)), [])

    def test_collapsed_group_has_a_head_and_no_items(self):
        groups = [group("images", 3), group("videos", 4), group("audio", 2)]
        lay = layout(groups, {"videos"}, 800, "grid", 1)
        self.assertEqual([b.group_id for b in heads(lay)], ["images", "videos", "audio"])
        self.assertEqual({b.group_id for b in items(lay)}, {"images", "audio"})
        # indices count every entry, the folded ones too
        self.assertEqual([b.index for b in items(lay)], [0, 1, 2, 7, 8])
        self.assertLess(lay.height, layout(groups, set(), 800, "grid", 1).height)

    def test_zoom_makes_items_bigger_and_is_clamped(self):
        groups = [group("all", 1, "")]
        sizes = [items(layout(groups, set(), 800, "grid", z))[0].w for z in range(len(ZOOMS))]
        self.assertEqual(sizes, sorted(set(sizes)))
        self.assertEqual(clamp_zoom(-5), 0)
        self.assertEqual(clamp_zoom(99), len(ZOOMS) - 1)
        self.assertEqual(clamp_zoom(1), 1)
        self.assertEqual(layout(groups, set(), 800, "grid", 99), layout(groups, set(), 800, "grid", len(ZOOMS) - 1))


class Neighbor(unittest.TestCase):
    def setUp(self):
        self.cols = columns(layout([group("all", 40, "")], set(), 600, "grid", 1))
        self.assertGreaterEqual(self.cols, 4)
        self.na = 2 * self.cols - 1       # a's last row is one short of full
        self.lay = layout([group("a", self.na), group("b", 2), group("c", 5)], set(), 600, "grid", 1)
        self.last = self.na + 6           # the last index

    def box(self, index):
        return next(b for b in items(self.lay) if b.index == index)

    def test_left_and_right_follow_the_order(self):
        self.assertEqual(neighbor(self.lay, 0, "right"), 1)
        self.assertEqual(neighbor(self.lay, 1, "left"), 0)
        self.assertEqual(neighbor(self.lay, 0, "left"), 0)
        self.assertEqual(neighbor(self.lay, self.last, "right"), self.last)

    def test_down_crosses_a_head_into_the_same_column(self):
        row = self.cols                   # the first of a's last row
        b0, b1 = self.na, self.na + 1
        self.assertEqual(neighbor(self.lay, row, "down"), b0)
        self.assertEqual(neighbor(self.lay, row + 1, "down"), b1)
        # b has two: from a column past them, the last of the shorter row
        self.assertEqual(neighbor(self.lay, row + 2, "down"), b1)
        self.assertEqual(self.box(neighbor(self.lay, b1, "down")).x, self.box(b1).x)
        self.assertEqual(neighbor(self.lay, 0, "down"), self.cols)

    def test_up_goes_back_and_stops_at_the_top(self):
        self.assertEqual(neighbor(self.lay, self.na, "up"), self.cols)
        self.assertEqual(neighbor(self.lay, self.na + 2, "up"), self.na)
        self.assertEqual(neighbor(self.lay, 0, "up"), 0)
        self.assertEqual(neighbor(self.lay, self.last, "down"), self.last)

    def test_folded_groups_are_skipped(self):
        lay = layout([group("a", 2), group("b", 2), group("c", 2)], {"b"}, 600, "grid", 1)
        self.assertEqual(neighbor(lay, 0, "down"), 4)
        self.assertEqual(neighbor(lay, 1, "right"), 4)
        self.assertEqual(neighbor(lay, 4, "left"), 1)

    def test_list_moves_by_rows(self):
        lay = layout([group("a", 3), group("b", 3)], set(), 600, "list", 1)
        self.assertEqual(neighbor(lay, 2, "down"), 3)
        self.assertEqual(neighbor(lay, 3, "up"), 2)


class Visible(unittest.TestCase):
    def test_hit(self):
        lay = layout([group("a", 3), group("b", 3)], set(), 800, "grid", 1)
        for b in lay.boxes:
            self.assertEqual(hit(lay, b.x + b.w // 2, b.y + b.h // 2), b)
        self.assertIsNone(hit(lay, 1, lay.height + 50))

    def test_visible_is_what_crosses_the_window(self):
        lay = layout([group("a", 50), group("b", 50)], set(), 800, "grid", 1)
        seen = visible(lay, 300, 700)
        self.assertTrue(seen)
        self.assertEqual(seen, [b for b in lay.boxes if b.y < 700 and b.y + b.h > 300])

    def test_twenty_thousand(self):
        groups = [group("a", 10000), group("b", 10000)]
        start = time.monotonic()
        lay = layout(groups, set(), 1000, "grid", 1)
        self.assertLess(time.monotonic() - start, 0.5)
        start = time.monotonic()
        seen = visible(lay, lay.height // 2, lay.height // 2 + 900)
        self.assertLess(time.monotonic() - start, 0.01)
        self.assertTrue(0 < len(seen) < 200)
        lay = layout(groups, set(), 1000, "list", 1)
        self.assertTrue(0 < len(visible(lay, 5000, 5900)) < 200)


class Masonry(unittest.TestCase):
    """Columns of pictures as tall as their thumbnails, each under the shortest column."""

    shapes = [1.5, 0.5, 1.0, 2.0, 0.75, None, 1.25, 0.6, 1.8, 1.0, None, 0.9] * 5

    def lay(self, width=1000, groups=None, collapsed=()):
        groups = groups or [group("all", len(self.shapes), "")]
        shape = {en.uri: self.shapes[i % len(self.shapes)] for i, en in enumerate(en for g in groups for en in g.entries)}
        return layout(groups, set(collapsed), width, "masonry", 1, lambda en: shape[en.uri])

    def test_columns_and_heights(self):
        lay = self.lay()
        boxes = items(lay)
        self.assertGreater(columns(lay), 2)
        self.assertEqual(len({b.w for b in boxes}), 1)              # every column as wide
        tall, flat = boxes[3], boxes[1]                             # 2.0 and 0.5 over their widths
        self.assertGreater(tall.h, flat.h * 2)
        for b in boxes:
            self.assertLessEqual(b.x + b.w, 1000)
        self.assertLess(columns(self.lay(200)), columns(lay))

    def test_under_the_shortest_column(self):
        lay = self.lay()
        bottoms = {}
        for b in items(lay):
            if bottoms:
                shortest = min(bottoms.values())
                # it goes where the column ends highest, once each column has one
                if b.x in bottoms:
                    self.assertEqual(bottoms[b.x], shortest)
            bottoms[b.x] = b.y + b.h
        self.assertGreaterEqual(lay.height, max(bottoms.values()))

    def test_visible_and_hit(self):
        lay = self.lay(groups=[group("a", 30), group("b", 30)])
        seen = visible(lay, 400, 900)
        expected = [b for b in lay.boxes if b.y < 900 and b.y + b.h > 400]
        self.assertEqual(seen, expected)
        for b in items(lay)[:20]:
            self.assertEqual(hit(lay, b.x + 3, b.y + 3), b)
        self.assertGreater(heads(lay)[1].y, max(b.y + b.h for b in items(lay) if b.group_id == "a"))

    def test_up_and_down_its_column(self):
        lay = self.lay()
        boxes = {b.index: b for b in items(lay)}
        for i, b in boxes.items():
            down = boxes[neighbor(lay, i, "down")]
            if down.index != i:
                self.assertEqual(down.x, b.x)
                self.assertGreater(down.y, b.y)
                between = [o for o in boxes.values() if o.x == b.x and b.y < o.y < down.y]
                self.assertEqual(between, [])
            self.assertEqual(neighbor(lay, i, "right"), min(i + 1, len(boxes) - 1))

    def test_a_folded_group(self):
        lay = self.lay(groups=[group("a", 10), group("b", 10)], collapsed=["a"])
        self.assertEqual({b.group_id for b in items(lay)}, {"b"})

    def test_shapes_kept_within_reason(self):
        from lumen_files_layout import picture_height
        self.assertEqual(picture_height(100, 10, 1), 250)
        self.assertEqual(picture_height(100, 0.01, 1), 40)
        self.assertEqual(picture_height(100, None, 1), picture_height(100, None, 1))


if __name__ == "__main__":
    unittest.main()
