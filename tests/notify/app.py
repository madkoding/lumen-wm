"""A program for tests/notify/run.sh to be sent to.

app.py window TITLE CLASS: a window, and nothing else.
app.py notify SUMMARY BODY [--own]: the windows Chat and Inbox, and a
notification of its own with a default action. It prints what the
notification service tells it; with --own it brings up Inbox by itself when
invoked, as some programs do."""
import sys, warnings

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk


def window(title, cls):
    w = Gtk.Window(title=title)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        w.set_wmclass(cls, cls)
    w.set_default_size(300, 200)
    w.connect("destroy", Gtk.main_quit)
    w.show_all()
    return w


def said(*words):
    print(*words, flush=True)


if sys.argv[1] == "window":
    window(sys.argv[2], sys.argv[3])
else:
    summary, body = sys.argv[2], sys.argv[3]
    chat, inbox = window("Chat", "probe-app"), window("Inbox", "probe-app")
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    mine = []

    def signal(bus, sender, path, iface, name, params):
        values = params.unpack()
        if values[0] not in mine:
            return
        said({"ActionInvoked": "invoked", "NotificationClosed": "closed"}.get(name, name), *values)
        if name == "ActionInvoked" and "--own" in sys.argv:
            inbox.present_with_time(Gtk.get_current_event_time())

    bus.signal_subscribe(None, "org.freedesktop.Notifications", None, "/org/freedesktop/Notifications", None,
                         Gio.DBusSignalFlags.NONE, signal)

    def send():
        nid = bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                            "org.freedesktop.Notifications", "Notify",
                            GLib.Variant("(susssasa{sv}i)", ("probe", 0, "", summary, body,
                                                             ["default", "Open"], {}, 300)),
                            None, Gio.DBusCallFlags.NONE, -1, None).unpack()[0]
        mine.append(nid)
        said("id", nid)
        return False

    GLib.timeout_add(500, send)
Gtk.main()
