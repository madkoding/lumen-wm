import importlib.machinery, importlib.util, json, os, sys, tempfile, unittest

prefix = sys.argv.pop(1)
sys.path.insert(0, prefix + "/share/lumen-wm")
loader = importlib.machinery.SourceFileLoader("settingsd", prefix + "/bin/lumen-settingsd")
spec = importlib.util.spec_from_loader("settingsd", loader)
settingsd = importlib.util.module_from_spec(spec)
loader.exec_module(settingsd)


class Volume:
    def __init__(self, mount=None, can=True, should=True):
        self.m, self.can, self.should, self.mounted = mount, can, should, 0

    def get_mount(self): return self.m
    def can_mount(self): return self.can
    def should_automount(self): return self.should
    def get_name(self): return "stick"
    def mount(self, *args): self.mounted += 1


class Automount(unittest.TestCase):
    def test_a_drive_that_comes_in_is_mounted(self):
        v = Volume()
        self.assertTrue(settingsd.automount(v))
        self.assertEqual(v.mounted, 1)

    def test_what_is_mounted_or_not_to_be_touched_is_left(self):
        for v in (Volume(mount=object()), Volume(can=False), Volume(should=False)):
            self.assertFalse(settingsd.automount(v))
            self.assertEqual(v.mounted, 0)

    def test_the_setting_can_forbid_it(self):
        settingsd.store.get = lambda ch, p, d=None: "false" if p == "/automount" else d
        v = Volume()
        self.assertFalse(settingsd.automount(v))
        self.assertEqual(v.mounted, 0)


if __name__ == "__main__":
    unittest.main()
