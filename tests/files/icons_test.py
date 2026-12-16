"""Folder icons of the user's choosing. The metadata needs GVfs and a session bus: run.sh uses neither, so
this runs itself on a bus of its own."""
import os, shutil, subprocess, sys, tempfile, unittest

INNER = """
import os, sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib
import lumen_files_icons as icons
from lumen_files_list import _ATTRIBUTES, _entry

home = os.environ["HOME"]
folder, png, text = os.path.join(home, "f"), os.path.join(home, "p.png"), os.path.join(home, "t.png")
os.mkdir(folder)
p = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 600, 300)
p.fill(0x00ff00ff)
p.savev(png, "png", [], [])
open(text, "w").write("not a picture")
f = Gio.File.new_for_path(folder)
uri = f.get_uri()
entry = lambda: _entry(f, f.query_info(_ATTRIBUTES, Gio.FileQueryInfoFlags.NONE, None))
assert icons.of(uri) is None and entry().icon is None
try:
    icons.set_icon(uri, text)
    raise SystemExit("a text file was taken as a picture")
except GLib.Error:
    pass
icons.set_icon(uri, png)
kept = icons.of(uri)
assert kept and kept != png and entry().icon == kept, (kept, entry().icon)
os.remove(png)
assert icons.of(uri) == kept, "the copy stays"
assert GdkPixbuf.Pixbuf.new_from_file(kept).get_width() == 256
icons.clear_icon(uri)
assert icons.of(uri) is None and entry().icon is None
assert icons.icon_path("http://example.org/a.png") is None
print("ok")
"""


class CustomIcon(unittest.TestCase):
    @unittest.skipUnless(shutil.which("dbus-run-session"), "no dbus-run-session")
    def test_a_folder_takes_keeps_and_drops_a_picture(self):
        with tempfile.TemporaryDirectory() as home:
            env = {k: v for k, v in os.environ.items() if k not in ("GIO_USE_VFS", "DBUS_SESSION_BUS_ADDRESS",
                                                                    "DISPLAY")}
            env.update(HOME=home, XDG_DATA_HOME=home + "/d", XDG_CONFIG_HOME=home + "/c",
                       XDG_CACHE_HOME=home + "/k", PYTHONPATH=os.pathsep.join(sys.path))
            r = subprocess.run(["dbus-run-session", "--", sys.executable, "-c", INNER], env=env,
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.stdout.strip().split("\n")[-1:], ["ok"], r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
