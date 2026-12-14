/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   snap-geometry.h for the Openbox window manager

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

#ifndef __snap_geometry_h
#define __snap_geometry_h

#include "geom.h"

#include <glib.h>

#define SNAP_MAX_LAYOUTS 6

/*! A part of an area, in twelfths of it */
typedef struct {
    gint x, y, w, h;
} SnapCell;

typedef struct {
    const SnapCell *cells;
    guint n;
} SnapLayout;

/*! The layouts offered on a monitor of this size, the whole one last */
const SnapLayout *snap_layouts(gint width, gint height, guint *n);

/*! Where a cell is in area, with gap between neighbouring cells */
void snap_cell_rect(const Rect *area, const SnapCell *cell, gint gap,
                    Rect *out);

gboolean snap_cell_is_whole(const SnapCell *cell);

/*! The bar at the top of area, and the n cards (the drawings) it holds */
void snap_bar_rects(const Rect *area, guint n, Rect *bar, Rect *cards);

#endif
