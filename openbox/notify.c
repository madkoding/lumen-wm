/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   notify.c for the Lumen window manager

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
/* A bus connection that becomes a monitor gets copies of the messages it asks
   for, here the calls to Notify, and may not send anything any more; so it is
   one of its own. Only who sent it and its title are looked at, and neither
   is kept longer than it takes to find the application's tile.
   https://specifications.freedesktop.org/notification-spec/latest/ */

#include "notify.h"
#include "shelf.h"
#include "tray.h"

#include <gio/gio.h>
#include <string.h>

#define RULE "type='method_call'," \
             "interface='org.freedesktop.Notifications',member='Notify'"

typedef struct {
    gchar *app, *entry, *title;
} Note;

static GDBusConnection *conn;
static GCancellable    *cancel;     /* while running */

static gboolean deliver(gpointer data)
{
    Note *n = data;

    if (cancel) shelf_notified(n->app, n->entry, n->title);
    g_free(n->app);
    g_free(n->entry);
    g_free(n->title);
    g_slice_free(Note, n);
    return FALSE;
}

/* In the connection's thread. Nothing goes on from here: GDBus would answer
   calls that are not for us, and the bus drops a monitor that talks. */
static GDBusMessage *filter(GDBusConnection *c, GDBusMessage *msg,
                            gboolean incoming, gpointer data)
{
    GVariant *body;

    if (!incoming || g_dbus_message_get_message_type(msg) !=
        G_DBUS_MESSAGE_TYPE_METHOD_CALL)
        return msg;

    body = g_dbus_message_get_body(msg);
    if (!g_strcmp0(g_dbus_message_get_member(msg), "Notify") && body &&
        g_variant_is_of_type(body, G_VARIANT_TYPE("(susssasa{sv}i)")))
    {
        Note *n = g_slice_new0(Note);
        GVariant *hints = g_variant_get_child_value(body, 6);

        g_variant_get_child(body, 0, "s", &n->app);
        g_variant_get_child(body, 3, "s", &n->title);
        g_variant_lookup(hints, "desktop-entry", "s", &n->entry);
        g_variant_unref(hints);
        g_idle_add(deliver, n);
    }
    g_object_unref(msg);
    return NULL;
}

static void monitoring(GObject *src, GAsyncResult *res, gpointer data)
{
    GError *err = NULL;
    GVariant *r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res,
                                                &err);

    if (r) g_variant_unref(r);
    if (err) {
        if (!g_error_matches(err, G_IO_ERROR, G_IO_ERROR_CANCELLED))
            g_message("The shelf can't see notifications: %s", err->message);
        g_error_free(err);
    }
}

static void connected(GObject *src, GAsyncResult *res, gpointer data)
{
    GDBusConnection *c = g_dbus_connection_new_for_address_finish(res, NULL);
    const gchar *rules[] = { RULE, NULL };

    if (!c) return;
    /* stopped, or started anew, in the meantime */
    if (!cancel || g_cancellable_is_cancelled(data) || conn) {
        g_object_unref(c);
        return;
    }
    conn = c;
    g_dbus_connection_add_filter(conn, filter, NULL, NULL);
    g_dbus_connection_call(conn, "org.freedesktop.DBus",
                           "/org/freedesktop/DBus",
                           "org.freedesktop.DBus.Monitoring", "BecomeMonitor",
                           g_variant_new("(^asu)", rules, 0), NULL,
                           G_DBUS_CALL_FLAGS_NONE, -1, cancel, monitoring,
                           NULL);
}

void notify_startup(void)
{
    gchar *address;

    if (cancel || !tray_have_bus()) return;
    address = g_dbus_address_get_for_bus_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    if (!address) return;
    cancel = g_cancellable_new();
    g_dbus_connection_new_for_address(
        address,
        G_DBUS_CONNECTION_FLAGS_AUTHENTICATION_CLIENT |
        G_DBUS_CONNECTION_FLAGS_MESSAGE_BUS_CONNECTION,
        NULL, cancel, connected, cancel);
    g_free(address);
}

void notify_shutdown(void)
{
    if (!cancel) return;
    g_cancellable_cancel(cancel);
    g_clear_object(&cancel);
    if (conn) g_dbus_connection_close(conn, NULL, NULL, NULL);
    g_clear_object(&conn);
}
