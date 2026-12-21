"""Builds every page of Lumen Settings and changes settings through its widgets."""
import os, subprocess, sys, time, unittest
import cairo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

PREFIX = sys.argv[1]
sys.path.insert(0, PREFIX + "/share/lumen-wm")
import lumen_config, lumen_ui
import lumen_pages

CONF = os.environ["XDG_CONFIG_HOME"]
RC = CONF + "/lumen/rc.xml"
WALLS = os.environ["XDG_DATA_HOME"] + "/lumen-wm/wallpapers"

def spin(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.01)

def calls():
    try:
        with open(os.environ["CALLS"]) as f:
            return f.read()
    except OSError:
        return ""

errors = []
sys.excepthook = lambda *a: errors.append(a[1])
app = lumen_ui.App(lumen_config.Config(RC), lumen_pages.PAGES)
app.window.show_all()
spin()

class Case(unittest.TestCase):
    def setUp(self):
        del errors[:]

    def tearDown(self):
        self.assertEqual(errors, [])

    def open(self, page):
        app.show(page)
        spin(0.3)
        self.assertEqual(errors, [])
        return app.widgets

    def build(self, page):
        app.build(page)
        spin(0.6)
        self.assertEqual(errors, [])
        return app.widgets

    def value(self, path):
        spin()
        return lumen_config.Config(RC).get(path)

    def test_every_page_builds(self):
        self.assertGreaterEqual(len(lumen_pages.PAGES), 16)
        for page in lumen_pages.PAGES:
            with self.subTest(page=page.id):
                self.open(page.id)
                self.assertEqual(errors, [], page.id)
                self.assertEqual(app.failed, {}, page.id)
                if os.environ.get("SHOTS"):
                    subprocess.run(["import", "-window", "root", "%s/%s.png" % (os.environ["SHOTS"], page.id)])

    def test_search_finds_a_page(self):
        app.search.set_text("separ")
        spin(0.2)
        self.assertEqual(app.visible_pages(), ["windows"])
        app.search.set_text("")

    def test_gap_and_snap(self):
        w = self.open("windows")
        w["snap/gap"].set_value(14)
        self.assertEqual(self.value("snap/gap"), "14")
        w["snap/enabled"].set_active(False)
        self.assertEqual(self.value("snap/enabled"), "no")

    def test_window_manager_takes_the_desktops(self):
        w = self.open("desktops")
        w["desktops/number"].set_value(3)
        spin(1.5)
        out = subprocess.run(["xprop", "-root", "_NET_NUMBER_OF_DESKTOPS"], capture_output=True, text=True).stdout
        self.assertEqual(out.split()[-1], "3")
        w = app.widgets              # the page was made anew
        w["names:0"].set_text("web")
        w["names:0"].emit("activate")
        spin(1.5)
        out = subprocess.run(["xprop", "-root", "_NET_DESKTOP_NAMES"], capture_output=True, text=True).stdout
        self.assertIn('"web"', out)

    def test_window_theme(self):
        w = self.open("appearance")
        w["theme:Lumen-Nord"].clicked()
        self.assertEqual(self.value("theme/name"), "Lumen-Nord")

    def test_minimizing_is_animated_by_lumen_or_the_compositor(self):
        os.makedirs(CONF + "/picom", exist_ok=True)
        with open(os.path.dirname(os.path.abspath(__file__)) + "/../../desktop/examples/picom.conf") as f:
            example = f.read()
        with open(CONF + "/picom/picom.conf", "w") as f:
            f.write(example)
        try:
            w = self.build("appearance")
            own, picom = w["theme/animateIconify"], w["picom:animations"]
            self.assertTrue(picom.get_active())
            self.assertTrue(own.get_active(), "an rc.xml from before: both on")
            self.assertTrue(own.get_sensitive(), "so it can be turned off")
            picom.set_active(False)
            picom.set_active(True)
            self.assertEqual(self.value("theme/animateIconify"), "no")
            self.assertFalse(own.get_sensitive())
            picom.set_active(False)
            self.assertEqual(self.value("theme/animateIconify"), "yes")
            self.assertTrue(own.get_sensitive())
            w = self.build("appearance")       # made anew: the compositor's off, Lumen's on
            self.assertTrue(w["theme/animateIconify"].get_sensitive())
            w["picom:animations"].set_active(True)
            self.assertEqual(self.value("theme/animateIconify"), "no")
        finally:
            os.remove(CONF + "/picom/picom.conf")

    def test_taskbar(self):
        w = self.open("taskbar")
        w["shelf/opacity"].set_value(40)
        self.assertEqual(self.value("shelf/opacity"), "40")

    def test_a_shortcut_that_is_taken(self):
        self.open("shortcuts")
        page = app.current
        self.assertIn("A-F4", page.used_by("A-F4").key)
        self.assertIsNone(page.used_by("W-C-S-F12"))

    def test_shortcuts_read_like_keys(self):
        w = self.open("shortcuts")
        import lumen_pages_keys as k
        self.assertEqual(k.pretty("C-A-Left"), "Ctrl + Alt + ←")
        self.assertEqual(k.pretty("W-e"), "Super + E")
        self.assertEqual(k.pretty("A-F4 x"), "Alt + F4, X")
        self.assertEqual(w["key:0"].get_tooltip_text(), "Ctrl + Alt + ←")
        self.assertIn("izquierda", k.describe([("GoToDesktop", {"to": "left"})]))

    def test_screens_and_wallpaper_are_one_page(self):
        ids = [p.id for p in lumen_pages.PAGES]
        self.assertNotIn("wallpaper", ids)
        app.show("wallpaper")                    # the old name still leads there
        spin()
        self.assertEqual(app.page_id, "displays")

    def gallery(self):
        for name in os.listdir(WALLS):          # each test starts with the one picture
            if name != "uno.png":
                os.remove(WALLS + "/" + name)
        app.build("displays")
        spin(1)
        return app.widgets

    def test_picking_a_picture_for_one_screen_or_all(self):
        open(os.environ["CALLS"], "w").close()
        w = self.gallery()
        w["target:DP-0"].clicked()
        spin()
        self.assertEqual(w["map"].selected, "DP-0")       # the map says the same
        self.assertIn("DP-0", w["pic-title"].get_text())
        w["pic:0"].clicked()
        spin()
        self.assertIn("--head=1", calls())                # DP-0 is monitor 1
        self.assertNotIn("--head=0", calls())
        w["map"].select("DP-2")
        spin()
        self.assertTrue(w["target:DP-2"].get_active())
        w["target:all"].clicked()
        w["pic:0"].clicked()
        spin()
        self.assertIn("--head=0", calls())
        self.assertIn(WALLS, calls())

    def test_the_gallery_is_the_collection(self):
        w = self.gallery()
        self.assertEqual([os.path.basename(p) for p, b in w["pics"].tiles], ["uno.png"])

    def test_a_chosen_picture_joins_it_and_the_x_takes_it_out(self):
        w = self.gallery()
        new = os.environ["HOME"] + "/Pictures/dos.png"
        w["pics"].add(new)
        spin()
        self.assertTrue(os.path.isfile(WALLS + "/dos.png"))
        self.assertIn(WALLS + "/dos.png", calls())
        app.build("displays")
        spin(1)
        w = app.widgets
        names = [os.path.basename(p) for p, b in w["pics"].tiles]
        w["pics"].add(os.environ["HOME"] + "/Pictures/tres.png")      # no longer shows dos
        spin()
        w["pic-remove:%d" % names.index("dos.png")].clicked()
        spin(1)
        self.assertFalse(os.path.exists(WALLS + "/dos.png"))
        self.assertTrue(os.path.isfile(new))                          # the original stays

    def test_a_picture_in_use_is_not_taken_out(self):
        w = self.gallery()
        w["target:all"].clicked()
        w["pic:0"].clicked()
        spin()
        w["pic-remove:0"].clicked()
        spin()
        self.assertTrue(os.path.isfile(WALLS + "/uno.png"))
        told = [d for d in Gtk.Window.list_toplevels() if isinstance(d, Gtk.MessageDialog) and d.get_visible()]
        self.assertEqual(len(told), 1)
        self.assertTrue(told[0].get_style_context().has_class("settings"), "it wears the app's theme")
        told[0].response(Gtk.ResponseType.CLOSE)
        spin()

    def halves(self):
        """A picture red on the left and blue on the right."""
        path = os.environ["HOME"] + "/halves.png"
        subprocess.run(["convert", "-size", "868x1702", "xc:red", "-size", "3472x1702", "xc:blue", "+append", path],
                       check=True)
        return path

    def colour(self, path, x, y):
        pix = GdkPixbuf.Pixbuf.new_from_file(path)
        at = y * pix.get_rowstride() + x * pix.get_n_channels()
        return tuple(pix.get_pixels()[at:at + 3])

    def spread(self):
        w = self.gallery()
        w["target:span"].clicked()
        spin()
        open(os.environ["CALLS"], "w").close()
        w["pics"].add(self.halves())
        spin(1.5)
        return w

    def crops(self):
        found = {}
        for line in calls().splitlines():
            if line.startswith("nitrogen ") and "--head=" in line:
                head, path = line.split("--head=")[1].split(" ", 1)
                found[int(head)] = path
        return found

    def test_one_picture_spread_across_the_screens(self):
        w = self.spread()
        self.assertIn("repartir", w["pic-title"].get_text())
        self.assertFalse(w["pic-fit"].get_sensitive())        # it always fills
        crops = self.crops()
        self.assertEqual(sorted(crops), [0, 1])
        sizes = {n: GdkPixbuf.Pixbuf.get_file_info(p)[1:] for n, p in crops.items()}
        self.assertEqual(sizes, {0: (3440, 1440), 1: (900, 1600)})        # DP-2, DP-0
        self.assertEqual(self.colour(crops[1], 450, 800), (255, 0, 0))     # the left screen: the left part
        self.assertEqual(self.colour(crops[0], 3000, 700), (0, 0, 255))

    def test_a_spread_picture_is_remembered_and_kept(self):
        w = self.spread()
        kept = WALLS + "/halves.png"
        app.build("displays")
        spin(1)
        w = app.widgets
        self.assertTrue(w["target:span"].get_active())
        names = [os.path.basename(p) for p, b in w["pics"].tiles]
        w["pic-remove:%d" % names.index("halves.png")].clicked()
        spin()
        self.assertTrue(os.path.isfile(kept))       # it is on the screens
        for d in Gtk.Window.list_toplevels():
            if isinstance(d, Gtk.MessageDialog):
                d.destroy()
        w["target:DP-0"].clicked()                  # one screen alone: no longer spread
        spin()
        w["pic:0"].clicked()
        spin()
        app.build("displays")
        spin(1)
        self.assertFalse(app.widgets["target:span"].get_active())

    def test_each_screen_says_which_it_is(self):
        app.build("displays")
        spin(0.5)
        app.widgets["displays:identify"].clicked()
        spin(0.5)
        badges = [w for w in Gtk.Window.list_toplevels() if w.get_name() == "lumen-badge" and w.get_visible()]
        self.assertEqual(len(badges), 2)
        said = {}
        for badge in badges:
            x, y = badge.get_position()
            width, height = badge.get_size()
            said[badge.get_title()] = (x + width // 2, y + height // 2)
        # in the middle of each screen: DP-0 at 0,102 (900x1600), DP-2 at 900,0 (3440x1440)
        self.assertEqual(said, {"1 · DP-0": (450, 902), "2 · DP-2": (2620, 720)})
        spin(3.5)
        self.assertFalse([w for w in Gtk.Window.list_toplevels() if w.get_name() == "lumen-badge"])

    def test_kitty_lives_in_the_taskbar_and_keeps_her_settings(self):
        import lumen_kitty
        toml = os.environ["XDG_CONFIG_HOME"] + "/kitty/config.toml"
        app.build("kitty")
        w = app.widgets
        self.assertFalse(w["kitty:island"].get_active())
        w["kitty:island"].set_active(True)
        spin()
        self.assertTrue(lumen_config.Config(RC).flag("shelf/kitty/enabled"))
        self.assertEqual(lumen_kitty.read(toml)["home"], "island")
        w["kitty:island"].set_active(False)
        spin()
        self.assertFalse(lumen_config.Config(RC).flag("shelf/kitty/enabled"))
        self.assertEqual(lumen_kitty.read(toml)["home"], "floating")
        self.assertTrue(w["kitty:desktop_control"].get_active())
        w["kitty:desktop_control"].set_active(False)
        spin()
        self.assertIs(lumen_kitty.read(toml)["desktop_control"], False)
        self.assertFalse(w["kitty:local"].get_active())
        self.assertEqual(w["kitty:local_model"].get_active_id(), "qwen3.5-4b")
        w["kitty:local"].set_active(True)
        w["kitty:local_model"].set_active_id("qwen3.5-9b")
        spin()
        got = lumen_kitty.read(toml)
        self.assertEqual((got["local"], got["local_model"]), (True, "qwen3.5-9b"))
        remote, mine, own = w["kitty:remote_card"], w["kitty:local_card"], w["kitty:custom_card"]
        self.assertEqual([c.get_visible() for c in (remote, mine, own)], [False, True, False])
        w["kitty:local_model"].set_active_id("custom")
        spin()
        self.assertTrue(own.get_visible())
        w["kitty:local_path"].set_text("/m/mio.gguf")
        w["kitty:local_path"].emit("activate")
        w["kitty:local_mmproj"].set_text("/m/mmproj.gguf")
        w["kitty:local_mmproj"].emit("activate")
        spin()
        got = lumen_kitty.read(toml)
        self.assertEqual((got["local_model"], got["local_path"], got["local_mmproj"]),
                         ("custom", "/m/mio.gguf", "/m/mmproj.gguf"))
        w["kitty:local"].set_active(False)
        spin()
        self.assertEqual([c.get_visible() for c in (remote, mine, own)], [True, False, False])
        w["kitty:stop_key"].set_text("ctrl+alt+k")
        w["kitty:stop_key"].emit("activate")
        w["kitty:max_steps"].set_value(30)
        spin(1)
        got = lumen_kitty.read(toml)
        self.assertEqual((got["stop_key"], got["max_steps"]), ("ctrl+alt+k", 30))

    def work_on(self):
        app.build("work")
        spin(0.4)
        if not app.widgets["work:enabled"].get_active():
            app.widgets["work:enabled"].set_active(True)
            spin(1)
        return app.widgets

    def test_the_work_environment_is_turned_on_and_off(self):
        import lumen_work
        w = self.work_on()
        cfg = lumen_config.Config(RC)
        self.assertTrue(lumen_work.enabled(cfg))
        with open(CONF + "/lumen/menu.xml") as f:
            self.assertIn('id="work-menu"', f.read())
        w["work:enabled"].set_active(False)
        spin(1)
        self.assertFalse(lumen_work.enabled(lumen_config.Config(RC)))
        with open(CONF + "/lumen/menu.xml") as f:
            self.assertNotIn('id="work-menu"', f.read())
        self.assertNotIn("work:open", app.widgets)          # nothing to set while it is off

    def test_what_the_work_environment_opens_and_when(self):
        import lumen_work
        w = self.work_on()
        w["work:app:web"].set_active(True)
        w["work:app:slack"].set_active(False)
        spin()
        open(os.environ["CALLS"], "w").close()
        w["work:day:6"].set_active(True)
        w["work:from"].set_active_id("0830")
        spin()
        values = lumen_work.read_conf(CONF + "/lumen/work.conf")
        self.assertEqual(values["APPS"].split(), ["teams", "web"])
        self.assertEqual((values["DAYS"], values["FROM"]), ("123456", "0830"))
        self.assertIn("systemctl --user daemon-reload", calls())
        w["work:open"].clicked()
        spin()
        self.assertIn("work open", calls())

    def test_the_mark_colour_reaches_the_rules(self):
        w = self.work_on()
        color = Gdk.RGBA()
        color.parse("#00aa00")
        w["work:color"].set_rgba(color)
        w["work:color"].emit("color-set")
        spin()
        marks = {r.get("mark") for r in lumen_config.Config(RC).rules() if r.get("mark")}
        self.assertEqual(marks, {"#00aa00"})

    def test_dragging_a_screen_in_the_map(self):
        app.build("displays")
        spin(1)
        m = app.widgets["map"]
        self.assertEqual(m.selected, "DP-2")     # the main one, to begin with
        self.assertFalse(app.widgets["displays:apply"].get_sensitive())
        m.drop("DP-0", 4500, 0)
        spin()
        self.assertTrue(app.widgets["displays:apply"].get_sensitive())
        self.assertNotIn("xrandr --output", calls().split("--listmonitors")[-1])

    def look(self, widget):
        """What a preview paints."""
        spin()
        size = widget.get_allocation()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size.width, size.height)
        widget.draw(cairo.Context(surface))
        surface.flush()
        return bytes(surface.get_data())

    def test_the_pages_show_what_they_set(self):
        for page in ("appearance", "windows", "desktops", "taskbar", "mouse", "input", "sound", "bluetooth",
                     "power", "notifications"):
            with self.subTest(page=page):
                app.build(page)
                spin(0.6)
                self.assertEqual(errors, [])
                preview = app.widgets["preview"]
                self.assertGreater(preview.get_allocated_height(), 90)
                self.assertGreater(len(set(self.look(preview))), 8, "something is painted")

    def changes(self, page, key, function):
        app.build(page)
        spin(0.6)
        before = self.look(app.widgets["preview"])
        function(app.widgets[key])
        spin(0.6)
        self.assertNotEqual(before, self.look(app.widgets["preview"]), key)

    def test_the_previews_follow_the_controls(self):
        self.changes("windows", "snap/gap", lambda w: w.set_value(60))
        self.changes("taskbar", "shelf/clock", lambda w: w.set_active_id("%H:%M:%S"))
        self.changes("appearance", "shelf/menuRadius", lambda w: w.set_value(32))
        self.changes("power", "power:blank-on-ac", lambda w: w.set_value(90))
        self.changes("sound", "volume:38", lambda w: w.set_value(130))

    def test_clicking_the_drawn_mouse_looks_for_that_button(self):
        app.build("mouse")
        spin(0.6)
        app.widgets["preview"].pick("Right")
        self.assertEqual(app.widgets["search"].get_text(), "Right")

    def test_the_drawn_mouse_reads_shared_contexts(self):
        app.build("mouse")
        app.cfg.add_mousebind("Titlebar Top Bottom", "Right", "Press", [("ShowMenu", {"menu": "client-menu"})])
        app.build("mouse")
        spin(0.6)
        self.assertIn("menú de la ventana", app.widgets["mouse-says"]("Right"))

    def test_a_desktop_card_takes_you_there(self):
        app.build("desktops")
        spin(0.6)
        app.widgets["preview"].pick(1)
        spin(1)
        out = subprocess.run(["xprop", "-root", "_NET_CURRENT_DESKTOP"], capture_output=True, text=True).stdout
        self.assertEqual(out.split()[-1], "1")
        subprocess.run(["xdotool", "set_desktop", "0"])

    def test_rows_of_programs_have_icons(self):
        for page in ("startup", "defaults", "shortcuts"):
            with self.subTest(page=page):
                app.build(page)
                spin(0.3)
                self.assertGreater(app.icons, 0)

    def test_the_sidebar_is_grouped(self):
        heads = [r.get_header() for r in app.list.get_children() if r.get_header()]
        self.assertGreaterEqual(len(heads), 5)
        self.assertLessEqual(len(heads), 6)

    def test_the_whole_sidebar_fits_the_window(self):
        app.show("appearance")
        spin(0.3)
        adjustment = app.list.get_ancestor(Gtk.ScrolledWindow).get_vadjustment()
        self.assertLessEqual(adjustment.get_upper(), adjustment.get_page_size())

    def test_every_page_says_what_it_is_for(self):
        for page in lumen_pages.PAGES:
            with self.subTest(page=page.id):
                app.build(page.id)
                spin(0.1)
                self.assertGreater(len(app.about.get_text()), 10)

    def test_a_change_says_it_was_saved_and_can_be_undone(self):
        app.build("windows")
        spin(0.3)
        app.toast.set_reveal_child(False)
        before = self.value("snap/gap")
        app.widgets["snap/gap"].set_value(23)
        spin()
        self.assertTrue(app.toast.get_reveal_child())
        self.assertTrue(app.toast_undo.get_visible())
        if os.environ.get("SHOTS"):
            subprocess.run(["import", "-window", "root", "%s/toast.png" % os.environ["SHOTS"]])
        app.toast_undo.clicked()
        spin()
        self.assertEqual(self.value("snap/gap"), before)

    def test_actions_read_as_words(self):
        import lumen_pages_keys as keys
        self.assertEqual(keys.describe([("Lower", {}), ("FocusToBottom", {}), ("FocusFallback", {})]),
                         "Enviar al fondo")
        self.assertEqual(keys.describe([("ShowMenu", {"menu": "client-menu"})]), "Abrir el menú de la ventana")
        self.assertEqual(keys.describe([("Unshade", {})]), "Desenrollar")
        self.assertEqual(keys.click_name("A-Left", "Drag"), "Alt + arrastrar con el botón izquierdo")
        self.assertEqual(keys.click_name("Up", "Click"), "Rueda hacia arriba")
        self.assertEqual(keys.context_name("Titlebar Top Right Bottom Left TLCorner BRCorner"),
                         "Barra de título, bordes y esquinas")

    def test_fonts_icons_and_clock_are_chosen_from_a_list(self):
        app.build("taskbar")
        spin(0.3)
        for key in ("shelf/font", "shelf/iconTheme", "shelf/clock", "shelf/date"):
            self.assertIsInstance(app.widgets[key], Gtk.ComboBoxText, key)
        self.assertGreater(len(app.widgets["shelf/font"].get_model()), 1)
        app.widgets["shelf/date"].set_active_id("%Y-%m-%d")
        self.assertEqual(self.value("shelf/date"), "%Y-%m-%d")

    def test_sound(self):
        w = self.open("sound")
        w["volume:38"].set_value(70)
        spin()
        self.assertIn("wpctl set-volume 38 0.70", calls())

    def test_pointer_settings_go_to_each_device(self):
        w = self.open("input")
        w["pointer:speed"].set_value(7)
        w["pointer:natural"].set_active(True)
        spin()
        import lumen_store
        saved = lumen_store.values("pointers")
        self.assertEqual(saved["/Xvfb_mouse/Acceleration"], 7)
        self.assertEqual(saved["/Xvfb_mouse/ReverseScrolling"], True)
        self.assertNotIn("/Default/Acceleration", saved)

    def test_searching_shortcuts_shows_the_matching_rows(self):
        w = self.open("shortcuts")
        w["search"].set_text("alt + f4")
        spin()
        i = [b.key for b in app.cfg.keybinds()].index("A-F4")
        self.assertTrue(w["key:%d" % i].get_mapped())
        self.assertFalse(w["key:0"].get_mapped())

    def test_a_silent_bluetooth_does_not_freeze_the_window(self):
        flag = os.environ["SLOW"]
        open(flag, "w").close()
        try:
            start = time.time()
            app.show("bluetooth")
            self.assertLess(time.time() - start, 1)
        finally:
            os.remove(flag)
        spin(3)

    def test_the_pins_of_the_pins_file(self):
        pins = CONF + "/lumen/pins"
        with open(pins, "w") as f:
            f.write("Uno|a|uno|Uno\nDos|b|dos|Dos\n")
        app.cfg.set("shelf/pinsFile", pins)
        app.cfg.set("shelf/pinsFile", pins)
        app.build("taskbar")            # it may be the page on show already
        spin(0.3)
        app.widgets["pins:remove:0"].clicked()
        spin()
        with open(pins) as f:
            self.assertEqual(f.read().splitlines()[-1], "Dos|b|dos|Dos")
        self.assertNotIn("Uno|", open(pins).read())

    def test_advanced_refuses_a_broken_file(self):
        w = self.open("advanced")
        before = open(RC).read()
        w["raw"].get_buffer().set_text("<openbox_config>")
        w["raw:save"].clicked()
        spin(0.3)
        self.assertEqual(open(RC).read(), before)

    def test_undo(self):
        w = self.open("windows")
        w["snap/gap"].set_value(30)
        spin()
        app.undo()
        self.assertEqual(open(RC).read(), app.cfg.opened)

r = unittest.main(argv=["ui"], exit=False).result
sys.exit(not r.wasSuccessful())
