#!/usr/bin/python3
"""lumen_aur: reading PKGBUILDs without running them, finding what they need, the order of the builds. Nothing here
goes to the internet nor runs pacman: the answers are made up. Run with PYTHONPATH at the installed modules."""
import io, os, tarfile, tempfile, unittest

import lumen_aur as aur

PKGBUILD = r'''# Maintainer: someone
pkgname=hello-tool
_name=hello
pkgver=1.2
pkgrel=3
pkgdesc="Says hello (the ${_name} one)"
arch=('x86_64')
depends=('glibc' "libfoo>=2"
         'aurdep'   # from the AUR
)
makedepends=(git)
depends+=(extra)
source=("$_name-$pkgver.tar.gz::https://example.org/$_name.tar.gz" fix.patch)
install=hello.install

build() {
  depends=(not-this)
  make
}

package()
{
  makedepends=(nor-this)
}
'''

SRCINFO = '''pkgbase = split
\tpkgdesc = two in one
\tpkgver = 2.0
\tpkgrel = 1
\tepoch = 1
\tmakedepends = cmake
\tdepends = shared
\tdepends_x86_64 = lib64
\tdepends_aarch64 = libarm

pkgname = split-a
\tdepends = only-a

pkgname = split-b
\tprovides = split-b-bin=2.0
'''


def write(folder, name, text):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w") as f:
        f.write(text)
    return os.path.join(folder, name)


def srcinfo(base, names=None, depends=(), makedepends=(), provides=()):
    lines = ["pkgbase = " + base, "\tpkgver = 1", "\tpkgrel = 1"]
    lines += ["\tdepends = " + d for d in depends] + ["\tmakedepends = " + d for d in makedepends]
    for n in names or [base]:
        lines += ["", "pkgname = " + n] + ["\tprovides = " + p for p in provides]
    return "\n".join(lines) + "\n"


class Fake(aur.Query):
    """A system with some packages installed and some in its repositories, and an AUR of folders made here."""

    def __init__(self, root, installed=(), repos=(), aur_pkgs=None):
        self.root, self.installed, self.repos, self.aur_pkgs = root, set(installed), set(repos), aur_pkgs or {}
        self.fetched = []

    def unsatisfied(self, deps):
        return [d for d in deps if aur.name_of(d) not in self.installed]

    def in_repos(self, name):
        return name in self.repos

    def aur(self, names):
        return {n: {"Name": n, "PackageBase": self.aur_pkgs[n][0]} for n in names if n in self.aur_pkgs}

    def provider(self, name):
        for n, (base, text) in self.aur_pkgs.items():
            if name in text:
                return {"Name": n, "PackageBase": base}
        return None

    def fetch(self, base, cache=None):
        self.fetched.append(base)
        text = next(t for b, t in self.aur_pkgs.values() if b == base)
        folder = os.path.join(self.root, "aur", base)
        write(folder, "PKGBUILD", "pkgname=%s\n" % base)
        write(folder, ".SRCINFO", text)
        return folder


class Reading(unittest.TestCase):
    def test_a_pkgbuild_is_read_not_run(self):
        f = aur.read_pkgbuild(PKGBUILD)
        self.assertEqual(f["pkgname"], ["hello-tool"])
        self.assertEqual(f["pkgdesc"], ["Says hello (the hello one)"])
        self.assertEqual(f["depends"], ["glibc", "libfoo>=2", "aurdep", "extra"])
        self.assertEqual(f["makedepends"], ["git"])
        self.assertEqual(f["source"], ["hello-1.2.tar.gz::https://example.org/hello.tar.gz", "fix.patch"])

    def test_srcinfo_of_a_split_package(self):
        f = aur.read_srcinfo(SRCINFO, machine="x86_64")
        self.assertEqual(f["pkgname"], ["split-a", "split-b"])
        self.assertEqual(f["depends"], ["shared", "lib64", "only-a"])
        pkg = aur.Pkg("/x", f)
        self.assertEqual((pkg.base, pkg.version, pkg.names), ("split", "1:2.0-1", ["split-a", "split-b"]))
        self.assertEqual(pkg.gives(), {"split-a", "split-b", "split-b-bin"})

    def test_names_and_sources(self):
        self.assertEqual([aur.name_of(d) for d in ("a>=1", "b=2", "c: why", "d")], ["a", "b", "c", "d"])
        self.assertEqual([aur.local(s) for s in ("a::https://x/y", "fix.patch", "git+https://x", "n::sub/f.diff")],
                         [None, "fix.patch", None, "n"])


class Sources(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = self.dir.name

    def tar(self, name, members):
        path = os.path.join(self.root, name)
        with tarfile.open(path, "w:gz") as t:
            for member, data in members:
                info = tarfile.TarInfo(member)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        return path

    def test_what_is_a_source(self):
        folder = os.path.dirname(write(os.path.join(self.root, "clone"), "PKGBUILD", PKGBUILD))
        self.assertEqual(aur.source(folder), "folder")
        self.assertEqual(aur.source(os.path.join(folder, "PKGBUILD")), "pkgbuild")
        self.assertEqual(aur.source(self.tar("hello.tar.gz", [("hello/PKGBUILD", b"x")])), "snapshot")
        self.assertIsNone(aur.source(self.tar("other.tar.gz", [("other/README", b"x")])))
        self.assertIsNone(aur.source(self.root))

    def test_a_snapshot_that_would_write_outside_is_refused(self):
        bad = self.tar("bad.tar.gz", [("bad/PKGBUILD", b"x"), ("bad/../../evil", b"x")])
        with self.assertRaises(OSError):
            aur.unpack(bad, os.path.join(self.root, "out"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "evil")))

    def test_a_snapshot_unpacks(self):
        good = self.tar("good.tar.gz", [("good/PKGBUILD", b"pkgname=good\n"), ("good/.SRCINFO", b"pkgbase = good\n")])
        folder = aur.unpack(good, os.path.join(self.root, "out"))
        self.assertTrue(os.path.isfile(os.path.join(folder, "PKGBUILD")))

    def test_a_folder_is_copied_with_only_what_it_uses(self):
        clone = os.path.join(self.root, "clone")
        for name in ("PKGBUILD", "fix.patch", "hello.install", "unrelated.iso"):
            write(clone, name, PKGBUILD if name == "PKGBUILD" else "x")
        folder = aur.prepare(os.path.join(clone, "PKGBUILD"), cache=os.path.join(self.root, "cache"))
        self.assertEqual(sorted(os.listdir(folder)), ["PKGBUILD", "fix.patch", "hello.install"])
        self.assertEqual(aur.Pkg(folder, aur.read_fields(folder)).files(), ["PKGBUILD", "hello.install", "fix.patch"])


class Resolving(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = self.dir.name
        self.target = os.path.join(self.root, "target")
        write(self.target, "PKGBUILD", "x")

    def plan(self, target_srcinfo, **fake):
        write(self.target, ".SRCINFO", target_srcinfo)
        query = Fake(self.root, **fake)
        return aur.resolve(self.target, query), query

    def test_from_the_repositories_installed_and_the_aur(self):
        plan, query = self.plan(srcinfo("app", depends=["glibc", "qt6-base>=6", "libaur"], makedepends=["cmake"]),
                                installed={"glibc"}, repos={"qt6-base", "cmake", "zlib"},
                                aur_pkgs={"libaur": ("libaur", srcinfo("libaur", depends=["zlib", "libdeep"])),
                                          "libdeep": ("deep-base", srcinfo("deep-base", names=["libdeep"]))})
        self.assertEqual([b.base for b in plan.builds], ["app", "libaur", "deep-base"])
        self.assertEqual(plan.repo, ["qt6-base", "cmake", "zlib"])
        self.assertEqual(plan.missing, [])
        self.assertEqual([[b.base for b in layer] for layer in aur.layers(plan.builds)],
                         [["deep-base"], ["libaur"], ["app"]])

    def test_a_provider_and_something_nowhere(self):
        plan, query = self.plan(srcinfo("app", depends=["java-runtime", "ghost"]),
                                aur_pkgs={"jre-x": ("jre-x", srcinfo("jre-x", provides=["java-runtime"]))})
        self.assertEqual([b.base for b in plan.builds], ["app", "jre-x"])
        self.assertEqual(plan.missing, ["ghost"])

    def test_two_that_need_each_other(self):
        plan, query = self.plan(srcinfo("app", depends=["a"]),
                                aur_pkgs={"a": ("a", srcinfo("a", depends=["b"])), "b": ("b", srcinfo("b", depends=["a"]))})
        self.assertEqual(query.fetched, ["a", "b"])
        with self.assertRaises(ValueError) as e:
            aur.layers(plan.builds)
        self.assertIn("a, b", str(e.exception))


class Commands(unittest.TestCase):
    def test_install(self):
        self.assertIsNone(aur.install_args())
        self.assertEqual(aur.install_args(targets=["/c/a.pkg.tar.zst"]),
                         ["pacman", "-U", "--needed", "--noconfirm", "/c/a.pkg.tar.zst"])
        three = aur.install_args(["r"], ["/c/d b.pkg.tar.zst"], ["/c/t.pkg.tar.zst"])
        self.assertEqual(three[:2], ["sh", "-c"])
        self.assertIn("--asdeps r &&", three[2])
        self.assertIn("'/c/d b.pkg.tar.zst'", three[2])

    def test_package_names(self):
        self.assertEqual(aur.package_name("/o/my-tool-git-1.0.r5-2-x86_64.pkg.tar.zst"), "my-tool-git")


if __name__ == "__main__":
    unittest.main()
