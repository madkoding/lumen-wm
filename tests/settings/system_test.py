import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

ls = common.load("lumen_system")

XRANDR = """Screen 0: minimum 8 x 8, current 5240 x 1706, maximum 32767 x 32767
DP-0 connected 900x1600+0+102 left (normal left inverted right x axis y axis) 443mm x 249mm
   1600x900      60.00*+
   1280x720      60.00    59.94
DP-1 disconnected (normal left inverted right x axis y axis)
DP-2 connected primary 3440x1440+900+0 (normal left inverted right x axis y axis) 797mm x 333mm
   3440x1440     74.98*+  59.97
   2560x1440     59.95
HDMI-0 connected (normal left inverted right x axis y axis)
   1920x1080     60.00 +
"""

WPCTL = """PipeWire 'pipewire-0' [1.4.2]
 └─ Clients:
        33. WirePlumber [1.4.2]

Audio
 ├─ Devices:
 │      49. GA106 High Definition Audio Controller [alsa]
 │
 ├─ Sinks:
 │  *   38. Ryzen HD Audio Estéreo                [vol: 0.35]
 │      48. GA106 Estéreo digital (HDMI)          [vol: 0.40 MUTED]
 │
 ├─ Sources:
 │  *   46. Ryzen HD Audio Estéreo                [vol: 1.00]
 │
 └─ Streams:

Video
 ├─ Sinks:
 │      70. nothing [vol: 1.00]
"""

PICOM = """backend = "glx";
shadow = true;
shadow-radius = 10;
corner-radius = 10;
rules = (
  { match = "a"; corner-radius = 0; },

  # ---- Animations: ordinary windows.
  { match = "b";
    animations = (
      { triggers = [ "open" ]; }
    ); }
);
"""

class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def file(self, name, text):
        path = self.dir + "/" + name
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def read(self, path):
        with open(path) as f:
            return f.read()

    def test_xrandr(self):
        outs = ls.parse_xrandr(XRANDR)
        self.assertEqual([o.name for o in outs], ["DP-0", "DP-2", "HDMI-0"])
        dp0, dp2, hdmi = outs
        self.assertEqual((dp0.on, dp0.x, dp0.y, dp0.rotation, dp0.mode, dp0.rate, dp0.primary),
                         (True, 0, 102, "left", "1600x900", "60.00", False))
        self.assertEqual((dp2.primary, dp2.mode, dp2.rate, dp2.rotation), (True, "3440x1440", "74.98", "normal"))
        self.assertEqual(dp2.modes["3440x1440"], ["74.98", "59.97"])
        self.assertEqual((hdmi.on, hdmi.mode), (False, "1920x1080"))
        self.assertEqual(dp0.size(), (900, 1600))
        cmd = ls.xrandr_command(outs)
        self.assertEqual(cmd[:2], ["xrandr", "--output"])
        text = " ".join(cmd)
        self.assertIn("--output DP-0 --mode 1600x900 --rate 60.00 --rotate left --pos 0x102", text)
        self.assertIn("--output DP-2 --mode 3440x1440 --rate 74.98 --rotate normal --pos 900x0 --primary", text)
        self.assertIn("--output HDMI-0 --off", text)

    def three(self):
        return ls.parse_xrandr(XRANDR)[:2]          # DP-0 900x1600 at 0,102; DP-2 3440x1440 at 900,0

    def test_a_dropped_screen_sticks_to_a_side(self):
        outs = self.three()
        ls.place(outs, "DP-0", 4500, 30)            # let go to the right of the wide one
        dp0, dp2 = outs
        self.assertEqual((dp2.x, dp0.x), (0, 3440))
        self.assertGreaterEqual(dp0.y, 0)
        ls.place(outs, "DP-0", 1200, -1700)         # and above it
        self.assertEqual((dp0.y, dp2.y), (0, 1600))

    def test_it_lines_up_when_nearly_in_line(self):
        outs = self.three()
        ls.place(outs, "DP-0", -880, 40)            # nearly level with the other's top
        self.assertEqual([(o.x, o.y) for o in outs], [(0, 0), (900, 0)])

    def test_screens_never_overlap_nor_float(self):
        outs = self.three()
        outs[0].rotation = "normal"                 # 1600x900 now, over its neighbour
        ls.settle(outs)
        a, b = outs
        self.assertEqual(a.x + a.size()[0], b.x)

    def test_screens_are_numbered_left_to_right(self):
        outs = self.three()
        outs[0].x, outs[1].x = 3440, 0              # DP-0, listed first, now on the right
        self.assertEqual(ls.numbers(outs), {"DP-2": 1, "DP-0": 2})

    def test_one_picture_over_all_the_screens(self):
        outs = self.three()
        outs[0].x, outs[0].y, outs[1].x, outs[1].y = 0, 102, 900, 0
        size, boxes = ls.span_boxes(outs)
        a, b = outs[0].size(), outs[1].size()
        self.assertEqual(boxes["DP-0"], (0, 102) + a)
        self.assertEqual(boxes["DP-2"], (900, 0) + b)
        self.assertEqual(size, (900 + b[0], max(102 + a[1], b[1])))
        outs[0].on = False       # a monitor that is off takes no part of it
        size, boxes = ls.span_boxes(outs)
        self.assertEqual(boxes, {"DP-2": (0, 0) + b})
        self.assertEqual(size, b)

    def test_wallpaper_tools_number_screens_as_xinerama_does(self):
        """Seen on three monitors: `xrandr --listmonitors` had the two side ones the other way round."""
        outs = self.three()
        outs[0].x, outs[0].y, outs[1].x, outs[1].y = 0, 158, 900, 0
        text = ("XINERAMA version 1.1 opcode: 140\n  head #0: 3440x1440 @ 900,0\n"
                "  head #1: 900x1600 @ 0,158\n  head #2: 900x1600 @ 4340,179\n")
        heads = ls.parse_heads(text)
        self.assertEqual(heads, [(900, 0), (0, 158), (4340, 179)])
        self.assertEqual(ls.head_numbers(outs, heads), {"DP-2": 0, "DP-0": 1})
        outs[0].on = False
        self.assertEqual(ls.head_numbers(outs, heads), {"DP-2": 0})

    def test_monitor_numbers(self):
        text = ("Monitors: 2\n 0: +*DP-2 3440/797x1440/333+900+0  DP-2\n"
                " 1: +DP-0 900/249x1600/443+0+102  DP-0\n")
        self.assertEqual(ls.parse_monitors(text), {"DP-2": 0, "DP-0": 1})

    def test_saved_wallpapers(self):
        text = "[xin_0]\nfile=/a b.jpg\nmode=5\nbgcolor=#000000\n\n[xin_1]\nfile=/c.png\nmode=2\n"
        self.assertEqual(ls.parse_wallpapers(text), {0: ("/a b.jpg", 5), 1: ("/c.png", 2)})

    def test_the_collection_of_wallpapers(self):
        mine = self.dir + "/walls"
        one = self.file("a/sea.jpg", "one")
        other = self.file("b/sea.jpg", "two")
        first = ls.keep_picture(mine, one)
        self.assertEqual(first, mine + "/sea.jpg")
        self.assertEqual(ls.keep_picture(mine, one), first)          # the same one, once
        self.assertEqual(ls.keep_picture(mine, first), first)        # already there
        second = ls.keep_picture(mine, other)
        self.assertEqual(second, mine + "/sea-2.jpg")
        self.file("walls/notes.txt", "x")
        self.assertEqual(ls.collection(mine), [first, second])
        self.assertEqual(self.read(one), "one")

    def test_the_screen_layout_is_kept_for_the_next_session(self):
        start = self.file("autostart", "lumen-monitors\nnitrogen --restore &\nxfsettingsd &\n")
        script = self.dir + "/monitors.sh"
        cmd = ["xrandr", "--output", "DP-2", "--primary", "--output", "DP-9", "--off"]
        ls.keep_layout(cmd, script, start)
        ls.keep_layout(cmd, script, start)
        lines = self.read(start).splitlines()
        self.assertEqual(lines[:3], ["lumen-monitors", "nitrogen --restore &", "xfsettingsd &"])
        self.assertEqual(lines[3:], ["(sleep 3; sh %s) &" % script])
        text = self.read(script)
        self.assertIn("xrandr --output DP-2 --primary", text)
        self.assertIn('grep -q "^DP-2 connected" || exit 0', text)
        self.assertNotIn('"^DP-9 connected"', text)

    def test_no_main_screen_and_no_leftover_transform(self):
        outs = ls.parse_xrandr(XRANDR)[:1]
        text = " ".join(ls.xrandr_command(outs))
        self.assertIn("--transform none", text)
        self.assertIn("--noprimary", text)

    def test_the_pins_file(self):
        path = self.file("pins", "# name|icon|command|class\nA|i|a --x|A\nbroken\n")
        self.assertEqual(ls.read_pins(path), [{"name": "A", "icon": "i", "command": "a --x", "class": "A"}])
        ls.write_pins(path, [{"name": "B|b", "icon": "j", "command": "b", "class": "B"}])
        self.assertEqual(self.read(path), "# name|icon|command|class\nB b|j|b|B\n")

    def test_pointer_names_as_xfce_keys_them(self):
        self.assertEqual(ls.device_key("Logitech USB Receiver (Mouse) 2.4G"), "Logitech_USB_Receiver_Mouse_24G")

    def test_sound(self):
        sinks, sources = ls.parse_wpctl(WPCTL)
        self.assertEqual([(s.id, s.default, s.volume, s.muted) for s in sinks],
                         [(38, True, 0.35, False), (48, False, 0.40, True)])
        self.assertEqual(sinks[0].name, "Ryzen HD Audio Estéreo")
        self.assertEqual([s.id for s in sources], [46])

    def test_bluetooth(self):
        self.assertEqual(ls.parse_devices("Device AA:BB:CC:DD:EE:FF WH-1000XM4\nnoise\n"),
                         [("AA:BB:CC:DD:EE:FF", "WH-1000XM4")])
        self.assertEqual(ls.parse_info("Device X\n\tPaired: yes\n\tConnected: no\n"),
                         {"Paired": "yes", "Connected": "no"})

    def test_compositor(self):
        path = self.file("picom.conf", PICOM)
        p = ls.Picom(path)
        self.assertEqual((p.get("corner-radius"), p.get("shadow"), p.get("blur-strength", "6")),
                         ("10", "true", "6"))
        p.set("corner-radius", 16)
        p.set("shadow", False)
        p.set("blur-strength", 3)
        text = self.read(path)
        self.assertIn("corner-radius = 16;", text)
        self.assertIn('{ match = "a"; corner-radius = 0; }', text)
        self.assertIn("shadow = false;", text)
        self.assertLess(text.index("blur-strength = 3;"), text.index("rules ="))
        self.assertTrue(p.animations())
        p.set_animations(False)
        self.assertFalse(ls.Picom(path).animations())
        p.set_animations(True)
        self.assertTrue(ls.Picom(path).animations())
        self.assertIn("triggers", self.read(path))

    def test_themes_and_their_frame(self):
        self.file("t/Lumen-A/openbox-3/themerc",
                  "border.width: 2\nmenu.items.bg.color: #101010\nmenu.items.active.bg.color: #ff0000\n")
        self.file("t/Other/gtk-3.0/gtk.css", "")
        themes = ls.window_themes([self.dir + "/t"])
        self.assertEqual(list(themes), ["Lumen-A"])
        self.assertEqual((themes["Lumen-A"]["bg"], themes["Lumen-A"]["accent"]), ("#101010", "#ff0000"))
        self.assertEqual(ls.themes_with([self.dir + "/t"], "gtk-3.0"), ["Other"])
        ls.set_border_width([self.dir + "/t"], 5)
        self.assertEqual(ls.border_width([self.dir + "/t"], "Lumen-A"), 5)

    def test_startup_programs(self):
        system = self.dir + "/sys"
        mine = self.dir + "/mine"
        self.file("sys/a.desktop", "[Desktop Entry]\nName=Agente\nExec=agent\n")
        self.file("sys/b.desktop", "[Desktop Entry]\nName=Otro\nExec=otro\nHidden=true\n")
        items = ls.autostart_entries([mine, system])
        self.assertEqual([(i.file, i.name, i.enabled) for i in items],
                         [("a.desktop", "Agente", True), ("b.desktop", "Otro", False)])
        ls.set_autostart(items[0], False, mine)
        ls.set_autostart(items[1], True, mine)
        self.assertEqual([i.enabled for i in ls.autostart_entries([mine, system])], [False, True])
        self.assertIn("Exec=agent", self.read(mine + "/a.desktop"))

    def test_a_missing_tool_is_not_an_error(self):
        self.assertIsNone(ls.run(["no-such-tool-here"]))

unittest.main()
