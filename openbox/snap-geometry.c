/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   snap-geometry.c for the Openbox window manager

   This program is free software; you can redistribute it and/or modify
   it under the terms of the GNU General Public License as published by
   the Free Software Foundation; either version 2 of the License, or
   (at your option) any later version.

   This program is distributed in the hope that it will be useful,
   but WITHOUT ANY WARRANTY; without even the implied warranty of
   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
   GNU General Public License for more details.

   See the COPYING file for a copy of the GNU General Public License.
*/

#include "snap-geometry.h"

#define PARTS   12     /* what an area is divided in, each way */
#define CARD_H  60
#define CARD_MIN 40
#define CARD_MAX 128
#define PAD     12
#define SPACE   10
#define TOP     8      /* from the top of the area to the bar */

/* side by side, on monitors wider than tall */
static const SnapCell halves[] = { { 0, 0, 6, 12 }, { 6, 0, 6, 12 } };
static const SnapCell main_side[] = { { 0, 0, 8, 12 }, { 8, 0, 4, 12 } };
static const SnapCell thirds[] = {
    { 0, 0, 4, 12 }, { 4, 0, 4, 12 }, { 8, 0, 4, 12 }
};
static const SnapCell middle[] = {
    { 0, 0, 3, 12 }, { 3, 0, 6, 12 }, { 9, 0, 3, 12 }
};
static const SnapCell quarters[] = {
    { 0, 0, 6, 12 }, { 6, 0, 6, 6 }, { 6, 6, 6, 6 }
};
/* stacked, on portrait ones */
static const SnapCell rows2[] = { { 0, 0, 12, 6 }, { 0, 6, 12, 6 } };
static const SnapCell rows3[] = {
    { 0, 0, 12, 4 }, { 0, 4, 12, 4 }, { 0, 8, 12, 4 }
};
static const SnapCell rows_main[] = { { 0, 0, 12, 8 }, { 0, 8, 12, 4 } };
static const SnapCell whole[] = { { 0, 0, 12, 12 } };

#define LAYOUT(c) { c, G_N_ELEMENTS(c) }

static const SnapLayout landscape[] = {
    LAYOUT(halves), LAYOUT(main_side), LAYOUT(quarters), LAYOUT(whole)
};
static const SnapLayout wide[] = {
    LAYOUT(halves), LAYOUT(main_side), LAYOUT(thirds), LAYOUT(middle),
    LAYOUT(quarters), LAYOUT(whole)
};
static const SnapLayout portrait[] = {
    LAYOUT(rows2), LAYOUT(rows3), LAYOUT(rows_main), LAYOUT(whole)
};

G_STATIC_ASSERT(G_N_ELEMENTS(wide) == SNAP_MAX_LAYOUTS);

const SnapLayout *snap_layouts(gint width, gint height, guint *n)
{
    if (height > width) {
        *n = G_N_ELEMENTS(portrait);
        return portrait;
    }
    if (width >= 2 * height) {
        *n = G_N_ELEMENTS(wide);
        return wide;
    }
    *n = G_N_ELEMENTS(landscape);
    return landscape;
}

/* where edge part of length starts; with the gap added to the length, each
   cell carries the gap after it */
static gint edge(gint length, gint part, gint gap)
{
    return ((length + gap) * part + PARTS / 2) / PARTS;
}

void snap_cell_rect(const Rect *area, const SnapCell *cell, gint gap,
                    Rect *out)
{
    const gint x = edge(area->width, cell->x, gap);
    const gint y = edge(area->height, cell->y, gap);

    out->x = area->x + x;
    out->y = area->y + y;
    out->width = MAX(1, edge(area->width, cell->x + cell->w, gap) - gap - x);
    out->height = MAX(1, edge(area->height, cell->y + cell->h, gap) - gap - y);
}

gboolean snap_cell_is_whole(const SnapCell *cell)
{
    return cell->w == PARTS && cell->h == PARTS;
}

void snap_bar_rects(const Rect *area, guint n, Rect *bar, Rect *cards)
{
    const gint w = CLAMP(CARD_H * area->width / MAX(1, area->height),
                         CARD_MIN, CARD_MAX);
    guint i;

    bar->width = 2 * PAD + (gint)n * w + ((gint)n - 1) * SPACE;
    bar->height = 2 * PAD + CARD_H;
    bar->x = area->x + (area->width - bar->width) / 2;
    bar->y = area->y + TOP;
    for (i = 0; i < n; ++i) {
        cards[i].x = bar->x + PAD + (gint)i * (w + SPACE);
        cards[i].y = bar->y + PAD;
        cards[i].width = w;
        cards[i].height = CARD_H;
    }
}
