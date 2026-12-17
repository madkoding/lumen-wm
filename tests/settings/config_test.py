import os, shutil, sys, tempfile, unittest
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

lc = common.load("lumen_config")

class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = self.dir + "/rc.xml"
        shutil.copy(common.ROOT + "/data/rc.xml", self.path)
        self.original = open(self.path).read()
        self.c = lc.Config(self.path)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def again(self):
        return lc.Config(self.path)

    def test_reads_and_writes_a_value(self):
        self.assertEqual(self.c.get("focus/followMouse"), "no")
        self.c.set("focus/followMouse", True)
        self.assertEqual(self.again().get("focus/followMouse"), "yes")

    def test_makes_the_missing_nodes(self):
        self.assertEqual(self.c.get("snap/nothing/here", "x"), "x")
        self.c.set("snap/nothing/here", 3)
        self.assertEqual(self.again().get("snap/nothing/here"), "3")

    def test_keeps_comments_and_stays_valid(self):
        self.c.set("focus/followMouse", True)
        text = open(self.path).read()
        self.assertEqual(text.count("<!--"), self.original.count("<!--"))
        self.assertIn('xmlns="http://openbox.org/3.4/rc"', text)
        ET.fromstring(text.encode())

    def test_backup_once_and_undo(self):
        self.c.set("focus/followMouse", True)
        self.c.set("desktops/number", 7)
        self.assertEqual(open(self.path + ".antes-ajustes").read(), self.original)
        self.c.undo()
        self.assertEqual(open(self.path).read(), self.original)
        self.assertEqual(self.c.get("focus/followMouse"), "no")

    def test_fonts_by_place(self):
        self.c.set_font("ActiveWindow", "Sansation", 13, "bold")
        self.assertEqual(self.again().font("ActiveWindow"), ("Sansation", 13, "bold"))

    def test_refuses_doctype_and_entities(self):
        bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><openbox_config>&a;</openbox_config>'
        with self.assertRaises(ValueError):
            self.c.set_text(bomb)

    def test_lists(self):
        self.c.set_names(["web", "código & más"])
        self.assertEqual(self.again().names(), ["web", "código & más"])
        pins = [{"name": "Archivos", "icon": "x", "command": "thunar", "class": "Thunar"}]
        self.c.set_records("shelf/pins", "pin", pins)
        self.assertEqual(self.again().records("shelf/pins", "pin"), pins)

    def test_shortcuts(self):
        binds = self.c.keybinds()
        self.assertIn("A-F4", [b.key for b in binds])
        close = next(b for b in binds if b.key == "A-F4")
        self.assertEqual(close.actions, [("Close", {})])
        self.c.set_key(close, "W-q")
        self.assertIn("W-q", [b.key for b in self.again().keybinds()])
        self.c.add_keybind("W-x", [("Execute", {"command": "xterm -e top"})])
        added = next(b for b in self.again().keybinds() if b.key == "W-x")
        self.assertEqual(added.actions, [("Execute", {"command": "xterm -e top"})])
        self.c.remove(next(b for b in self.c.keybinds() if b.key == "W-x"))
        self.assertNotIn("W-x", [b.key for b in self.again().keybinds()])

    def test_actions_keep_what_they_do_not_show(self):
        b = self.c.keybinds()[0]
        xml = self.c.actions_xml(b)
        self.c.set_actions_xml(b, xml)
        self.assertEqual(self.again().keybinds()[0].actions, b.actions)
        with self.assertRaises(ValueError):
            self.c.set_actions_xml(b, "<action name='Close'>")

    def test_mouse_actions(self):
        binds = self.c.mousebinds()
        double = next(b for b in binds if (b.context, b.button, b.event) == ("Titlebar", "Left", "DoubleClick"))
        self.c.set_actions(double, [("Iconify", {})])
        double = next(b for b in self.again().mousebinds()
                      if (b.context, b.button, b.event) == ("Titlebar", "Left", "DoubleClick"))
        self.assertEqual(double.actions, [("Iconify", {})])
        self.c.add_mousebind("Titlebar", "Middle", "Click", [("Close", {})])
        self.assertIn(("Titlebar", "Middle", "Click"),
                      [(b.context, b.button, b.event) for b in self.again().mousebinds()])

    def test_application_rules(self):
        self.assertEqual(self.c.rules(), [])      # the examples are comments
        self.c.set_rules([{"class": "Thunar", "desktop": "2", "maximized": "yes"}])
        self.assertEqual(self.again().rules(),
                         [{"class": "Thunar", "desktop": "2", "maximized": "yes"}])
        self.c.set_rules([])
        self.assertEqual(self.again().rules(), [])

    def test_removing_a_rule_leaves_the_others_whole(self):
        self.c.set_text(self.original.replace("</openbox_config>",
            '<applications><application class="Gimp"><position force="yes"><x>0</x><y>0</y></position>'
            '<desktop>2</desktop></application><application class="Firefox"><maximized>yes</maximized>'
            '</application></applications></openbox_config>')
            if "<applications>" not in self.original else
            self.original.replace("<applications>",
            '<applications><application class="Gimp"><position force="yes"><x>0</x><y>0</y></position>'
            '<desktop>2</desktop></application><application class="Firefox"><maximized>yes</maximized>'
            '</application>'))
        self.c.remove_rule(0)
        self.assertEqual(self.again().rules(), [{"class": "Firefox", "maximized": "yes"}])
        self.assertNotIn('force="yes"', open(self.path).read().split('class="Firefox"')[1].split("</application>")[0])

    def test_a_rule_names_its_monitor_where_lumen_reads_it(self):
        self.c.set_rules([{"class": "a", "monitor": "2"}])
        self.assertEqual(self.again().rules(), [{"class": "a", "monitor": "2"}])
        app = ET.parse(self.path).getroot().find("{*}applications/{*}application")
        self.assertEqual(app.find("{*}position/{*}monitor").text, "2")
        self.c.set_rules([{"class": "a"}])
        self.assertEqual(self.again().rules(), [{"class": "a"}])

    def outside(self, old, new):
        text = open(self.path).read().replace(old, new, 1)
        with open(self.path, "w") as f:
            f.write(text)

    def test_an_edit_made_meanwhile_is_kept(self):
        self.outside("<focus>", "<!-- by hand --><focus>")
        self.c.set("snap/gap", 5)
        text = open(self.path).read()
        self.assertIn("by hand", text)
        self.assertEqual(self.again().get("snap/gap"), "5")
        self.c.undo()                       # back to what the hand left
        self.assertIn("by hand", open(self.path).read())

    def test_a_change_to_something_read_before_an_outside_edit_is_refused(self):
        bind = self.c.keybinds()[0]
        self.outside("<focus>", "<!-- by hand --><focus>")
        with self.assertRaises(lc.Stale):
            self.c.set_actions(bind, [("Close", {})])
        self.assertIn("by hand", open(self.path).read())
        with self.assertRaises(lc.Stale):
            self.c.set_text(self.original, based_on=self.original)

    def test_changing_an_action_keeps_what_it_holds_inside(self):
        bind = self.c.add_keybind("W-t", [("Execute", {"command": "a"})])
        self.c.set_actions_xml(bind, '<action name="Execute"><command>a</command>'
                                     '<startupnotify><enabled>yes</enabled></startupnotify></action>')
        self.c.set_action(bind, "Execute", {"command": "b"})
        xml = self.c.actions_xml(bind)
        self.assertIn("<command>b</command>", xml)
        self.assertIn("<startupnotify>", xml)

    def test_reading_a_font_adds_nothing(self):
        self.c.set_text(self.original.replace('place="MenuItem"', 'place="Other"'))
        self.c.font("MenuItem")
        self.c.set("snap/gap", 5)
        self.assertNotIn('place="MenuItem"', open(self.path).read())

    def test_raw_text_is_only_saved_if_it_parses(self):
        with self.assertRaises(ValueError):
            self.c.set_text("<openbox_config>")
        self.assertEqual(open(self.path).read(), self.original)
        self.c.set_text(self.original.replace("<number>4<", "<number>2<"))
        self.assertEqual(self.c.get("desktops/number"), "2")

    def test_tells_the_window_manager_after_a_write(self):
        calls = []
        c = lc.Config(self.path, on_change=lambda: calls.append(1))
        c.set("desktops/number", 2)
        c.set("desktops/number", 2)            # nothing changed
        self.assertEqual(len(calls), 1)

unittest.main()
