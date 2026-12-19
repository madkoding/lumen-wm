"""lumen-setup on machines with everything, with nothing, and with a setup of their own."""
import os, shutil, subprocess, sys, tempfile, unittest
from xml.dom import minidom

PREFIX = sys.argv.pop(1)
SETUP = PREFIX + "/bin/lumen-setup"


def texts(node, tag):
    return [n.firstChild.data if n.firstChild else "" for n in node.getElementsByTagName(tag)]


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.bin, self.home = self.dir + "/bin", self.dir + "/home"
        os.mkdir(self.bin)
        os.mkdir(self.home)
        self.conf = self.home + "/.config"

    def has(self, name, body="exit 0"):
        path = self.bin + "/" + name
        with open(path, "w") as f:
            f.write("#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)

    def everything(self):
        for name in ("nitrogen", "xinput", "xcape", "lumen-files", "lumen-terminal", "firefox-esr",
                     "lumen-start", "lumen-notify", "lumen-settings", "lumen-settingsd", "lumen-power"):
            self.has(name)
        self.has("picom", 'echo "v12.5"')
        self.has("fc-list", 'echo "Sansation"')

    def run_setup(self, *args, distro="debian"):
        env = {"HOME": self.home, "PATH": self.bin, "XDG_CONFIG_HOME": self.conf,
               "XDG_DATA_DIRS": self.dir + "/share", "LUMEN_DISTRO": distro}
        return subprocess.run([SETUP, *args], env=env, capture_output=True, text=True)

    def read(self, name):
        with open(self.conf + "/" + name) as f:
            return f.read()

    def shelf(self):
        return minidom.parse(self.conf + "/lumen/rc.xml").getElementsByTagName("shelf")[0]

    def test_a_machine_with_everything_gets_the_whole_look(self):
        self.everything()
        done = self.run_setup()
        self.assertEqual(done.returncode, 0, done.stderr)
        rc = minidom.parse(self.conf + "/lumen/rc.xml")
        self.assertEqual(texts(rc.getElementsByTagName("theme")[0], "name")[0], "Lumen-Mocha")
        shelf = self.shelf()
        self.assertEqual(texts(shelf, "enabled")[0], "yes")
        self.assertEqual(texts(shelf, "launcher")[0], "lumen-start")
        self.assertEqual(texts(shelf, "font")[0], "Sansation")
        self.assertEqual(texts(shelf, "command")[:3], ["lumen-terminal", "lumen-files", "firefox-esr"])
        keys = [k.getAttribute("key") for k in rc.getElementsByTagName("keybind")]
        self.assertIn("C-A-space", keys)
        self.assertIn("W-Return", keys)
        # the shelf looks for a compositor when it is made: tell it once there is one
        self.assertIn("picom -b && lumen-wm --reconfigure", self.read("lumen/autostart"))
        self.assertIn("blur-method", self.read("picom/picom.conf"))
        self.assertIn("<command>lumen-settings</command>", self.read("lumen/menu.xml"))
        minidom.parse(self.conf + "/lumen/menu.xml")

    def test_pins_take_their_icons_from_papirus(self):
        self.everything()
        os.makedirs(self.dir + "/share/icons/Papirus-Dark")
        self.run_setup()
        self.assertEqual(texts(self.shelf(), "iconTheme")[0], "Papirus-Dark")
        self.assertEqual(texts(self.shelf(), "icon")[:3],
                         ["utilities-terminal", "system-file-manager", "web-browser"])

    def test_without_papirus_each_pin_has_its_programs_own_icon(self):
        self.everything()
        self.run_setup()
        self.assertEqual(texts(self.shelf(), "iconTheme")[0], "hicolor")
        self.assertEqual(texts(self.shelf(), "icon")[:3], ["utilities-terminal", "system-file-manager", "firefox-esr"])

    def test_a_bare_machine_still_gets_a_working_desktop(self):
        done = self.run_setup()
        self.assertEqual(done.returncode, 0, done.stderr)
        shelf = self.shelf()
        self.assertEqual(texts(shelf, "enabled")[0], "yes")
        self.assertEqual(texts(shelf, "launcher")[0], "")       # the button shows the root menu
        self.assertEqual(texts(shelf, "font")[0], "")
        self.assertEqual(texts(shelf, "opacity")[0], "100")     # nothing to see through without picom
        self.assertFalse(os.path.exists(self.conf + "/picom/picom.conf"))
        ran = subprocess.run(["/bin/sh", self.conf + "/lumen/autostart"], env={"PATH": self.bin, "HOME": self.home},
                             capture_output=True, text=True)
        self.assertEqual(ran.stderr, "")
        self.assertIn("apt install", done.stdout)

    def test_the_packages_are_named_as_the_distribution_does(self):
        fedora = self.run_setup(distro="fedora").stdout
        self.assertIn("sudo dnf install", fedora)
        self.assertIn(" xset", fedora)
        self.assertNotIn("x11-xserver-utils", fedora)
        lacking, = [line for line in fedora.splitlines() if line.startswith("Not in")]
        self.assertIn("xcape", lacking)                 # Fedora has none: said apart
        arch = self.run_setup("--force", distro="arch").stdout     # a second run, so --force
        self.assertIn("sudo pacman -S --needed", arch)
        self.assertIn("xorg-xinput", arch)
        self.assertIn("nitrogen", [line for line in arch.splitlines() if line.startswith("Not in")][0])

    def test_lumens_own_compositor_comes_before_picom(self):
        self.everything()
        self.has("lumen-compositor", 'echo "v12.5 (Lumen)"')
        done = self.run_setup()
        self.assertEqual(done.returncode, 0, done.stderr)
        autostart = self.read("lumen/autostart")
        self.assertIn("lumen-compositor -b && lumen-wm --reconfigure", autostart)
        self.assertNotIn("picom -b", autostart)
        self.assertIn("blur-method", self.read("picom/picom.conf"))
        self.assertEqual(texts(self.shelf(), "opacity")[0], "65")

    def test_lumens_own_compositor_needs_no_picom(self):
        self.has("lumen-compositor", 'echo "v12.5 (Lumen)"')
        done = self.run_setup()
        self.assertIn("lumen-compositor -b", self.read("lumen/autostart"))
        self.assertNotIn("picom", done.stdout.split("apt install")[-1])

    def test_the_nvidia_line_is_only_an_example(self):
        self.everything()
        self.has("nvidia-settings")
        self.run_setup()
        self.assertNotIn("AllowFlipping", self.read("lumen/autostart"))

    def test_an_old_picom_is_left_alone(self):
        self.has("picom", 'echo "v10.2"')
        self.assertEqual(self.run_setup().returncode, 0)
        self.assertNotIn("picom -b", self.read("lumen/autostart"))

    def test_a_setup_of_ones_own_is_not_overwritten(self):
        os.makedirs(self.conf + "/lumen")
        with open(self.conf + "/lumen/autostart", "w") as f:
            f.write("mine\n")
        done = self.run_setup()
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.read("lumen/autostart"), "mine\n")
        self.assertFalse(os.path.exists(self.conf + "/lumen/rc.xml"))
        self.assertIn("--force", done.stderr)

    def test_force_keeps_a_copy_of_what_was_there(self):
        self.has("lumen-notify")
        os.makedirs(self.conf + "/lumen")
        with open(self.conf + "/lumen/autostart", "w") as f:
            f.write("mine\n")
        for _ in range(2):
            self.assertEqual(self.run_setup("--force").returncode, 0)
        self.assertEqual(self.read("lumen/autostart.before-setup-1"), "mine\n")
        self.assertIn("lumen-notify", self.read("lumen/autostart.before-setup-2"))


if __name__ == "__main__":
    unittest.main()
