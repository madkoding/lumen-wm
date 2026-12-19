#!/usr/bin/env python3
"""A stand-in for Kitty on the session bus (org.lumen.Kitty) for tests/shelf/kitty.sh.

  fake_kitty.py LOGFILE

Every line on stdin is "state NAME" or "face TEXT" and changes what it publishes.
ToggleBubble, Stop and Quit calls are appended to LOGFILE as "toggle X Y W H", "stop"
and "quit"."""
import sys

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

XML = """<node><interface name="org.lumen.Kitty">
<property name="State" type="s" access="read"/><property name="Face" type="s" access="read"/>
<property name="Task" type="s" access="read"/><property name="BubbleOpen" type="b" access="read"/>
<method name="ToggleBubble"><arg type="i" direction="in"/><arg type="i" direction="in"/>
<arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Stop"/><method name="Quit"/></interface></node>"""

state = {"State": "idle", "Face": "( ^.^ )", "Task": "", "BubbleOpen": False}
log = open(sys.argv[1], "a", buffering=1)
conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def variant(v):
    return GLib.Variant("b" if isinstance(v, bool) else "s", v)


def on_method(_c, _s, _p, _i, method, params, inv):
    if method == "ToggleBubble":
        log.write("toggle %d %d %d %d\n" % params.unpack())
    else:
        log.write(method.lower() + "\n")
    inv.return_value(None)
    if method == "Quit":
        loop.quit()


def on_get(_c, _s, _p, _i, name):
    return variant(state[name])


node = Gio.DBusNodeInfo.new_for_xml(XML)
conn.register_object("/org/lumen/Kitty", node.interfaces[0], on_method, on_get, None)
conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
               "RequestName", GLib.Variant("(su)", ("org.lumen.Kitty", 4)), None,
               Gio.DBusCallFlags.NONE, -1, None)
print("ready", flush=True)


def on_stdin(_fd, _cond):
    line = sys.stdin.readline()
    if not line:
        return False
    key, _, value = line.rstrip("\n").partition(" ")
    name = {"state": "State", "face": "Face"}.get(key)
    if name:
        state[name] = value
        conn.emit_signal(None, "/org/lumen/Kitty", "org.freedesktop.DBus.Properties",
                         "PropertiesChanged",
                         GLib.Variant("(sa{sv}as)", ("org.lumen.Kitty",
                                                     {name: variant(value)}, [])))
    return True


loop = GLib.MainLoop()
GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_IN, on_stdin)
loop.run()
