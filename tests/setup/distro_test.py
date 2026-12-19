"""lumen_distro: which family of packages a distribution is, and how it names and handles them."""
import os, subprocess, sys, tempfile, unittest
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
        self.assertEqual(distro.install_args("/x/a.rpm", "fedora"),
                         ["dnf", "install", "-y", "--setopt=install_weak_deps=False", "/x/a.rpm"])
        self.assertEqual(distro.install_args("/x/a.pkg.tar.zst", "arch")[:2], ["pacman", "-U"])
        self.assertEqual(distro.install_args("/x/a.deb", "debian")[-2:], ["--no-remove", "/x/a.deb"])
        self.assertEqual(distro.remove_args("a", "suse"), ["zypper", "--non-interactive", "remove", "a"])
        with self.assertRaises(OSError):
            distro.package_info("/nonexistent.pkg", None)



APT = """NOTE: This is only a simulation!
Reading package lists...
The following packages will be REMOVED:
  old
The following NEW packages will be installed:
  dep krita
Remv old [1.0]
Inst dep (2.0 Debian:13/stable [amd64])
Inst krita (5.2 local-deb [amd64])
Conf dep (2.0 Debian:13/stable [amd64])
"""
DNF = """Updating and loading repositories:
Package                 Arch    Version      Repository        Size
Installing:
 krita                  x86_64  5.2-1.fc44   @commandline   1.0 MiB
Installing dependencies:
 libdep                 x86_64  2.0-1.fc44   fedora         2.0 MiB
Removing:
 old                    x86_64  1.0-1.fc44   @System        3.0 MiB

Transaction Summary:
 Installing:         2 packages
"""


class Packages(unittest.TestCase):
    def test_dependency_names(self):
        for dep, name in (("a (>= 1.2) | b", "a"), ("foo>=1.2", "foo"), ("pyqt5: for the GUI", "pyqt5"),
                          ("libx.so=1-64", "libx.so"), ("foo:any", "foo"), ("/usr/bin/xcape", "/usr/bin/xcape"),
                          ("(a if b)", None), ("  ", None)):
            self.assertEqual(distro.dependency_name(dep), name, dep)

    def test_what_installing_does(self):
        self.assertEqual(distro.read_preview(APT, "debian"), {"install": ["dep", "krita"], "remove": ["old"]})
        self.assertEqual(distro.read_preview(DNF, "fedora"), {"install": ["krita", "libdep"], "remove": ["old"]})
        self.assertEqual(distro.read_preview("krita\nlibdep\n", "arch"), {"install": ["krita", "libdep"],
                                                                         "remove": []})
        self.assertIsNone(distro.preview_args("/x/a.rpm", "fedora"))
        self.assertEqual(distro.preview_args("/x/a.deb", "debian", ["b"])[-2:], ["/x/a.deb", "b"])

    def test_install_with_optional_and_removing(self):
        self.assertEqual(distro.install_args("/x/a.deb", "debian", ["r"], remove=True)[-3:],
                         ["--no-install-recommends", "/x/a.deb", "r"])
        self.assertIn("--allowerasing", distro.install_args("/x/a.rpm", "fedora", remove=True))
        self.assertEqual(distro.install_args("/x/a.rpm", "suse", ["w"])[-2:], ["/x/a.rpm", "w"])
        self.assertIn("--ask=4", distro.install_args("/x/a.pkg.tar.zst", "arch", remove=True))
        two = distro.install_args("/x/a.pkg.tar.zst", "arch", ["o1", "o2"])
        self.assertEqual((two[:2], two[-3:]), (["sh", "-c"], ["/x/a.pkg.tar.zst", "o1", "o2"]))
        self.assertIn("--asdeps", two[2])


@unittest.skipUnless(distro.shutil.which("dpkg-deb") and distro.shutil.which("apt-get"), "not a Debian")
class DebFile(unittest.TestCase):
    """A real .deb, made here: its optional dependencies, conflicts and preview."""

    def make(self, name, **fields):
        root = os.path.join(self.dir.name, name)
        os.makedirs(root + "/DEBIAN")
        control = {"Package": name, "Version": "1.0", "Architecture": "all", "Maintainer": "t <t@t>",
                   "Description": "a test"}
        control.update(fields)
        with open(root + "/DEBIAN/control", "w") as f:
            f.write("".join("%s: %s\n" % kv for kv in control.items()))
        subprocess.run(["dpkg-deb", "--build", "-Zgzip", root, root + ".deb"], check=True, capture_output=True)
        return root + ".deb"

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_optional_and_conflicts(self):
        deb = self.make("lumen-probe-a", Recommends="coreutils, lumen-not-a-package-1 (>= 2)",
                        Suggests="lumen-not-a-package-2 | coreutils", Conflicts="coreutils, lumen-not-installed")
        self.assertEqual([(n, t) for n, __, t in distro.optional_deps(deb, "debian")],
                         [("lumen-not-a-package-1", True), ("lumen-not-a-package-2", False)])
        self.assertEqual(distro.declared_conflicts(deb, "debian"), ["coreutils"])

    def test_preview(self):
        deb = self.make("lumen-probe-b")
        r = subprocess.run(distro.preview_args(deb, "debian"), capture_output=True, text=True)
        self.assertEqual(distro.read_preview(r.stdout, "debian"), {"install": ["lumen-probe-b"], "remove": []})


if __name__ == "__main__":
    unittest.main()
