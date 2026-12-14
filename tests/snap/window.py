"""A window for tests/snap/run.sh: window.py fixed | min WIDTH"""
import sys, warnings

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

w = Gtk.Window(title="probe")
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    w.set_wmclass("probe", "probe")
if sys.argv[1] == "fixed":
    w.set_resizable(False)
    w.set_size_request(300, 200)
else:
    w.set_size_request(int(sys.argv[2]), 200)
w.connect("destroy", Gtk.main_quit)
w.show_all()
Gtk.main()
