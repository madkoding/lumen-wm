"""The work environment's files, without a window."""
import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load

load("lumen_system")
lw = load("lumen_work")
lc = load("lumen_config")

RC = """<?xml version="1.0"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <desktops><number>4</number><names><name>escritorio 1</name><name>Trabajo</name></names></desktops>
  <applications>
    <application class="Gimp"><desktop>3</desktop></application>
    <application class="Slack"><desktop>2</desktop></application>
  </applications>
</openbox_config>
"""
MENU = """<openbox_menu>
<menu id="root-menu" label="Lumen">
  <menu id="apps-menu"/>
</menu>
</openbox_menu>
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.rc = self.file("rc.xml", RC)
        self.cfg = lc.Config(self.rc)

    def file(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def read(self, path):
        with open(path) as f:
            return f.read()

    def rules(self):
        return lc.Config(self.rc).rules()

    def test_settings_have_defaults_and_are_written_for_a_shell_to_read(self):
        path = os.path.join(self.dir, "work.conf")
        values = lw.read_conf(path)
        self.assertEqual((values["APPS"], values["COLOR"], values["WS"]), ("slack teams", "#ff8800", "1"))
        values.update(APPS="", DAYS="67", FROM="0830")
        lw.write_conf(path, values)
        self.assertIn("\nAPPS=none\n", self.read(path))
        self.assertEqual(lw.read_conf(path)["APPS"], "")
        self.assertEqual(lw.read_conf(path)["DAYS"], "67")

    def test_rules_mark_the_work_windows_and_send_them_to_their_desktop(self):
        self.assertFalse(lw.enabled(self.cfg))
        lw.mark_windows(self.cfg, "#00aa00", 3)
        self.assertTrue(lw.enabled(self.cfg))
        found = {r.get("class") or r.get("machine"): r for r in self.rules()}
        for name in ("com.slack.Slack", "TeamsWork", "WorkChrome", "WorkTerm"):
            self.assertEqual((found[name]["mark"], found[name]["desktop"]), ("#00aa00", "3"), name)
        self.assertEqual(found["trabajo"]["mark"], "#00aa00")
        self.assertNotIn("desktop", found["trabajo"])
        self.assertEqual(found["Gimp"], {"class": "Gimp", "desktop": "3"})
        lw.mark_windows(self.cfg, "#112233", 2)          # changed, not added again
        self.assertEqual(len([r for r in self.rules() if r.get("mark")]), 5)

    def test_turned_off_only_its_rules_go(self):
        lw.mark_windows(self.cfg, "#ff8800", 2)
        lw.unmark_windows(self.cfg)
        self.assertEqual(self.rules(), [{"class": "Gimp", "desktop": "3"}])

    def test_the_work_menu_goes_in_and_out_leaving_the_rest_alone(self):
        menu = self.file("menu.xml", MENU)
        lw.menu_on(menu, "/x/work")
        lw.menu_on(menu, "/x/work")
        text = self.read(menu)
        self.assertEqual(text.count('<menu id="work-menu" label='), 1)
        self.assertEqual(text.count('<menu id="work-menu"/>'), 1)
        self.assertIn("<command>/x/work open</command>", text)
        lw.menu_off(menu)
        self.assertEqual(self.read(menu), MENU)

    def test_the_desktop_keeps_its_name_when_it_moves(self):
        lw.move_desktop_name(self.cfg, 2, 3)
        self.assertEqual(lc.Config(self.rc).names(), ["escritorio 1", "", "Trabajo"])

    def test_the_timers_follow_the_hours(self):
        self.assertEqual(lw.calendar("12345", "0900"), "Mon,Tue,Wed,Thu,Fri *-*-* 09:00:00")
        calls = []
        lw.schedule(True, "67", "0830", "1400", self.dir, lambda cmd: calls.append(cmd[2:]) or "")
        start = self.read(self.dir + "/work-start.timer.d/lumen.conf")
        self.assertIn("OnCalendar=\nOnCalendar=Sat,Sun *-*-* 08:30:00", start)
        stop = self.read(self.dir + "/work-stop.timer.d/lumen.conf")
        self.assertIn("OnCalendar=Sat,Sun *-*-* 14:00:00", stop)
        self.assertIn("Persistent=false", stop)      # a missed closing must not close things later
        self.assertIn(["daemon-reload"], calls)
        self.assertIn(["enable", "work-start.timer", "work-stop.timer"], calls)
        del calls[:]
        lw.schedule(False, "67", "0830", "1400", self.dir, lambda cmd: calls.append(cmd[2:]) or "")
        self.assertIn(["disable", "--now", "work-start.timer", "work-stop.timer"], calls)

    def test_what_is_running(self):
        units = ("work-chrome-teams-12-3.service loaded active running x\n"
                 "work-term-4-5.service loaded active running y\nwork-start.service loaded inactive dead z\n")
        self.assertEqual(lw.running(units, "com.slack.Slack\n"), ["slack", "teams", "term"])


if __name__ == "__main__":
    unittest.main()
