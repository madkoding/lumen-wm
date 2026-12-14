/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   tray.c for the Lumen window manager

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
/* The protocol:
   https://www.freedesktop.org/wiki/Specifications/StatusNotifierItem/
   with the org.kde names everybody uses, and com.canonical.dbusmenu for the
   menus. Everything is asynchronous: an application that hangs must not
   take the window manager with it. */

#include "tray.h"
#include "openbox.h"
#include "config.h"
#include "menu.h"
#include "menuframe.h"
#include "shelf.h"

#include <gio/gio.h>
#include <string.h>

#define WATCHER_NAME  "org.kde.StatusNotifierWatcher"
#define WATCHER_PATH  "/StatusNotifierWatcher"
#define ITEM_IFACE    "org.kde.StatusNotifierItem"
#define ITEM_PATH     "/StatusNotifierItem"
#define MENU_IFACE    "com.canonical.dbusmenu"
#define MENU_NAME     "shelf-tray-menu"

#define MAX_ITEMS     32    /* what we listen to; nobody has that many */
#define MAX_PIXELS    1024  /* the side of the largest icon taken */
#define MAX_DEPTH     8     /* of submenus */
#define MAX_ENTRIES   500   /* of a menu with its submenus */
#define WANT_PIXELS   40    /* the size the shelf draws from (20, doubled) */
#define CALL_MS       3000
#define REFRESH_MS    40    /* changes that come together are read once */

struct _ObTrayItem {
    guint     ref;
    gboolean  gone;       /* not in the list any more */
    gchar    *bus, *path;
    gchar    *name;       /* bus and path, as the watcher lists it */
    guint     watch, signals, refresh;
    gboolean  reading, again;

    gboolean  known;      /* its properties arrived */
    gboolean  passive, is_menu, symbolic;
    gchar    *title, *menu;
    GVariant *props;      /* to look the icon up again */
    RrImage  *icon;
};

static const gchar watcher_xml[] =
    "<node><interface name='" WATCHER_NAME "'>"
    "<method name='RegisterStatusNotifierItem'>"
    "<arg name='service' type='s' direction='in'/></method>"
    "<method name='RegisterStatusNotifierHost'>"
    "<arg name='service' type='s' direction='in'/></method>"
    "<property name='RegisteredStatusNotifierItems' type='as' access='read'/>"
    "<property name='IsStatusNotifierHostRegistered' type='b' access='read'/>"
    "<property name='ProtocolVersion' type='i' access='read'/>"
    "<signal name='StatusNotifierItemRegistered'><arg type='s'/></signal>"
    "<signal name='StatusNotifierItemUnregistered'><arg type='s'/></signal>"
    "<signal name='StatusNotifierHostRegistered'/>"
    "<signal name='StatusNotifierHostUnregistered'/>"
    "</interface></node>";

static GDBusConnection *conn;
static GCancellable    *cancel;     /* every call in flight */
static GDBusNodeInfo   *node;
static guint            owner, object;
static gboolean         running;
static GList           *items;      /* ObTrayItem, the oldest first */
static guint            revision;

/* the menu that is open: its ObMenus, and whose it is */
static GSList          *menus;
static ObTrayItem      *menu_item;
static guint            menu_serial;

static void refresh(ObTrayItem *self);

/* ---- items ---------------------------------------------------------------- */

static void item_unref(ObTrayItem *self)
{
    if (--self->ref) return;
    g_free(self->bus);
    g_free(self->path);
    g_free(self->name);
    g_free(self->title);
    g_free(self->menu);
    if (self->props) g_variant_unref(self->props);
    if (self->icon) RrImageUnref(self->icon);
    g_slice_free(ObTrayItem, self);
}

static ObTrayItem *item_ref(ObTrayItem *self)
{
    ++self->ref;
    return self;
}

static void emit(const gchar *signal, const gchar *arg)
{
    if (conn && object)
        g_dbus_connection_emit_signal(conn, NULL, WATCHER_PATH, WATCHER_NAME,
                                      signal,
                                      arg ? g_variant_new("(s)", arg) : NULL,
                                      NULL);
}

static void item_remove(ObTrayItem *self)
{
    if (self->gone) return;
    self->gone = TRUE;
    items = g_list_remove(items, self);
    if (self->watch) g_bus_unwatch_name(self->watch);
    if (self->signals)
        g_dbus_connection_signal_unsubscribe(conn, self->signals);
    if (self->refresh) g_source_remove(self->refresh);
    self->watch = self->signals = self->refresh = 0;
    ++revision;
    emit("StatusNotifierItemUnregistered", self->name);
    item_unref(self);
}

static gchar *prop_string(GVariant *props, const gchar *name)
{
    GVariant *v = g_variant_lookup_value(props, name, NULL);
    gchar *s = NULL;

    if (v && (g_variant_is_of_type(v, G_VARIANT_TYPE_STRING) ||
              g_variant_is_of_type(v, G_VARIANT_TYPE_OBJECT_PATH)))
        s = g_variant_dup_string(v, NULL);
    if (v) g_variant_unref(v);
    if (s && !*s) { g_free(s); s = NULL; }
    return s;
}

/* BASE/NAME.svg or .png, if it is there */
static gchar *icon_in(const gchar *base, const gchar *name)
{
    static const gchar *exts[] = { "svg", "png", NULL };
    gint e;

    for (e = 0; exts[e]; ++e) {
        gchar *f = g_strdup_printf("%s/%s.%s", base, name, exts[e]);
        if (g_file_test(f, G_FILE_TEST_IS_REGULAR)) return f;
        g_free(f);
    }
    return NULL;
}

/* An icon of a theme's folder, the sizes made for trays first */
static gchar *icon_in_theme(const gchar *theme, const gchar *name)
{
    static const gchar *sizes[] = { "22x22", "24x24", "scalable", "symbolic",
                                    "48x48", "32x32", "64x64", "128x128",
                                    "256x256", "16x16", NULL };
    gchar *f = NULL;
    gint z;

    for (z = 0; !f && sizes[z]; ++z) {
        gchar *base = g_build_filename(theme, sizes[z], NULL);
        GDir *dir = g_dir_open(base, 0, NULL);
        const gchar *ctx;

        while (dir && !f && (ctx = g_dir_read_name(dir))) {
            gchar *b = g_build_filename(base, ctx, NULL);
            f = icon_in(b, name);
            g_free(b);
        }
        if (dir) g_dir_close(dir);
        g_free(base);
    }
    return f;
}

static gchar *icon_in_data_dir(const gchar *data, const gchar *name)
{
    const gchar *themes[] = { config_shelf_icon_theme, "hicolor", NULL };
    gchar *f = NULL, *base;
    guint t;

    for (t = 0; !f && t < 2; ++t) {
        if (!themes[t] || !*themes[t]) continue;
        base = g_build_filename(data, "icons", themes[t], NULL);
        f = icon_in_theme(base, name);
        g_free(base);
    }
    if (!f) {
        base = g_build_filename(data, "pixmaps", NULL);
        f = icon_in(base, name);
        g_free(base);
    }
    return f;
}

/* The file of an icon: a path, or a name in the application's own folder or
   in the icon theme */
static gchar *icon_file(const gchar *name, const gchar *own)
{
    const gchar * const *dirs = g_get_system_data_dirs();
    gchar *f = NULL, *hicolor;

    if (g_path_is_absolute(name))
        return g_file_test(name, G_FILE_TEST_IS_REGULAR) ? g_strdup(name) : NULL;
    if (strchr(name, '/')) return NULL;

    if (own && g_path_is_absolute(own)) {
        if ((f = icon_in(own, name))) return f;
        if ((f = icon_in_theme(own, name))) return f;
        hicolor = g_build_filename(own, "hicolor", NULL);
        f = icon_in_theme(hicolor, name);
        g_free(hicolor);
        if (f) return f;
    }
    f = icon_in_data_dir(g_get_user_data_dir(), name);
    for (; !f && *dirs; ++dirs)
        f = icon_in_data_dir(*dirs, name);
    return f;
}

static RrImage *icon_named(GVariant *props, const gchar *prop,
                           gboolean *symbolic)
{
    gchar *name = prop_string(props, prop);
    gchar *own = prop_string(props, "IconThemePath");
    gchar *file = name ? icon_file(name, own) : NULL;
    RrImage *im = file ? RrImageNewFromName(ob_rr_icons, file) : NULL;

    *symbolic = im && g_strrstr(file, "-symbolic.") != NULL;
    g_free(file);
    g_free(own);
    g_free(name);
    return im;
}

/* The picture nearest to the size it is drawn at, from its "a(iiay)": width,
   height, and ARGB with the alpha in the first byte */
/* Shrink a picture so many times, a pixel for each square of f by f */
static RrPixel32 *shrink(const RrPixel32 *src, gint sw, gint w, gint h, gint f)
{
    RrPixel32 *out = g_new(RrPixel32, (gsize)w * h);
    gint x, y, i, j;

    for (y = 0; y < h; ++y)
        for (x = 0; x < w; ++x) {
            guint64 a = 0, r = 0, g = 0, b = 0;
            for (j = 0; j < f; ++j)
                for (i = 0; i < f; ++i) {
                    RrPixel32 p = src[(gsize)(y * f + j) * sw + x * f + i];
                    guint pa = p >> RrDefaultAlphaOffset & 0xff;
                    a += pa;
                    r += (p >> RrDefaultRedOffset & 0xff) * pa;
                    g += (p >> RrDefaultGreenOffset & 0xff) * pa;
                    b += (p >> RrDefaultBlueOffset & 0xff) * pa;
                }
            out[(gsize)y * w + x] = !a ? 0 :
                (RrPixel32)(a / (f * f)) << RrDefaultAlphaOffset |
                (RrPixel32)(r / a) << RrDefaultRedOffset |
                (RrPixel32)(g / a) << RrDefaultGreenOffset |
                (RrPixel32)(b / a) << RrDefaultBlueOffset;
        }
    return out;
}

static RrImage *icon_pixmap(GVariant *props, const gchar *prop)
{
    GVariant *v = g_variant_lookup_value(props, prop,
                                         G_VARIANT_TYPE("a(iiay)"));
    GVariant *best = NULL, *data;
    gint bw = 0, bh = 0, w, h;
    GVariantIter it;
    RrImage *im = NULL;

    if (!v) return NULL;
    g_variant_iter_init(&it, v);
    while (g_variant_iter_next(&it, "(ii@ay)", &w, &h, &data)) {
        if (w > 0 && h > 0 && w <= MAX_PIXELS && h <= MAX_PIXELS &&
            g_variant_get_size(data) == (gsize)w * h * 4 &&
            (!best || (bw < WANT_PIXELS && w > bw) ||
             (w >= WANT_PIXELS && w < bw)))
        {
            if (best) g_variant_unref(best);
            best = data;
            bw = w;
            bh = h;
        } else {
            g_variant_unref(data);
        }
    }
    if (best) {
        const guchar *s = g_variant_get_data(best);
        RrPixel32 *px = g_new(RrPixel32, (gsize)bw * bh);
        gsize i, n = (gsize)bw * bh;

        for (i = 0; i < n; ++i, s += 4)
            px[i] = ((RrPixel32)s[0] << RrDefaultAlphaOffset) |
                ((RrPixel32)s[1] << RrDefaultRedOffset) |
                ((RrPixel32)s[2] << RrDefaultGreenOffset) |
                ((RrPixel32)s[3] << RrDefaultBlueOffset);
        /* some send a picture many times the size it is shown at */
        i = MIN(bw, bh) / (2 * WANT_PIXELS);
        if (i > 1) {
            RrPixel32 *less = shrink(px, bw, bw / i, bh / i, i);
            g_free(px);
            px = less;
            bw /= i;
            bh /= i;
        }
        im = RrImageNewFromData(ob_rr_icons, px, bw, bh);
        g_free(px);
        g_variant_unref(best);
    }
    g_variant_unref(v);
    return im;
}

static void load_icon(ObTrayItem *self)
{
    RrImage *old = self->icon;
    gchar *status;

    self->icon = NULL;
    self->symbolic = FALSE;
    if (self->props) {
        status = prop_string(self->props, "Status");
        if (status && !strcmp(status, "NeedsAttention") &&
            !(self->icon = icon_named(self->props, "AttentionIconName",
                                      &self->symbolic)))
            self->icon = icon_pixmap(self->props, "AttentionIconPixmap");
        if (!self->icon)
            self->icon = icon_named(self->props, "IconName", &self->symbolic);
        if (!self->icon)
            self->icon = icon_pixmap(self->props, "IconPixmap");
        g_free(status);
    }
    /* after the new one, so a picture that didn't change stays cached */
    if (old) RrImageUnref(old);
}

static void read_props(ObTrayItem *self, GVariant *props)
{
    gchar *status = prop_string(props, "Status");
    gboolean b;

    if (self->props) g_variant_unref(self->props);
    self->props = g_variant_ref(props);

    g_free(self->title);
    self->title = prop_string(props, "Title");
    if (!self->title) self->title = prop_string(props, "Id");
    g_free(self->menu);
    self->menu = prop_string(props, "Menu");
    /* how an item says it has none */
    if (self->menu && (!strcmp(self->menu, "/") ||
                       !strcmp(self->menu, "/NO_DBUSMENU")))
    {
        g_free(self->menu);
        self->menu = NULL;
    }
    self->passive = status && !strcmp(status, "Passive");
    self->is_menu = g_variant_lookup(props, "ItemIsMenu", "b", &b) && b;
    self->known = TRUE;
    g_free(status);
    load_icon(self);
    ++revision;
}

static void got_props(GObject *src, GAsyncResult *res, gpointer data)
{
    ObTrayItem *self = data;
    GVariant *r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res,
                                                NULL);

    self->reading = FALSE;
    if (r && !self->gone) {
        GVariant *props = g_variant_get_child_value(r, 0);
        read_props(self, props);
        g_variant_unref(props);
    }
    if (r) g_variant_unref(r);
    if (self->again && !self->gone) refresh(self);
    item_unref(self);
}

static gboolean refresh_now(gpointer data)
{
    ObTrayItem *self = data;

    self->refresh = 0;
    self->again = self->reading;
    if (self->reading) return FALSE;
    self->reading = TRUE;
    g_dbus_connection_call(conn, self->bus, self->path,
                           "org.freedesktop.DBus.Properties", "GetAll",
                           g_variant_new("(s)", ITEM_IFACE),
                           G_VARIANT_TYPE("(a{sv})"), G_DBUS_CALL_FLAGS_NONE,
                           CALL_MS, cancel, got_props, item_ref(self));
    return FALSE;
}

static void refresh(ObTrayItem *self)
{
    if (!self->refresh)
        self->refresh = g_timeout_add(REFRESH_MS, refresh_now, self);
}

static void item_signal(GDBusConnection *c, const gchar *sender,
                        const gchar *path, const gchar *iface,
                        const gchar *signal, GVariant *args, gpointer data)
{
    refresh(data);
}

static void item_vanished(GDBusConnection *c, const gchar *name, gpointer data)
{
    item_remove(data);
}

/* An item registers its bus name, or (libappindicator) the path of its
   object on the connection it calls from */
static void item_add(const gchar *service, const gchar *sender)
{
    gboolean is_path = *service == '/';
    const gchar *bus = is_path ? sender : service;
    const gchar *path = is_path ? service : ITEM_PATH;
    ObTrayItem *self;
    gchar *name;
    GList *it;

    if (!bus || !g_dbus_is_name(bus) || !g_variant_is_object_path(path))
        return;
    name = g_strconcat(bus, path, NULL);
    for (it = items; it; it = g_list_next(it)) {
        self = it->data;
        if (!strcmp(self->name, name)) {
            refresh(self);
            g_free(name);
            return;
        }
    }
    if (g_list_length(items) >= MAX_ITEMS) { g_free(name); return; }

    self = g_slice_new0(ObTrayItem);
    self->ref = 1;
    self->bus = g_strdup(bus);
    self->path = g_strdup(path);
    self->name = name;
    items = g_list_append(items, self);
    self->signals =
        g_dbus_connection_signal_subscribe(conn, bus, ITEM_IFACE, NULL, path,
                                           NULL, G_DBUS_SIGNAL_FLAGS_NONE,
                                           item_signal, self, NULL);
    self->watch = g_bus_watch_name_on_connection(conn, bus,
                                                 G_BUS_NAME_WATCHER_FLAGS_NONE,
                                                 NULL, item_vanished, self,
                                                 NULL);
    refresh(self);
    emit("StatusNotifierItemRegistered", name);
}

/* ---- the watcher ---------------------------------------------------------- */

static void watcher_call(GDBusConnection *c, const gchar *sender,
                         const gchar *path, const gchar *iface,
                         const gchar *method, GVariant *args,
                         GDBusMethodInvocation *inv, gpointer data)
{
    if (!strcmp(method, "RegisterStatusNotifierItem")) {
        const gchar *service;
        g_variant_get(args, "(&s)", &service);
        item_add(service, sender);
    }
    /* other hosts may register: there already is one, us */
    g_dbus_method_invocation_return_value(inv, NULL);
}

static GVariant *watcher_get(GDBusConnection *c, const gchar *sender,
                             const gchar *path, const gchar *iface,
                             const gchar *prop, GError **err, gpointer data)
{
    GVariantBuilder b;
    GList *it;

    if (!strcmp(prop, "IsStatusNotifierHostRegistered"))
        return g_variant_new_boolean(TRUE);
    if (!strcmp(prop, "ProtocolVersion"))
        return g_variant_new_int32(0);
    g_variant_builder_init(&b, G_VARIANT_TYPE("as"));
    for (it = items; it; it = g_list_next(it))
        g_variant_builder_add(&b, "s", ((ObTrayItem*)it->data)->name);
    return g_variant_builder_end(&b);
}

static const GDBusInterfaceVTable watcher_vtable = {
    watcher_call, watcher_get, NULL, { 0 }
};

static void name_acquired(GDBusConnection *c, const gchar *name, gpointer data)
{
    emit("StatusNotifierHostRegistered", NULL);
}

/* Another panel is the watcher: the items are its own */
static void name_lost(GDBusConnection *c, const gchar *name, gpointer data)
{
    while (items) item_remove(items->data);
}

static void got_bus(GObject *src, GAsyncResult *res, gpointer data)
{
    GError *err = NULL;
    GDBusConnection *c = g_bus_get_finish(res, &err);

    if (!c) {
        if (!g_error_matches(err, G_IO_ERROR, G_IO_ERROR_CANCELLED))
            g_message("No status icons, the session bus doesn't answer: %s",
                      err->message);
        g_error_free(err);
        return;
    }
    if (!running || conn) { g_object_unref(c); return; }
    conn = c;
    /* the bus going away must not end the session */
    g_dbus_connection_set_exit_on_close(conn, FALSE);
    node = g_dbus_node_info_new_for_xml(watcher_xml, NULL);
    object = g_dbus_connection_register_object(conn, WATCHER_PATH,
                                               node->interfaces[0],
                                               &watcher_vtable, NULL, NULL,
                                               NULL);
    owner = g_bus_own_name_on_connection(conn, WATCHER_NAME,
                                         G_BUS_NAME_OWNER_FLAGS_NONE,
                                         name_acquired, name_lost, NULL, NULL);
}

/* Only a bus that is there: asking for one could start it */
gboolean tray_have_bus(void)
{
    const gchar *addr = g_getenv("DBUS_SESSION_BUS_ADDRESS");
    gchar *sock;
    gboolean r;

    if (addr && *addr) return TRUE;
    sock = g_build_filename(g_get_user_runtime_dir(), "bus", NULL);
    r = g_file_test(sock, G_FILE_TEST_EXISTS);
    g_free(sock);
    return r;
}

void tray_startup(void)
{
    GList *it;

    if (running) {
        /* the icon theme may be another one now */
        for (it = items; it; it = g_list_next(it)) load_icon(it->data);
        ++revision;
        return;
    }
    if (!tray_have_bus()) return;
    running = TRUE;
    cancel = g_cancellable_new();
    g_bus_get(G_BUS_TYPE_SESSION, cancel, got_bus, NULL);
}

void tray_shutdown(void)
{
    if (!running) return;
    running = FALSE;
    g_cancellable_cancel(cancel);
    g_clear_object(&cancel);
    ++menu_serial;
    if (menu_item) { item_unref(menu_item); menu_item = NULL; }
    if (owner) g_bus_unown_name(owner);
    while (items) item_remove(items->data);
    if (object) g_dbus_connection_unregister_object(conn, object);
    owner = object = 0;
    if (node) { g_dbus_node_info_unref(node); node = NULL; }
    if (conn) g_dbus_connection_flush_sync(conn, NULL, NULL);
    g_clear_object(&conn);
}

/* ---- what the shelf shows ------------------------------------------------- */

static gboolean shown(const ObTrayItem *self)
{
    return self->known && !self->passive;
}

guint tray_revision(void)
{
    return revision;
}

guint tray_count(void)
{
    GList *it;
    guint n = 0;

    for (it = items; it; it = g_list_next(it))
        if (shown(it->data)) ++n;
    return n;
}

ObTrayItem *tray_nth(guint n)
{
    GList *it;

    for (it = items; it; it = g_list_next(it))
        if (shown(it->data) && !n--) return it->data;
    return NULL;
}

RrImage *tray_item_icon(const ObTrayItem *self, gboolean *symbolic)
{
    *symbolic = self->symbolic;
    return self->icon;
}

const gchar *tray_item_title(const ObTrayItem *self)
{
    return self->title ? self->title : "?";
}

/* ---- menus ---------------------------------------------------------------- */

typedef struct {
    ObTrayItem *item;
    guint       serial;     /* only the last menu asked for opens */
    gint        x, y;
} Ask;

static void item_call(ObTrayItem *self, const gchar *method, GVariant *args,
                      GAsyncReadyCallback done, gpointer data)
{
    g_dbus_connection_call(conn, self->bus, self->path, ITEM_IFACE, method,
                           args, NULL, G_DBUS_CALL_FLAGS_NONE, CALL_MS, cancel,
                           done, data);
}

static void menu_gone(ObMenu *menu, gpointer data)
{
    menus = g_slist_remove(menus, menu);
}

static void menu_execute(ObMenuEntry *e, ObMenuFrame *f, struct _ObClient *c,
                         guint state, gpointer data)
{
    if (menu_item && !menu_item->gone && menu_item->menu && conn)
        g_dbus_connection_call(conn, menu_item->bus, menu_item->menu,
                               MENU_IFACE, "Event",
                               g_variant_new("(isvu)", (gint32)e->id,
                                             "clicked",
                                             g_variant_new_int32(0),
                                             (guint32)0),
                               NULL, G_DBUS_CALL_FLAGS_NONE, CALL_MS, NULL,
                               NULL, NULL);
    menu_frame_hide_all();
}

static ObMenu *menu_make(const gchar *title)
{
    /* the menus are found by name */
    gchar *name = menus ? g_strdup_printf(MENU_NAME "-%u",
                                          g_slist_length(menus)) :
                          g_strdup(MENU_NAME);
    ObMenu *m = menu_new(name, title, FALSE, NULL);

    g_free(name);
    menu_set_execute_func(m, menu_execute);
    menu_set_destroy_func(m, menu_gone);
    menus = g_slist_prepend(menus, m);
    return m;
}

/* A label has '_' before its shortcut, and "__" for one */
static gchar *menu_label(GVariant *props)
{
    gchar *label = NULL, *s, *d;
    gint32 state = 0;

    g_variant_lookup(props, "label", "s", &label);
    if (!label) return g_strdup("");
    for (s = d = label; *s; ++s) {
        if (*s == '_' && s[1]) ++s;
        *d++ = *s == '\n' ? ' ' : *s;
    }
    *d = 0;
    if (g_variant_lookup(props, "toggle-state", "i", &state) && state == 1) {
        s = g_strconcat("\342\234\223 ", label, NULL);
        g_free(label);
        label = s;
    }
    return label;
}

/* The entries of a "(ia{sv}av)": id, properties, children */
static void menu_fill(ObMenu *menu, GVariant *layout, gint depth, gint *left)
{
    GVariant *kids = g_variant_get_child_value(layout, 2), *v;
    GVariantIter it;
    gboolean rule = FALSE, any = menu->entries != NULL;

    g_variant_iter_init(&it, kids);
    while (*left > 0 && g_variant_iter_next(&it, "v", &v)) {
        GVariant *props, *sub;
        gboolean visible = TRUE, enabled = TRUE;
        gchar *type = NULL, *display = NULL, *label;
        gint32 id;

        --*left;
        if (!g_variant_is_of_type(v, G_VARIANT_TYPE("(ia{sv}av)"))) {
            g_variant_unref(v);
            continue;
        }
        g_variant_get(v, "(i@a{sv}@av)", &id, &props, &sub);
        g_variant_lookup(props, "visible", "b", &visible);
        g_variant_lookup(props, "enabled", "b", &enabled);
        g_variant_lookup(props, "type", "s", &type);
        g_variant_lookup(props, "children-display", "s", &display);

        if (!visible) {
        } else if (type && !strcmp(type, "separator")) {
            rule = any;     /* none at the ends, nor two together */
        } else {
            if (rule) menu_add_separator(menu, -1, NULL);
            rule = FALSE;
            any = TRUE;
            label = menu_label(props);
            if (enabled && depth < MAX_DEPTH && g_variant_n_children(sub) &&
                (!display || !strcmp(display, "submenu")))
            {
                ObMenu *m = menu_make(label);
                menu_fill(m, v, depth + 1, left);
                menu_add_submenu(menu, id, m->name);
            } else {
                ObMenuEntry *e = menu_add_normal(menu, id, label, NULL, FALSE);
                e->data.normal.enabled = enabled;
            }
            g_free(label);
        }
        g_free(type);
        g_free(display);
        g_variant_unref(props);
        g_variant_unref(sub);
        g_variant_unref(v);
    }
    g_variant_unref(kids);
}

static void ask_free(Ask *a)
{
    item_unref(a->item);
    g_slice_free(Ask, a);
}

static gboolean ask_current(const Ask *a)
{
    return conn && !a->item->gone && a->serial == menu_serial;
}

static void got_layout(GObject *src, GAsyncResult *res, gpointer data)
{
    Ask *a = data;
    GVariant *r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res,
                                                NULL);

    if (ask_current(a)) {
        if (r) {
            GVariant *layout = g_variant_get_child_value(r, 1);
            gint left = MAX_ENTRIES;
            ObMenu *top;

            menu_frame_hide_all();
            while (menus) menu_free(menus->data);
            if (menu_item) item_unref(menu_item);
            menu_item = item_ref(a->item);
            top = menu_make("");
            if (a->item->title)
                menu_add_separator(top, -1, a->item->title);
            menu_fill(top, layout, 0, &left);
            g_variant_unref(layout);
            shelf_menu_open(top, a->x);
        } else {
            item_call(a->item, "ContextMenu",
                      g_variant_new("(ii)", a->x, a->y), NULL, NULL);
        }
    }
    if (r) g_variant_unref(r);
    ask_free(a);
}

/* It had its chance to fill the menu, whatever it answered */
static void about_to_show(GObject *src, GAsyncResult *res, gpointer data)
{
    Ask *a = data;
    GVariant *r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res,
                                                NULL);

    if (r) g_variant_unref(r);
    if (!ask_current(a) || !a->item->menu) { ask_free(a); return; }
    g_dbus_connection_call(conn, a->item->bus, a->item->menu, MENU_IFACE,
                           "GetLayout",
                           g_variant_new("(iias)", (gint32)0, (gint32)-1,
                                         NULL),
                           G_VARIANT_TYPE("(u(ia{sv}av))"),
                           G_DBUS_CALL_FLAGS_NONE, CALL_MS, cancel,
                           got_layout, a);
}

static void open_menu(ObTrayItem *self, gint x, gint y)
{
    Ask *a;

    if (!self->menu) {
        item_call(self, "ContextMenu", g_variant_new("(ii)", x, y), NULL, NULL);
        return;
    }
    a = g_slice_new0(Ask);
    a->item = item_ref(self);
    a->serial = ++menu_serial;
    a->x = x;
    a->y = y;
    g_dbus_connection_call(conn, self->bus, self->menu, MENU_IFACE,
                           "AboutToShow", g_variant_new("(i)", (gint32)0),
                           NULL, G_DBUS_CALL_FLAGS_NONE, CALL_MS, cancel,
                           about_to_show, a);
}

/* Those of libappindicator have only a menu, and no Activate */
static void activated(GObject *src, GAsyncResult *res, gpointer data)
{
    Ask *a = data;
    GVariant *r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res,
                                                NULL);

    if (r) g_variant_unref(r);
    else if (ask_current(a) && a->item->menu) open_menu(a->item, a->x, a->y);
    ask_free(a);
}

void tray_item_button(ObTrayItem *self, guint button, gint x, gint y)
{
    Ask *a;

    if (!conn || self->gone) return;
    switch (button) {
    case 1:
        if (self->is_menu) { open_menu(self, x, y); break; }
        a = g_slice_new0(Ask);
        a->item = item_ref(self);
        a->serial = ++menu_serial;
        a->x = x;
        a->y = y;
        item_call(self, "Activate", g_variant_new("(ii)", x, y), activated, a);
        break;
    case 2:
        item_call(self, "SecondaryActivate", g_variant_new("(ii)", x, y), NULL,
                  NULL);
        break;
    case 3:
        open_menu(self, x, y);
        break;
    case 4:
    case 5:
        item_call(self, "Scroll",
                  g_variant_new("(is)", button == 4 ? 120 : -120, "vertical"),
                  NULL, NULL);
        break;
    default:
        break;
    }
}
