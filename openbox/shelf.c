/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   shelf.c for the Openbox window manager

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

#include "shelf.h"
#include "shelf_kitty.h"
#include "openbox.h"
#include "config.h"
#include "client.h"
#include "focus.h"
#include "menu.h"
#include "menuframe.h"
#include "screen.h"
#include "paint.h"
#include "tray.h"
#include "notify.h"
#include "gettext.h"
#include "obrender/render.h"
#include "obrender/font.h"
#include "obrender/theme.h"

#include <arpa/inet.h>
#include <ifaddrs.h>
#include <netinet/in.h>
#include <cairo.h>
#include <pango/pangocairo.h>
#include <math.h>
#include <string.h>
#include <stdio.h>
#include <glib/gstdio.h>
#include <time.h>

/* The measurements of the "Studio" desktop: 40px tiles 8px apart in islands
   of 16px radius, held 16px off the edge of the screen. */
#define TILE        40
#define TILE_GAP    8
#define TILE_RADIUS 11
#define PAD         8
#define ISLAND_H    (TILE + 2 * PAD)
#define ISLAND_R    16
#define ISLAND_GAP  8
#define ISLANDS     6     /* dock, marked windows, media, weather, Kitty, status */
#define MARKED_W    66    /* the room for the label of the marked windows */
#define EDGE_INSET  16
#define DIVIDER_H   24
#define DIVIDER_W   (1 + 2 * 8)
#define CLOCK_W     78    /* at least */
#define CLOCK_PX    21
#define DATE_PX     11
#define CLOCK_GAP   10          /* from the clock's digits to the date's */
#define GLYPH       15
#define GLYPH_GAP   10
#define TRAY_W      30    /* a status icon and the room around it */
#define TRAY_ICON   20
#define LAN_W       86    /* the glyph and the two rates beside it */
#define LAN_SECS    2     /* what the rates are averaged over */
/* Room the shadow needs left and right of the islands, and above them */
#define SIDE        24
#define LIP         2
#define TICK_MS     250
#define HOP_US      550000   /* a hop of a tile that wants attention */
#define HOPS        3
#define START_HOPS  54           /* while an application starts: half a minute */
#define PULSE_US    2000000  /* then its mark fades in and out */
#define HOP_MS      25       /* between the frames of each */
#define PULSE_MS    100
#define GUEST_US    5000000  /* then a missing desktop file is looked for anew */
#define THUMB_W     224  /* a window's picture over its tile */
#define THUMB_H     140
#define CARD_PAD    8    /* around it, and around all of them */
#define CARD_HEAD   28   /* the icon and the title above it */
#define CARD_SHADOW 24
#define CARD_ICON   16
#define OPEN_MS     350  /* the pointer on a tile before its windows show */
#define CLOSE_MS    300  /* and away from them before they go */
#define LIVE_MS     1000 /* between one picture of them and the next */
#define NOTE_MS     700      /* what the player says about a new track, before
                                its notification is looked at */
#define ART         40
#define BTN         32
#define BTN_GAP     6
#define DAY_W       50   /* a day of the forecast: its glyph and temperature */
#define DAY_GLYPH   18
#define WPAD        16
#define KITTY_COLS 22        /* the grid kitty/sprites.py draws */
#define KITTY_ROWS 22
#define KITTY_PX   2
#define MENU_GAP    10    /* between a menu and the island it opens from */
#define HIT_KITTY   (-80)
#define HIT_NET     (-90)
#define HIT_VOL     (-91)
#define HIT_POWER   (-92)
#define HIT_BATT    (-93)
#define HIT_LAN     (-94)
#define HIT_PREV    (-100)
#define HIT_TRAY    (-200)   /* the first icon; the nth is HIT_TRAY - n */
#define HIT_TOGGLE  (-101)
#define HIT_NEXT    (-102)

StrutPartial shelf_strut;

/* the commands behind the entries of the status glyphs' menus */
static GPtrArray *sys_cmds;

typedef struct {
    gdouble r, g, b;
} Rgb;

typedef enum { G_SOLID, G_VERT, G_HORIZ, G_DIAG, G_CROSS, G_MIRROR } GradKind;

/* A fill: one colour, or stops of the theme's gradient (0, 0.5 and 1; a
   split gradient has a hard edge at 0.5 between c[1] and c[2]). */
typedef struct {
    GradKind kind;
    gboolean split;
    Rgb      c[4];
} Fill;

typedef struct {
    gboolean light;
    Fill     fill;       /* the island's gradient; body is its mean */
    Rgb      body;       /* island material */
    Rgb      ink;
    gdouble  stroke_a;   /* white stroke alpha */
    Rgb      stroke;
    Rgb      shadow;
    gdouble  shadow_near_a, shadow_mid_a;
    gdouble  hover_a;
    Rgb      hover;
    gdouble  divider_a;
    Rgb      divider;
    Rgb      accent;     /* the running mark of the focused window */
    Fill     hover_fill;
    Fill     accent_fill;
} Material;

#define RGB(r, g, b) { (r) / 255.0, (g) / 255.0, (b) / 255.0 }

static const Material mat_dark = {
    FALSE, { G_SOLID }, RGB(0x21, 0x25, 0x2b), RGB(0xe7, 0xe9, 0xe8),
    0.045, RGB(255, 255, 255), RGB(9, 11, 14), 0.38, 0.72,
    0.10, RGB(255, 255, 255), 0.22, RGB(255, 255, 255),
    RGB(0xe7, 0xe9, 0xe8), { G_SOLID }, { G_SOLID }
};
static const Material mat_light = {
    TRUE, { G_SOLID }, RGB(0xec, 0xee, 0xf1), RGB(0x2b, 0x30, 0x36),
    0.82, RGB(255, 255, 255), RGB(20, 22, 26), 0.14, 0.40,
    0.07, RGB(25, 27, 31), 0.22, RGB(30, 34, 39),
    RGB(0x2b, 0x30, 0x36), { G_SOLID }, { G_SOLID }
};

/* The material taken from the Openbox theme in use, see theme_material(). */
static Material mat_theme;

static void set_rgb(cairo_t *cr, Rgb c, gdouble a);

static Rgb rr_rgb(const RrColor *c)
{
    Rgb o = { RrColorRed(c) / 255.0, RrColorGreen(c) / 255.0,
              RrColorBlue(c) / 255.0 };
    return o;
}

static gdouble linear(gdouble v)
{
    return v <= 0.03928 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4);
}

/* WCAG relative luminance */
static gdouble luminance(Rgb c)
{
    return 0.2126 * linear(c.r) + 0.7152 * linear(c.g) + 0.0722 * linear(c.b);
}

static gdouble contrast(Rgb a, Rgb b)
{
    gdouble la = luminance(a), lb = luminance(b);
    return la > lb ? (la + 0.05) / (lb + 0.05) : (lb + 0.05) / (la + 0.05);
}

/* the colour when it reads on the body, else black or white, whichever does */
static Rgb readable(Rgb c, Rgb body, gdouble min)
{
    const Rgb white = RGB(255, 255, 255), black = RGB(0, 0, 0);
    if (contrast(c, body) >= min) return c;
    return contrast(white, body) > contrast(black, body) ? white : black;
}

static Rgb mix(Rgb a, Rgb b)
{
    Rgb o = { (a.r + b.r) / 2, (a.g + b.g) / 2, (a.b + b.b) / 2 };
    return o;
}

/* the gradient of an Openbox appearance, as a Fill */
static Fill rr_fill(const RrAppearance *a)
{
    const RrSurface *sf = &a->surface;
    Fill f;

    memset(&f, 0, sizeof f);
    f.c[0] = f.c[1] = f.c[2] = f.c[3] = rr_rgb(sf->primary);
    if (!sf->secondary) return f;
    f.c[1] = f.c[2] = f.c[3] = rr_rgb(sf->secondary);
    switch (sf->grad) {
    case RR_SURFACE_SPLIT_VERTICAL:
        f.kind = G_VERT;
        f.split = TRUE;
        if (sf->split_primary && sf->split_secondary) {
            f.c[2] = rr_rgb(sf->split_primary);
            f.c[3] = rr_rgb(sf->split_secondary);
        }
        break;
    case RR_SURFACE_HORIZONTAL:        f.kind = G_HORIZ; break;
    case RR_SURFACE_DIAGONAL:          f.kind = G_DIAG; break;
    case RR_SURFACE_CROSS_DIAGONAL:    f.kind = G_CROSS; break;
    case RR_SURFACE_MIRROR_HORIZONTAL:
    case RR_SURFACE_PYRAMID:           f.kind = G_MIRROR; break;
    case RR_SURFACE_VERTICAL:          f.kind = G_VERT; break;
    default:                           break;
    }
    return f;
}

static Rgb fill_mean(const Fill *f)
{
    return f->kind == G_SOLID ? f->c[0] : mix(f->c[0], f->c[3]);
}

/* make the fill the source of cr for a box */
static void fill_source(cairo_t *cr, const Fill *f, gdouble x, gdouble y,
                        gdouble w, gdouble h, gdouble alpha)
{
    cairo_pattern_t *p;
    gdouble x1 = x, y1 = y, x2 = x, y2 = y + h;

    if (f->kind == G_SOLID) { set_rgb(cr, f->c[0], alpha); return; }
    if (f->kind == G_HORIZ)      { x2 = x + w; y2 = y; }
    else if (f->kind == G_DIAG)  { x2 = x + w; }
    else if (f->kind == G_CROSS) { x1 = x + w; x2 = x; }
    p = cairo_pattern_create_linear(x1, y1, x2, y2);
    #define STOP(o, c) cairo_pattern_add_color_stop_rgba(p, o, c.r, c.g, c.b, alpha)
    if (f->kind == G_MIRROR) {
        STOP(0, f->c[0]); STOP(0.5, f->c[1]); STOP(1, f->c[0]);
    } else if (f->split) {
        STOP(0, f->c[0]); STOP(0.5, f->c[1]);
        STOP(0.5, f->c[2]); STOP(1, f->c[3]);
    } else {
        STOP(0, f->c[0]); STOP(1, f->c[1]);
    }
    #undef STOP
    cairo_set_source(cr, p);
    cairo_pattern_destroy(p);
}

static void hover_source(cairo_t *cr, const Material *m, gdouble x,
                         gdouble y)
{
    if (m->hover_fill.kind != G_SOLID)
        fill_source(cr, &m->hover_fill, x, y, TILE, TILE, m->hover_a);
    else
        set_rgb(cr, m->hover, m->hover_a);
}

/* Build the shelf's material from the colours of the Openbox theme: the
   island is the menu's background, the text its text, the hover its selected
   item and the running mark the title bar of the focused window. */
static const Material *theme_material(void)
{
    const RrTheme *t = ob_rr_theme;
    Material *m = &mat_theme;
    Rgb body, hover, accent;

    if (!t || !t->a_menu || !t->a_menu_selected || !t->a_focused_title ||
        !t->menu_color || !t->menu_border_color || !t->menu_selected_color)
        return &mat_dark;

    m->fill = rr_fill(t->a_menu);
    m->hover_fill = rr_fill(t->a_menu_selected);
    body = fill_mean(&m->fill);
    hover = fill_mean(&m->hover_fill);
    m->accent_fill = rr_fill(t->a_focused_title);
    accent = fill_mean(&m->accent_fill);
    /* a titlebar like the island marks nothing: then the selected item */
    if (contrast(accent, body) < 3.0 && contrast(hover, body) >= 3.0) {
        m->accent_fill = m->hover_fill;
        accent = hover;
    }

    m->body = body;
    m->light = luminance(body) > 0.4;
    m->ink = readable(rr_rgb(t->menu_color), body, 4.5);
    m->stroke = rr_rgb(t->menu_border_color);
    m->stroke_a = contrast(m->stroke, body) > 1.15 ? 0.85 : 0.0;
    m->shadow = m->light ? mat_light.shadow : mat_dark.shadow;
    m->shadow_near_a = m->light ? mat_light.shadow_near_a :
                                  mat_dark.shadow_near_a;
    m->shadow_mid_a = m->light ? mat_light.shadow_mid_a :
                                 mat_dark.shadow_mid_a;
    /* the selected item, but only when it stands out from the island */
    if (contrast(hover, body) >= 1.12 && contrast(m->ink, hover) >= 3.0) {
        m->hover = hover;
        m->hover_a = 0.9;
    } else {
        m->hover_fill.kind = G_SOLID;
        m->hover = m->ink;
        m->hover_a = 0.10;
    }
    m->divider = m->ink;
    m->divider_a = 0.22;
    m->accent = contrast(accent, body) >= 3.0 ? accent : m->ink;
    if (m->accent.r != accent.r || m->accent.g != accent.g ||
        m->accent.b != accent.b)
        m->accent_fill.kind = G_SOLID;
    return m;
}

static gboolean parse_hex(const gchar *s, Rgb *out)
{
    guint r, g, b;
    gchar tail;
    if (!s || sscanf(s, " #%2x%2x%2x %c", &r, &g, &b, &tail) != 3)
        return FALSE;
    out->r = r / 255.0; out->g = g / 255.0; out->b = b / 255.0;
    return TRUE;
}

/* the material with the colours of <colors> laid over it */
static const Material *override_material(const Material *base)
{
    static Material m;
    Rgb c;
    gboolean any = FALSE;

    m = *base;
    if (parse_hex(config_shelf_color_body, &c)) {
        m.body = c; m.fill.kind = G_SOLID; m.fill.c[0] = c;
        m.light = luminance(c) > 0.4;
        if (!parse_hex(config_shelf_color_text, &m.ink))
            m.ink = readable(m.ink, c, 4.5);
        any = TRUE;
    }
    if (parse_hex(config_shelf_color_text, &c)) { m.ink = c; any = TRUE; }
    if (parse_hex(config_shelf_color_hover, &c)) {
        m.hover = c; m.hover_a = 0.9; m.hover_fill.kind = G_SOLID; any = TRUE;
    }
    if (parse_hex(config_shelf_color_accent, &c)) {
        m.accent = c; m.accent_fill.kind = G_SOLID; any = TRUE;
    }
    return any ? &m : base;
}

/* OB_SHELF_DEBUG=1: print the material, for tools/shelf-themes.sh */
static void dump_material(const Material *m)
{
    g_printerr("shelf-material light=%d body=%.3f,%.3f,%.3f "
               "ink=%.3f,%.3f,%.3f contrast=%.2f hover=%.2f accent=%.2f "
               "hover_ink=%.2f\n",
               m->light, m->body.r, m->body.g, m->body.b,
               m->ink.r, m->ink.g, m->ink.b, contrast(m->ink, m->body),
               contrast(m->hover_fill.kind != G_SOLID ?
                        fill_mean(&m->hover_fill) : m->hover, m->body),
               contrast(m->accent, m->body),
               m->hover_a < 0.5 ? 21.0 :
               contrast(m->ink, m->hover_fill.kind != G_SOLID ?
                        fill_mean(&m->hover_fill) : m->hover));
}

/* An application that runs in the windows of another, such as a web
   application installed from a browser: the window's class is the browser's,
   its name the one a desktop file of its own gives in StartupWMClass */
typedef struct {
    gboolean known;      /* there is such a file; else only since matters */
    gint64   since;
    gchar   *name, *command, *icon;
} Guest;

typedef struct {
    ObShelfPin *pin;     /* the pinned application, or NULL */
    RrImage    *pin_icon;
    ObClient   *client;  /* its window; NULL for a pin that is not running */
    gint        x;       /* in window coordinates */
    gint64      alert;   /* since when it wants attention, or 0 */
    gint64      start, rest;   /* it starts since when, and until when */
} Tile;

/* A pin that was clicked and has no window yet */
typedef struct {
    ObShelfPin *pin;
    GPid        pid;     /* of its command, or 0 once that ended well */
    gint64      since, until;
} Start;

/* Something to look at: a window that asks for attention, or an application
   that sent a notification (then client is NULL) */
typedef struct {
    ObClient *client;
    gchar    *app, *entry;   /* as app_key() makes them */
    gint64    since;
} Alert;

/* What a command prints, kept and refreshed on a timer. */
typedef struct {
    const gchar *command;
    guint        interval;
    gchar       *out;        /* everything it printed, or NULL */
    guint        timer;
    gboolean     running;
} Feed;

typedef struct {
    gchar *day, *temp, *glyph;
} Day;

static struct {
    ObWindowId           win;
    Feed             media, weather, net, vol;
    gboolean         has_media, has_weather;
    gchar           *art_file;   /* the picture the media island shows */
    RrImage         *art;
    gint             media_x, media_w, weather_x, weather_w;
    gint             kitty_x, kitty_w;   /* Kitty's island, 0 wide when off */
    gint             text_w;     /* the title's room in the media island */
    gboolean         argb;       /* a compositor is running */
    gboolean         shown;
    gint             wx, wy, ww, wh;
    gint             dock_x, dock_w, status_x, status_w, island_y;
    gint             marked_x, marked_w;
    gint             clock_w;
    gint             tray_n;     /* how many status icons are shown */
    gchar           *lan;        /* the wired interface in use, or NULL */
    guint64          lan_rx, lan_tx;      /* its counters at lan_at */
    gint64           lan_at;
    gchar           *lan_down, *lan_up;   /* the rates, as shown */
    gboolean         show_net;   /* the wifi glyph has something to tell */
    GArray          *tiles;      /* Tile, the dock's app tiles */
    GHashTable      *pin_icons;  /* ObShelfPin* -> RrImage* (or NULL) */
    gint             hover;      /* -1 nothing, 0 the apps tile, n the nth app */
    gchar           *sig;
    gint             press, press_x;  /* a tile held down with button 1 */
    gboolean         dragging;
    gint             batt_pct;   /* -1 when there is no battery */
    gboolean         batt_charging;
    guint            pins_rev;   /* bumped when the pins change */
    guint            tick_id;
    guint            snap_id;
    cairo_surface_t *bg;         /* what the wallpaper looks like under us */
    GHashTable      *guests;     /* Guest, by the name of the window */
    GSList          *alerts;     /* Alert */
    GSList          *starts;     /* Start */
    cairo_surface_t *base;       /* what paint() drew, but for the tiles that
                                    want attention: those move */
    guint            anim_id;
    GHashTable      *icons;      /* what icon_scaled() drew */
    ObWindowId       backs[ISLANDS];   /* behind each island, when it lets see */
    cairo_surface_t *islands;    /* what islands() drew, and for which sizes */
    gint             islands_x[ISLANDS], islands_w[ISLANDS];
    const Material  *m;
    gboolean         ready;
} S;

/* ---- drawing helpers ---------------------------------------------------- */

static void rrect(cairo_t *cr, gdouble x, gdouble y, gdouble w, gdouble h,
                  gdouble r)
{
    cairo_new_sub_path(cr);
    cairo_arc(cr, x + w - r, y + r,     r, -G_PI / 2, 0);
    cairo_arc(cr, x + w - r, y + h - r, r, 0,          G_PI / 2);
    cairo_arc(cr, x + r,     y + h - r, r, G_PI / 2,   G_PI);
    cairo_arc(cr, x + r,     y + r,     r, G_PI,       3 * G_PI / 2);
    cairo_close_path(cr);
}

static void set_rgb(cairo_t *cr, Rgb c, gdouble a)
{
    cairo_set_source_rgba(cr, c.r, c.g, c.b, a);
}

/* A box blur in three passes closely follows a gaussian of this sigma. */
static void box_blur(guint8 *a, gint w, gint h, gint r)
{
    guint8 *tmp = g_malloc(MAX(w, h));
    gint pass, x, y;
    if (r < 1) { g_free(tmp); return; }
    for (pass = 0; pass < 3; ++pass) {
        for (y = 0; y < h; ++y) {
            guint8 *row = a + y * w;
            gint sum = 0, n = 2 * r + 1;
            for (x = -r; x <= r; ++x) sum += (x >= 0 && x < w ? row[x] : 0);
            for (x = 0; x < w; ++x) {
                tmp[x] = sum / n;
                sum += (x + r + 1 < w ? row[x + r + 1] : 0)
                     - (x - r >= 0 ? row[x - r] : 0);
            }
            memcpy(row, tmp, w);
        }
        for (x = 0; x < w; ++x) {
            gint sum = 0, n = 2 * r + 1;
            for (y = -r; y <= r; ++y)
                sum += (y >= 0 && y < h ? a[y * w + x] : 0);
            for (y = 0; y < h; ++y) {
                tmp[y] = sum / n;
                sum += (y + r + 1 < h ? a[(y + r + 1) * w + x] : 0)
                     - (y - r >= 0 ? a[(y - r) * w + x] : 0);
            }
            for (y = 0; y < h; ++y) a[y * w + x] = tmp[y];
        }
    }
    g_free(tmp);
}

/* css: box-shadow: 0 <dy>px <blur>px <spread>px colour, blur radius = 2 sigma */
static void shadow(cairo_t *cr, gdouble x, gdouble y, gdouble w, gdouble h,
                   gdouble r, gdouble dy, gdouble blur, gdouble spread,
                   Rgb col, gdouble alpha, gint ww, gint wh)
{
    cairo_surface_t *mask = cairo_image_surface_create(CAIRO_FORMAT_A8, ww, wh);
    cairo_t *mc = cairo_create(mask);
    gint stride = cairo_image_surface_get_stride(mask);
    guint8 *data, *packed;
    gint yy;

    cairo_set_source_rgba(mc, 0, 0, 0, 1);
    rrect(mc, x - spread, y + dy - spread, w + 2 * spread, h + 2 * spread,
          MAX(0, r + spread));
    cairo_fill(mc);
    cairo_destroy(mc);
    cairo_surface_flush(mask);
    data = cairo_image_surface_get_data(mask);
    packed = g_malloc(ww * wh);
    for (yy = 0; yy < wh; ++yy) memcpy(packed + yy * ww, data + yy * stride, ww);
    box_blur(packed, ww, wh, MAX(1, (gint)(blur / 2.0 * 0.6 + 0.5)));
    for (yy = 0; yy < wh; ++yy) memcpy(data + yy * stride, packed + yy * ww, ww);
    g_free(packed);
    cairo_surface_mark_dirty(mask);

    set_rgb(cr, col, alpha);
    cairo_mask_surface(cr, mask, 0, 0);
    cairo_surface_destroy(mask);
}

static PangoLayout *text(cairo_t *cr, const gchar *str, gdouble px,
                         PangoWeight weight)
{
    PangoLayout *l = pango_cairo_create_layout(cr);
    PangoFontDescription *fd =
        pango_font_description_from_string(config_shelf_font &&
                                           *config_shelf_font ?
                                           config_shelf_font : "Sans");
    pango_font_description_set_absolute_size(fd, px * PANGO_SCALE);
    pango_font_description_set_weight(fd, weight);
    pango_layout_set_font_description(l, fd);
    pango_layout_set_text(l, str, -1);
    pango_font_description_free(fd);
    return l;
}

/* How far below the top of its digits the middle of a line is, which is what
   the functions that draw text take, and how tall the digits are */
static gdouble digits_offset(cairo_t *cr, gdouble px, PangoWeight weight,
                             gdouble *height)
{
    PangoLayout *l = text(cr, "0", px, weight);
    PangoRectangle ink, logical;

    pango_layout_get_pixel_extents(l, &ink, &logical);
    g_object_unref(l);
    *height = ink.height;
    return logical.height / 2.0 - ink.y;
}

/* The two lines an island at y holds, the large one over the small one, as the
   clock and the date: the middle of each (what the functions that draw text
   take) and of the large one's digits. They are centred by the digits' own
   height, since where they sit in a line depends on the font. */
typedef struct { gdouble large, small, digits; } Lines;

static Lines island_lines(cairo_t *cr, gdouble y)
{
    Lines r;
    gdouble ch, co = digits_offset(cr, CLOCK_PX, PANGO_WEIGHT_SEMIBOLD, &ch);
    gdouble dh, d0 = digits_offset(cr, DATE_PX, PANGO_WEIGHT_MEDIUM, &dh);
    gdouble top = y + floor((ISLAND_H - (ch + CLOCK_GAP + dh)) / 2.0 + 0.5);

    r.large = top + co;
    r.small = top + ch + CLOCK_GAP + d0;
    r.digits = top + ch / 2.0;
    return r;
}

static void centred_text(cairo_t *cr, const gchar *str, gdouble px,
                         PangoWeight weight, gdouble cx, gdouble cy,
                         Rgb col, gdouble alpha)
{
    PangoLayout *l = text(cr, str, px, weight);
    PangoRectangle ink, logical;
    pango_layout_get_pixel_extents(l, &ink, &logical);
    set_rgb(cr, col, alpha);
    cairo_move_to(cr, cx - logical.width / 2.0, cy - logical.height / 2.0);
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
}

/* Text whose digits all take the same room, so a clock doesn't shake when
   they change. Returns its width; draws it centred on cy, in the current
   colour, when asked to. */
static gdouble steady_text(cairo_t *cr, const gchar *str, gdouble px,
                           PangoWeight weight, gdouble x, gdouble cy,
                           gboolean draw)
{
    gdouble x0 = x, cell = 0;
    const gchar *c;
    PangoLayout *l = text(cr, "", px, weight);
    PangoRectangle r;

    for (c = "0123456789"; *c; ++c) {
        pango_layout_set_text(l, c, 1);
        pango_layout_get_extents(l, NULL, &r);
        cell = MAX(cell, (gdouble)r.width / PANGO_SCALE);
    }
    cell = ceil(cell);
    for (c = str; *c; ) {
        /* what is between digits goes together */
        gint n = 1;
        gdouble w;
        if (!g_ascii_isdigit(*c))
            while (c[n] && !g_ascii_isdigit(c[n])) ++n;
        pango_layout_set_text(l, c, n);
        pango_layout_get_extents(l, NULL, &r);
        w = (gdouble)r.width / PANGO_SCALE;
        if (draw) {
            gdouble off = g_ascii_isdigit(*c) ? (cell - w) / 2.0 : 0;
            cairo_move_to(cr, x + off,
                          cy - (gdouble)r.height / PANGO_SCALE / 2.0);
            pango_cairo_show_layout(cr, l);
        }
        x += g_ascii_isdigit(*c) ? cell : w;
        c += n;
    }
    g_object_unref(l);
    return x - x0;
}

/* Lucide-style glyphs, 24 unit grid drawn with a 2 unit round stroke. */
static void glyph_begin(cairo_t *cr, gdouble x, gdouble y, Rgb ink)
{
    cairo_new_path(cr);   /* text leaves a current point behind */
    cairo_save(cr);
    cairo_translate(cr, x, y);
    cairo_scale(cr, GLYPH / 24.0, GLYPH / 24.0);
    cairo_set_line_width(cr, 2);
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
    set_rgb(cr, ink, 1);
}

static void glyph_wifi(cairo_t *cr, gdouble x, gdouble y, Rgb ink)
{
    glyph_begin(cr, x, y, ink);
    cairo_arc(cr, 12, 20, 0.01, 0, 2 * G_PI);
    cairo_stroke(cr);
    cairo_new_path(cr); cairo_arc(cr, 12, 19, 8.5, G_PI * 1.2, G_PI * 1.8);
    cairo_stroke(cr);
    cairo_new_path(cr); cairo_arc(cr, 12, 18.5, 4.8, G_PI * 1.2, G_PI * 1.8);
    cairo_stroke(cr);
    cairo_new_path(cr); cairo_arc(cr, 12, 18.5, 13, G_PI * 1.2, G_PI * 1.8);
    cairo_stroke(cr);
    cairo_restore(cr);
}

static void glyph_lan(cairo_t *cr, gdouble x, gdouble y, Rgb ink)
{
    glyph_begin(cr, x, y, ink);
    cairo_rectangle(cr, 9, 2, 6, 6);
    cairo_rectangle(cr, 2, 16, 6, 6);
    cairo_rectangle(cr, 16, 16, 6, 6);
    cairo_move_to(cr, 5, 16); cairo_line_to(cr, 5, 12);
    cairo_line_to(cr, 19, 12); cairo_line_to(cr, 19, 16);
    cairo_move_to(cr, 12, 12); cairo_line_to(cr, 12, 8);
    cairo_stroke(cr);
    cairo_restore(cr);
}

/* A small arrow centred on x, y: not every font has one */
static void glyph_arrow(cairo_t *cr, gdouble x, gdouble y, gboolean up,
                        Rgb ink, gdouble alpha)
{
    gdouble d = up ? -1 : 1;

    cairo_new_path(cr);
    cairo_save(cr);
    cairo_set_line_width(cr, 1.2);
    cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
    set_rgb(cr, ink, alpha);
    cairo_move_to(cr, x, y - 3.5 * d); cairo_line_to(cr, x, y + 3.5 * d);
    cairo_move_to(cr, x - 2.5, y + d); cairo_line_to(cr, x, y + 3.5 * d);
    cairo_line_to(cr, x + 2.5, y + d);
    cairo_stroke(cr);
    cairo_restore(cr);
}

static void glyph_volume(cairo_t *cr, gdouble x, gdouble y, Rgb ink)
{
    glyph_begin(cr, x, y, ink);
    cairo_move_to(cr, 11, 4.7); cairo_line_to(cr, 6.5, 9); cairo_line_to(cr, 3, 9);
    cairo_line_to(cr, 3, 15); cairo_line_to(cr, 6.5, 15); cairo_line_to(cr, 11, 19.3);
    cairo_close_path(cr); cairo_stroke(cr);
    cairo_new_path(cr); cairo_arc(cr, 11, 12, 6, -G_PI / 4, G_PI / 4);
    cairo_stroke(cr);
    cairo_new_path(cr); cairo_arc(cr, 11, 12, 10.5, -G_PI / 4, G_PI / 4);
    cairo_stroke(cr);
    cairo_restore(cr);
}

static void glyph_battery(cairo_t *cr, gdouble x, gdouble y, Rgb ink,
                          gint pct, gboolean charging)
{
    glyph_begin(cr, x, y, ink);
    rrect(cr, 2, 6.5, 17, 11, 2.5);
    cairo_stroke(cr);
    cairo_move_to(cr, 22, 10.5); cairo_line_to(cr, 22, 13.5);
    cairo_stroke(cr);
    if (charging) {
        cairo_move_to(cr, 11.5, 8); cairo_line_to(cr, 8.5, 12.5);
        cairo_line_to(cr, 12.5, 12.5); cairo_line_to(cr, 9.5, 17);
        cairo_stroke(cr);
    } else {
        rrect(cr, 4.5, 9, MAX(1.5, 12 * CLAMP(pct, 0, 100) / 100.0), 6, 1);
        cairo_fill(cr);
    }
    cairo_restore(cr);
}

static void glyph_power(cairo_t *cr, gdouble x, gdouble y, Rgb ink)
{
    glyph_begin(cr, x, y, ink);
    cairo_move_to(cr, 12, 2); cairo_line_to(cr, 12, 12); cairo_stroke(cr);
    cairo_new_path(cr);
    cairo_arc(cr, 12, 13, 9, -G_PI * 0.30, G_PI * 1.30 - 2 * G_PI + 2 * G_PI);
    cairo_stroke(cr);
    cairo_restore(cr);
}

static void glyph_apps(cairo_t *cr, gdouble cx, gdouble cy, Rgb ink)
{
    gint i;
    for (i = 0; i < 4; ++i) {
        cairo_arc(cr, cx + (i % 2 ? 5 : -5), cy + (i / 2 ? 5 : -5), 2.6, 0,
                  2 * G_PI);
        set_rgb(cr, ink, 1);
        cairo_fill(cr);
    }
}

/* The picture of an icon that suits a size */
static RrImagePic *icon_pic(RrImage *image, gint size)
{
    RrImagePic *best = NULL;
    RrImageSet *set;
    gint i;

    if (!image || !(set = image->set)) return NULL;
    for (i = 0; i < set->n_original; ++i) {
        RrImagePic *p = set->original[i];
        if (!best ||
            (best->width < size && p->width > best->width) ||
            (p->width >= size && p->width < best->width))
            best = p;
    }
    return best && best->width > 0 && best->height > 0 ? best : NULL;
}

/* The same as a premultiplied cairo surface */
static cairo_surface_t *icon_surface(RrImage *image, gint size)
{
    RrImagePic *best = icon_pic(image, size);
    cairo_surface_t *s;
    guint32 *dst;
    gint i, n;

    if (!best) return NULL;
    s = cairo_image_surface_create(CAIRO_FORMAT_ARGB32,
                                   best->width, best->height);
    dst = (guint32*)cairo_image_surface_get_data(s);
    n = best->width * best->height;
    cairo_surface_flush(s);
    for (i = 0; i < n; ++i) {
        guint32 p = best->data[i];
        guint a = p >> 24, r = (p >> 16) & 0xff, g = (p >> 8) & 0xff,
              b = p & 0xff;
        dst[i] = (a << 24) | ((r * a / 255) << 16) | ((g * a / 255) << 8) |
                 (b * a / 255);
    }
    cairo_surface_mark_dirty(s);
    return s;
}

/* An icon drawn at a size, centred in a square of it or stretched over it.
   Kept, since every repaint wants the same ones and shrinking a large picture
   is slow; by what the picture is, as applications change theirs. The surface
   stays ours. */
#define ICONS_KEPT 128

static cairo_surface_t *icon_scaled(RrImage *image, gint size, gint from,
                                    gboolean stretch)
{
    RrImagePic *pic = icon_pic(image, from);
    cairo_surface_t *src, *s;
    cairo_t *cr;
    gdouble kx, ky;
    guint64 hash = G_GUINT64_CONSTANT(14695981039346656037);
    gsize i, n;
    gchar *key;

    if (!pic) return NULL;
    /* pic->sum is the same for the frames of an icon that turns */
    n = (gsize)pic->width * pic->height;
    for (i = 0; i < n; ++i)
        hash = (hash ^ pic->data[i]) * G_GUINT64_CONSTANT(1099511628211);
    key = g_strdup_printf("%" G_GINT64_MODIFIER "x:%dx%d:%d:%d", hash,
                          pic->width, pic->height, size, stretch);
    if (!S.icons)
        S.icons = g_hash_table_new_full(g_str_hash, g_str_equal, g_free,
                                        (GDestroyNotify)cairo_surface_destroy);
    if ((s = g_hash_table_lookup(S.icons, key))) {
        g_free(key);
        return s;
    }
    if (g_hash_table_size(S.icons) >= ICONS_KEPT)
        g_hash_table_remove_all(S.icons);

    src = icon_surface(image, from);
    kx = (gdouble)size / pic->width;
    ky = (gdouble)size / pic->height;
    if (!stretch) kx = ky = MIN(kx, ky);
    s = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, size, size);
    cr = cairo_create(s);
    cairo_translate(cr, (size - pic->width * kx) / 2.0,
                    (size - pic->height * ky) / 2.0);
    cairo_scale(cr, kx, ky);
    cairo_set_source_surface(cr, src, 0, 0);
    cairo_pattern_set_filter(cairo_get_source(cr), CAIRO_FILTER_BEST);
    cairo_paint(cr);
    cairo_destroy(cr);
    cairo_surface_destroy(src);
    g_hash_table_insert(S.icons, key, s);
    return s;
}

static void guest_free(Guest *g)
{
    g_free(g->name);
    g_free(g->command);
    g_free(g->icon);
    g_slice_free(Guest, g);
}

/* A desktop file's command without its field codes (%u...): nothing is opened
   with it */
static gchar *plain_command(const gchar *exec)
{
    GString *s = g_string_new(NULL);

    for (; exec && *exec; ++exec) {
        if (*exec != '%') g_string_append_c(s, *exec);
        else if (!*++exec) break;
        else if (*exec == '%') g_string_append_c(s, '%');
    }
    return g_strstrip(g_string_free(s, FALSE));
}

/* Whose window it is when it isn't its class's, or NULL */
static const Guest *guest_of(const ObClient *c)
{
    const gint64 now = g_get_monotonic_time();
    GKeyFile *kf;
    Guest *g;
    gchar *file, *wm;

    if (!c->name || !*c->name || !c->class || strchr(c->name, '/') ||
        !g_ascii_strcasecmp(c->name, c->class))
        return NULL;
    if (!S.guests)
        S.guests = g_hash_table_new_full(g_str_hash, g_str_equal, g_free,
                                         (GDestroyNotify)guest_free);
    g = g_hash_table_lookup(S.guests, c->name);
    if (g && (g->known || now - g->since < GUEST_US))
        return g->known ? g : NULL;

    g = g_slice_new0(Guest);
    g->since = now;
    kf = g_key_file_new();
    file = g_strdup_printf("applications/%s.desktop", c->name);
    if (g_key_file_load_from_data_dirs(kf, file, NULL, G_KEY_FILE_NONE, NULL))
    {
        wm = g_key_file_get_string(kf, "Desktop Entry", "StartupWMClass",
                                   NULL);
        if (!g_strcmp0(wm, c->name)) {
            gchar *exec = g_key_file_get_string(kf, "Desktop Entry", "Exec",
                                                NULL);
            g->known = TRUE;
            g->name = g_key_file_get_locale_string(kf, "Desktop Entry", "Name",
                                                   NULL, NULL);
            g->icon = g_key_file_get_string(kf, "Desktop Entry", "Icon", NULL);
            g->command = plain_command(exec);
            g_free(exec);
        }
        g_free(wm);
    }
    g_free(file);
    g_key_file_free(kf);
    g_hash_table_replace(S.guests, g_strdup(c->name), g);
    return g->known ? g : NULL;
}

/* The label's first letter, for a tile without a picture */
static const gchar *tile_label(const Tile *t)
{
    ObClient *c = t->client;
    if (t->pin && t->pin->name && *t->pin->name) return t->pin->name;
    if (c) {
        const Guest *g = guest_of(c);
        if (g && g->name && *g->name) return g->name;
        return c->class && *c->class ? c->class : c->name;
    }
    return t->pin ? t->pin->command : NULL;
}

static void draw_tile(cairo_t *cr, const Tile *t, gdouble x, gdouble y,
                      const Material *m)
{
    ObClient *c = t->client;
    gboolean iconic = c && c->iconic;
    cairo_surface_t *ic = icon_scaled(t->pin_icon ? t->pin_icon :
                                      c ? c->icon_set : NULL, TILE, TILE,
                                      TRUE);

    cairo_save(cr);
    rrect(cr, x, y, TILE, TILE, TILE_RADIUS);
    cairo_clip(cr);
    if (ic) {
        cairo_set_source_surface(cr, ic, x, y);
        cairo_paint_with_alpha(cr, iconic ? 0.5 : 1.0);
    } else {
        gchar init[8] = "?";
        const gchar *name = tile_label(t);
        if (name && *name)
            g_unichar_to_utf8(g_unichar_toupper(g_utf8_get_char(name)), init),
            init[g_utf8_next_char(name) - name] = 0;
        cairo_set_source_rgba(cr, m->ink.r, m->ink.g, m->ink.b, 0.14);
        cairo_paint(cr);
        cairo_restore(cr);
        cairo_save(cr);
        centred_text(cr, init, 20, PANGO_WEIGHT_SEMIBOLD, x + TILE / 2.0,
                     y + TILE / 2.0, m->ink, iconic ? 0.5 : 1);
    }
    cairo_restore(cr);
}

/* A status icon, centred in its column; its first letter when the
   application gave no picture we can read */
static void draw_tray_item(cairo_t *cr, const ObTrayItem *it, gdouble x,
                           gdouble y, gboolean hover, const Material *m)
{
    gboolean symbolic;
    cairo_surface_t *ic = icon_scaled(tray_item_icon(it, &symbolic), TRAY_ICON,
                                      2 * TRAY_ICON, FALSE);
    gdouble ox = x + (TRAY_W - TRAY_ICON) / 2.0, oy = y - TRAY_ICON / 2.0;

    if (hover) {
        rrect(cr, x, y - TRAY_W / 2.0, TRAY_W, TRAY_W, 8);
        set_rgb(cr, m->ink, 0.12);
        cairo_fill(cr);
    }
    cairo_save(cr);
    if (ic) {
        if (symbolic) {
            set_rgb(cr, m->ink, 1);
            cairo_mask_surface(cr, ic, ox, oy);
        } else {
            cairo_set_source_surface(cr, ic, ox, oy);
            cairo_paint(cr);
        }
    } else {
        gchar init[8] = "";
        init[g_unichar_to_utf8(g_unichar_toupper(
                                   g_utf8_get_char(tray_item_title(it))),
                               init)] = 0;
        rrect(cr, ox, oy, TRAY_ICON, TRAY_ICON, 5);
        set_rgb(cr, m->ink, 0.14);
        cairo_fill(cr);
        centred_text(cr, init, 12, PANGO_WEIGHT_SEMIBOLD, x + TRAY_W / 2.0, y,
                     m->ink, 1);
    }
    cairo_restore(cr);
}

/* ---- layout --------------------------------------------------------------- */

static gboolean listed(ObClient *c)
{
    return !c->skip_taskbar &&
           (c->desktop == DESKTOP_ALL || c->desktop == screen_desktop);
}

static gboolean covered_by_fullscreen(void)
{
    return focus_client && focus_client->fullscreen &&
           (focus_client->desktop == DESKTOP_ALL ||
            focus_client->desktop == screen_desktop);
}

/* The pin's window class: named in rc.xml, else the command's first word */
/* The class of a pin's windows: what it says, or its command's first word */
static gchar *pin_class(const ObShelfPin *p)
{
    gchar *first, *word;

    if (p->wmclass && *p->wmclass) return g_strdup(p->wmclass);
    first = g_strndup(p->command, strcspn(p->command, " \t"));
    word = g_path_get_basename(first);
    g_free(first);
    return word;
}

static gboolean pin_matches(const ObShelfPin *p, const ObClient *c)
{
    gchar *want;
    gboolean ok;

    if (c->mark) return FALSE;
    want = pin_class(p);
    ok = (c->class && !g_ascii_strcasecmp(c->class, want) && !guest_of(c)) ||
         (c->name && !g_ascii_strcasecmp(c->name, want));
    g_free(want);
    return ok;
}

static gboolean pinned(const ObClient *c)
{
    GSList *it;
    for (it = config_shelf_pins; it; it = g_slist_next(it))
        if (pin_matches(it->data, c)) return TRUE;
    return FALSE;
}

/* ---- the media and weather islands --------------------------------------- */

/* The nth line a feed printed, stripped ("" when it has none) */
static gchar *feed_line(const Feed *f, gint n)
{
    gchar **v;
    gchar *r;
    if (!f->out) return g_strdup("");
    v = g_strsplit(f->out, "\n", 0);
    r = g_strdup(g_strv_length(v) > (guint)n ? v[n] : "");
    g_strfreev(v);
    return g_strstrip(r);
}

static gboolean media_shown(void)
{
    gchar *st;
    gboolean ok;
    if (!S.has_media) return FALSE;
    st = feed_line(&S.media, 0);
    ok = !g_ascii_strcasecmp(st, "playing") || !g_ascii_strcasecmp(st, "paused");
    g_free(st);
    return ok;
}

static gboolean media_playing(void)
{
    gchar *st = feed_line(&S.media, 0);
    gboolean ok = !g_ascii_strcasecmp(st, "playing");
    g_free(st);
    return ok;
}

static gboolean weather_shown(void)
{
    gchar *t;
    gboolean ok;
    if (!S.has_weather) return FALSE;
    t = feed_line(&S.weather, 0);
    ok = !!*t;
    g_free(t);
    return ok;
}

/* The forecast days ("day|temperature|glyph" lines): up to three */
static gint weather_days(Day days[3])
{
    gint i, n = 0;
    for (i = 2; i < 5; ++i) {
        gchar *l = feed_line(&S.weather, i);
        gchar **v = g_strsplit(l, "|", 3);
        if (g_strv_length(v) == 3) {
            days[n].day = g_strdup(v[0]);
            days[n].temp = g_strdup(v[1]);
            days[n].glyph = g_strdup(v[2]);
            ++n;
        }
        g_strfreev(v);
        g_free(l);
    }
    return n;
}

static void days_free(Day days[3], gint n)
{
    while (n--) {
        g_free(days[n].day);
        g_free(days[n].temp);
        g_free(days[n].glyph);
    }
}

static gint text_width(cairo_t *cr, const gchar *str, gdouble px,
                       PangoWeight weight)
{
    PangoLayout *l = text(cr, str, px, weight);
    PangoRectangle ink, logical;
    pango_layout_get_pixel_extents(l, &ink, &logical);
    g_object_unref(l);
    return logical.width;
}

/* Sizes of the two islands, from what their commands printed */
static void layout_islands(void)
{
    cairo_surface_t *sc = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, 1, 1);
    cairo_t *cr = cairo_create(sc);

    S.media_w = S.weather_w = S.kitty_w = 0;
    if (media_shown()) {
        gchar *title = feed_line(&S.media, 1), *artist = feed_line(&S.media, 2);
        gint tw = MAX(text_width(cr, title, 15, PANGO_WEIGHT_SEMIBOLD),
                      text_width(cr, artist, 13, PANGO_WEIGHT_NORMAL));
        S.text_w = CLAMP(tw, 60, 150);
        S.media_w = PAD + ART + 12 + S.text_w + 16 +
                    3 * BTN + 2 * BTN_GAP + PAD;
        g_free(title);
        g_free(artist);
    }
    if (weather_shown()) {
        gchar *temp = feed_line(&S.weather, 0), *sky = feed_line(&S.weather, 1);
        Day days[3];
        gint lw = MAX(text_width(cr, temp, CLOCK_PX, PANGO_WEIGHT_SEMIBOLD),
                      text_width(cr, sky, DATE_PX, PANGO_WEIGHT_MEDIUM));
        gint n = weather_days(days);
        lw = MIN(lw, 130);
        S.weather_w = 2 * WPAD + lw +
                      (n ? DIVIDER_W + n * DAY_W + (n - 1) * 4 : 0);
        days_free(days, n);
        g_free(temp);
        g_free(sky);
    }
    if (config_shelf_kitty) {
        /* her sprite has one size for every face, so the island never jumps */
        S.kitty_w = 2 * WPAD + KITTY_COLS * KITTY_PX;
    }
    cairo_destroy(cr);
    cairo_surface_destroy(sc);
}

/* The first battery the kernel lists, or -1 */
static void battery_poll(void)
{
    GDir *dir;
    const gchar *name, *root;

    S.batt_pct = -1;
    S.batt_charging = FALSE;
    if (!config_shelf_battery) return;
    root = config_shelf_battery_dir && *config_shelf_battery_dir ?
           config_shelf_battery_dir : "/sys/class/power_supply";
    dir = g_dir_open(root, 0, NULL);
    while (dir && (name = g_dir_read_name(dir))) {
        gchar *base = g_build_filename(root, name, NULL);
        gchar *f, *type = NULL, *cap = NULL, *st = NULL;

        f = g_build_filename(base, "type", NULL);
        g_file_get_contents(f, &type, NULL, NULL);
        g_free(f);
        f = g_build_filename(base, "capacity", NULL);
        g_file_get_contents(f, &cap, NULL, NULL);
        g_free(f);
        f = g_build_filename(base, "status", NULL);
        g_file_get_contents(f, &st, NULL, NULL);
        g_free(f);
        if (type && cap && g_ascii_isdigit(*cap) &&
            g_str_has_prefix(type, "Battery")) {
            S.batt_pct = CLAMP((gint)g_ascii_strtoll(cap, NULL, 10), 0, 100);
            S.batt_charging = st && g_str_has_prefix(st, "Charging");
        }
        g_free(base); g_free(type); g_free(cap); g_free(st);
        if (S.batt_pct >= 0) break;
    }
    if (dir) g_dir_close(dir);
}

static const gchar *lan_root(void)
{
    return config_shelf_lan_dir && *config_shelf_lan_dir ?
           config_shelf_lan_dir : "/sys/class/net";
}

/* What the kernel says in one of an interface's files, or NULL */
static gchar *lan_read(const gchar *name, const gchar *file)
{
    gchar *p = g_build_filename(lan_root(), name, file, NULL), *s = NULL;

    g_file_get_contents(p, &s, NULL, NULL);
    g_free(p);
    return s ? g_strstrip(s) : NULL;
}

static guint64 lan_count(const gchar *name, const gchar *file)
{
    gchar *s = lan_read(name, file);
    guint64 n = s ? g_ascii_strtoull(s, NULL, 10) : 0;

    g_free(s);
    return n;
}

static gboolean lan_has(const gchar *name, const gchar *file)
{
    gchar *p = g_build_filename(lan_root(), name, file, NULL);
    gboolean r = g_file_test(p, G_FILE_TEST_EXISTS);

    g_free(p);
    return r;
}

/* A network card (not a bridge, a tunnel or the loopback), wired, with its
   cable connected */
static gboolean lan_connected(const gchar *name)
{
    gchar *type = lan_read(name, "type"), *st = lan_read(name, "operstate");
    gboolean r = type && st && !strcmp(type, "1") && !strcmp(st, "up") &&
        lan_has(name, "device") && !lan_has(name, "wireless");

    g_free(type); g_free(st);
    return r;
}

static gchar *lan_rate(gdouble bytes)
{
    if (bytes >= 999.5e6) return g_strdup_printf("%.1f GB/s", bytes / 1e9);
    if (bytes >= 99.95e6) return g_strdup_printf("%.0f MB/s", bytes / 1e6);
    if (bytes >= 999.5e3) return g_strdup_printf("%.1f MB/s", bytes / 1e6);
    return g_strdup_printf("%.0f kB/s", bytes / 1e3);
}

/* The wired interface and how fast it goes. tick() asks often; the kernel is
   only read every LAN_SECS. */
static void lan_poll(void)
{
    gint64 now = g_get_monotonic_time();
    gdouble secs = (now - S.lan_at) / (gdouble)G_USEC_PER_SEC;
    const gchar *name;
    gchar *found = NULL;
    guint64 rx, tx;
    GDir *dir;

    if (!config_shelf_lan || (S.lan_at && secs < LAN_SECS)) return;

    /* stay with the one shown while it is connected */
    if (S.lan && lan_connected(S.lan))
        found = g_strdup(S.lan);
    else if ((dir = g_dir_open(lan_root(), 0, NULL))) {
        while (!found && (name = g_dir_read_name(dir)))
            if (lan_connected(name)) found = g_strdup(name);
        g_dir_close(dir);
    }

    rx = found ? lan_count(found, "statistics/rx_bytes") : 0;
    tx = found ? lan_count(found, "statistics/tx_bytes") : 0;
    g_free(S.lan_down); g_free(S.lan_up);
    S.lan_down = S.lan_up = NULL;
    if (found) {
        /* the counters start again when the card does */
        gboolean same = S.lan && !strcmp(S.lan, found) &&
            rx >= S.lan_rx && tx >= S.lan_tx;
        S.lan_down = lan_rate(same ? (rx - S.lan_rx) / secs : 0);
        S.lan_up = lan_rate(same ? (tx - S.lan_tx) / secs : 0);
    }
    g_free(S.lan);
    S.lan = found;
    S.lan_rx = rx;
    S.lan_tx = tx;
    S.lan_at = now;
}

/* What a strftime format says now; the usual when there is none */
static void time_text(gchar *buf, gsize n, const gchar *format,
                      const gchar *usual, const struct tm *tm)
{
    if (!format || !*format || !strftime(buf, n, format, tm) ||
        !g_utf8_validate(buf, -1, NULL))
        strftime(buf, n, usual, tm);
}

static void clock_text(gchar *buf, gsize n, const struct tm *tm)
{
    time_text(buf, n, config_shelf_clock, "%H:%M", tm);
}

static void date_text(gchar *buf, gsize n, const struct tm *tm)
{
    time_text(buf, n, config_shelf_date, "%a %-d %b", tm);
}

static gint clock_width(void)
{
    cairo_surface_t *s = cairo_image_surface_create(CAIRO_FORMAT_A8, 1, 1);
    cairo_t *cr = cairo_create(s);
    time_t now = time(NULL);
    gchar buf[64];
    struct tm tm;
    PangoLayout *l;
    gdouble w;
    gint dw;

    localtime_r(&now, &tm);
    clock_text(buf, sizeof buf, &tm);
    w = steady_text(cr, buf, CLOCK_PX, PANGO_WEIGHT_SEMIBOLD, 0, 0, FALSE);
    date_text(buf, sizeof buf, &tm);
    l = text(cr, buf, DATE_PX, PANGO_WEIGHT_MEDIUM);
    pango_layout_get_pixel_size(l, &dw, NULL);
    g_object_unref(l);
    cairo_destroy(cr);
    cairo_surface_destroy(s);
    /* some air at the sides of a text wider than the usual ones */
    return MAX(CLOCK_W, (gint)ceil(MAX(w, dw)) + 10);
}

static gint tray_w(void)
{
    return S.tray_n * TRAY_W;
}

static gint lan_w(void)
{
    return S.lan ? LAN_W : 0;
}

/* Whether the machine has a wireless card. Where the kernel doesn't tell
   (no sysfs), assume it does. */
static gboolean have_wifi(void)
{
    GDir *dir = g_dir_open("/sys/class/net", 0, NULL);
    const gchar *name;
    gboolean found = FALSE;

    if (!dir) return TRUE;
    while (!found && (name = g_dir_read_name(dir))) {
        gchar *p = g_build_filename("/sys/class/net", name, "wireless", NULL);
        found = g_file_test(p, G_FILE_TEST_IS_DIR);
        g_free(p);
    }
    g_dir_close(dir);
    return found;
}

/* A network list from rc.xml always shows; the default one needs a card */
static void net_poll(void)
{
    S.show_net = config_shelf_network && config_shelf_network->list &&
        (!config_shelf_network->fallback || have_wifi());
}

/* A column of the status island: the glyph, and under it a value when the
   config can tell one. Wider when there are values to show. */
static gint col_w(void)
{
    return config_shelf_battery ||
           S.show_net ||
           (config_shelf_volume && config_shelf_volume->level) ?
           34 : GLYPH + GLYPH_GAP;
}

static gint battery_w(void)
{
    return S.batt_pct >= 0 ? col_w() : 0;
}

/* The active network's signal, from the "in-use:signal:name" lines */
static gchar *net_text(void)
{
    gchar **lines, *res = NULL;
    gint i;

    if (!S.net.out) return NULL;
    lines = g_strsplit(S.net.out, "\n", -1);
    for (i = 0; lines[i] && !res; ++i) {
        gchar *c = lines[i], *e;
        if (*c != '*' || !(c = strchr(c, ':'))) continue;
        for (e = ++c; g_ascii_isdigit(*e); ++e);
        if (e > c && *e == ':') res = g_strdup_printf("%.*s%%", (gint)(e - c), c);
    }
    g_strfreev(lines);
    return res;
}

/* The volume as the command prints it: a number gets a percent sign */
static gchar *vol_text(void)
{
    gchar *t, *e;

    if (!S.vol.out || !*S.vol.out) return NULL;
    t = g_strdup(S.vol.out);
    t[strcspn(t, "\n \t")] = 0;
    for (e = t; g_ascii_isdigit(*e); ++e);
    if (e > t && !*e) {
        gchar *p = g_strdup_printf("%s%%", t);
        g_free(t);
        return p;
    }
    if (strlen(t) > 5) t[5] = 0;
    return t;
}

/* ---- what wants attention ------------------------------------------------- */

/* The letters and digits of a name, in lower case: "Google Chrome",
   "google-chrome" and "Google-chrome" are one application */
static gchar *app_key(const gchar *s)
{
    GString *k = g_string_new(NULL);

    for (; s && *s; ++s)
        if (g_ascii_isalnum(*s)) g_string_append_c(k, g_ascii_tolower(*s));
    return g_string_free(k, FALSE);
}

/* key and the name mean the same application; one may have a domain before it,
   as in org.telegram.desktop */
static gboolean key_is(const gchar *key, const gchar *name)
{
    gchar *other = app_key(name);
    const gsize a = strlen(key), b = strlen(other);
    gboolean r = a && b &&
        (!strcmp(key, other) ||
         (b >= 5 && a > b && g_str_has_suffix(key, other)) ||
         (a >= 5 && b > a && g_str_has_suffix(other, key)));

    g_free(other);
    return r;
}

static gboolean alert_names(const Alert *a, const gchar *name)
{
    return name && *name && (key_is(a->entry, name) || key_is(a->app, name));
}

static gboolean alert_of_client(const Alert *a, const ObClient *c)
{
    const Guest *g;

    if (a->client) return a->client == c;
    if ((g = guest_of(c)))
        return alert_names(a, c->name) || alert_names(a, g->name);
    return alert_names(a, c->class) || alert_names(a, c->name);
}

static gboolean alert_of_pin(const Alert *a, const ObShelfPin *p)
{
    gchar *class;
    gboolean r;

    if (a->client) return pin_matches(p, a->client);
    class = pin_class(p);
    r = alert_names(a, class) || alert_names(a, p->name);
    g_free(class);
    return r;
}

static gint64 client_alert(const ObClient *c)
{
    gint64 since = 0;
    GSList *it;

    for (it = S.alerts; it; it = g_slist_next(it))
        if (alert_of_client(it->data, c))
            since = MAX(since, ((Alert*)it->data)->since);
    return since;
}

static gint64 pin_alert(const ObShelfPin *p)
{
    gint64 since = 0;
    GSList *it;

    for (it = S.alerts; it; it = g_slist_next(it))
        if (alert_of_pin(it->data, p))
            since = MAX(since, ((Alert*)it->data)->since);
    return since;
}

static void alert_free(Alert *a)
{
    g_free(a->app);
    g_free(a->entry);
    g_slice_free(Alert, a);
}

/* The application of a notification is the one in use */
static gboolean note_in_use(const Alert *a)
{
    GSList *it;

    if (!focus_client) return FALSE;
    if (alert_of_client(a, focus_client)) return TRUE;
    for (it = config_shelf_pins; it; it = g_slist_next(it))
        if (pin_matches(it->data, focus_client) && alert_of_pin(a, it->data))
            return TRUE;
    return FALSE;
}

/* Forget what was seen to, and find the windows that ask for it now */
static void alerts_sync(void)
{
    GSList *it, *next;
    GList *l;

    for (it = S.alerts; it; it = next) {
        Alert *a = it->data;
        next = g_slist_next(it);
        if (a->client ? !g_list_find(client_list, a->client) ||
                        !a->client->demands_attention : note_in_use(a))
        {
            S.alerts = g_slist_delete_link(S.alerts, it);
            alert_free(a);
        }
    }
    if (!config_shelf_attention) return;
    for (l = client_list; l; l = g_list_next(l)) {
        ObClient *c = l->data;
        Alert *a;
        if (!c->demands_attention || c->skip_taskbar) continue;
        for (it = S.alerts; it; it = g_slist_next(it))
            if (((Alert*)it->data)->client == c) break;
        if (it) continue;
        a = g_slice_new0(Alert);
        a->client = c;
        a->since = g_get_monotonic_time();
        S.alerts = g_slist_prepend(S.alerts, a);
    }
}

/* The end of the hop it is in */
static void start_land(Start *s)
{
    const gint64 now = g_get_monotonic_time();
    s->until = MIN(s->until,
                   s->since + ((now - s->since) / HOP_US + 1) * HOP_US);
}

/* Those with a window by now hop no more */
static void starts_sync(void)
{
    const gint64 now = g_get_monotonic_time();
    GSList *it, *next;
    GList *l;

    for (it = S.starts; it; it = next) {
        Start *s = it->data;
        next = g_slist_next(it);
        if (now >= s->until) {
            S.starts = g_slist_delete_link(S.starts, it);
            g_slice_free(Start, s);
            continue;
        }
        for (l = client_list; l; l = g_list_next(l))
            if (pin_matches(s->pin, l->data)) { start_land(s); break; }
    }
}

static gint marked_label_w(void)
{
    return config_shelf_marked_label && *config_shelf_marked_label ?
        MARKED_W : 0;
}

static void layout(void)
{
    const Rect *mon = screen_physical_area_monitor(screen_monitor_primary(FALSE));
    GList *it;
    GSList *is;
    gint n = 0, dock_n, row_w, row_x, bottom, x;

    alerts_sync();
    starts_sync();
    if (S.tiles) g_array_set_size(S.tiles, 0);
    else S.tiles = g_array_new(FALSE, TRUE, sizeof(Tile));

    /* the pins, each with its most recently focused window if it has one */
    for (is = config_shelf_pins; is; is = g_slist_next(is)) {
        Tile t = { is->data, g_hash_table_lookup(S.pin_icons, is->data),
                   NULL, 0, pin_alert(is->data), 0, 0 };
        GSList *st;

        for (st = S.starts; st; st = g_slist_next(st)) {
            const Start *s = st->data;
            if (s->pin == t.pin) { t.start = s->since; t.rest = s->until; }
        }
        /* or the one that wants attention, wherever it is */
        for (it = t.alert ? client_list : NULL; it; it = g_list_next(it)) {
            ObClient *c = it->data;
            if (c->demands_attention && !c->skip_taskbar &&
                pin_matches(t.pin, c))
            {
                t.client = c;
                break;
            }
        }
        for (it = t.client ? NULL : focus_order; it; it = g_list_next(it))
            if (listed(it->data) && pin_matches(t.pin, it->data)) {
                t.client = it->data;
                break;
            }
        for (it = t.client || !t.alert ? NULL : client_list; it;
             it = g_list_next(it))
            if (!((ObClient*)it->data)->skip_taskbar &&
                pin_matches(t.pin, it->data))
            {
                t.client = it->data;
                break;
            }
        g_array_append_val(S.tiles, t);
        ++n;
    }
    /* then the windows no pin claims */
    for (it = client_list; it; it = g_list_next(it)) {
        Tile t = { NULL, NULL, it->data, 0, client_alert(it->data), 0, 0 };
        if ((listed(t.client) || (t.alert && !t.client->skip_taskbar)) &&
            !t.client->mark && !pinned(t.client))
        {
            g_array_append_val(S.tiles, t);
            ++n;
        }
    }

    S.dock_w = 2 * PAD + TILE;
    if (n) S.dock_w += DIVIDER_W + n * TILE + (n - 1) * TILE_GAP;

    /* the marked windows, from every desktop: after the dock's tiles */
    dock_n = n;
    for (it = client_list; it; it = g_list_next(it)) {
        Tile t = { NULL, NULL, it->data, 0, client_alert(it->data), 0, 0 };
        if (t.client->mark && !t.client->skip_taskbar) {
            g_array_append_val(S.tiles, t);
            ++n;
        }
    }
    S.marked_w = n == dock_n ? 0 : 2 * PAD + marked_label_w() +
        (n - dock_n) * (TILE + TILE_GAP) - TILE_GAP;
    layout_islands();
    battery_poll();
    net_poll();
    lan_poll();
    S.tray_n = config_shelf_tray ? tray_count() : 0;
    S.clock_w = clock_width();
    S.status_w = 2 * PAD + S.clock_w + DIVIDER_W + tray_w() + battery_w() +
        lan_w() +
        (S.show_net ? 3 : 2) * col_w();
    row_w = S.dock_w + ISLAND_GAP + S.status_w;
    if (S.marked_w) row_w += ISLAND_GAP + S.marked_w;
    if (S.media_w) row_w += ISLAND_GAP + S.media_w;
    if (S.weather_w) row_w += ISLAND_GAP + S.weather_w;
    if (S.kitty_w) row_w += ISLAND_GAP + S.kitty_w;
    row_x = mon->x + (mon->width - row_w) / 2;
    bottom = mon->y + mon->height;

    S.ww = row_w + 2 * SIDE;
    S.wx = row_x - SIDE;
    S.island_y = LIP;
    S.wh = LIP + ISLAND_H + EDGE_INSET;
    S.wy = bottom - S.wh;
    S.dock_x = SIDE;
    x = SIDE + S.dock_w + ISLAND_GAP;
    S.marked_x = x;
    if (S.marked_w) x += S.marked_w + ISLAND_GAP;
    S.media_x = x;
    if (S.media_w) x += S.media_w + ISLAND_GAP;
    S.weather_x = x;
    if (S.weather_w) x += S.weather_w + ISLAND_GAP;
    S.kitty_x = x;
    if (S.kitty_w) x += S.kitty_w + ISLAND_GAP;
    S.status_x = x;

    x = S.dock_x + PAD + TILE + DIVIDER_W;
    for (n = 0; n < (gint)S.tiles->len; ++n) {
        if (n == dock_n) x = S.marked_x + PAD + marked_label_w();
        g_array_index(S.tiles, Tile, n).x = x;
        x += TILE + TILE_GAP;
    }

    STRUT_PARTIAL_SET(shelf_strut, 0, 0, 0,
                      EDGE_INSET + ISLAND_H + SHELF_GAP,
                      0, 0, 0, 0, 0, 0,
                      mon->x, mon->x + mon->width - 1);
}

/* ---- painting ------------------------------------------------------------- */

/* Glyphs of the media buttons: filled, centred on (cx, cy), 12 px high. */
static void glyph_prev(cairo_t *cr, gdouble cx, gdouble cy, Rgb ink)
{
    set_rgb(cr, ink, 1);
    cairo_rectangle(cr, cx - 6, cy - 6, 2, 12);
    cairo_fill(cr);
    cairo_move_to(cr, cx + 6, cy - 6);
    cairo_line_to(cr, cx + 6, cy + 6);
    cairo_line_to(cr, cx - 3, cy);
    cairo_close_path(cr);
    cairo_fill(cr);
}

static void glyph_next(cairo_t *cr, gdouble cx, gdouble cy, Rgb ink)
{
    set_rgb(cr, ink, 1);
    cairo_rectangle(cr, cx + 4, cy - 6, 2, 12);
    cairo_fill(cr);
    cairo_move_to(cr, cx - 6, cy - 6);
    cairo_line_to(cr, cx - 6, cy + 6);
    cairo_line_to(cr, cx + 3, cy);
    cairo_close_path(cr);
    cairo_fill(cr);
}

static void glyph_pause(cairo_t *cr, gdouble cx, gdouble cy, Rgb ink)
{
    set_rgb(cr, ink, 1);
    rrect(cr, cx - 5, cy - 6, 3.5, 12, 1);
    cairo_fill(cr);
    rrect(cr, cx + 1.5, cy - 6, 3.5, 12, 1);
    cairo_fill(cr);
}

static void glyph_play(cairo_t *cr, gdouble cx, gdouble cy, Rgb ink)
{
    set_rgb(cr, ink, 1);
    cairo_move_to(cr, cx - 4, cy - 7);
    cairo_line_to(cr, cx - 4, cy + 7);
    cairo_line_to(cr, cx + 7, cy);
    cairo_close_path(cr);
    cairo_fill(cr);
}

static void cloud_shape(cairo_t *cr, gdouble cx, gdouble cy, gdouble k)
{
    cairo_new_sub_path(cr);
    cairo_arc(cr, cx - 5 * k, cy + 1 * k, 4 * k, 0, 2 * G_PI);
    cairo_new_sub_path(cr);
    cairo_arc(cr, cx - 0.5 * k, cy - 2 * k, 5 * k, 0, 2 * G_PI);
    cairo_new_sub_path(cr);
    cairo_arc(cr, cx + 5 * k, cy + 1 * k, 4 * k, 0, 2 * G_PI);
    cairo_rectangle(cr, cx - 5 * k, cy + 1 * k, 10 * k, 4 * k);
}

/* A weather glyph in a 20 px box centred on (cx, cy). */
static void glyph_weather(cairo_t *cr, const gchar *kind, gdouble cx,
                          gdouble cy, Rgb ink)
{
    gboolean sun = !strcmp(kind, "sun") || !strcmp(kind, "cloud-sun");
    gboolean cloud = !strcmp(kind, "cloud") || !strcmp(kind, "cloud-sun") ||
                     !strcmp(kind, "rain") || !strcmp(kind, "snow") ||
                     !strcmp(kind, "storm");
    gint i;

    cairo_save(cr);
    set_rgb(cr, ink, 1);
    if (sun) {
        gdouble sx = cloud ? cx + 2 : cx, sy = cloud ? cy - 2 : cy;
        gdouble r = cloud ? 3.2 : 4.2;
        cairo_arc(cr, sx, sy, r, 0, 2 * G_PI);
        cairo_fill(cr);
        cairo_set_line_width(cr, 1.5);
        cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
        for (i = 0; i < 8; ++i) {
            gdouble a = i * G_PI / 4;
            if (cloud && (i == 2 || i == 3 || i == 4 || i == 5)) continue;
            cairo_move_to(cr, sx + cos(a) * (r + 2), sy + sin(a) * (r + 2));
            cairo_line_to(cr, sx + cos(a) * (r + 4), sy + sin(a) * (r + 4));
        }
        cairo_stroke(cr);
    }
    if (cloud) {
        gdouble k = !strcmp(kind, "cloud-sun") ? 0.62 : 0.8;
        gdouble ox = !strcmp(kind, "cloud-sun") ? -4 : 0;
        gdouble oy = !strcmp(kind, "cloud-sun") ? 5 : 0;
        if (!strcmp(kind, "rain") || !strcmp(kind, "snow") ||
            !strcmp(kind, "storm")) oy = -3;
        cloud_shape(cr, cx + ox, cy + oy, k);
        cairo_fill(cr);
        if (!strcmp(kind, "rain")) {
            cairo_set_line_width(cr, 1.6);
            cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
            for (i = 0; i < 3; ++i) {
                cairo_move_to(cr, cx - 4 + i * 4 + 1, cy + 3);
                cairo_line_to(cr, cx - 4 + i * 4 - 1, cy + 7);
            }
            cairo_stroke(cr);
        } else if (!strcmp(kind, "snow")) {
            for (i = 0; i < 3; ++i) {
                cairo_arc(cr, cx - 4 + i * 4, cy + 5 + (i % 2), 1.2, 0,
                          2 * G_PI);
                cairo_fill(cr);
            }
        } else if (!strcmp(kind, "storm")) {
            cairo_move_to(cr, cx + 1, cy + 2);
            cairo_line_to(cr, cx - 3, cy + 6);
            cairo_line_to(cr, cx, cy + 6);
            cairo_line_to(cr, cx - 2, cy + 9);
            cairo_line_to(cr, cx + 3, cy + 5);
            cairo_line_to(cr, cx, cy + 5);
            cairo_close_path(cr);
            cairo_fill(cr);
        }
    } else if (!strcmp(kind, "fog")) {
        cairo_set_line_width(cr, 1.8);
        cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
        for (i = 0; i < 3; ++i) {
            cairo_move_to(cr, cx - 7, cy - 4 + i * 4);
            cairo_line_to(cr, cx + 7, cy - 4 + i * 4);
        }
        cairo_stroke(cr);
    }
    cairo_restore(cr);
}

static void paint_media(cairo_t *cr, const Material *m, gint y)
{
    gdouble x = S.media_x + PAD, cy = y + ISLAND_H / 2.0;
    gchar *title = feed_line(&S.media, 1), *artist = feed_line(&S.media, 2);
    PangoLayout *l;
    PangoRectangle ink, lg;
    gint i;
    gboolean playing = media_playing();
    cairo_surface_t *ic = icon_scaled(S.art, ART, ART, TRUE);

    /* the cover, or a note on a tinted square */
    cairo_save(cr);
    rrect(cr, x, y + PAD, ART, ART, 9);
    cairo_clip(cr);
    if (ic) {
        cairo_set_source_surface(cr, ic, x, y + PAD);
        cairo_paint(cr);
    } else {
        set_rgb(cr, m->ink, 0.14);
        cairo_paint(cr);
    }
    cairo_restore(cr);

    /* title over artist */
    x += ART + 12;
    l = text(cr, title, 15, PANGO_WEIGHT_SEMIBOLD);
    pango_layout_set_width(l, S.text_w * PANGO_SCALE);
    pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END);
    pango_layout_get_pixel_extents(l, &ink, &lg);
    set_rgb(cr, m->ink, 1);
    cairo_move_to(cr, x, cy - 1 - lg.height);
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
    l = text(cr, artist, 13, PANGO_WEIGHT_NORMAL);
    pango_layout_set_width(l, S.text_w * PANGO_SCALE);
    pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END);
    set_rgb(cr, m->ink, 0.62);
    cairo_move_to(cr, x, cy + 1);
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
    g_free(title);
    g_free(artist);

    /* previous, play/pause, next: round buttons */
    x += S.text_w + 16;
    for (i = 0; i < 3; ++i) {
        gdouble bx = x + i * (BTN + BTN_GAP) + BTN / 2.0;
        cairo_arc(cr, bx, cy, BTN / 2.0, 0, 2 * G_PI);
        set_rgb(cr, m->ink, (i == 1 ? 0.18 : 0.09) +
                (S.hover == HIT_PREV - i ? 0.10 : 0));
        cairo_fill(cr);
        if (i == 0) glyph_prev(cr, bx, cy, m->ink);
        else if (i == 1) (playing ? glyph_pause : glyph_play)(cr, bx, cy, m->ink);
        else glyph_next(cr, bx, cy, m->ink);
    }
}

static void paint_weather(cairo_t *cr, const Material *m, gint y)
{
    gdouble x = S.weather_x + WPAD;
    Lines at = island_lines(cr, y);
    gchar *temp = feed_line(&S.weather, 0), *sky = feed_line(&S.weather, 1);
    Day days[3];
    gint i, n = weather_days(days);
    gint lw = S.weather_w - 2 * WPAD -
              (n ? DIVIDER_W + n * DAY_W + (n - 1) * 4 : 0);
    PangoLayout *l;
    PangoRectangle ink, lg;

    l = text(cr, temp, CLOCK_PX, PANGO_WEIGHT_SEMIBOLD);
    pango_layout_get_pixel_extents(l, &ink, &lg);
    set_rgb(cr, m->ink, 1);
    cairo_move_to(cr, x, at.large - lg.height / 2.0);
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
    l = text(cr, sky, DATE_PX, PANGO_WEIGHT_MEDIUM);
    pango_layout_set_width(l, lw * PANGO_SCALE);
    pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END);
    pango_layout_get_pixel_extents(l, &ink, &lg);
    set_rgb(cr, m->ink, 0.62);
    cairo_move_to(cr, x, at.small - lg.height / 2.0);
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);

    if (n) {
        gdouble dx = x + lw + 12;
        cairo_rectangle(cr, dx, y + (ISLAND_H - DIVIDER_H) / 2.0, 1, DIVIDER_H);
        set_rgb(cr, m->divider, m->divider_a);
        cairo_fill(cr);
        dx += DIVIDER_W - 8;
        for (i = 0; i < n; ++i) {
            gdouble mx = dx + i * (DAY_W + 4) + DAY_W / 2.0;
            gint tw = text_width(cr, days[i].temp, 13, PANGO_WEIGHT_SEMIBOLD);
            gdouble th, to = digits_offset(cr, 13, PANGO_WEIGHT_SEMIBOLD, &th);
            gdouble gx = mx - (DAY_GLYPH + 4 + tw) / 2.0;

            glyph_weather(cr, days[i].glyph, gx + DAY_GLYPH / 2.0, at.digits,
                          m->ink);
            centred_text(cr, days[i].temp, 13, PANGO_WEIGHT_SEMIBOLD,
                         gx + DAY_GLYPH + 4 + tw / 2.0,
                         at.digits - th / 2.0 + to, m->ink, 1);
            centred_text(cr, days[i].day, DATE_PX, PANGO_WEIGHT_MEDIUM, mx,
                         at.small, m->ink, 0.62);
        }
    }
    days_free(days, n);
    g_free(temp);
    g_free(sky);
}

static gboolean kitty_colour(gchar c, gdouble *r, gdouble *g, gdouble *b)
{
    switch (c) {
    case 'k': *r = 0.17; *g = 0.09; *b = 0.03; return TRUE;
    case 'o': *r = 1.0;  *g = 0.604; *b = 0.18; return TRUE;
    case 'd': *r = 0.80; *g = 0.40; *b = 0.08; return TRUE;
    case 'l': *r = 1.0;  *g = 0.85; *b = 0.60; return TRUE;
    case 'p': *r = 1.0;  *g = 0.45; *b = 0.58; return TRUE;
    case 'w': *r = 1.0;  *g = 1.0;  *b = 1.0;  return TRUE;
    case 'y': *r = 1.0;  *g = 0.86; *b = 0.20; return TRUE;
    case 'b': *r = 0.55; *g = 0.80; *b = 1.0;  return TRUE;
    }
    return FALSE;
}

/* Her 8-bit sprite with its top left corner at (x, y): one square per pixel */
static void paint_sprite(cairo_t *cr, const gchar *rows, gdouble x, gdouble y,
                         gdouble alpha)
{
    gint col = 0, row = 0;
    const gchar *p;

    for (p = rows; *p; p++) {
        gdouble r, g, b;
        if (*p == '\n') { row++; col = 0; continue; }
        if (col < KITTY_COLS && row < KITTY_ROWS &&
            kitty_colour(*p, &r, &g, &b)) {
            cairo_set_source_rgba(cr, r, g, b, alpha);
            cairo_rectangle(cr, x + col * KITTY_PX, y + row * KITTY_PX,
                            KITTY_PX, KITTY_PX);
            cairo_fill(cr);
        }
        col++;
    }
}

/* Kitty's island: her face, centred. A bar under it while she works, a dot
   beside it when something went wrong; faded while she is not running. */
static void paint_kitty(cairo_t *cr, const Material *m, gint y)
{
    const gchar *state = shelf_kitty_state();
    gboolean off = !shelf_kitty_present();
    gdouble cx = S.kitty_x + S.kitty_w / 2.0, cy = y + ISLAND_H / 2.0;
    gint tw = KITTY_COLS * KITTY_PX;

    gint th = KITTY_ROWS * KITTY_PX;

    /* centred in the island; the working bar goes in the room left under her */
    paint_sprite(cr, shelf_kitty_sprite(), floor(cx - tw / 2.0),
                 floor(cy - th / 2.0), off ? 0.45 : 1);
    if (!strcmp(state, "working")) {
        rrect(cr, cx - 9, floor(cy + th / 2.0) + 1, 18, 3, 1.5);
        set_rgb(cr, m->accent, 1);
        cairo_fill(cr);
    } else if (!strcmp(state, "error") || !strcmp(state, "confused")) {
        cairo_arc(cr, cx + tw / 2.0 + 8, cy - 10, 3.5, 0, 2 * G_PI);
        set_rgb(cr, m->accent, 1);
        cairo_fill(cr);
    }
}

static void update_art(void);

/* The islands without what is on them: shadow, material, stroke. Kept until
   one of them changes size, since the clock may repaint every second and the
   shadows are most of the work. */
static cairo_surface_t *islands(const Material *m, gint y)
{
    const gint xs[ISLANDS] = { S.dock_x, S.marked_x, S.media_x,
                               S.weather_x, S.kitty_x, S.status_x };
    const gint ws[ISLANDS] = { S.dock_w, S.marked_w, S.media_w,
                               S.weather_w, S.kitty_w, S.status_w };
    const gdouble a = S.argb ? config_shelf_opacity / 100.0 : 1.0;
    cairo_t *cr;
    gint i;

    if (S.islands && !memcmp(xs, S.islands_x, sizeof xs) &&
        !memcmp(ws, S.islands_w, sizeof ws) &&
        cairo_image_surface_get_width(S.islands) == S.ww &&
        cairo_image_surface_get_height(S.islands) == S.wh)
        return S.islands;
    if (S.islands) cairo_surface_destroy(S.islands);
    memcpy(S.islands_x, xs, sizeof xs);
    memcpy(S.islands_w, ws, sizeof ws);
    S.islands = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, S.ww, S.wh);
    cr = cairo_create(S.islands);
    cairo_set_antialias(cr, CAIRO_ANTIALIAS_BEST);

    for (i = 0; i < ISLANDS; ++i) {
        if (!ws[i]) continue;
        shadow(cr, xs[i], y, ws[i], ISLAND_H, ISLAND_R, 22, 52, -15, m->shadow,
               m->shadow_mid_a, S.ww, S.wh);
        shadow(cr, xs[i], y, ws[i], ISLAND_H, ISLAND_R, 3, 8, 0, m->shadow,
               m->shadow_near_a, S.ww, S.wh);
    }
    for (i = 0; i < ISLANDS; ++i) {
        if (!ws[i]) continue;
        rrect(cr, xs[i], y, ws[i], ISLAND_H, ISLAND_R);
        if (a < 1) {
            /* the shadow is not seen through it */
            cairo_set_operator(cr, CAIRO_OPERATOR_CLEAR);
            cairo_fill_preserve(cr);
            cairo_set_operator(cr, CAIRO_OPERATOR_OVER);
        }
        if (m->fill.kind == G_SOLID) set_rgb(cr, m->body, a);
        else fill_source(cr, &m->fill, xs[i], y, ws[i], ISLAND_H, a);
        cairo_fill(cr);
        rrect(cr, xs[i] + 0.5, y + 0.5, ws[i] - 1, ISLAND_H - 1,
              ISLAND_R - 0.5);
        cairo_set_line_width(cr, 1);
        set_rgb(cr, m->stroke, m->stroke_a);
        cairo_stroke(cr);
    }
    cairo_destroy(cr);
    return S.islands;
}

/* A tile with what goes on it: the icon and the running mark, 18x3 on the
   island's lower edge; a pin that is not running has none. One that wants
   attention hops for a moment, and its mark, longer and in a colour of its
   own, comes and goes until it is seen to. One that starts only hops. */
static void draw_app(cairo_t *cr, const Tile *t, gdouble tx, gdouble ty,
                     const Material *m)
{
    const gdouble cx = tx + TILE / 2.0, low = ty - PAD + ISLAND_H;
    const gboolean focused = t->client && t->client == focus_client;
    const Rgb call_dark = { 1.0, 0.69, 0.25 }, call_light = { 0.76, 0.3, 0.0 };
    const Rgb call = m->light ? call_light : call_dark;
    gdouble half = 9, glow = 0;

    if (t->start && !t->alert) {
        const gint64 now = g_get_monotonic_time();
        if (now < t->rest) {
            const gdouble p = (gdouble)((now - t->start) % HOP_US) / HOP_US;
            ty -= 9 * 4 * p * (1 - p);
        }
    }
    if (t->alert) {
        const gint64 d = MAX(0, g_get_monotonic_time() - t->alert);
        half = 13;
        if (d < HOPS * HOP_US) {
            const gdouble p = (gdouble)(d % HOP_US) / HOP_US;
            /* each lower than the one before; there are PAD + LIP pixels */
            ty -= (9 - 2.5 * (d / HOP_US)) * 4 * p * (1 - p);
            glow = 1;
        } else {
            glow = 0.5 + 0.5 * cos(2 * G_PI * ((d - HOPS * HOP_US) %
                                               PULSE_US) / PULSE_US);
        }
        rrect(cr, tx, low - PAD - TILE, TILE, TILE, TILE_RADIUS);
        set_rgb(cr, call, 0.06 + 0.16 * glow);
        cairo_fill(cr);
    }
    draw_tile(cr, t, tx, ty, m);
    if (t->client && t->client->mark) {
        const guint32 c = t->client->mark;
        const Rgb ring = { ((c >> 16) & 0xff) / 255.0,
                           ((c >> 8) & 0xff) / 255.0, (c & 0xff) / 255.0 };
        rrect(cr, tx + 1, ty + 1, TILE - 2, TILE - 2, TILE_RADIUS);
        set_rgb(cr, ring, 1.0);
        cairo_set_line_width(cr, 2);
        cairo_stroke(cr);
    }
    if (!t->client && !t->alert) return;

    cairo_new_path(cr);
    cairo_move_to(cr, cx - half, low);
    cairo_line_to(cr, cx - half, low - 1);
    cairo_arc(cr, cx - half + 2, low - 1, 2, G_PI, 1.5 * G_PI);
    cairo_line_to(cr, cx + half - 2, low - 3);
    cairo_arc(cr, cx + half - 2, low - 1, 2, 1.5 * G_PI, 2 * G_PI);
    cairo_line_to(cr, cx + half, low);
    cairo_close_path(cr);
    if (t->alert)
        set_rgb(cr, call, 0.45 + 0.55 * glow);
    else if (!focused)
        set_rgb(cr, m->ink, 0.45);
    else if (m->accent_fill.kind != G_SOLID)
        fill_source(cr, &m->accent_fill, cx - half, low - 3, 2 * half, 3, 1.0);
    else
        set_rgb(cr, m->accent, 1.0);
    cairo_fill(cr);
}

/* Not part of what paint() keeps */
static gboolean moves(const Tile *t)
{
    return t->alert || t->start;
}

/* A tile's window is gone since the last layout */
static gboolean stale(void)
{
    guint i;

    for (i = 0; S.tiles && i < S.tiles->len; ++i) {
        const Tile *t = &g_array_index(S.tiles, Tile, i);
        if (t->client && !g_list_find(client_list, t->client)) return TRUE;
    }
    return FALSE;
}

static void paint(void);
static void paint_frame(void);

static gboolean anim_cb(gpointer data)
{
    S.anim_id = 0;
    if (stale()) paint();
    else paint_frame();
    return FALSE;
}

/* Show what paint() drew, with the tiles that want attention as they are at
   this moment, and come back for the next frame while there are any. */
static void paint_frame(void)
{
    const gint64 now = g_get_monotonic_time();
    cairo_surface_t *img;
    ObImage pic;
    cairo_t *cr = NULL;
    gboolean hops = FALSE;
    guint i;

    if (!S.ready || !S.shown || !S.base) return;
    img = cairo_surface_reference(S.base);
    for (i = 0; i < S.tiles->len; ++i) {
        const Tile *t = &g_array_index(S.tiles, Tile, i);
        if (!moves(t)) continue;
        if (!cr) {
            cairo_surface_destroy(img);
            img = cairo_image_surface_create(
                CAIRO_FORMAT_ARGB32, cairo_image_surface_get_width(S.base),
                cairo_image_surface_get_height(S.base));
            cr = cairo_create(img);
            cairo_set_source_surface(cr, S.base, 0, 0);
            cairo_paint(cr);
        }
        draw_app(cr, t, t->x, S.island_y + PAD, S.m);
        if (now - t->alert < HOPS * HOP_US || now < t->rest) hops = TRUE;
    }
    if (cr) {
        cairo_destroy(cr);
        if (S.anim_id) g_source_remove(S.anim_id);
        S.anim_id = g_timeout_add(hops ? HOP_MS : PULSE_MS, anim_cb, NULL);
    }

    cairo_surface_flush(img);
    pic.data = (const guint32*)cairo_image_surface_get_data(img);
    pic.width = cairo_image_surface_get_width(img);
    pic.height = cairo_image_surface_get_height(img);
    pic.stride = cairo_image_surface_get_stride(img);
    ob_backend->canvas_present(S.win, &pic, NULL);
    cairo_surface_destroy(img);
    ob_backend->flush(FALSE);
}

static void place(void);

static void paint(void)
{
    cairo_surface_t *img;
    cairo_t *cr;
    const Material *m = S.m;
    gint i, y = S.island_y;
    time_t now = time(NULL);
    struct tm tm;
    gchar tbuf[64], dbuf[64];
    gdouble cx;

    if (!S.ready || !S.shown) return;
    if (stale()) place();
    y = S.island_y;
    update_art();

    img = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, S.ww, S.wh);
    cr = cairo_create(img);
    cairo_set_antialias(cr, CAIRO_ANTIALIAS_BEST);

    if (!S.argb && S.bg) {
        cairo_set_source_surface(cr, S.bg, 0, 0);
        cairo_paint(cr);
    } else if (!S.argb) {
        cairo_set_source_rgb(cr, m->body.r, m->body.g, m->body.b);
        cairo_paint(cr);
    }

    cairo_set_source_surface(cr, islands(m, y), 0, 0);
    cairo_paint(cr);

    /* the dock: apps tile, rule, one tile per window */
    {
        gdouble ax = S.dock_x + PAD, ay = y + PAD;
        if (S.hover == 0) {
            rrect(cr, ax, ay, TILE, TILE, TILE_RADIUS);
            hover_source(cr, m, ax, ay);
            cairo_fill(cr);
        }
        glyph_apps(cr, ax + TILE / 2.0, ay + TILE / 2.0, m->ink);

        if (S.tiles->len) {
            gdouble dx = ax + TILE + 8;
            cairo_rectangle(cr, dx, y + (ISLAND_H - DIVIDER_H) / 2.0, 1,
                            DIVIDER_H);
            set_rgb(cr, m->divider, m->divider_a);
            cairo_fill(cr);
        }
        for (i = 0; i < (gint)S.tiles->len; ++i) {
            Tile *t = &g_array_index(S.tiles, Tile, i);
            gdouble tx = t->x, ty = y + PAD;

            if (S.hover == i + 1) {
                rrect(cr, tx, ty, TILE, TILE, TILE_RADIUS);
                hover_source(cr, m, tx, ty);
                cairo_fill(cr);
            }
            if (!moves(t)) draw_app(cr, t, tx, ty, m);
        }
    }

    /* the label of the marked windows, in the colour of the first one */
    if (S.marked_w && marked_label_w()) {
        for (i = 0; i < (gint)S.tiles->len; ++i) {
            const ObClient *c = g_array_index(S.tiles, Tile, i).client;
            if (c && c->mark) {
                const Rgb ink = { ((c->mark >> 16) & 0xff) / 255.0,
                                  ((c->mark >> 8) & 0xff) / 255.0,
                                  (c->mark & 0xff) / 255.0 };
                centred_text(cr, config_shelf_marked_label, 12,
                             PANGO_WEIGHT_BOLD,
                             S.marked_x + PAD + (MARKED_W - TILE_GAP) / 2.0,
                             y + ISLAND_H / 2.0, ink, 1);
                break;
            }
        }
    }

    if (S.media_w) paint_media(cr, m, y);
    if (S.weather_w) paint_weather(cr, m, y);
    if (S.kitty_w) paint_kitty(cr, m, y);

    /* the status island: clock, rule, glyphs */
    localtime_r(&now, &tm);
    clock_text(tbuf, sizeof tbuf, &tm);
    date_text(dbuf, sizeof dbuf, &tm);
    cx = S.status_x + PAD + S.clock_w / 2.0;
    set_rgb(cr, m->ink, 1);
    {
        Lines at = island_lines(cr, y);

        steady_text(cr, tbuf, CLOCK_PX, PANGO_WEIGHT_SEMIBOLD,
                    cx - steady_text(cr, tbuf, CLOCK_PX, PANGO_WEIGHT_SEMIBOLD,
                                     0, 0, FALSE) / 2.0, at.large, TRUE);
        centred_text(cr, dbuf, DATE_PX, PANGO_WEIGHT_MEDIUM, cx, at.small,
                     m->ink, 0.62);
    }
    {
        gdouble dx = S.status_x + PAD + S.clock_w + 8;
        gint cw = col_w();
        gdouble gx = S.status_x + PAD + S.clock_w + DIVIDER_W;
        gchar *bt = S.batt_pct >= 0 ?
                    g_strdup_printf("%d%%", S.batt_pct) : NULL;
        gchar *nt = net_text(), *vt = vol_text();
        gdouble gy_text = y + 13, gy_bare = y + (ISLAND_H - GLYPH) / 2.0;

        cairo_rectangle(cr, dx, y + (ISLAND_H - DIVIDER_H) / 2.0, 1, DIVIDER_H);
        set_rgb(cr, m->divider, m->divider_a);
        cairo_fill(cr);
        for (i = 0; i < S.tray_n; ++i, gx += TRAY_W) {
            const ObTrayItem *it = tray_nth(i);
            if (it) draw_tray_item(cr, it, gx, y + ISLAND_H / 2.0,
                                   S.hover == HIT_TRAY - i, m);
        }
        if (bt) {
            gdouble cx0 = gx + cw / 2.0;
            glyph_battery(cr, cx0 - GLYPH / 2.0, gy_text, m->ink,
                          S.batt_pct, S.batt_charging);
            centred_text(cr, bt, 10, PANGO_WEIGHT_MEDIUM, cx0, y + 38, m->ink,
                         0.7);
            gx += cw;
        }
        if (S.lan) {
            gdouble tx = gx + 5 + GLYPH + 9, cy = y + ISLAND_H / 2.0;
            gint i;
            glyph_lan(cr, gx + 5, gy_bare, m->ink);
            for (i = 0; i < 2; ++i) {
                PangoLayout *l = text(cr, i ? S.lan_up : S.lan_down, 10,
                                      PANGO_WEIGHT_MEDIUM);
                gdouble ly = cy + (i ? 8 : -8);
                PangoRectangle r;
                pango_layout_get_pixel_extents(l, NULL, &r);
                glyph_arrow(cr, tx, ly, i, m->ink, 0.7);
                set_rgb(cr, m->ink, 0.7);
                cairo_move_to(cr, tx + 7, ly - r.height / 2.0);
                pango_cairo_show_layout(cr, l);
                g_object_unref(l);
            }
            gx += lan_w();
        }
        if (S.show_net) {
            glyph_wifi(cr, gx + (cw - GLYPH) / 2.0, nt ? gy_text : gy_bare,
                       m->ink);
            if (nt)
                centred_text(cr, nt, 10, PANGO_WEIGHT_MEDIUM, gx + cw / 2.0,
                             y + 38, m->ink, 0.7);
            gx += cw;
        }
        glyph_volume(cr, gx + (cw - GLYPH) / 2.0, vt ? gy_text : gy_bare,
                     m->ink);
        if (vt)
            centred_text(cr, vt, 10, PANGO_WEIGHT_MEDIUM, gx + cw / 2.0, y + 38,
                         m->ink, 0.7);
        gx += cw;
        glyph_power(cr, gx + (cw - GLYPH) / 2.0, gy_bare, m->ink);
        g_free(bt); g_free(nt); g_free(vt);
    }
    cairo_destroy(cr);

    if (S.base) cairo_surface_destroy(S.base);
    S.base = img;
    paint_frame();
}

/* ---- window --------------------------------------------------------------- */

static void shape_input(void)
{
    Rect r[ISLANDS] = {
        { S.dock_x,    S.island_y, S.dock_w,    ISLAND_H },
        { S.marked_x,  S.island_y, S.marked_w,  ISLAND_H },
        { S.media_x,   S.island_y, S.media_w,   ISLAND_H },
        { S.weather_x, S.island_y, S.weather_w, ISLAND_H },
        { S.kitty_x,   S.island_y, S.kitty_w,   ISLAND_H },
        { S.status_x,  S.island_y, S.status_w,  ISLAND_H }
    };
    gint n = 0, i;
    for (i = 0; i < ISLANDS; ++i)
        if (r[i].width) r[n++] = r[i];
    /* the pointer goes through between the islands */
    ob_backend->canvas_set_input(S.win, r, n);
}

static void snapshot(void)
{
    Rect area;
    ObImage im;
    gint y;

    if (S.argb) return;
    if (S.bg) { cairo_surface_destroy(S.bg); S.bg = NULL; }
    RECT_SET(area, S.wx, S.wy, S.ww, S.wh);
    if (!ob_backend->screen_read(&area, &im)) return;
    S.bg = cairo_image_surface_create(CAIRO_FORMAT_RGB24, S.ww, S.wh);
    cairo_surface_flush(S.bg);
    for (y = 0; y < S.wh; ++y)
        memcpy(cairo_image_surface_get_data(S.bg) +
               y * cairo_image_surface_get_stride(S.bg),
               (const guchar*)im.data + y * im.stride, 4 * S.ww);
    cairo_surface_mark_dirty(S.bg);
    g_free((guint32*)im.data);
}

/* keep what the compositor blurs right under the islands */
static void place_backs(void)
{
    const gint xs[ISLANDS] = { S.dock_x, S.marked_x, S.media_x,
                               S.weather_x, S.kitty_x, S.status_x };
    const gint ws[ISLANDS] = { S.dock_w, S.marked_w, S.media_w,
                               S.weather_w, S.kitty_w, S.status_w };
    gint i;

    for (i = 0; i < ISLANDS; ++i) {
        if (!S.backs[i]) continue;
        if (ws[i])
            paint_place(S.backs[i], S.wx + xs[i], S.wy + S.island_y, ws[i],
                        ISLAND_H);
        ob_backend->canvas_show(S.backs[i], S.shown && ws[i]);
    }
}

static void place(void)
{
    layout();
    paint_place(S.win, S.wx, S.wy, S.ww, S.wh);
    place_backs();
    shape_input();
}

/* above every window */
static void show_raised(void)
{
    guintptr w[ISLANDS + 1] = { S.win };
    gint i, n = 1;

    for (i = 0; i < ISLANDS; ++i)
        if (S.backs[i]) w[n++] = S.backs[i];
    ob_backend->restack(OB_SURFACE_NONE, w, n);
    place_backs();
    ob_backend->canvas_show(S.win, TRUE);
}

static gboolean snap_cb(gpointer data)
{
    S.snap_id = 0;
    snapshot();
    S.ready = TRUE;
    S.shown = !covered_by_fullscreen();
    if (S.shown) show_raised();
    paint();
    return FALSE;
}

/* The wallpaper under the islands is read with our window out of the way. */
static void resnap(guint delay)
{
    if (S.argb) { S.ready = TRUE; return; }
    ob_backend->canvas_show(S.win, FALSE);
    S.shown = FALSE;
    if (S.snap_id) g_source_remove(S.snap_id);
    S.snap_id = g_timeout_add(delay, snap_cb, NULL);
}

static gchar *signature(void)
{
    GString *g = g_string_new(NULL);
    GList *it;
    time_t now = time(NULL);
    struct tm tm;
    gchar buf[64];

    localtime_r(&now, &tm);
    clock_text(buf, sizeof buf, &tm);
    g_string_append(g, buf);
    date_text(buf, sizeof buf, &tm);
    g_string_append(g, buf);
    battery_poll();
    g_string_append_printf(g, "|%d|%d|%u|b:%d%d", covered_by_fullscreen(),
                           S.hover, S.pins_rev, S.batt_pct, S.batt_charging);
    g_string_append_printf(g, "|t:%u", tray_revision());
    {
        GSList *a;
        for (a = S.alerts; a; a = g_slist_next(a))
            g_string_append_printf(g, "|a:%" G_GINT64_FORMAT,
                                   ((Alert*)a->data)->since);
        for (a = S.starts; a; a = g_slist_next(a))
            g_string_append_printf(g, "|s:%" G_GINT64_FORMAT,
                                   ((Start*)a->data)->until);
    }
    lan_poll();
    if (S.lan)
        g_string_append_printf(g, "|l:%s %s %s", S.lan, S.lan_down, S.lan_up);
    if (config_shelf_kitty)
        g_string_append_printf(g, "|k:%s:%s", shelf_kitty_state(),
                               shelf_kitty_sprite());
    g_string_append_printf(g, "|m:%s|w:%s|n:%s|v:%s",
                           S.media.out ? S.media.out : "",
                           S.weather.out ? S.weather.out : "",
                           S.net.out ? S.net.out : "",
                           S.vol.out ? S.vol.out : "");
    for (it = client_list; it; it = g_list_next(it)) {
        ObClient *c = it->data;
        if (!listed(c) && !c->mark) continue;
        g_string_append_printf(g, "|%p:%d:%d:%p", (void*)c,
                               c == focus_client, c->iconic,
                               (void*)c->icon_set);
    }
    return g_string_free(g, FALSE);
}

static gboolean tick(gpointer data)
{
    gchar *sig;
    gboolean fs;

    if (!S.ready) return TRUE;
    alerts_sync();
    starts_sync();
    sig = signature();
    if (S.sig && !strcmp(sig, S.sig)) { g_free(sig); return TRUE; }
    g_free(S.sig);
    S.sig = sig;

    fs = covered_by_fullscreen();
    if (fs && S.shown) {
        ob_backend->canvas_show(S.win, FALSE);
        S.shown = FALSE;
        place_backs();
    } else if (!fs && !S.shown) {
        S.shown = TRUE;
        place();
        show_raised();
    }
    if (S.shown) {
        gint ow = S.ww, ox = S.wx;
        place();
        if ((ow != S.ww || ox != S.wx) && !S.argb) {
            /* the row changed width, so the picture behind it has to too;
               with alpha there is no picture, only the new row to paint */
            resnap(80);
            return TRUE;
        }
        paint();
    }
    return TRUE;
}

/* A pin's icon: a file, or a name found under the icon theme's folders
   (scalable first, then the sizes, in any context directory). */
static gchar *find_icon_file(const gchar *icon)
{
    static const gchar *sizes[] = { "scalable", "48x48", "64x64", "32x32",
                                    "small", NULL };
    static const gchar *exts[] = { "svg", "png", NULL };
    const gchar * const *dirs = g_get_system_data_dirs();
    gint d, z, e;

    if (!icon || !*icon) return NULL;
    if (g_path_is_absolute(icon))
        return g_file_test(icon, G_FILE_TEST_IS_REGULAR) ?
               g_strdup(icon) : NULL;
    if (!config_shelf_icon_theme || !*config_shelf_icon_theme) return NULL;

    for (d = 0; dirs[d]; ++d)
        for (z = 0; sizes[z]; ++z) {
            gchar *base = g_build_filename(dirs[d], "icons",
                                           config_shelf_icon_theme,
                                           sizes[z], NULL);
            GDir *dir = g_dir_open(base, 0, NULL);
            const gchar *ctx;
            while (dir && (ctx = g_dir_read_name(dir)))
                for (e = 0; exts[e]; ++e) {
                    gchar *f = g_strdup_printf("%s/%s/%s.%s", base, ctx,
                                               icon, exts[e]);
                    if (g_file_test(f, G_FILE_TEST_IS_REGULAR)) {
                        if (dir) g_dir_close(dir);
                        g_free(base);
                        return f;
                    }
                    g_free(f);
                }
            if (dir) g_dir_close(dir);
            g_free(base);
        }
    return NULL;
}

static void load_pin_icons(void)
{
    GSList *it;

    S.pin_icons = g_hash_table_new(g_direct_hash, g_direct_equal);
    for (it = config_shelf_pins; it; it = g_slist_next(it)) {
        ObShelfPin *p = it->data;
        gchar *file = find_icon_file(p->icon);
        RrImage *im = file ? RrImageNewFromName(ob_rr_icons, file) : NULL;
        g_free(file);
        g_hash_table_insert(S.pin_icons, p, im);
    }
}

static void unload_pin_icons(void)
{
    GHashTableIter it;
    gpointer k, v;

    if (!S.pin_icons) return;
    g_hash_table_iter_init(&it, S.pin_icons);
    while (g_hash_table_iter_next(&it, &k, &v))
        if (v) RrImageUnref(v);
    g_hash_table_destroy(S.pin_icons);
    S.pin_icons = NULL;
}

/* ---- the commands behind the islands -------------------------------------- */

typedef struct {
    Feed    *feed;
    GString *buf;
} Run;

static void feed_done(Feed *f, GString *buf)
{
    gchar *out = g_strdup(buf->str);
    if (!g_utf8_validate(out, -1, NULL)) *out = 0;
    g_strstrip(out);
    if (g_strcmp0(f->out, out)) {
        g_free(f->out);
        f->out = out;
    } else {
        g_free(out);
    }
    f->running = FALSE;
}

static gboolean run_read(GIOChannel *ch, GIOCondition cond, gpointer data)
{
    Run *r = data;
    gchar chunk[512];
    gsize got;
    gboolean eof = FALSE;

    /* drain what is there first: the pipe can say HUP with data still in it */
    for (;;) {
        GIOStatus st = g_io_channel_read_chars(ch, chunk, sizeof chunk, &got,
                                               NULL);
        if (st == G_IO_STATUS_NORMAL) {
            g_string_append_len(r->buf, chunk, got);
            if (r->buf->len > 4096) { eof = TRUE; break; }
        } else {
            if (st == G_IO_STATUS_EOF || st == G_IO_STATUS_ERROR) eof = TRUE;
            break;
        }
    }
    if (!eof) return TRUE;

    /* S is zeroed when the shelf shuts down: the feed is then not ours */
    if (S.win && (r->feed == &S.media || r->feed == &S.weather ||
                  r->feed == &S.net || r->feed == &S.vol))
        feed_done(r->feed, r->buf);
    g_string_free(r->buf, TRUE);
    g_io_channel_shutdown(ch, FALSE, NULL);
    g_slice_free(Run, r);
    return FALSE;
}

/* Runs the feed's command without waiting for it (a slow one must not stall
   the window manager); Openbox reaps the child. */
static gboolean refresh_feed(Feed *f)
{
    gchar *argv[] = { "/bin/sh", "-c", (gchar*)f->command, NULL };
    gint out;
    GIOChannel *ch;
    Run *r;

    if (f->running || !f->command) return TRUE;
    if (!g_spawn_async_with_pipes(NULL, argv, NULL, G_SPAWN_STDERR_TO_DEV_NULL,
                                  NULL, NULL, NULL, NULL, &out, NULL, NULL))
        return TRUE;
    f->running = TRUE;
    r = g_slice_new0(Run);
    r->feed = f;
    r->buf = g_string_new(NULL);
    ch = g_io_channel_unix_new(out);
    g_io_channel_set_close_on_unref(ch, TRUE);
    g_io_channel_set_encoding(ch, NULL, NULL);
    g_io_channel_set_flags(ch, G_IO_FLAG_NONBLOCK, NULL);
    g_io_add_watch(ch, G_IO_IN | G_IO_HUP | G_IO_ERR, run_read, r);
    g_io_channel_unref(ch);
    return TRUE;
}

static gboolean feed_timer(gpointer data)
{
    return refresh_feed(data);
}

/* Kitty said something: show it now, not at the next tick */
static gboolean kitty_changed_idle(gpointer data)
{
    if (S.win) tick(NULL);
    return FALSE;
}

static void kitty_changed(void)
{
    if (S.win) g_idle_add(kitty_changed_idle, NULL);
}

static void start_feeds(void)
{
    if (config_shelf_kitty) shelf_kitty_start(kitty_changed);
    if (config_shelf_media) {
        S.has_media = TRUE;
        S.media.command = config_shelf_media->command;
        S.media.interval = config_shelf_media->interval;
        refresh_feed(&S.media);
        S.media.timer = g_timeout_add_seconds(S.media.interval, feed_timer,
                                              &S.media);
    }
    if (config_shelf_network && config_shelf_network->list) {
        S.net.command = config_shelf_network->list;
        S.net.interval = 10;
        refresh_feed(&S.net);
        S.net.timer = g_timeout_add_seconds(S.net.interval, feed_timer, &S.net);
    }
    if (config_shelf_volume && config_shelf_volume->level) {
        S.vol.command = config_shelf_volume->level;
        S.vol.interval = 3;
        refresh_feed(&S.vol);
        S.vol.timer = g_timeout_add_seconds(S.vol.interval, feed_timer, &S.vol);
    }
    if (config_shelf_weather) {
        S.has_weather = TRUE;
        S.weather.command = config_shelf_weather->command;
        S.weather.interval = config_shelf_weather->interval;
        refresh_feed(&S.weather);
        S.weather.timer = g_timeout_add_seconds(S.weather.interval,
                                                feed_timer, &S.weather);
    }
}

static void stop_feeds(void)
{
    shelf_kitty_stop();
    if (S.media.timer) g_source_remove(S.media.timer);
    if (S.weather.timer) g_source_remove(S.weather.timer);
    if (S.net.timer) g_source_remove(S.net.timer);
    if (S.vol.timer) g_source_remove(S.vol.timer);
    g_free(S.lan); g_free(S.lan_down); g_free(S.lan_up);
    g_free(S.net.out);
    g_free(S.vol.out);
    g_free(S.media.out);
    g_free(S.weather.out);
    if (S.art) RrImageUnref(S.art);
    g_free(S.art_file);
}

/* The cover the player printed (a file), loaded when it changes */
static void update_art(void)
{
    gchar *file = media_shown() ? feed_line(&S.media, 3) : g_strdup("");
    if (g_strcmp0(file, S.art_file ? S.art_file : "")) {
        if (S.art) RrImageUnref(S.art);
        S.art = NULL;
        g_free(S.art_file);
        S.art_file = file;
        if (*file && g_file_test(file, G_FILE_TEST_IS_REGULAR))
            S.art = RrImageNewFromName(ob_rr_icons, file);
    } else {
        g_free(file);
    }
}

static void launch(const gchar *command);
static void menu_text(cairo_t *cr, const gchar *text, const RrFont *font,
                      RrJustify justify, gdouble x, gdouble y, gdouble w,
                      gdouble h, Rgb c, gdouble alpha);

static gboolean refresh_status_later(gpointer data)
{
    if (S.net.command) refresh_feed(&S.net);
    if (S.vol.command) refresh_feed(&S.vol);
    return FALSE;
}

typedef struct {
    Alert *alert;
    gchar *title;
} Note;

static gboolean note_due(gpointer data)
{
    Note *note = data;
    Alert *a = note->alert;
    gchar *track = S.win && media_shown() ? feed_line(&S.media, 1) : NULL;
    GSList *it, *next;
    GList *l;
    gboolean known = FALSE;

    /* it has a tile, or would on its own desktop */
    for (it = config_shelf_pins; it && !known; it = g_slist_next(it))
        known = alert_of_pin(a, it->data);
    for (l = client_list; l && !known; l = g_list_next(l))
        known = !((ObClient*)l->data)->skip_taskbar &&
            alert_of_client(a, l->data);

    /* a player that tells the new track is not calling for anybody */
    if (S.win && config_shelf_attention && known && !note_in_use(a) &&
        (!track || !*track || g_strcmp0(track, note->title)))
    {
        for (it = S.alerts; it; it = next) {
            Alert *b = it->data;
            next = g_slist_next(it);
            if (b->client || strcmp(a->app, b->app) ||
                strcmp(a->entry, b->entry)) continue;
            S.alerts = g_slist_delete_link(S.alerts, it);
            alert_free(b);
        }
        a->since = g_get_monotonic_time();
        S.alerts = g_slist_prepend(S.alerts, a);
        if (S.ready && S.shown) { place(); paint(); }
    } else {
        alert_free(a);
    }
    g_free(track);
    g_free(note->title);
    g_slice_free(Note, note);
    return FALSE;
}

void shelf_notified(const gchar *app, const gchar *entry, const gchar *title)
{
    Note *note;

    if (!S.win) return;
    if (S.has_media) refresh_feed(&S.media);
    note = g_slice_new0(Note);
    note->title = g_strstrip(g_strdup(title ? title : ""));
    note->alert = g_slice_new0(Alert);
    note->alert->app = app_key(app);
    note->alert->entry = app_key(entry);
    g_timeout_add(NOTE_MS, note_due, note);
}

static gboolean refresh_media_later(gpointer data)
{
    if (S.has_media) refresh_feed(&S.media);
    return FALSE;
}

static void launch(const gchar *command)
{
    gchar *argv[] = { "/bin/sh", "-c", (gchar*)command, NULL };
    GError *err = NULL;

    if (!g_spawn_async(NULL, argv, NULL, G_SPAWN_SEARCH_PATH |
                       G_SPAWN_STDOUT_TO_DEV_NULL |
                       G_SPAWN_STDERR_TO_DEV_NULL, NULL, NULL, NULL, &err)) {
        g_message("Failed to run shelf pin \"%s\": %s", command,
                  err->message);
        g_error_free(err);
    }
}

/* One that fails has nothing to wait for; one that ends well may have left
   the application running */
void shelf_child_exited(GPid pid, gint status)
{
    GSList *it;

    for (it = S.starts; it; it = g_slist_next(it)) {
        Start *s = it->data;
        if (s->pid != pid) continue;
        s->pid = 0;
        if (status) start_land(s);
    }
}

/* Start a pin that isn't running: its tile hops until it has a window */
static void start_pin(ObShelfPin *p)
{
    gchar *argv[] = { "/bin/sh", "-c", p->command, NULL };
    GSList *it;
    Start *s;
    GPid pid;

    for (it = S.starts; it; it = g_slist_next(it))
        if (((Start*)it->data)->pin == p) break;
    if (it || !g_spawn_async(NULL, argv, NULL, G_SPAWN_DO_NOT_REAP_CHILD |
                             G_SPAWN_STDOUT_TO_DEV_NULL |
                             G_SPAWN_STDERR_TO_DEV_NULL, NULL, NULL, &pid,
                             NULL))
    {
        launch(p->command);   /* hops already, or says what is wrong */
        return;
    }
    s = g_slice_new0(Start);
    s->pin = p;
    s->pid = pid;
    s->since = g_get_monotonic_time();
    s->until = s->since + START_HOPS * HOP_US;
    S.starts = g_slist_prepend(S.starts, s);
    ob_watch_child(pid);
    if (S.ready && S.shown) { place(); paint(); }
}

static void start_free(gpointer s)
{
    g_slice_free(Start, s);
}

/* ---- the windows of a tile ------------------------------------------------ */

/* The last that was seen of each window, cairo_surface_t by ObClient. What is
   hidden can't be read any more, so it is kept from before. */
static GHashTable *shots;

/* The panel over a tile, with its windows to choose from */
static struct {
    ObWindowId  win;       /* 0 when it isn't shown */
    ObShelfPin *pin;       /* whose windows they are, the pin's... */
    ObClient   *client;    /* ...or, without a pin, this one */
    GPtrArray  *clients;   /* ObClient */
    gint        per_row, hover;
    Rect        area;      /* on the screen, without the shadow */
    gint        margin;
    guint       open_id, close_id, live_id;
} P;

static void shot_take(ObClient *c)
{
    ObImage img;
    cairo_surface_t *s;
    gint y;

    if (!ob_backend->surface_thumbnail(c->window, THUMB_W, THUMB_H, &img))
        return;
    s = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, img.width,
                                   img.height);
    cairo_surface_flush(s);
    for (y = 0; y < img.height; ++y)
        memcpy(cairo_image_surface_get_data(s) +
               y * cairo_image_surface_get_stride(s),
               (const guchar*)img.data + y * img.stride, 4 * img.width);
    cairo_surface_mark_dirty(s);
    g_free((guint32*)img.data);
    if (!shots)
        shots = g_hash_table_new_full(g_direct_hash, g_direct_equal, NULL,
                                      (GDestroyNotify)cairo_surface_destroy);
    g_hash_table_insert(shots, c, s);
}

void shelf_client_hiding(ObClient *c)
{
    if (S.win && config_shelf_previews && !c->skip_taskbar) shot_take(c);
}

static void preview_stop(guint *id)
{
    if (*id) g_source_remove(*id);
    *id = 0;
}

static void preview_close(void)
{
    preview_stop(&P.open_id);
    preview_stop(&P.close_id);
    preview_stop(&P.live_id);
    if (P.win) ob_backend->canvas_free(P.win);
    P.win = 0;
    P.pin = NULL;
    P.client = NULL;
}

/* The tile's windows, in the order they were opened. FALSE without any. */
static gboolean preview_find(void)
{
    GList *it;

    if (!P.clients) P.clients = g_ptr_array_new();
    g_ptr_array_set_size(P.clients, 0);
    for (it = client_list; it; it = g_list_next(it)) {
        ObClient *c = it->data;
        if (!P.pin ? c == P.client :
            (listed(c) || (c->demands_attention && !c->skip_taskbar)) &&
            pin_matches(P.pin, c))
            g_ptr_array_add(P.clients, c);
    }
    return P.clients->len > 0;
}

static void preview_card(gint n, gint *x, gint *y)
{
    *x = CARD_PAD + (n % P.per_row) * (THUMB_W + 2 * CARD_PAD);
    *y = CARD_PAD + (n / P.per_row) * (THUMB_H + CARD_HEAD + 2 * CARD_PAD);
}

static void preview_paint(void)
{
    const gint s = P.margin, w = P.area.width, h = P.area.height;
    const gint ww = w + 2 * s, wh = h + 2 * s;
    const Material *m = S.m;
    cairo_surface_t *dst;
    cairo_t *cr;
    ObImage img;
    guint i;

    dst = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, ww, wh);
    cr = cairo_create(dst);
    cairo_set_antialias(cr, CAIRO_ANTIALIAS_BEST);
    if (s) {
        shadow(cr, s, s, w, h, ISLAND_R, 8, 22, -4, m->shadow, 0.34, ww, wh);
        shadow(cr, s, s, w, h, ISLAND_R, 1, 4, 0, m->shadow, 0.22, ww, wh);
    } else {
        set_rgb(cr, m->body, 1);
        cairo_paint(cr);
    }
    cairo_translate(cr, s, s);
    rrect(cr, 0, 0, w, h, s ? ISLAND_R : 0);
    set_rgb(cr, m->body, 1);
    cairo_fill(cr);
    rrect(cr, 0.5, 0.5, w - 1, h - 1, s ? ISLAND_R - 0.5 : 0);
    cairo_set_line_width(cr, 1);
    set_rgb(cr, m->stroke, m->stroke_a);
    cairo_stroke(cr);

    for (i = 0; i < P.clients->len; ++i) {
        ObClient *c = g_ptr_array_index(P.clients, i);
        cairo_surface_t *shot = shots ? g_hash_table_lookup(shots, c) : NULL;
        cairo_surface_t *icon = icon_scaled(c->icon_set, CARD_ICON, TILE,
                                            FALSE);
        gint x, y, tx;

        preview_card(i, &x, &y);
        if (P.hover == (gint)i) {
            rrect(cr, x, y, THUMB_W + 2 * CARD_PAD,
                  THUMB_H + CARD_HEAD + 2 * CARD_PAD, TILE_RADIUS);
            set_rgb(cr, m->hover, m->hover_a);
            cairo_fill(cr);
        }
        x += CARD_PAD;
        y += CARD_PAD;
        tx = x;
        if (icon) {
            cairo_set_source_surface(cr, icon, x,
                                     y + (CARD_HEAD - 8 - CARD_ICON) / 2);
            cairo_paint(cr);
            tx += CARD_ICON + 8;
        }
        menu_text(cr, c->title, ob_rr_theme->menu_font, RR_JUSTIFY_LEFT, tx,
                  y, x + THUMB_W - tx, CARD_HEAD - 8, m->ink, 1);
        y += CARD_HEAD;

        if (shot) {
            const gint pw = cairo_image_surface_get_width(shot);
            const gint ph = cairo_image_surface_get_height(shot);
            const gint px = x + (THUMB_W - pw) / 2;
            const gint py = y + (THUMB_H - ph) / 2;
            cairo_save(cr);
            rrect(cr, px, py, pw, ph, MIN(6, MIN(pw, ph) / 2.0));
            cairo_clip(cr);
            cairo_set_source_surface(cr, shot, px, py);
            cairo_paint(cr);
            cairo_restore(cr);
        } else {
            /* never seen: its icon, large */
            cairo_surface_t *big = icon_scaled(c->icon_set, 48, 48, FALSE);
            rrect(cr, x, y, THUMB_W, THUMB_H, 6);
            set_rgb(cr, m->ink, 0.06);
            cairo_fill(cr);
            if (big) {
                cairo_set_source_surface(cr, big, x + (THUMB_W - 48) / 2,
                                         y + (THUMB_H - 48) / 2);
                cairo_paint(cr);
            }
        }
    }
    cairo_destroy(cr);
    cairo_surface_flush(dst);
    img.data = (const guint32*)cairo_image_surface_get_data(dst);
    img.width = ww;
    img.height = wh;
    img.stride = cairo_image_surface_get_stride(dst);
    ob_backend->canvas_present(P.win, &img, NULL);
    cairo_surface_destroy(dst);
    ob_backend->flush(FALSE);
}

/* Show the windows of P's tile over it. FALSE when it has none. */
static gboolean preview_show(void)
{
    const Rect *mon =
        screen_physical_area_monitor(screen_monitor_primary(FALSE));
    const gint cw = THUMB_W + 2 * CARD_PAD;
    const gint ch = THUMB_H + CARD_HEAD + 2 * CARD_PAD;
    gint i, rows, middle = -1;
    Rect r;

    if (!S.ready || !S.shown || !S.tiles || !preview_find()) return FALSE;
    for (i = 0; i < (gint)S.tiles->len; ++i) {
        const Tile *t = &g_array_index(S.tiles, Tile, i);
        if (P.pin ? t->pin == P.pin : !t->pin && t->client == P.client)
            middle = S.wx + t->x + TILE / 2;
    }
    if (middle < 0) return FALSE;

    P.per_row = CLAMP((mon->width - 2 * CARD_PAD) / cw, 1,
                      (gint)P.clients->len);
    rows = MAX(1, (S.wy - mon->y - 2 * CARD_PAD) / ch);
    if ((gint)P.clients->len > rows * P.per_row)
        g_ptr_array_set_size(P.clients, rows * P.per_row);
    rows = (P.clients->len + P.per_row - 1) / P.per_row;
    P.area.width = P.per_row * cw + 2 * CARD_PAD;
    P.area.height = rows * ch + 2 * CARD_PAD;
    P.area.x = CLAMP(middle - P.area.width / 2, mon->x,
                     MAX(mon->x, mon->x + mon->width - P.area.width));
    P.area.y = S.wy + S.island_y - 8 - P.area.height;
    if (P.hover >= (gint)P.clients->len) P.hover = -1;

    for (i = 0; i < (gint)P.clients->len; ++i) {
        ObClient *c = g_ptr_array_index(P.clients, i);
        if (!c->iconic) shot_take(c);   /* else it may still be going */
    }
    if (!P.win) {
        P.win = (ObWindowId)ob_backend->canvas_new(
            OB_CANVAS_POPUP, OB_SURFACE_NONE, OB_CANVAS_INPUT_PRESS |
            OB_CANVAS_INPUT_MOTION | OB_CANVAS_INPUT_CROSSING |
            OB_CANVAS_ALPHA);
        P.margin = ob_backend->canvas_has_alpha(P.win) ? CARD_SHADOW : 0;
    }
    paint_place(P.win, P.area.x - P.margin, P.area.y - P.margin,
                P.area.width + 2 * P.margin, P.area.height + 2 * P.margin);
    RECT_SET(r, P.margin, P.margin, P.area.width, P.area.height);
    ob_backend->canvas_set_input(P.win, &r, 1);
    preview_paint();
    ob_backend->canvas_show(P.win, TRUE);
    return TRUE;
}

static gboolean preview_live(gpointer data)
{
    gint x, y;

    /* should the pointer have left unseen */
    if (!P.close_id && (!ob_backend->pointer_position(&x, &y) ||
                        (!RECT_CONTAINS(P.area, x, y) && S.hover < 1)))
    {
        P.live_id = 0;
        preview_close();
        return FALSE;
    }
    if (preview_show()) return TRUE;
    P.live_id = 0;
    preview_close();
    return FALSE;
}

static gboolean preview_open(gpointer data)
{
    P.open_id = 0;
    P.hover = -1;
    if (!preview_show()) preview_close();
    else if (!P.live_id)
        P.live_id = g_timeout_add(LIVE_MS, preview_live, NULL);
    return FALSE;
}

static gboolean preview_leave(gpointer data)
{
    P.close_id = 0;
    preview_close();
    return FALSE;
}

/* The pointer is on another tile, or on none (NULL) */
static void preview_hover(const Tile *t)
{
    preview_stop(&P.open_id);
    if (!config_shelf_previews || !t || !t->client) {
        if (P.win && !P.close_id)
            P.close_id = g_timeout_add(CLOSE_MS, preview_leave, NULL);
        return;
    }
    preview_stop(&P.close_id);
    if (P.win && P.pin == t->pin && (t->pin || P.client == t->client)) return;
    P.pin = t->pin;
    P.client = t->pin ? NULL : t->client;
    /* at once from one tile to the next */
    if (P.win) preview_open(NULL);
    else P.open_id = g_timeout_add(OPEN_MS, preview_open, NULL);
}

static void preview_input(const ObInputEvent *e)
{
    gint i, n = -1;

    for (i = 0; i < (gint)P.clients->len; ++i) {
        gint x, y;
        preview_card(i, &x, &y);
        x += P.margin;
        y += P.margin;
        if (e->x >= x && e->x < x + THUMB_W + 2 * CARD_PAD && e->y >= y &&
            e->y < y + THUMB_H + CARD_HEAD + 2 * CARD_PAD) n = i;
    }
    switch (e->type) {
    case OB_INPUT_LEAVE:
        n = -1;
        if (!P.close_id)
            P.close_id = g_timeout_add(CLOSE_MS, preview_leave, NULL);
        break;
    case OB_INPUT_ENTER:
    case OB_INPUT_MOTION:
        preview_stop(&P.close_id);
        break;
    case OB_INPUT_BUTTON_PRESS:
        if (e->button == 1 && n >= 0) {
            ObClient *c = g_ptr_array_index(P.clients, n);
            preview_close();
            client_activate(c, TRUE, listed(c), TRUE, TRUE, TRUE);
            return;
        }
        break;
    default:
        break;
    }
    if (n != P.hover) { P.hover = n; preview_paint(); }
}

static void preview_client_gone(ObClient *c, gpointer data)
{
    if (shots) g_hash_table_remove(shots, c);
    if (P.client == c) preview_close();
    else if (P.win && P.clients && g_ptr_array_remove(P.clients, c)) {
        /* the window's are on their way out of client_list: draw what is
           left when that is done */
        if (!P.clients->len) preview_close();
        else {
            preview_stop(&P.open_id);
            P.open_id = g_timeout_add(0, preview_open, NULL);
        }
    }
}

static const Material *chosen_material(void)
{
    const Material *m;

    if (config_shelf_material &&
        !g_ascii_strcasecmp(config_shelf_material, "light"))
        m = &mat_light;
    else if (config_shelf_material &&
             !g_ascii_strcasecmp(config_shelf_material, "dark"))
        m = &mat_dark;
    else
        m = theme_material();
    return override_material(m);
}

void shelf_colours(gdouble body[3], gdouble ink[3], gdouble accent[3])
{
    const Material *m = S.m ? S.m : chosen_material();

    body[0] = m->body.r; body[1] = m->body.g; body[2] = m->body.b;
    ink[0] = m->ink.r; ink[1] = m->ink.g; ink[2] = m->ink.b;
    accent[0] = m->accent.r; accent[1] = m->accent.g; accent[2] = m->accent.b;
}

void shelf_startup(gboolean reconfig)
{
    memset(&S, 0, sizeof S);
    S.hover = -1;
    STRUT_PARTIAL_SET(shelf_strut, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
    if (!config_shelf_enabled) {
        tray_shutdown();
        notify_shutdown();
        return;
    }

    S.m = chosen_material();
    if (g_getenv("OB_SHELF_DEBUG")) dump_material(S.m);

    /* drawn with real alpha when a compositor runs, else over a copy of the
       wallpaper */
    S.win = (ObWindowId)ob_backend->canvas_new(OB_CANVAS_PANEL, OB_SURFACE_NONE,
                                           OB_CANVAS_INPUT_BUTTONS |
                                           OB_CANVAS_INPUT_MOTION |
                                           OB_CANVAS_INPUT_CROSSING |
                                           OB_CANVAS_ALPHA);
    S.argb = ob_backend->canvas_has_alpha(S.win);
    if (S.argb && config_shelf_opacity < 100) {
        const Rect none = { 0, 0, 0, 0 };
        gint i;
        for (i = 0; i < ISLANDS; ++i) {
            S.backs[i] = (ObWindowId)ob_backend->canvas_new(
                OB_CANVAS_BACKDROP, OB_SURFACE_NONE, OB_CANVAS_ALPHA);
            ob_backend->canvas_fill(S.backs[i], 0);
            ob_backend->canvas_set_input(S.backs[i], &none, 0);
        }
    }
    client_add_destroy_notify(preview_client_gone, NULL);
    load_pin_icons();
    start_feeds();
    if (config_shelf_tray) tray_startup();
    else tray_shutdown();
    if (config_shelf_attention && config_shelf_notifications) notify_startup();
    else notify_shutdown();
    layout();
    paint_place(S.win, S.wx, S.wy, S.ww, S.wh);
    shape_input();
    screen_update_areas();
    resnap(1200);
    if (S.argb) snap_cb(NULL);
    S.tick_id = g_timeout_add(TICK_MS, tick, NULL);
}

void shelf_shutdown(gboolean reconfig)
{
    gint i;

    if (!S.win) return;
    /* kept when only the configuration is read again: the applications
       would have to register once more */
    if (!reconfig) { tray_shutdown(); notify_shutdown(); }
    preview_close();
    if (P.clients) g_ptr_array_free(P.clients, TRUE);
    memset(&P, 0, sizeof P);
    client_remove_destroy_notify(preview_client_gone);
    if (shots && (!reconfig || !config_shelf_previews)) {
        g_hash_table_destroy(shots);
        shots = NULL;
    }
    if (S.tick_id) g_source_remove(S.tick_id);
    if (S.snap_id) g_source_remove(S.snap_id);
    if (S.anim_id) g_source_remove(S.anim_id);
    if (S.base) cairo_surface_destroy(S.base);
    g_slist_free_full(S.alerts, (GDestroyNotify)alert_free);
    g_slist_free_full(S.starts, start_free);
    ob_backend->canvas_free(S.win);
    for (i = 0; i < ISLANDS; ++i)
        if (S.backs[i]) ob_backend->canvas_free(S.backs[i]);
    if (S.bg) cairo_surface_destroy(S.bg);
    if (S.islands) cairo_surface_destroy(S.islands);
    if (S.icons) g_hash_table_destroy(S.icons);
    if (S.guests) g_hash_table_destroy(S.guests);
    if (S.tiles) g_array_free(S.tiles, TRUE);
    if (sys_cmds) { g_ptr_array_free(sys_cmds, TRUE); sys_cmds = NULL; }
    stop_feeds();
    unload_pin_icons();
    g_free(S.sig);
    STRUT_PARTIAL_SET(shelf_strut, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
    memset(&S, 0, sizeof S);
}

/* ---- events --------------------------------------------------------------- */

static gint hit(gint x, gint y)
{
    gint i;
    if (S.kitty_w && x >= S.kitty_x && x < S.kitty_x + S.kitty_w &&
        y >= S.island_y && y < S.island_y + ISLAND_H)
        return HIT_KITTY;
    if (S.media_w && y >= S.island_y + (ISLAND_H - BTN) / 2 &&
        y < S.island_y + (ISLAND_H + BTN) / 2) {
        gint bx = S.media_x + PAD + ART + 12 + S.text_w + 16;
        for (i = 0; i < 3; ++i)
            if (x >= bx + i * (BTN + BTN_GAP) &&
                x < bx + i * (BTN + BTN_GAP) + BTN)
                return HIT_PREV - i;
    }
    if (y >= S.island_y + PAD && y < S.island_y + PAD + TILE) {
        gint cw = col_w();
        gint gx = S.status_x + PAD + S.clock_w + DIVIDER_W;
        if (x >= gx && x < gx + tray_w())
            return HIT_TRAY - (x - gx) / TRAY_W;
        gx += tray_w();
        if (S.batt_pct >= 0) {
            if (x >= gx && x < gx + cw) return HIT_BATT;
            gx += cw;
        }
        if (S.lan) {
            if (x >= gx && x < gx + lan_w()) return HIT_LAN;
            gx += lan_w();
        }
        for (i = S.show_net ? 0 : 1; i < 3; ++i, gx += cw)
            if (x >= gx && x < gx + cw)
                return HIT_NET - i;
    }
    if (y < S.island_y + PAD || y >= S.island_y + PAD + TILE) return -1;
    if (x >= S.dock_x + PAD && x < S.dock_x + PAD + TILE) return 0;
    for (i = 0; i < (gint)S.tiles->len; ++i) {
        Tile *t = &g_array_index(S.tiles, Tile, i);
        if (x >= t->x && x < t->x + TILE) return i + 1;
    }
    return -1;
}

/* The menu is not "user positioned": Openbox then keeps it on screen, which
   from the bottom edge means opening upwards. */
static void show_menu(const gchar *name, gint rx, gint ry, ObClient *c)
{
    GravityPoint pos = { { 0, }, };
    pos.x.pos = rx;
    pos.y.pos = ry;
    /* opened by the pointer: nothing is selected, so a menu's info line is
       not shown as if it were picked */
    menu_show((gchar*)name, &pos, screen_monitor_primary(FALSE), TRUE, FALSE,
              c);
}

/* ---- pinning from the dock ------------------------------------------------ */

#define SHELF_MENU_NAME "shelf-menu"
enum { SM_PIN = 1, SM_UNPIN, SM_WINDOW, SM_OPEN };
#define SM_COMMAND  100   /* ids from here run sys_cmds[id - SM_COMMAND] */

static ObMenu *shelf_menu;
static ObShelfPin *menu_pin;     /* the tile the menu was opened on */
static ObClient   *menu_client;

/* One pin per line: name|icon|command|class. '|' and newlines can not be
   part of a field. */
static void clean_field(GString *g, const gchar *f)
{
    for (; f && *f; ++f)
        g_string_append_c(g, *f == '|' || *f == '\n' ? ' ' : *f);
}

static void save_pins(void)
{
    GString *g;
    GSList *it;
    gchar *dir;

    if (!config_shelf_pins_file || !*config_shelf_pins_file) return;
    g = g_string_new("# name|icon|command|class, written by the shelf\n");
    for (it = config_shelf_pins; it; it = g_slist_next(it)) {
        ObShelfPin *p = it->data;
        clean_field(g, p->name);    g_string_append_c(g, '|');
        clean_field(g, p->icon);    g_string_append_c(g, '|');
        clean_field(g, p->command); g_string_append_c(g, '|');
        clean_field(g, p->wmclass); g_string_append_c(g, '\n');
    }
    dir = g_path_get_dirname(config_shelf_pins_file);
    g_mkdir_with_parents(dir, 0755);
    g_free(dir);
    if (!g_file_set_contents(config_shelf_pins_file, g->str, g->len, NULL))
        g_message("Failed to write the shelf pins to %s",
                  config_shelf_pins_file);
    g_string_free(g, TRUE);
}

static void pins_changed(void)
{
    save_pins();
    S.pins_rev++;
    g_free(S.sig);
    S.sig = NULL;   /* repaint on the next tick */
}

/* The window's command line, to start it again: every argument, quoted. The
   first one alone when the line is long or the process is gone. */
static gchar *client_command(const ObClient *c, gchar **exe)
{
    gchar *path = g_strdup_printf("/proc/%d/cmdline", (gint)c->pid);
    gchar *data = NULL;
    gsize len = 0, off;
    GString *cmd = NULL;

    if (c->pid > 0 && g_file_get_contents(path, &data, &len, NULL) && len &&
        *data) {
        cmd = g_string_new(NULL);
        *exe = g_strdup(data);
        for (off = 0; off < len; off += strlen(data + off) + 1) {
            gchar *q = g_shell_quote(data + off);
            if (cmd->len) {
                if (cmd->len + strlen(q) > 480) { g_free(q); break; }
                g_string_append_c(cmd, ' ');
            }
            g_string_append(cmd, q);
            g_free(q);
        }
    }
    g_free(data);
    g_free(path);
    if (!cmd) {
        gchar *low = g_ascii_strdown(c->class ? c->class : c->name, -1);
        *exe = g_strdup(low);
        return low;
    }
    return g_string_free(cmd, FALSE);
}

/* How well a desktop file's name fits a window: as a whole, or the last part
   of one such as org.example.Editor */
static gint desktop_id_fits(const gchar *id, const gchar *name)
{
    const gchar *last = strrchr(id, '.');

    if (!name || !*name) return 0;
    if (!g_ascii_strcasecmp(id, name)) return 2;
    return last && !g_ascii_strcasecmp(last + 1, name) ? 1 : 0;
}

/* The command of the window's application by its desktop file, or NULL: the
   one that says the window's class is its own, else the one called like it.
   A process can't always be started again by its command line; one in a
   sandbox only knows its own side of it. Reads them all: only for a click. */
static gchar *desktop_command(const ObClient *c)
{
    const gchar *const *sys = g_get_system_data_dirs();
    gchar *best = NULL;
    gint i, best_fit = 0;

    /* the user's own first, which stand for the system's */
    for (i = -1; i < 0 || sys[i]; ++i) {
        gchar *path = g_build_filename(i < 0 ? g_get_user_data_dir() : sys[i],
                                       "applications", NULL);
        GDir *dir = g_dir_open(path, 0, NULL);
        const gchar *f;

        while (dir && (f = g_dir_read_name(dir))) {
            GKeyFile *kf;
            gchar *file, *id, *wm, *exec;
            gint fit;

            if (!g_str_has_suffix(f, ".desktop")) continue;
            id = g_strndup(f, strlen(f) - strlen(".desktop"));
            file = g_build_filename(path, f, NULL);
            kf = g_key_file_new();
            if (g_key_file_load_from_file(kf, file, G_KEY_FILE_NONE, NULL)) {
                wm = g_key_file_get_string(kf, "Desktop Entry",
                                           "StartupWMClass", NULL);
                fit = MAX(desktop_id_fits(id, c->class),
                          desktop_id_fits(id, c->name));
                if (wm && *wm &&
                    ((c->class && !g_ascii_strcasecmp(wm, c->class)) ||
                     (c->name && !g_ascii_strcasecmp(wm, c->name))))
                    fit += 3;
                if (fit > best_fit &&
                    !g_key_file_get_boolean(kf, "Desktop Entry", "Terminal",
                                            NULL) &&
                    (exec = g_key_file_get_string(kf, "Desktop Entry", "Exec",
                                                  NULL)))
                {
                    g_free(best);
                    best = plain_command(exec);
                    best_fit = fit;
                    g_free(exec);
                }
                g_free(wm);
            }
            g_key_file_free(kf);
            g_free(file);
            g_free(id);
        }
        if (dir) g_dir_close(dir);
        g_free(path);
    }
    if (best && !*best) { g_free(best); best = NULL; }
    return best;
}

/* What starts the tile's application once more */
static gchar *tile_command(const Tile *t)
{
    const Guest *g;
    gchar *cmd, *exe = NULL;

    if (t->pin) return g_strdup(t->pin->command);
    if ((g = guest_of(t->client)) && *g->command) return g_strdup(g->command);
    if ((cmd = desktop_command(t->client))) return cmd;
    cmd = client_command(t->client, &exe);
    g_free(exe);
    return cmd;
}

static void pin_client(ObClient *c)
{
    ObShelfPin *p;
    gchar *low, *base, *file, *cmd, *exe = NULL;
    const Guest *g;

    if (!c || pinned(c)) return;
    g = guest_of(c);
    if (g && !*g->command) g = NULL;
    p = g_slice_new0(ObShelfPin);
    p->command = g ? g_strdup(g->command) : client_command(c, &exe);
    if (!g && (cmd = desktop_command(c))) {
        g_free(p->command);
        p->command = cmd;
    }
    p->wmclass = g_strdup(g || !c->class ? c->name : c->class);
    p->name = g_strdup(g && g->name ? g->name : p->wmclass);
    low = g && g->icon ? g_strdup(g->icon) : g_ascii_strdown(p->wmclass, -1);
    base = g_path_get_basename(exe ? exe : p->wmclass);
    g_free(exe);
    /* the icon is the first of the class and the command that the theme has */
    file = find_icon_file(low);
    if (file) p->icon = g_strdup(low);
    else {
        g_free(file);
        file = find_icon_file(base);
        p->icon = g_strdup(file ? base : low);
    }
    g_free(file);
    g_free(low);
    g_free(base);
    config_shelf_pins = g_slist_append(config_shelf_pins, p);
    {
        gchar *f = find_icon_file(p->icon);
        RrImage *im = f ? RrImageNewFromName(ob_rr_icons, f) : NULL;
        g_free(f);
        g_hash_table_insert(S.pin_icons, p, im);
    }
    pins_changed();
}

static void unpin(ObShelfPin *p)
{
    RrImage *im;
    GSList *it;

    if (!p || !g_slist_find(config_shelf_pins, p)) return;
    for (it = S.starts; it; it = g_slist_next(it))
        if (((Start*)it->data)->pin == p) {
            start_free(it->data);
            S.starts = g_slist_delete_link(S.starts, it);
            break;
        }
    config_shelf_pins = g_slist_remove(config_shelf_pins, p);
    if ((im = g_hash_table_lookup(S.pin_icons, p))) RrImageUnref(im);
    g_hash_table_remove(S.pin_icons, p);
    g_free(p->name);
    g_free(p->icon);
    g_free(p->command);
    g_free(p->wmclass);
    g_slice_free(ObShelfPin, p);
    pins_changed();
}

static void shelf_menu_execute(ObMenuEntry *e, ObMenuFrame *f, ObClient *c,
                               guint state, gpointer data)
{
    if (!S.win) return;
    switch (e->id) {
    case SM_PIN:   pin_client(menu_client); break;
    case SM_UNPIN: unpin(menu_pin); break;
    case SM_OPEN:
        if (g_slist_find(config_shelf_pins, menu_pin)) start_pin(menu_pin);
        break;
    default:
        if (e->id >= SM_COMMAND && sys_cmds &&
            (guint)(e->id - SM_COMMAND) < sys_cmds->len)
        {
            launch(g_ptr_array_index(sys_cmds, e->id - SM_COMMAND));
            g_timeout_add(700, refresh_status_later, NULL);
        }
    }
    menu_pin = NULL;
    menu_client = NULL;
    menu_frame_hide_all();
}

/* Above the tile that was clicked: below it would be under the shelf */
static void shelf_menu_place(ObMenuFrame *frame, gint *x, gint *y,
                             gboolean mouse, gpointer data)
{
    gint dx, dy;

    *y -= frame->area.height;
    menu_frame_move_on_screen(frame, *x, *y, &dx, &dy);
    *x += dx;
    *y += dy;
}

gint shelf_menu_limit(void)
{
    if (!S.win || !S.shown) return -1;
    return S.wy + S.island_y - 8;
}

/* the text of a menu entry, in the theme's font, laid out in a box */
static void menu_text(cairo_t *cr, const gchar *text, const RrFont *font,
                      RrJustify justify, gdouble x, gdouble y, gdouble w,
                      gdouble h, Rgb c, gdouble alpha)
{
    PangoLayout *l;
    gint lw, lh;

    if (!text || !*text || w <= 0) return;
    l = pango_cairo_create_layout(cr);
    pango_layout_set_font_description(l, font->font_desc);
    pango_layout_set_text(l, text, -1);
    pango_layout_set_ellipsize(l, PANGO_ELLIPSIZE_END);
    pango_layout_set_width(l, (gint)(w * PANGO_SCALE));
    pango_layout_set_alignment(l, justify == RR_JUSTIFY_CENTER ?
                               PANGO_ALIGN_CENTER : justify == RR_JUSTIFY_RIGHT ?
                               PANGO_ALIGN_RIGHT : PANGO_ALIGN_LEFT);
    pango_layout_get_pixel_size(l, &lw, &lh);
    set_rgb(cr, c, alpha);
    cairo_move_to(cr, x, y + floor((h - lh) / 2.0));
    pango_cairo_show_layout(cr, l);
    g_object_unref(l);
}

/* a 1-bit mask of the theme (the client menu's glyphs), centred in a box */
static void menu_mask(cairo_t *cr, const RrPixmapMask *m, gdouble x,
                      gdouble y, gdouble size, Rgb c, gdouble alpha)
{
    gint i, j, stride;
    gdouble ox, oy;

    if (!m || !m->data) return;
    stride = (m->width + 7) / 8;
    ox = floor(x + (size - m->width) / 2.0);
    oy = floor(y + (size - m->height) / 2.0);
    set_rgb(cr, c, alpha);
    for (j = 0; j < m->height; ++j)
        for (i = 0; i < m->width; ++i)
            if (m->data[j * stride + i / 8] & (1 << (i % 8)))
                cairo_rectangle(cr, ox + i, oy + j, 1, 1);
    cairo_fill(cr);
}

void shelf_menu_paint(ObMenuFrame *f)
{
    const RrTheme *t = ob_rr_theme;
    gint w = f->area.width, h = f->area.height, b = t->mbwidth;
    gint s = f->shadow, ww = w + 2 * s, wh = h + 2 * s;
    gint pad = MENU_ITEM_PADDING;
    gdouble r = MIN(config_shelf_menu_radius, MIN(w, h) / 2.0);
    gdouble ir = CLAMP(r - config_shelf_menu_padding, 4, 8);
    Fill bg = rr_fill(t->a_menu), sel = rr_fill(t->a_menu_selected);
    Rgb bgm = fill_mean(&bg), selm = fill_mean(&sel);
    Rgb ink = readable(rr_rgb(t->menu_color), bgm, 4.5);
    cairo_surface_t *dst;
    ObImage img;
    cairo_t *cr;
    GList *it;

    if (w <= 0 || h <= 0) return;
    dst = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, ww, wh);
    cr = cairo_create(dst);
    cairo_set_antialias(cr, CAIRO_ANTIALIAS_BEST);
    cairo_set_operator(cr, CAIRO_OPERATOR_SOURCE);
    cairo_set_source_rgba(cr, 0, 0, 0, 0);
    cairo_paint(cr);
    cairo_set_operator(cr, CAIRO_OPERATOR_OVER);

    /* a soft shadow like the islands': a wide one and a close one */
    if (s) {
        shadow(cr, s, s, w, h, r, 8, 22, -4, mat_dark.shadow, 0.34, ww, wh);
        shadow(cr, s, s, w, h, r, 1, 4, 0, mat_dark.shadow, 0.22, ww, wh);
    }
    cairo_translate(cr, s, s);

    /* the box: the border, then the background inside it; the background
       has the size of the items' own, so gradients line up */
    if (b > 0) {
        rrect(cr, 0, 0, w, h, r);
        set_rgb(cr, rr_rgb(t->menu_border_color), 1);
        cairo_fill(cr);
    }
    rrect(cr, b, b, w - 2 * b, h - 2 * b, MAX(r - b, 0));
    fill_source(cr, &bg, b, b, w - 2 * b, h - 2 * b, 1);
    cairo_fill(cr);
    if (b == 0) {
        rrect(cr, 0.5, 0.5, w - 1, h - 1, MAX(r - 0.5, 0));
        cairo_set_line_width(cr, 1);
        set_rgb(cr, ink, 0.12);
        cairo_stroke(cr);
    }

    for (it = f->entries; it; it = g_list_next(it)) {
        ObMenuEntryFrame *e = it->data;
        ObMenuEntry *me = e->entry;
        gdouble ex = b + e->area.x, ey = b + e->area.y;
        gdouble ew = e->area.width, eh = e->area.height;
        gboolean selected = e == f->selected, enabled = TRUE;
        const gchar *label = NULL;
        Rgb c;
        gdouble isz, calpha;

        if (me->type == OB_MENU_ENTRY_TYPE_SEPARATOR) {
            if (me->data.separator.label) {
                /* a title: quiet text on the menu, not a box */
                menu_text(cr, me->data.separator.label, t->menu_title_font,
                          t->a_menu_text_title->texture[0].data.text.justify,
                          ex + pad + 2, ey, ew - 2 * pad - 4, eh, ink, 0.55);
            } else {
                cairo_rectangle(cr, ex + pad + 2, floor(ey + eh / 2.0),
                                ew - 2 * pad - 4, 1);
                set_rgb(cr, ink, 0.14);
                cairo_fill(cr);
            }
            continue;
        }

        if (me->type == OB_MENU_ENTRY_TYPE_NORMAL) {
            enabled = me->data.normal.enabled;
            label = me->data.normal.label;
        } else if (me->data.submenu.submenu) {
            label = me->data.submenu.submenu->title;
        }
        if (selected && enabled) {
            rrect(cr, ex, ey, ew, eh, MIN(ir, eh / 2.0));
            fill_source(cr, &sel, ex, ey, ew, eh, 1);
            cairo_fill(cr);
        }
        /* the theme's colours, as long as they read on what is under them;
           a disabled entry that would vanish is the text, dimmed */
        {
            gdouble alpha = 1;
            if (!enabled) {
                c = rr_rgb(t->menu_disabled_color);
                if (contrast(c, bgm) < 3.0) { c = ink; alpha = 0.45; }
            } else if (selected) {
                c = readable(rr_rgb(t->menu_selected_color), selm, 4.5);
            } else {
                c = ink;
            }
            calpha = alpha;
        }

        isz = eh - f->item_margin.top - f->item_margin.bottom;
        if (me->data.normal.icon) {
            cairo_surface_t *ic = icon_surface(me->data.normal.icon, TILE);
            if (ic) {
                gint iw = cairo_image_surface_get_width(ic);
                gint ih = cairo_image_surface_get_height(ic);
                cairo_save(cr);
                cairo_translate(cr, ex + pad, ey + f->item_margin.top);
                cairo_scale(cr, isz / iw, isz / ih);
                cairo_set_source_surface(cr, ic, 0, 0);
                cairo_pattern_set_filter(cairo_get_source(cr),
                                         CAIRO_FILTER_BEST);
                cairo_paint_with_alpha(cr, enabled ?
                                       me->data.normal.icon_alpha / 255.0 :
                                       0.5);
                cairo_restore(cr);
                cairo_surface_destroy(ic);
            }
        } else if (me->type == OB_MENU_ENTRY_TYPE_NORMAL &&
                   me->data.normal.mask) {
            menu_mask(cr, me->data.normal.mask, ex + pad,
                      ey + f->item_margin.top, isz, c, calpha);
        }

        menu_text(cr, label, t->menu_font, RR_JUSTIFY_LEFT, ex + f->text_x,
                  ey, f->text_w - (me->type == OB_MENU_ENTRY_TYPE_SUBMENU ?
                                   eh : 0), eh, c, calpha);

        if (me->type == OB_MENU_ENTRY_TYPE_SUBMENU) {
            /* the arrow: a small chevron at the right end */
            gdouble ax = ex + ew - pad - 6, ay = ey + eh / 2.0;
            cairo_new_path(cr);
            cairo_move_to(cr, ax - 2.5, ay - 4.5);
            cairo_line_to(cr, ax + 2, ay);
            cairo_line_to(cr, ax - 2.5, ay + 4.5);
            cairo_set_line_width(cr, 1.6);
            cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
            cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
            set_rgb(cr, c, 0.8 * calpha);
            cairo_stroke(cr);
        }
    }

    cairo_destroy(cr);
    cairo_surface_flush(dst);
    img.data = (const guint32*)cairo_image_surface_get_data(dst);
    img.width = ww;
    img.height = wh;
    img.stride = cairo_image_surface_get_stride(dst);
    ob_backend->canvas_present(f->window, &img, NULL);
    cairo_surface_destroy(dst);
}

void shelf_menu_open(ObMenu *menu, gint x)
{
    if (!S.win) return;
    menu_set_place_func(menu, shelf_menu_place);
    show_menu(menu->name, x, S.wy + S.island_y - MENU_GAP, NULL);
}

void shelf_menu_startup(void)
{
    shelf_menu = menu_new(SHELF_MENU_NAME, "Dock", FALSE, NULL);
    menu_set_execute_func(shelf_menu, shelf_menu_execute);
    menu_set_place_func(shelf_menu, shelf_menu_place);
}

/* ---- the status glyphs' menus --------------------------------------------- */

static void sys_menu_begin(void)
{
    menu_clear_entries(shelf_menu);
    menu_pin = NULL;
    menu_client = NULL;
    if (sys_cmds) g_ptr_array_free(sys_cmds, TRUE);
    sys_cmds = g_ptr_array_new_with_free_func(g_free);
}

static void sys_menu_add(const gchar *label, const gchar *command,
                         gboolean enabled)
{
    ObMenuEntry *e;
    gint id = SM_COMMAND + sys_cmds->len;

    g_ptr_array_add(sys_cmds, g_strdup(command ? command : ""));
    e = menu_add_normal(shelf_menu, id, label, NULL, FALSE);
    e->data.normal.enabled = enabled && command;
}

/* A line that only informs: a title, never a selectable entry */
static void sys_menu_info(const gchar *label)
{
    menu_add_separator(shelf_menu, -1, label);
}

static gchar *replace_all(const gchar *s, const gchar *what, const gchar *with)
{
    gchar **parts = g_strsplit(s, what, -1);
    gchar *r = g_strjoinv(with, parts);
    g_strfreev(parts);
    return r;
}

/* "in-use:name" lines; a ':' in the name is escaped with a backslash */
static void network_menu(void)
{
    gchar *argv[] = { "/bin/sh", "-c", config_shelf_network->list, NULL };
    gchar *out = NULL, **lines;
    GHashTable *seen = g_hash_table_new_full(g_str_hash, g_str_equal, g_free,
                                             NULL);
    gint i, n = 0;

    g_spawn_sync(NULL, argv, NULL, G_SPAWN_STDERR_TO_DEV_NULL, NULL, NULL,
                 &out, NULL, NULL, NULL);
    lines = g_strsplit(out ? out : "", "\n", -1);
    for (i = 0; lines[i] && n < 20; ++i) {
        gchar *colon = strchr(lines[i], ':');
        gboolean active;
        GString *name;
        gchar *c, *label, *cmd = NULL, *q, *signal = NULL, *secure = NULL;

        if (!colon || !colon[1]) continue;
        active = lines[i][0] == '*';
        name = g_string_new(NULL);
        c = colon + 1;
        /* "in-use:signal:name" when the command prints the signal too */
        {
            gchar *e = c;
            while (g_ascii_isdigit(*e)) ++e;
            if (e > c && *e == ':' && e[1]) {
                signal = g_strndup(c, e - c);
                c = e + 1;
            }
        }
        /* a ':' that is not escaped now ends the security column */
        {
            gchar *e = c;
            while (*e && *e != ':') { if (*e == '\\' && e[1]) ++e; ++e; }
            if (signal && *e == ':' && e[1]) {
                secure = g_strndup(c, e - c);
                c = e + 1;
            }
        }
        for (; *c; ++c) {
            if (*c == '\\' && c[1]) ++c;
            g_string_append_c(name, *c);
        }
        if (g_hash_table_contains(seen, name->str)) {
            g_string_free(name, TRUE);
            g_free(signal);
            g_free(secure);
            continue;
        }
        g_hash_table_add(seen, g_strdup(name->str));
        label = g_strdup_printf("%s%s%s%s%s", active ? "\342\234\223 " : "",
                                name->str, signal ? "   " : "",
                                signal ? signal : "", signal ? "%" : "");
        g_free(signal);
        if (config_shelf_network->connect && !active) {
            gboolean locked = secure && *secure && strcmp(secure, "--") &&
                              config_shelf_network->secured &&
                              config_shelf_network->password;
            q = g_shell_quote(name->str);
            if (locked) {
                /* ask first; the answer reaches the command as "$pw" */
                gchar *t = replace_all(config_shelf_network->secured, "%p",
                                       "\"$pw\""), *c2 = replace_all(t, "%s", q);
                cmd = g_strdup_printf("pw=$(%s) || exit 0; %s",
                                      config_shelf_network->password, c2);
                g_free(t);
                g_free(c2);
            } else {
                cmd = replace_all(config_shelf_network->connect, "%s", q);
            }
            g_free(q);
        }
        g_free(secure);
        sys_menu_add(label, cmd, TRUE);
        g_free(label);
        g_free(cmd);
        g_string_free(name, TRUE);
        ++n;
    }
    if (!n) sys_menu_info("No networks found");
    g_strfreev(lines);
    g_free(out);
    g_hash_table_destroy(seen);
}

/* Level (when the config can print it) and the steps of the volume */
static void volume_menu(void)
{
    ObShelfVolume *v = config_shelf_volume;

    if (v->level) {
        gchar *argv[] = { "/bin/sh", "-c", v->level, NULL };
        gchar *out = NULL, *l;
        g_spawn_sync(NULL, argv, NULL, G_SPAWN_STDERR_TO_DEV_NULL, NULL, NULL,
                     &out, NULL, NULL, NULL);
        if (out) g_strstrip(out);
        l = g_strdup_printf("Volume %s", out && *out ? out : "unknown");
        sys_menu_info(l);
        g_free(l);
        g_free(out);
    }
    if (v->up) sys_menu_add("Louder", v->up, TRUE);
    if (v->down) sys_menu_add("Quieter", v->down, TRUE);
    if (v->toggle) sys_menu_add("Mute / unmute", v->toggle, TRUE);
}

static void lan_menu(void)
{
    guint64 mbit = lan_count(S.lan, "speed");
    struct ifaddrs *all = NULL, *it;
    gchar *l;

    /* a card that doesn't know its speed says -1 */
    if (mbit && mbit < 1000000)
        l = g_strdup_printf("%s, %" G_GUINT64_FORMAT " Mb/s", S.lan, mbit);
    else
        l = g_strdup(S.lan);
    sys_menu_info(l);
    g_free(l);
    if (getifaddrs(&all)) return;
    for (it = all; it; it = it->ifa_next) {
        gchar ip[INET_ADDRSTRLEN];
        if (it->ifa_addr && it->ifa_addr->sa_family == AF_INET &&
            !strcmp(it->ifa_name, S.lan) &&
            inet_ntop(AF_INET,
                      &((struct sockaddr_in*)it->ifa_addr)->sin_addr,
                      ip, sizeof ip))
            sys_menu_info(ip);
    }
    freeifaddrs(all);
}

static void show_status_menu(gint h, gint rx, gint ry)
{
    GSList *it;

    if (!shelf_menu) return;
    if (h == HIT_NET && config_shelf_network) {
        sys_menu_begin();
        network_menu();
    } else if (h == HIT_VOL && config_shelf_volume) {
        sys_menu_begin();
        volume_menu();
    } else if (h == HIT_POWER && config_shelf_power) {
        sys_menu_begin();
        for (it = config_shelf_power; it; it = g_slist_next(it)) {
            ObShelfPower *p = it->data;
            sys_menu_add(p->name, p->command, TRUE);
        }
    } else if (h == HIT_LAN && S.lan) {
        sys_menu_begin();
        lan_menu();
    } else if (h == HIT_BATT && S.batt_pct >= 0) {
        gchar *l;
        sys_menu_begin();
        l = g_strdup_printf("%d%%, %s", S.batt_pct,
                            S.batt_charging ? "charging" : "on battery");
        sys_menu_info(l);
        g_free(l);
    } else {
        return;
    }
    show_menu(SHELF_MENU_NAME, rx, ry, NULL);
}

static void show_tile_menu(Tile *t, gint rx, gint ry)
{
    gchar *cmd;

    if (!shelf_menu) return;
    sys_menu_begin();
    menu_pin = t->pin;
    menu_client = t->client;
    if (t->client) {
        cmd = tile_command(t);
        sys_menu_add(_("New window"), cmd, *cmd);
        g_free(cmd);
    } else
        menu_add_normal(shelf_menu, SM_OPEN, _("Open"), NULL, FALSE);
    if (t->pin)
        menu_add_normal(shelf_menu, SM_UNPIN, _("Unpin from dock"), NULL, FALSE);
    else
        menu_add_normal(shelf_menu, SM_PIN, _("Pin to dock"), NULL, FALSE);
    if (t->client) {
        menu_add_separator(shelf_menu, -1, NULL);
        menu_add_submenu(shelf_menu, SM_WINDOW, "client-menu");
    }
    show_menu(SHELF_MENU_NAME, rx, ry, t->client);
}

/* Left click on a tile: start it, or focus it, or minimise it */
static void tile_click(Tile *t)
{
    ObClient *c = t->client;

    if (!c) {
        if (t->pin) {
            GSList *it, *next;
            for (it = S.alerts; it; it = next) {
                Alert *a = it->data;
                next = g_slist_next(it);
                if (a->client || !alert_of_pin(a, t->pin)) continue;
                S.alerts = g_slist_delete_link(S.alerts, it);
                alert_free(a);
            }
            start_pin(t->pin);
        }
        return;
    }
    if (!g_list_find(client_list, c)) return;
    if (c == focus_client && !c->iconic)
        client_iconify(c, TRUE, TRUE, TRUE);
    else
        /* one on another desktop is here for wanting attention: go there */
        client_activate(c, TRUE, listed(c), TRUE, TRUE, TRUE);
}

/* Drops a dragged pin where another one is */
static void move_pin(gint from, gint to)
{
    Tile *a = &g_array_index(S.tiles, Tile, from - 1);
    Tile *b = &g_array_index(S.tiles, Tile, to - 1);
    ObShelfPin *p = a->pin;
    gint at;

    if (!p || !b->pin || p == b->pin) return;
    at = g_slist_index(config_shelf_pins, b->pin);
    config_shelf_pins = g_slist_remove(config_shelf_pins, p);
    config_shelf_pins = g_slist_insert(config_shelf_pins, p, at);
    pins_changed();
}

gboolean shelf_input(const ObInputEvent *e)
{
    gint h;

    if (P.win && e->over == (guintptr)P.win) {
        preview_input(e);
        return TRUE;
    }
    if (!S.win || e->over != (guintptr)S.win) return FALSE;

    switch (e->type) {
    case OB_INPUT_MOTION:
        h = hit(e->x, e->y);
        if (S.press && ABS(e->x - S.press_x) > 6) S.dragging = TRUE;
        if (S.dragging) preview_close();
        else if (h != S.hover)
            preview_hover(h > 0 ? &g_array_index(S.tiles, Tile, h - 1) :
                          NULL);
        if (h != S.hover) { S.hover = h; paint(); }
        break;
    case OB_INPUT_BUTTON_RELEASE:
        if (e->button == 1 && S.press) {
            gint from = S.press;
            S.press = 0;
            h = hit(e->x, e->y);
            if (!S.dragging) {
                if (h == from) tile_click(&g_array_index(S.tiles, Tile, from - 1));
            } else if (h > 0) {
                move_pin(from, h);
            }
            S.dragging = FALSE;
        }
        break;
    case OB_INPUT_LEAVE:
        preview_hover(NULL);
        if (S.hover != -1) { S.hover = -1; paint(); }
        break;
    case OB_INPUT_BUTTON_PRESS:
        h = hit(e->x, e->y);
        /* the click is the answer: not again until the pointer changes
           tiles */
        preview_close();
        if (h == HIT_KITTY) {
            if (e->button == 1) {
                shelf_kitty_toggle(S.wx + S.kitty_x, S.wy + S.island_y,
                                   S.kitty_w, ISLAND_H);
            } else if (e->button == 3 && shelf_kitty_present()) {
                gchar *stop = shelf_kitty_command("Stop");
                gchar *quit = shelf_kitty_command("Quit");
                sys_menu_begin();
                sys_menu_add(_("Stop task"), stop,
                             !strcmp(shelf_kitty_state(), "working"));
                sys_menu_add(_("Quit Kitty"), quit, TRUE);
                g_free(stop);
                g_free(quit);
                show_menu(SHELF_MENU_NAME, S.wx + S.kitty_x,
                          S.wy + S.island_y - MENU_GAP, NULL);
            }
        } else if (h == 0 && e->button == 1 && config_shelf_launcher &&
            *config_shelf_launcher) {
            /* where to open: over the tile, above the shelf */
            gchar *cmd = g_strdup_printf("export LUMEN_SHELF_X=%d "
                                         "LUMEN_SHELF_Y=%d; %s",
                                         S.wx + S.dock_x,
                                         S.wy + S.island_y - MENU_GAP,
                                         config_shelf_launcher);
            launch(cmd);
            g_free(cmd);
        } else if (h == 0 && (e->button == 1 || e->button == 3)) {
            show_menu("root-menu", S.wx + S.dock_x,
                      S.wy + S.island_y - MENU_GAP, NULL);
        } else if (h <= HIT_NET && h >= HIT_LAN) {
            guint b = e->button;
            if (h == HIT_VOL && config_shelf_volume) {
                const gchar *cmd = b == 2 ? config_shelf_volume->toggle :
                                   b == 4 ? config_shelf_volume->up :
                                   b == 5 ? config_shelf_volume->down : NULL;
                if (cmd) {
                    launch(cmd);
                    g_timeout_add(200, refresh_status_later, NULL);
                } else if (b == 1)
                    show_status_menu(h, e->root_x,
                                     S.wy + S.island_y - MENU_GAP);
            } else if (b == 1) {
                show_status_menu(h, e->root_x,
                                 S.wy + S.island_y - MENU_GAP);
            }
        } else if (h <= HIT_TRAY) {
            ObTrayItem *it = tray_nth(HIT_TRAY - h);
            if (it) tray_item_button(it, e->button, e->root_x, e->root_y);
        } else if (h <= HIT_PREV && e->button == 1) {
            const gchar *cmd = h == HIT_PREV ? config_shelf_media->previous :
                               h == HIT_TOGGLE ? config_shelf_media->toggle :
                               config_shelf_media->next;
            if (cmd) {
                launch(cmd);
                /* show what the click changed (the track, play or pause) */
                g_timeout_add(600, refresh_media_later, NULL);
            }
        } else if (h > 0) {
            Tile *t = &g_array_index(S.tiles, Tile, h - 1);
            if (e->button == 3) {
                show_tile_menu(t, S.wx + t->x, S.wy + S.island_y - MENU_GAP);
            } else if (e->button == 1) {
                /* acts on release: a drag moves a pin instead */
                S.press = h;
                S.press_x = e->x;
                S.dragging = FALSE;
            }
        }
        break;
    default:
        break;
    }
    return TRUE;
}
