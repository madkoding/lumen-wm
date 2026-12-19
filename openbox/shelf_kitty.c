/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   shelf_kitty.c for the Lumen window manager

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

#include "shelf_kitty.h"

#include <gio/gio.h>
#include <string.h>

#define CALL_TIMEOUT 2000        /* ms: a Kitty that does not answer is left */
#define SLEEPING_FACE "( -.- )"
/* her sleeping sprite (the same grid kitty/sprites.py makes), for when she is not running */
#define SLEEPING_SPRITE "......k........k...bbb\n.....kok......kok....b\n.....kopkkkkkkpok...b.\n.....kooodoodoook..b..\n....kooooooooooook.bbb\n....kooooooooooook....\n....kokkkooookkkok....\n.ww.koooolpplooook.ww.\n..wwkoooollllooookww..\n.....kooooooooook.....\n......kkkkkkkkkk......\n.....kooooooooook.....\n....koooollllooook....\n....kdooollllooodk..kk\n....koooollllooook.kok\n....kdooollllooodk.kdk\n....kooooooooooookkook\n....kooooooooooookkdok\n....kooook..kooookkook\n....kooook..kooook.kkk\n....kllllk..kllllk....\n....kkkkkk..kkkkkk...."

static struct {
    GDBusConnection *conn;
    guint            watch;
    guint            signals;
    gboolean         present;
    gchar           *state;
    gchar           *face;
    gchar           *sprite;
    gboolean         started;
    void           (*changed)(void);
} K;

static void notify(void)
{
    if (K.changed) K.changed();
}

static void forget(void)
{
    g_free(K.state); K.state = NULL;
    g_free(K.face);  K.face = NULL;
    g_free(K.sprite); K.sprite = NULL;
}

/* Takes what a dictionary of properties says */
static void take(GVariant *props)
{
    GVariantIter it;
    const gchar *key;
    GVariant *v;

    g_variant_iter_init(&it, props);
    while (g_variant_iter_next(&it, "{&sv}", &key, &v)) {
        if (g_variant_is_of_type(v, G_VARIANT_TYPE_STRING)) {
            if (!strcmp(key, "State")) {
                g_free(K.state);
                K.state = g_variant_dup_string(v, NULL);
            } else if (!strcmp(key, "Sprite")) {
                g_free(K.sprite);
                K.sprite = g_variant_dup_string(v, NULL);
            } else if (!strcmp(key, "Face")) {
                g_free(K.face);
                K.face = g_variant_dup_string(v, NULL);
            }
        }
        g_variant_unref(v);
    }
}

static void got_all(GObject *src, GAsyncResult *res, gpointer data)
{
    GVariant *r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res,
                                                NULL);
    if (r) {
        GVariant *props = g_variant_get_child_value(r, 0);
        if (K.started && K.present) {
            take(props);
            notify();
        }
        g_variant_unref(props);
        g_variant_unref(r);
    }
}

static void ask_all(void)
{
    g_dbus_connection_call(K.conn, SHELF_KITTY_NAME, SHELF_KITTY_PATH,
                           "org.freedesktop.DBus.Properties", "GetAll",
                           g_variant_new("(s)", "org.lumen.Kitty"),
                           G_VARIANT_TYPE("(a{sv})"), G_DBUS_CALL_FLAGS_NO_AUTO_START,
                           CALL_TIMEOUT, NULL, got_all, NULL);
}

static void changed_signal(GDBusConnection *c, const gchar *sender,
                           const gchar *path, const gchar *iface,
                           const gchar *name, GVariant *params, gpointer data)
{
    GVariant *props;
    const gchar *which;

    if (!K.started) return;
    g_variant_get(params, "(&s@a{sv}@as)", &which, &props, NULL);
    if (!strcmp(which, "org.lumen.Kitty")) {
        take(props);
        notify();
    }
    g_variant_unref(props);
}

static void appeared(GDBusConnection *c, const gchar *name,
                     const gchar *owner, gpointer data)
{
    K.present = TRUE;
    ask_all();
    notify();
}

static void vanished(GDBusConnection *c, const gchar *name, gpointer data)
{
    K.present = FALSE;
    forget();
    notify();
}

void shelf_kitty_start(void (*changed)(void))
{
    GError *err = NULL;

    if (K.started) return;
    K.conn = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, &err);
    if (!K.conn) {
        g_clear_error(&err);
        return;
    }
    K.started = TRUE;
    K.changed = changed;
    K.signals = g_dbus_connection_signal_subscribe(
        K.conn, SHELF_KITTY_NAME, "org.freedesktop.DBus.Properties",
        "PropertiesChanged", SHELF_KITTY_PATH, NULL,
        G_DBUS_SIGNAL_FLAGS_NONE, changed_signal, NULL, NULL);
    K.watch = g_bus_watch_name_on_connection(
        K.conn, SHELF_KITTY_NAME, G_BUS_NAME_WATCHER_FLAGS_NONE,
        appeared, vanished, NULL, NULL);
}

void shelf_kitty_stop(void)
{
    if (!K.started) return;
    K.started = FALSE;
    if (K.watch) g_bus_unwatch_name(K.watch);
    if (K.signals) g_dbus_connection_signal_unsubscribe(K.conn, K.signals);
    if (K.conn) g_object_unref(K.conn);
    forget();
    memset(&K, 0, sizeof K);
}

gboolean shelf_kitty_present(void)
{
    return K.present;
}

const gchar *shelf_kitty_state(void)
{
    return K.present && K.state ? K.state : "offline";
}

const gchar *shelf_kitty_face(void)
{
    return K.present && K.face && *K.face ? K.face : SLEEPING_FACE;
}

const gchar *shelf_kitty_sprite(void)
{
    return K.present && K.sprite && *K.sprite ? K.sprite : SLEEPING_SPRITE;
}

void shelf_kitty_toggle(gint x, gint y, gint w, gint h)
{
    if (!K.started) return;
    /* started by the bus (activation) when Kitty is not there: no
       NO_AUTO_START flag here */
    g_dbus_connection_call(K.conn, SHELF_KITTY_NAME, SHELF_KITTY_PATH,
                           "org.lumen.Kitty", "ToggleBubble",
                           g_variant_new("(iiii)", x, y, w, h), NULL,
                           G_DBUS_CALL_FLAGS_NONE, CALL_TIMEOUT, NULL, NULL,
                           NULL);
}

gchar *shelf_kitty_command(const gchar *method)
{
    return g_strdup_printf("gdbus call --session --timeout 2 --dest %s "
                           "--object-path %s --method org.lumen.Kitty.%s",
                           SHELF_KITTY_NAME, SHELF_KITTY_PATH, method);
}
