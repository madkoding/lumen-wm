"""lumen_distro: which family of packages a distribution is, and how it names and handles them."""
import os, sys, tempfile, unittest
from unittest import mock

PREFIX = sys.argv.pop(1)
sys.path.insert(0, PREFIX + "/share/lumen-wm")
import lumen_distro as distro  # noqa: E402


def nothing(_tool):
    return None


class Family(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("LUMEN_DISTRO", None)

    def test_by_os_release(self):
        for release, fam in (({"ID": "debian"}, "debian"), ({"ID": "ubuntu", "ID_LIKE": "debian"}, "debian"),
                             ({"ID": "linuxmint", "ID_LIKE": "ubuntu"}, "debian"), ({"ID": "fedora"}, "fedora"),
                             ({"ID": "rocky", "ID_LIKE": "rhel centos fedora"}, "fedora"),
                             ({"ID": "opensuse-tumbleweed", "ID_LIKE": "opensuse suse"}, "suse"),
                             ({"ID": "arch"}, "arch"), ({"ID": "endeavouros", "ID_LIKE": "arch"}, "arch"),
                             ({"ID": "someday", "ID_LIKE": "Arch"}, "arch")):
            self.assertEqual(distro.family(release, have=nothing), fam, release)

    def test_by_its_package_manager_when_unknown(self):
        self.assertEqual(distro.family({"ID": "x"}, have=lambda t: "/usr/bin/" + t if t == "pacman" else None),
                         "arch")
        self.assertIsNone(distro.family({"ID": "x"}, have=nothing))

    def test_said_by_hand(self):
        os.environ["LUMEN_DISTRO"] = "fedora"
        self.assertEqual(distro.family({"ID": "debian"}, have=nothing), "fedora")
        os.environ["LUMEN_DISTRO"] = "beos"
        self.assertEqual(distro.family({"ID": "debian"}, have=nothing), "debian")

    def test_os_release_read(self):
        with tempfile.NamedTemporaryFile("w", suffix="os-release") as f:
            f.write('NAME="Fedora Linux"\nID=fedora\n# a comment\nID_LIKE=\'rhel\'\n')
            f.flush()
            self.assertEqual(distro.os_release(f.name), {"NAME": "Fedora Linux", "ID": "fedora", "ID_LIKE": "rhel"})


class Names(unittest.TestCase):
    def test_each_family_names_its_own(self):
        wanted = ["picom", "x11-xserver-utils", "xinput", "nitrogen", "xcape"]
        self.assertEqual(distro.package_names(wanted, "debian"), (wanted, []))
        self.assertEqual(distro.package_names(wanted, "fedora"), (["picom", "xset", "xinput", "nitrogen"], ["xcape"]))
        self.assertEqual(distro.package_names(wanted, "arch"),
                         (["picom", "xorg-xset", "xorg-xinput", "xcape"], ["nitrogen"]))
        self.assertEqual(distro.install_line(["a", "b"], "arch"), "sudo pacman -S --needed a b")
        self.assertIsNone(distro.install_line(["a"], None))

    def test_package_files(self):
        self.assertTrue(distro.is_package_file("/x/Krita_5.2_amd64.DEB", "debian"))
        self.assertFalse(distro.is_package_file("/x/a.rpm", "debian"))
        self.assertTrue(distro.is_package_file("/x/a-1.0-1.x86_64.rpm", "suse"))
        self.assertTrue(distro.is_package_file("/x/a-1.0-1-x86_64.pkg.tar.zst", "arch"))
        self.assertFalse(distro.is_package_file("/x/a.deb", None))

    def test_commands(self):
        self.assertEqual(distro.install_args("/x/a.rpm", "fedora"), ["dnf", "install", "-y", "/x/a.rpm"])
        self.assertEqual(distro.install_args("/x/a.pkg.tar.zst", "arch")[:2], ["pacman", "-U"])
        self.assertEqual(distro.install_args("/x/a.deb", "debian")[-2:], ["--no-remove", "/x/a.deb"])
        self.assertEqual(distro.remove_args("a", "suse"), ["zypper", "--non-interactive", "remove", "a"])
        with self.assertRaises(OSError):
            distro.package_info("/nonexistent.pkg", None)


if __name__ == "__main__":
    unittest.main()
