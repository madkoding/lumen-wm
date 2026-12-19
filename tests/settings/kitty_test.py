"""Kitty's config.toml, without a window."""
import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load

lk = load("lumen_kitty")

TOML = """# Kitty
stop_key = "Pause"   # emergency
max_steps = 60

[extra]
x = 1
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = os.path.join(self.dir, "kitty", "config.toml")

    def write(self, text):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w") as f:
            f.write(text)

    def text(self):
        with open(self.path) as f:
            return f.read()

    def test_a_missing_or_broken_file_reads_as_nothing(self):
        self.assertEqual(lk.read(self.path), {})
        self.write("a = = 1")
        self.assertEqual(lk.read(self.path), {})

    def test_a_value_replaces_its_line_and_keeps_the_rest(self):
        self.write(TOML)
        lk.set_value(self.path, "max_steps", 30)
        self.assertEqual(self.text(), TOML.replace("max_steps = 60", "max_steps = 30"))
        self.assertEqual(lk.read(self.path)["max_steps"], 30)

    def test_a_new_value_goes_before_the_first_table(self):
        self.write(TOML)
        lk.set_value(self.path, "home", "island")
        lines = self.text().splitlines()
        self.assertLess(lines.index('home = "island"'), lines.index("[extra]"))
        self.assertEqual(lk.read(self.path)["home"], "island")
        self.assertEqual(lk.read(self.path)["extra"], {"x": 1})

    def test_the_file_and_its_folder_are_made_when_there_are_none(self):
        lk.set_value(self.path, "stop_key", "ctrl+alt+k")
        self.assertEqual(self.text(), 'stop_key = "ctrl+alt+k"\n')

    def test_types_and_quotes(self):
        for key, value in (("temperature", 0.3), ("enable_thinking", True), ("model", 'a"b\\c')):
            lk.set_value(self.path, key, value)
            self.assertEqual(lk.read(self.path)[key], value)

    def test_a_key_that_is_not_a_bare_name_is_refused(self):
        with self.assertRaises(ValueError):
            lk.set_value(self.path, "a b\nc", 1)

    def test_no_kitty_on_the_bus_is_none_not_an_error(self):
        os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
        self.assertIsNone(lk.reload_running())
        self.assertFalse(lk.running())


if __name__ == "__main__":
    unittest.main()
