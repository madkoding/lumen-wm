/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*- */

/* Unit tests of the zones of the snap layouts. */

#undef G_DISABLE_ASSERT       /* the build turns assertions off */

#include "openbox/snap-geometry.h"

#include <glib.h>

static const gint shapes[][2] = {
    { 1200, 800 }, { 3440, 1440 }, { 900, 1600 }
};

#define check_rect(r, X, Y, W, H) G_STMT_START { \
    g_assert_cmpint((r).x, ==, (X));             \
    g_assert_cmpint((r).y, ==, (Y));             \
    g_assert_cmpint((r).width, ==, (W));         \
    g_assert_cmpint((r).height, ==, (H));        \
} G_STMT_END

static void test_shapes(void)
{
    static const gint sizes[][3] = {
        { 1200, 800, 4 }, { 3440, 1440, 6 }, { 1600, 800, 6 },
        { 900, 1600, 4 }
    };
    guint i, n;

    for (i = 0; i < G_N_ELEMENTS(sizes); ++i) {
        const SnapLayout *l = snap_layouts(sizes[i][0], sizes[i][1], &n);
        g_assert_cmpuint(n, ==, sizes[i][2]);
        g_assert_cmpuint(n, <=, SNAP_MAX_LAYOUTS);
        g_assert_cmpuint(l[n - 1].n, ==, 1);
        g_assert_true(snap_cell_is_whole(&l[n - 1].cells[0]));
        g_assert_false(snap_cell_is_whole(&l[0].cells[0]));
    }
}

static void test_halves(void)
{
    const Rect area = { 8, 8, 1184, 784 };
    guint n;
    const SnapLayout *l = snap_layouts(1200, 800, &n);
    Rect r;

    snap_cell_rect(&area, &l[0].cells[0], 8, &r);
    check_rect(r, 8, 8, 588, 784);
    snap_cell_rect(&area, &l[0].cells[1], 8, &r);
    check_rect(r, 604, 8, 588, 784);
}

static void test_thirds(void)
{
    const Rect area = { 8, 8, 1984, 784 };
    guint n, i;
    const SnapLayout *l = snap_layouts(2000, 800, &n);
    Rect r;

    g_assert_cmpuint(l[2].n, ==, 3);
    for (i = 0; i < 3; ++i) {
        snap_cell_rect(&area, &l[2].cells[i], 8, &r);
        g_assert_cmpint(r.width, ==, 656);
    }
    g_assert_cmpint(r.x + r.width, ==, 1992);
}

static void test_tiles(void)
{
    guint s, i, j, n;

    for (s = 0; s < G_N_ELEMENTS(shapes); ++s) {
        const SnapLayout *l = snap_layouts(shapes[s][0], shapes[s][1], &n);
        for (i = 0; i < n; ++i) {
            guint8 used[12][12] = { { 0 } };
            gint x, y, covered = 0;
            for (j = 0; j < l[i].n; ++j) {
                const SnapCell *c = &l[i].cells[j];
                for (x = c->x; x < c->x + c->w; ++x)
                    for (y = c->y; y < c->y + c->h; ++y) {
                        g_assert_cmpint(used[x][y], ==, 0);
                        used[x][y] = 1;
                        ++covered;
                    }
            }
            g_assert_cmpint(covered, ==, 144);
        }
    }
}

static void test_bar(void)
{
    const Rect area = { 0, 0, 1200, 800 };
    Rect bar, cards[SNAP_MAX_LAYOUTS];

    snap_bar_rects(&area, 4, &bar, cards);
    check_rect(bar, 393, 8, 414, 84);
    check_rect(cards[0], 405, 20, 90, 60);
    g_assert_cmpint(cards[1].x, ==, 505);
}

int main(int argc, char **argv)
{
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/snap/shapes", test_shapes);
    g_test_add_func("/snap/halves", test_halves);
    g_test_add_func("/snap/thirds", test_thirds);
    g_test_add_func("/snap/tiles", test_tiles);
    g_test_add_func("/snap/bar", test_bar);
    return g_test_run();
}
