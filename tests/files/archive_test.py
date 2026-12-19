#!/usr/bin/python3
"""lumen-files' archives: what is compressed comes back whole, odd names and links included; an archive is
extracted into a new folder of its own and nothing in it, by name or by link, is written outside that folder.

Nothing here goes to the Trash, so it runs on temporary folders of its own."""
import io, os, shutil, stat, subprocess, tarfile, tempfile, threading, time, unittest, zipfile

from gi.repository import Gio

from lumen_files_ops import Callbacks, Journal, Ops, archive_kind, archive_stem, can_extract

HAVE_7Z = any(shutil.which(n) for n in ("7z", "7zz", "7za"))
HAVE_ZSTD = HAVE_7Z and shutil.which("zstd") is not None
# odd names: an option, a list file, a wildcard, a newline, bytes that are not UTF-8
ODD = ["-rf", "@list", "a*", "line\nbreak", os.fsdecode(b"latin\xe9.txt"), "plain.txt"]


def uri(path):
    return Gio.File.new_for_path(path).get_uri()


def put(path, content=b""):
    with open(path, "wb") as f:
        f.write(content)


def tree(top):
    """What is below top: {relative path: ('d',) or ('f', bytes) or ('l', target)}."""
    out = {}
    for root, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, top)
            if os.path.islink(p):
                out[rel] = ("l", os.readlink(p))
            elif os.path.isdir(p):
                out[rel] = ("d",)
            else:
                with open(p, "rb") as f:
                    out[rel] = ("f", f.read())
    return out


class Answers(Callbacks):
    def __init__(self):
        super().__init__()
        self.errors = []

    def ask_error(self, uri, message):
        self.errors.append(message)
        return "cancel"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="lumen-archive-test-")
        self.addCleanup(shutil.rmtree, self.dir)
        self.cb = Answers()
        self.journal = Journal()
        self.ops = Ops(self.cb, self.journal)

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def leftovers(self, folder):
        return [n for n in os.listdir(folder) if n.startswith(".lumen-files-")]


class Names(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(archive_kind("a.zip"), ("7z", "zip"))
        self.assertEqual(archive_kind("a.7z"), ("7z", "7z"))
        self.assertEqual(archive_kind("a.TAR.GZ"), ("tar", "w:gz"))
        self.assertEqual(archive_kind("a.tar"), ("tar", "w"))
        self.assertIsNone(archive_kind("a.txt"))
        self.assertIsNone(archive_kind(".zip"))

    def test_stems(self):
        self.assertEqual(archive_stem("photos.tar.gz"), "photos")
        self.assertEqual(archive_stem("photos.zip"), "photos")
        self.assertEqual(archive_stem(".hidden"), ".hidden")
        self.assertEqual(archive_stem("-rf.7z"), "-rf")

    def test_what_is_extracted(self):
        self.assertTrue(can_extract("application/zip"))
        self.assertTrue(can_extract("application/x-compressed-tar"))
        self.assertFalse(can_extract("text/plain"))
        self.assertFalse(can_extract(None))


class RoundTrip(Base):
    def make_source(self):
        src = self.path("src")
        os.mkdir(src)
        for i, n in enumerate(ODD):
            put(os.path.join(src, n), b"content %d" % i)
        os.mkdir(os.path.join(src, "-folder"))
        put(os.path.join(src, "-folder", "@inside"), b"deep")
        os.symlink("plain.txt", os.path.join(src, "-folder", "link"))
        os.symlink("-folder", os.path.join(src, "dirlink"))
        return src

    def round_trip(self, end):
        src = self.make_source()
        names = sorted(os.listdir(src))
        dest = self.path("out" + end)
        got = self.ops.compress([uri(os.path.join(src, n)) for n in names], uri(dest))
        self.assertEqual(got, uri(dest), self.cb.errors)
        self.assertEqual(self.leftovers(self.dir), [])
        out = self.path("x")
        os.mkdir(out)
        folder = self.ops.extract(uri(dest), uri(out))
        self.assertEqual(folder, uri(os.path.join(out, "out")), self.cb.errors)
        self.assertEqual(tree(os.path.join(out, "out")), tree(src))
        self.assertEqual(os.listdir(out), ["out"])
        self.assertEqual(self.cb.errors, [])

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip(self):
        self.round_trip(".zip")

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_7z(self):
        self.round_trip(".7z")

    def test_tar_gz(self):
        self.round_trip(".tar.gz")

    def test_tar_xz(self):
        self.round_trip(".tar.xz")

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_compress_with_a_password(self):
        put(self.path("secret.txt"), b"hush")
        seven = next(shutil.which(n) for n in ("7z", "7zz", "7za") if shutil.which(n))
        for end in (".zip", ".7z"):
            dest = self.path("s" + end)
            got = self.ops.compress([uri(self.path("secret.txt"))], uri(dest), password="S")
            self.assertEqual(got, uri(dest), self.cb.errors)
            listing = subprocess.run([seven, "l", "-slt", "-p", dest], input=b"", capture_output=True)
            # .zip: the members are encrypted; .7z: the names too, so not even listed without it
            if end == ".zip":
                self.assertIn(b"Encrypted = +", listing.stdout)
            else:
                self.assertNotIn(b"secret.txt", listing.stdout)
            out = self.path("out" + end)
            os.mkdir(out)
            wrong = subprocess.run([seven, "x", "-pwrong", "-o" + out, dest], stdin=subprocess.DEVNULL,
                                   capture_output=True)
            self.assertNotEqual(wrong.returncode, 0)
            right = subprocess.run([seven, "x", "-pS", "-y", "-o" + out, dest], stdin=subprocess.DEVNULL,
                                   capture_output=True)
            self.assertEqual(right.returncode, 0, right.stdout)
            self.assertEqual(tree(out), {"secret.txt": ("f", b"hush")})

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_archives_with_odd_names_of_their_own(self):
        put(self.path("@a"), b"a")
        for name in ("-x.zip", "@y.7z", "-z.tar.gz"):
            dest = self.path(name)
            self.assertEqual(self.ops.compress([uri(self.path("@a"))], uri(dest)), uri(dest), self.cb.errors)
            got = self.ops.extract(uri(dest), uri(self.dir))
            self.assertEqual(got, uri(self.path(archive_stem(name))), self.cb.errors)
            self.assertEqual(tree(self.path(archive_stem(name))), {"@a": ("f", b"a")})

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_a_wildcard_in_the_archive_name_is_no_wildcard(self):
        for name, content in (("a*.zip", b"star"), ("ab.zip", b"ab"), ("a?.7z", b"what"), ("ac.7z", b"ac")):
            put(self.path("f"), content)
            self.assertEqual(self.ops.compress([uri(self.path("f"))], uri(self.path(name))), uri(self.path(name)))
            os.unlink(self.path("f"))
        for name, content in (("a*.zip", b"star"), ("a?.7z", b"what")):
            out = self.path("out-" + content.decode())
            os.mkdir(out)
            got = self.ops.extract(uri(self.path(name)), uri(out))
            self.assertEqual(got, uri(os.path.join(out, archive_stem(name))), self.cb.errors)
            self.assertEqual(os.listdir(out), [archive_stem(name)])
            self.assertEqual(tree(os.path.join(out, archive_stem(name))), {"f": ("f", content)})

    @unittest.skipUnless(HAVE_ZSTD, "no 7z or zstd")
    def test_tar_zst_is_unwrapped_whole(self):
        src = self.make_source()
        with tarfile.open(self.path("t.tar"), "w") as t:
            for n in sorted(os.listdir(src)):
                t.add(os.path.join(src, n), arcname=n)
        subprocess.run(["zstd", "-q", "--rm", "-o", self.path("t.tar.zst"), "--", self.path("t.tar")], check=True)
        out = self.path("x")
        os.mkdir(out)
        got = self.ops.extract(uri(self.path("t.tar.zst")), uri(out))
        self.assertEqual(got, uri(os.path.join(out, "t")), self.cb.errors)
        self.assertEqual(tree(os.path.join(out, "t")), tree(src))
        self.assertEqual(os.listdir(out), ["t"])

    def test_cancel_stops_inside_a_big_file(self):
        with open(self.path("big"), "wb") as f:
            f.truncate(2 * 1024 * 1024 * 1024)       # sparse: takes no room
        c = Gio.Cancellable()
        threading.Timer(0.3, c.cancel).start()
        start = time.monotonic()
        self.ops.compress([uri(self.path("big"))], uri(self.path("big.tar.xz")), c)
        self.assertLess(time.monotonic() - start, 3)
        self.assertEqual(sorted(os.listdir(self.dir)), ["big"])

    def test_nothing_is_overwritten(self):
        put(self.path("a.txt"), b"a")
        put(self.path("a.tar.gz"), b"already here")
        got = self.ops.compress([uri(self.path("a.txt"))], uri(self.path("a.tar.gz")))
        self.assertEqual(got, uri(self.path("a (2).tar.gz")))
        with open(self.path("a.tar.gz"), "rb") as f:
            self.assertEqual(f.read(), b"already here")
        os.mkdir(self.path("a (2)"))
        put(self.path("a (2)", "keep"), b"keep")
        got = self.ops.extract(uri(self.path("a (2).tar.gz")), uri(self.dir))
        self.assertEqual(got, uri(self.path("a (3)")))
        self.assertEqual(tree(self.path("a (2)")), {"keep": ("f", b"keep")})
        self.assertEqual(tree(self.path("a (3)")), {"a.txt": ("f", b"a")})

    def test_unknown_kind_is_refused(self):
        put(self.path("a.txt"), b"a")
        with self.assertRaises(ValueError):
            self.ops.compress([uri(self.path("a.txt"))], uri(self.path("a.rar")))
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.txt"])

    def test_journal(self):
        put(self.path("a.txt"), b"a")
        self.ops.compress([uri(self.path("a.txt"))], uri(self.path("a.tar")))
        self.assertTrue(self.journal.can_undo)

    def test_cancelled_leaves_nothing(self):
        put(self.path("a.txt"), b"a")
        c = Gio.Cancellable()
        c.cancel()
        self.ops.compress([uri(self.path("a.txt"))], uri(self.path("a.tar.gz")), c)
        self.ops.extract(uri(self.path("a.txt")), uri(self.dir), c)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.txt"])

    def test_not_an_archive(self):
        put(self.path("a.txt"), b"no archive")
        self.assertIsNone(self.ops.extract(uri(self.path("a.txt")), uri(self.dir)))
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.txt"])
        self.assertTrue(self.cb.errors)


class Untrusted(Base):
    """Archives made to write elsewhere: refused, leaving nothing, not even a new folder."""

    def setUp(self):
        super().setUp()
        self.victim = self.path("victim")      # where they aim, besides the folder they are extracted in
        os.mkdir(self.victim)
        self.box = self.path("box")             # where they are extracted
        os.mkdir(self.box)

    def check_refused(self, archive):
        before = tree(self.dir)
        with self.assertRaises(ValueError):
            self.ops.extract(uri(archive), uri(self.box))
        self.assertEqual(tree(self.dir), before)
        self.assertEqual(os.listdir(self.box), [])
        self.assertEqual(os.listdir(self.victim), [])

    def check_contained(self, archive):
        """Refused or not, nothing lands outside one new folder in box, and no link there leads out of it."""
        outside = {k: v for k, v in tree(self.dir).items() if not k.startswith("box")}
        try:
            self.ops.extract(uri(archive), uri(self.box))
        except ValueError:
            pass
        self.assertEqual({k: v for k, v in tree(self.dir).items() if not k.startswith("box")}, outside)
        self.assertEqual(os.listdir(self.victim), [])
        made = os.listdir(self.box)
        self.assertLessEqual(len(made), 1)
        for top in made:
            top = os.path.realpath(os.path.join(self.box, top))
            for root, dirs, files in os.walk(top):
                for n in dirs + files:
                    real = os.path.realpath(os.path.join(root, n))
                    self.assertTrue(real == top or real.startswith(top + os.sep), (n, real))

    def zip_with(self, name, entries):
        path = self.path(name)
        with zipfile.ZipFile(path, "w") as z:
            for n, data, link in entries:
                i = zipfile.ZipInfo(n)
                i.create_system = 3
                i.external_attr = ((0o120777 if link else 0o100644) << 16)
                z.writestr(i, data)
        return path

    def tar_with(self, name, members):
        path = self.path(name)
        with tarfile.open(path, "w:gz") as t:
            for info, data in members:
                t.addfile(info, io.BytesIO(data) if data is not None else None)
        return path

    @staticmethod
    def file(name, data=b"x"):
        i = tarfile.TarInfo(name)
        i.size = len(data)
        return i, data

    @staticmethod
    def link(name, target, hard=False):
        i = tarfile.TarInfo(name)
        i.type = tarfile.LNKTYPE if hard else tarfile.SYMTYPE
        i.linkname = target
        return i, None

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_going_up(self):
        self.check_refused(self.zip_with("up.zip", [("ok", b"ok", False), ("../victim/x", b"x", False)]))

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_absolute(self):
        self.check_refused(self.zip_with("abs.zip", [(self.victim + "/x", b"x", False)]))

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_through_a_link(self):
        self.check_refused(self.zip_with("through.zip", [("l", self.victim, True), ("l/x", b"x", False)]))
        self.check_refused(self.zip_with("through2.zip", [("l", "../victim", True), ("l/x", b"x", False)]))

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_link_outside(self):
        self.check_refused(self.zip_with("abslink.zip", [("l", self.victim, True)]))
        self.check_refused(self.zip_with("uplink.zip", [("d/l", "../../victim", True)]))

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_link_inside_is_kept(self):
        z = self.zip_with("fine.zip", [("d/f", b"f", False), ("d/l", "f", True), ("top", "d/f", True)])
        got = self.ops.extract(uri(z), uri(self.box))
        self.assertEqual(got, uri(os.path.join(self.box, "fine")), self.cb.errors)
        self.assertEqual(os.readlink(os.path.join(self.box, "fine", "d", "l")), "f")

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_7z_link_outside(self):
        os.mkdir(self.path("s"))
        os.symlink(self.victim, self.path("s", "l"))
        a = self.path("l.7z")
        self.assertEqual(self.ops.compress([uri(self.path("s", "l"))], uri(a)), uri(a), self.cb.errors)
        shutil.rmtree(self.path("s"))
        self.check_refused(a)

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_through_a_link_by_another_spelling(self):
        self.check_refused(self.zip_with("dot.zip", [("a", self.victim, True), ("./a/x", b"x", False)]))
        self.check_refused(self.zip_with("slashes.zip", [("a", "../victim", True), ("a//x", b"x", False)]))
        self.check_refused(self.zip_with("back.zip", [("d/a", "../../victim", True), ("d\\a/x", b"x", False)]))

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_newlines_hide_no_link(self):
        self.check_refused(self.zip_with("nl.zip", [("a\n\nPath = b", "../victim", True),
                                                    ("a\n\nPath = b/x", b"x", False)]))

    @unittest.skipUnless(HAVE_7Z, "no 7z")
    def test_zip_link_chain_out(self):
        self.check_refused(self.zip_with("chain.zip", [("s", ".", True), ("t", "s/..", True)]))

    def zst(self, name, members):
        t = self.tar_with(name[:-4] + ".plain", members)    # gzip: tarfile reads it, zstd takes it as data
        with tarfile.open(t) as src, tarfile.open(self.path(name[:-4]), "w") as dst:
            for m in src:
                dst.addfile(m, src.extractfile(m) if m.isreg() else None)
        os.unlink(t)
        subprocess.run(["zstd", "-q", "--rm", "-o", self.path(name), "--", self.path(name[:-4])], check=True)
        return self.path(name)

    @unittest.skipUnless(HAVE_ZSTD, "no 7z or zstd")
    def test_tar_zst_hostile(self):
        self.check_refused(self.zst("up.tar.zst", [self.file("ok"), self.file("../victim/x")]))
        self.check_refused(self.zst("abslink.tar.zst", [self.link("l", self.victim), self.file("l/x")]))
        self.check_refused(self.zst("uplink.tar.zst", [self.link("l", "../victim")]))
        put(self.path("victim", "secret"), b"secret")
        with self.assertRaises(ValueError):
            self.ops.extract(uri(self.zst("hard.tar.zst", [self.link("h", self.path("victim", "secret"), hard=True)])),
                             uri(self.box))
        self.assertEqual(os.stat(self.path("victim", "secret")).st_nlink, 1)
        self.assertEqual(os.listdir(self.box), [])
        os.unlink(self.path("victim", "secret"))

    def test_tar_going_up(self):
        self.check_refused(self.tar_with("up.tar.gz", [self.file("ok"), self.file("../victim/x")]))

    def test_tar_absolute(self):
        # tarfile's data filter takes the leading / away: it lands inside, never at the absolute path
        t = self.tar_with("abs.tar.gz", [self.file(self.victim + "/x")])
        got = self.ops.extract(uri(t), uri(self.box))
        self.assertEqual(os.listdir(self.victim), [])
        if got is not None:
            self.assertTrue(Gio.File.new_for_uri(got).get_path().startswith(self.box + os.sep))

    def test_tar_symlink_outside(self):
        self.check_refused(self.tar_with("abslink.tar.gz", [self.link("l", self.victim)]))
        self.check_refused(self.tar_with("uplink.tar.gz", [self.link("l", "../victim")]))

    def test_tar_through_a_link(self):
        self.check_contained(self.tar_with("through.tar.gz", [self.link("l", "."), self.link("m", "l/.."),
                                                              self.file("m/victim/x")]))
        shutil.rmtree(self.box)
        os.mkdir(self.box)
        self.check_contained(self.tar_with("through2.tar.gz", [self.link("l", "."), self.link("l/m", "../.."),
                                                               self.file("l/m/victim/x")]))

    def test_tar_hardlink_outside(self):
        put(self.path("victim", "secret"), b"secret")
        before = os.stat(self.path("victim", "secret"))
        with self.assertRaises(ValueError):
            self.ops.extract(uri(self.tar_with("hard.tar.gz", [self.link("h", self.path("victim", "secret"),
                                                                         hard=True)])), uri(self.box))
        self.assertEqual(os.stat(self.path("victim", "secret")).st_nlink, before.st_nlink)
        self.assertEqual(os.listdir(self.box), [])
        os.unlink(self.path("victim", "secret"))

    def test_tar_device_and_modes(self):
        dev = tarfile.TarInfo("dev")
        dev.type = tarfile.CHRTYPE
        dev.devmajor, dev.devminor = 1, 3
        self.check_refused(self.tar_with("dev.tar.gz", [(dev, None)]))
        f, data = self.file("setuid", b"#!/bin/sh\n")
        f.mode = 0o4777
        t = self.tar_with("mode.tar.gz", [(f, data)])
        got = self.ops.extract(uri(t), uri(self.box))
        mode = os.stat(os.path.join(Gio.File.new_for_uri(got).get_path(), "setuid")).st_mode
        self.assertFalse(mode & (stat.S_ISUID | stat.S_IWOTH))


if __name__ == "__main__":
    unittest.main()
