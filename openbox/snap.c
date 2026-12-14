/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   snap.c for the Openbox window manager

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

#include "snap.h"
#include "snap-geometry.h"
#include "backend.h"
#include "client.h"
#include "config.h"
#include "event.h"
#include "screen.h"
#include "shelf.h"
#include "stacking.h"
#include "window.h"

#include <math.h>
#include <cairo.h>

#define TRIGGER     32  /* from the top of a monitor, to show the bar */
#define CARD_GAP    3   /* between the cells of a drawing */
#define BAR_RADIUS  14
#define EDGE        3   /* the preview's outline */

static struct {
    gboolean shown;
    guint monitor;
    Rect area;                  /* of the zones, the gap taken from it */
    Rect bar, cards[SNAP_MAX_LAYOUTS];
    const SnapLayout *layouts;
    guint n;
    gint layout, cell;          /* under the pointer, or -1 */
    ObInternalWindow preview_win, bar_win;
} S;

/* where the drag began, and whether it may call the bar yet */
static gint from_y;
static gboolean armed;

static void canvas_make(ObInternalWindow *w)
{
    w->type = OB_WINDOW_CLASS_INTERNAL;
    w->window = (ObWindowId)ob_backend->canvas_new(OB_CANVAS_OVERLAY,
                                                   OB_SURFACE_NONE,
                                                   OB_CANVAS_ALPHA);
    stacking_add(INTERNAL_AS_WINDOW(w));
    window_add(&w->window, INTERNAL_AS_WINDOW(w));
}

static void canvas_drop(ObInternalWindow *w)
{
    window_remove(w->window);
    stacking_remove(INTERNAL_AS_WINDOW(w));
    ob_backend->canvas_free((ObCanvasId)w->window);
    w->window = 0;
}

static void present(ObCanvasId c, cairo_surface_t *img)
{
    ObImage pic;

    cairo_surface_flush(img);
    pic.data = (const guint32*)cairo_image_surface_get_data(img);
    pic.width = cairo_image_surface_get_width(img);
    pic.height = cairo_image_surface_get_height(img);
    pic.stride = cairo_image_surface_get_stride(img);
    ob_backend->canvas_present(c, &pic, NULL);
    cairo_surface_destroy(img);
}

static void rounded(cairo_t *cr, gdouble x, gdouble y, gdouble w, gdouble h,
                    gdouble r)
{
    cairo_new_sub_path(cr);
    cairo_arc(cr, x + w - r, y + r, r, -G_PI / 2, 0);
    cairo_arc(cr, x + w - r, y + h - r, r, 0, G_PI / 2);
    cairo_arc(cr, x + r, y + h - r, r, G_PI / 2, G_PI);
    cairo_arc(cr, x + r, y + r, r, G_PI, 3 * G_PI / 2);
    cairo_close_path(cr);
}

static void paint_bar(void)
{
    const ObCanvasId c = (ObCanvasId)S.bar_win.window;
    gdouble body[3], ink[3], accent[3];
    cairo_surface_t *img;
    cairo_t *cr;
    guint i, j;

    shelf_colours(body, ink, accent);
    img = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, S.bar.width,
                                     S.bar.height);
    cr = cairo_create(img);
    cairo_set_source_rgb(cr, body[0], body[1], body[2]);
    if (ob_backend->canvas_has_alpha(c))
        rounded(cr, 0, 0, S.bar.width, S.bar.height, BAR_RADIUS);
    else
        cairo_rectangle(cr, 0, 0, S.bar.width, S.bar.height);
    cairo_fill_preserve(cr);
    cairo_set_source_rgba(cr, ink[0], ink[1], ink[2], 0.25);
    cairo_set_line_width(cr, 1);
    cairo_stroke(cr);

    for (i = 0; i < S.n; ++i)
        for (j = 0; j < S.layouts[i].n; ++j) {
            Rect r;

            snap_cell_rect(&S.cards[i], &S.layouts[i].cells[j], CARD_GAP, &r);
            if ((gint)i == S.layout && (gint)j == S.cell)
                cairo_set_source_rgb(cr, accent[0], accent[1], accent[2]);
            else
                cairo_set_source_rgba(cr, ink[0], ink[1], ink[2],
                                      (gint)i == S.layout ? 0.35 : 0.18);
            rounded(cr, r.x - S.bar.x, r.y - S.bar.y, r.width, r.height, 4);
            cairo_fill(cr);
        }

    cairo_destroy(cr);
    present(c, img);
}

/* where the window would go: a veil with an outline, or the outline alone
   where nothing composites */
static void show_preview(const Rect *at)
{
    const ObCanvasId c = (ObCanvasId)S.preview_win.window;
    const gboolean alpha = ob_backend->canvas_has_alpha(c);
    gdouble body[3], ink[3], accent[3];
    cairo_surface_t *img;
    cairo_t *cr;

    shelf_colours(body, ink, accent);
    img = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, at->width,
                                     at->height);
    cr = cairo_create(img);
    cairo_set_source_rgba(cr, accent[0], accent[1], accent[2],
                          alpha ? 0.22 : 1.0);
    cairo_paint(cr);
    cairo_set_source_rgba(cr, accent[0], accent[1], accent[2], 0.9);
    cairo_set_line_width(cr, EDGE);
    cairo_rectangle(cr, EDGE / 2.0, EDGE / 2.0, at->width - EDGE,
                    at->height - EDGE);
    cairo_stroke(cr);
    cairo_destroy(cr);

    ob_backend->canvas_place(c, at, NULL);
    if (!alpha) {
        const gint w = at->width, h = at->height;
        guint32 *px = g_new0(guint32, (gsize)w * h);
        ObImage mask = { px, w, h, w * 4 };
        gint x, y;

        for (y = 0; y < h; ++y)
            for (x = 0; x < w; ++x)
                if (x < EDGE || y < EDGE || x >= w - EDGE || y >= h - EDGE)
                    px[y * w + x] = 0xff000000u;
        ob_backend->canvas_set_outline(c, &mask);
        g_free(px);
    }
    ob_backend->canvas_show(c, TRUE);
    present(c, img);
}

static void hide_preview(void)
{
    ob_backend->canvas_show((ObCanvasId)S.preview_win.window, FALSE);
}

void snap_drag_end(void)
{
    gulong ignore_start;

    if (!S.shown) return;
    S.shown = FALSE;
    /* no focus following the pointer onto what was under the bar */
    ignore_start = event_start_ignore_all_enters();
    canvas_drop(&S.bar_win);
    canvas_drop(&S.preview_win);
    event_end_ignore_all_enters(ignore_start);
}

gboolean snap_bar_shown(void)
{
    return S.shown;
}

/* the layouts of a monitor, and the bar that offers them */
static void show(ObClient *c, guint monitor)
{
    Rect *area = screen_area(c->desktop, monitor, NULL);

    S.monitor = monitor;
    S.layouts = snap_layouts(area->width, area->height, &S.n);
    snap_bar_rects(area, S.n, &S.bar, S.cards);
    S.area = *area;
    screen_pad_area(&S.area, config_snap_gap);
    g_slice_free(Rect, area);

    S.layout = S.cell = -1;
    S.shown = TRUE;
    canvas_make(&S.preview_win);
    canvas_make(&S.bar_win);       /* made last, so above the preview */
    ob_backend->canvas_place((ObCanvasId)S.bar_win.window, &S.bar, NULL);
    ob_backend->canvas_show((ObCanvasId)S.bar_win.window, TRUE);
    paint_bar();
}

void snap_drag_start(gint y)
{
    from_y = y;
    armed = FALSE;
}

/* the cell of a drawing under x, y */
static void under(gint x, gint y, gint *layout, gint *cell)
{
    guint i, j;

    *layout = *cell = -1;
    for (i = 0; i < S.n; ++i) {
        const Rect *card = &S.cards[i];
        gint px, py;

        if (!RECT_CONTAINS(*card, x, y)) continue;
        px = (x - card->x) * 12 / card->width;
        py = (y - card->y) * 12 / card->height;
        for (j = 0; j < S.layouts[i].n; ++j) {
            const SnapCell *z = &S.layouts[i].cells[j];
            if (px >= z->x && px < z->x + z->w &&
                py >= z->y && py < z->y + z->h)
            {
                *layout = i;
                *cell = j;
                return;
            }
        }
    }
}

void snap_drag_motion(ObClient *c, gint x, gint y)
{
    guint i, monitor = screen_num_monitors;
    gint layout, cell;
    const Rect *mon;
    Rect at;

    if (!config_snap_enabled || c->fullscreen ||
        c->type != OB_CLIENT_TYPE_NORMAL || c->modal ||
        !(c->functions & OB_CLIENT_FUNC_RESIZE) ||
        !(c->functions & OB_CLIENT_FUNC_MAXIMIZE))
        return;

    for (i = 0; i < screen_num_monitors; ++i)
        if (RECT_CONTAINS(*screen_physical_area_monitor(i), x, y)) {
            monitor = i;
            break;
        }
    if (monitor == screen_num_monitors) {
        snap_drag_end();
        return;
    }
    mon = screen_physical_area_monitor(monitor);

    if (S.shown && S.monitor != monitor)
        snap_drag_end();
    /* a window taken by a title bar that is already at the top is not being
       brought there: the pointer has to leave the top first, or go up */
    if (y >= mon->y + TRIGGER || y <= from_y - 8)
        armed = TRUE;
    if (y < mon->y + TRIGGER) {
        if (!S.shown && armed) show(c, monitor);
    }
    else if (S.shown && !(x >= S.bar.x && x < S.bar.x + S.bar.width &&
                          y < S.bar.y + S.bar.height))
        snap_drag_end();
    if (!S.shown) return;

    under(x, y, &layout, &cell);
    if (layout == S.layout && cell == S.cell) return;
    S.layout = layout;
    S.cell = cell;
    paint_bar();
    if (layout < 0)
        hide_preview();
    else {
        if (snap_cell_is_whole(&S.layouts[layout].cells[cell]))
            at = S.area;
        else
            snap_cell_rect(&S.area, &S.layouts[layout].cells[cell],
                           config_snap_gap, &at);
        show_preview(&at);
    }
}

gboolean snap_drag_take(Rect *frame, gboolean *whole)
{
    const SnapCell *cell;

    if (!S.shown || S.layout < 0) {
        snap_drag_end();
        return FALSE;
    }
    cell = &S.layouts[S.layout].cells[S.cell];
    *whole = snap_cell_is_whole(cell);
    snap_cell_rect(&S.area, cell, config_snap_gap, frame);
    snap_drag_end();
    return TRUE;
}
