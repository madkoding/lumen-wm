import io, os, shutil, tarfile, tempfile, time, unittest, zipfile
from unittest import mock

from gi.repository import Gio, GLib

import lumen_files_archive as arc
from archive_fixtures import SEVEN, make


@unittest.skipUnless(SEVEN, "no 7z")
class TakingOut(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(arc.passwords.clear)
        self.dest = os.path.join(self.dir, "out")
        os.mkdir(self.dest)
        self.cache = os.path.join(self.dir, "cache")
        patch = mock.patch.object(GLib, "get_user_cache_dir", return_value=self.cache)
        patch.start()
        self.addCleanup(patch.stop)
        self.uri = make(os.path.join(self.dir, "t.zip"), {"a/b/c.txt": b"hello", "a/d.txt": b"d", "top.txt": b"t"})

    def read(self, path):
        with open(path, "rb") as f:
            return f.read()

    def test_one_file_out(self):
        got = arc.extract_members(self.uri, ["a/b/c.txt"], self.dest)
        self.assertEqual(got, [self.dest + "/c.txt"])
        self.assertEqual(self.read(got[0]), b"hello")
        self.assertEqual(os.listdir(self.dest), ["c.txt"])

    def test_a_folder_out_with_all_below(self):
        got = arc.extract_members(self.uri, ["a"], self.dest)
        self.assertEqual(got, [self.dest + "/a"])
        self.assertEqual(self.read(self.dest + "/a/b/c.txt"), b"hello")
        self.assertEqual(self.read(self.dest + "/a/d.txt"), b"d")
        self.assertEqual(os.listdir(self.dest), ["a"])

    def test_clash_gets_another_name(self):
        with open(self.dest + "/c.txt", "wb") as f:
            f.write(b"mine")
        got = arc.extract_members(self.uri, ["a/b/c.txt"], self.dest)
        self.assertEqual(got, [self.dest + "/c (2).txt"])
        self.assertEqual(self.read(self.dest + "/c.txt"), b"mine")

    def test_odd_names_come_out(self):
        names = ["-x", "a*b", "q?", "sp ace"]
        uri = make(os.path.join(self.dir, "odd.7z"), {n: n.encode() for n in names})
        got = arc.extract_members(uri, names, self.dest)
        self.assertEqual(sorted(os.path.basename(p) for p in got), sorted(names))
        for n in names:
            self.assertEqual(self.read(os.path.join(self.dest, n)), n.encode())

    def test_members_outside_are_refused(self):
        bad = os.path.join(self.dir, "bad.zip")
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("../evil", b"x")
            z.writestr("ok.txt", b"ok")
        uri = Gio.File.new_for_path(bad).get_uri()
        with self.assertRaises(ValueError):
            arc.extract_members(uri, ["evil"], self.dest)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "evil")))
        self.assertEqual(os.listdir(self.dest), [])
        tar = os.path.join(self.dir, "bad.tar")
        with tarfile.open(tar, "w") as tf:
            link = tarfile.TarInfo("l")
            link.type, link.linkname = tarfile.SYMTYPE, "../../etc"
            tf.addfile(link)
            inside = tarfile.TarInfo("l/x")
            inside.size = 1
            tf.addfile(inside, io.BytesIO(b"x"))
        with self.assertRaises(ValueError):
            arc.extract_members(Gio.File.new_for_path(tar).get_uri(), ["l"], self.dest)
        self.assertEqual(os.listdir(self.dest), [])

    def test_wrong_password_leaves_nothing(self):
        uri = make(os.path.join(self.dir, "e.zip"), {"x.txt": b"secret"}, password="S")
        with self.assertRaises(arc.NeedPassword):
            arc.extract_members(uri, ["x.txt"], self.dest)
        arc.passwords[uri] = "no"
        with self.assertRaises(arc.WrongPassword):
            arc.extract_members(uri, ["x.txt"], self.dest)
        self.assertEqual(os.listdir(self.dest), [])
        arc.passwords[uri] = "S"
        got = arc.extract_members(uri, ["x.txt"], self.dest)
        self.assertEqual(self.read(got[0]), b"secret")

    def test_cancel_leaves_nothing(self):
        c = Gio.Cancellable()
        c.cancel()
        with self.assertRaises(GLib.Error) as caught:
            arc.extract_members(self.uri, ["a"], self.dest, c)
        self.assertTrue(caught.exception.matches(Gio.io_error_quark(), Gio.IOErrorEnum.CANCELLED))
        self.assertEqual(os.listdir(self.dest), [])

    def test_tars_come_out(self):
        uri = make(os.path.join(self.dir, "t.tar.gz"), {"a/b/c.txt": b"tgz"})
        got = arc.extract_members(uri, ["a/b"], self.dest)
        self.assertEqual(self.read(got[0] + "/c.txt"), b"tgz")

    def test_open_copy_and_cache_cleaning(self):
        path = arc.open_copy(self.uri, "a/b/c.txt")
        self.assertTrue(path.startswith(arc.cache_root() + "/"))
        self.assertTrue(path.endswith("/a/b/c.txt"))
        self.assertEqual(self.read(path), b"hello")
        self.assertEqual(arc.open_copy(self.uri, "a/b/c.txt"), path)
        arc.clean_cache(now=time.time())
        self.assertTrue(os.path.exists(path))
        arc.clean_cache(now=time.time() + 2 * 86400)
        self.assertFalse(os.path.exists(path))

    def test_selection_size(self):
        got = arc.listing(self.uri)
        self.assertEqual(arc.selection_size(got, ["a", "top.txt"]), 7)


if __name__ == "__main__":
    unittest.main()
