/* An application with a status icon, for tests/tray/run.sh: registers with
   the watcher and prints what it is told, one line each.

     item NAME [menu|indicator|hung|huge]

   menu: ItemIsMenu, so a left click opens the menu.
   indicator: like libappindicator, registers a path and has no Activate.
   hung: registers, then never answers.
   huge: its icon is 786 pixels wide.
   Just "item server" owns the name of the notification server, for
   tests/shelf/attention.sh.
   Its icon is a magenta square. Entry 9 of its menu hides it (Passive). */

#include <gio/gio.h>
#include <stdio.h>
#include <string.h>

static const gchar xml[] =
    "<node><interface name='org.kde.StatusNotifierItem'>"
    "<method name='Activate'><arg type='i' direction='in'/>"
    "<arg type='i' direction='in'/></method>"
    "<method name='SecondaryActivate'><arg type='i' direction='in'/>"
    "<arg type='i' direction='in'/></method>"
    "<method name='Scroll'><arg type='i' direction='in'/>"
    "<arg type='s' direction='in'/></method>"
    "<property name='Id' type='s' access='read'/>"
    "<property name='Title' type='s' access='read'/>"
    "<property name='Status' type='s' access='read'/>"
    "<property name='ItemIsMenu' type='b' access='read'/>"
    "<property name='IconName' type='s' access='read'/>"
    "<property name='IconPixmap' type='a(iiay)' access='read'/>"
    "<property name='Menu' type='o' access='read'/>"
    "<signal name='NewStatus'><arg type='s'/></signal>"
    "</interface><interface name='com.canonical.dbusmenu'>"
    "<method name='AboutToShow'><arg type='i' direction='in'/>"
    "<arg type='b' direction='out'/></method>"
    "<method name='GetLayout'><arg type='i' direction='in'/>"
    "<arg type='i' direction='in'/><arg type='as' direction='in'/>"
    "<arg type='u' direction='out'/><arg type='(ia{sv}av)' direction='out'/>"
    "</method>"
    "<method name='Event'><arg type='i' direction='in'/>"
    "<arg type='s' direction='in'/><arg type='v' direction='in'/>"
    "<arg type='u' direction='in'/></method>"
    "</interface></node>";

static const gchar *name, *mode = "";
static const gchar *status = "Active";
static const gchar *path = "/StatusNotifierItem";

static void say(const gchar *what)
{
    printf("%s %s\n", name, what);
    fflush(stdout);
}

static GVariant *layout(void)
{
    /* separators at the ends and in pairs, a hidden entry, a submenu */
    return g_variant_new_parsed(
        "(uint32 1, (0, {'children-display': <'submenu'>}, ["
        "<(1, {'type': <'separator'>}, @av [])>,"
        "<(2, {'label': <'_Open'>}, @av [])>,"
        "<(3, {'label': <'Hidden'>, 'visible': <false>}, @av [])>,"
        "<(4, {'type': <'separator'>}, @av [])>,"
        "<(5, {'type': <'separator'>}, @av [])>,"
        "<(6, {'label': <'More'>, 'children-display': <'submenu'>},"
        " [<(7, {'label': <'On'>, 'toggle-type': <'checkmark'>,"
        " 'toggle-state': <1>}, @av [])>])>,"
        "<(8, {'label': <'Off'>, 'enabled': <false>}, @av [])>,"
        "<(9, {'label': <'Hide__me'>}, @av [])>,"
        "<(10, {'type': <'separator'>}, @av [])>]))");
}

static void call(GDBusConnection *c, const gchar *sender, const gchar *p,
                 const gchar *iface, const gchar *method, GVariant *args,
                 GDBusMethodInvocation *inv, gpointer data)
{
    if (!strcmp(method, "GetLayout")) {
        g_dbus_method_invocation_return_value(inv, layout());
        return;
    }
    if (!strcmp(method, "AboutToShow")) {
        g_dbus_method_invocation_return_value(inv,
                                              g_variant_new("(b)", FALSE));
        return;
    }
    if (!strcmp(mode, "indicator") && !strcmp(method, "Activate")) {
        g_dbus_method_invocation_return_dbus_error(
            inv, "org.freedesktop.DBus.Error.UnknownMethod", "no Activate");
        return;
    }
    if (!strcmp(method, "Event")) {
        gint32 id;
        const gchar *type;
        gchar *s;
        g_variant_get(args, "(i&s@vu)", &id, &type, NULL, NULL);
        s = g_strdup_printf("%s %d", type, id);
        say(s);
        g_free(s);
        if (id == 9) {
            status = "Passive";
            g_dbus_connection_emit_signal(c, NULL, path,
                                          "org.kde.StatusNotifierItem",
                                          "NewStatus",
                                          g_variant_new("(s)", status), NULL);
        }
    } else {
        say(method);
    }
    g_dbus_method_invocation_return_value(inv, NULL);
}

static GVariant *get(GDBusConnection *c, const gchar *sender, const gchar *p,
                     const gchar *iface, const gchar *prop, GError **err,
                     gpointer data)
{
    if (!strcmp(prop, "Status")) return g_variant_new_string(status);
    if (!strcmp(prop, "ItemIsMenu"))
        return g_variant_new_boolean(!strcmp(mode, "menu"));
    if (!strcmp(prop, "IconName")) return g_variant_new_string("");
    if (!strcmp(prop, "Menu")) return g_variant_new_object_path("/Menu");
    if (!strcmp(prop, "IconPixmap")) {
        guchar px[22 * 22 * 4];
        GVariantBuilder b;
        guint i;
        if (!strcmp(mode, "huge")) {
            const gsize n = 786 * 786 * 4;
            guchar *big = g_malloc(n);
            gsize k;
            for (k = 0; k < n; ++k) big[k] = k % 4 == 2 ? 0 : 0xff;
            g_variant_builder_init(&b, G_VARIANT_TYPE("a(iiay)"));
            g_variant_builder_add(&b, "(ii@ay)", 786, 786,
                                  g_variant_new_from_data(
                                      G_VARIANT_TYPE_BYTESTRING, big, n, TRUE,
                                      g_free, big));
            return g_variant_builder_end(&b);
        }
        for (i = 0; i < sizeof px; i += 4) {
            px[i] = px[i + 1] = px[i + 3] = 0xff;
            px[i + 2] = 0;
        }
        g_variant_builder_init(&b, G_VARIANT_TYPE("a(iiay)"));
        /* one that lies about its size must be ignored */
        g_variant_builder_add(&b, "(ii@ay)", 64, 64,
                              g_variant_new_fixed_array(G_VARIANT_TYPE_BYTE,
                                                        px, 8, 1));
        g_variant_builder_add(&b, "(ii@ay)", 22, 22,
                              g_variant_new_fixed_array(G_VARIANT_TYPE_BYTE,
                                                        px, sizeof px, 1));
        return g_variant_builder_end(&b);
    }
    return g_variant_new_string(name);
}

static const GDBusInterfaceVTable vtable = { call, get, NULL, { 0 } };

static void appeared(GDBusConnection *c, const gchar *watcher,
                     const gchar *owner, gpointer data)
{
    g_dbus_connection_call(c, watcher, "/StatusNotifierWatcher",
                           "org.kde.StatusNotifierWatcher",
                           "RegisterStatusNotifierItem",
                           g_variant_new("(s)", !strcmp(mode, "indicator") ?
                                         path :
                                         g_dbus_connection_get_unique_name(c)),
                           NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL, NULL, NULL);
    say("registered");
}

int main(int argc, char **argv)
{
    GDBusConnection *c = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    GDBusNodeInfo *node = g_dbus_node_info_new_for_xml(xml, NULL);

    if (argc < 2 || !c) return 2;
    name = argv[1];
    if (argc > 2) mode = argv[2];
    if (!strcmp(name, "server")) {
        g_bus_own_name_on_connection(c, "org.freedesktop.Notifications",
                                     G_BUS_NAME_OWNER_FLAGS_NONE, NULL, NULL,
                                     NULL, NULL);
        g_main_loop_run(g_main_loop_new(NULL, FALSE));
    }
    if (!strcmp(mode, "indicator")) path = "/org/ayatana/NotificationItem/test";
    if (!strcmp(mode, "hung")) {
        /* asked from GDBus's own thread, answered by nobody */
        g_dbus_connection_call_sync(c, "org.kde.StatusNotifierWatcher",
                                    "/StatusNotifierWatcher",
                                    "org.kde.StatusNotifierWatcher",
                                    "RegisterStatusNotifierItem",
                                    g_variant_new("(s)",
                                        g_dbus_connection_get_unique_name(c)),
                                    NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL,
                                    NULL);
        g_dbus_connection_register_object(c, path, node->interfaces[0],
                                          &vtable, NULL, NULL, NULL);
        for (;;) g_usleep(G_USEC_PER_SEC);
    }
    g_dbus_connection_register_object(c, path, node->interfaces[0], &vtable,
                                      NULL, NULL, NULL);
    g_dbus_connection_register_object(c, "/Menu", node->interfaces[1], &vtable,
                                      NULL, NULL, NULL);
    g_bus_watch_name_on_connection(c, "org.kde.StatusNotifierWatcher",
                                   G_BUS_NAME_WATCHER_FLAGS_NONE, appeared,
                                   NULL, NULL, NULL);
    g_main_loop_run(g_main_loop_new(NULL, FALSE));
    return 0;
}
