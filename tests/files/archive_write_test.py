import gzip, os, shutil, tempfile, unittest
from unittest import mock

from gi.repository import Gio, GLib

import lumen_files_archive as arc
from archive_fixtures import SEVEN, ZSTD, make

FORMATS = ["t.zip", "t.7z", "t.tar", "t.tar.gz", "t.tar.xz", "t.tar.bz2"] + (["t.tar.zst"] if ZSTD else [])


@unittest.skipUnless(SEVEN, "no 7z")
class Changing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(arc.passwords.clear)
        patch = mock.patch.object(GLib, "get_user_cache_dir", return_value=os.path.join(self.dir, "cache"))
        patch.start()
        self.addCleanup(patch.stop)

    def file(self, name, data):
        path = os.path.join(self.dir, "src", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def each(self):
        """(name, URI) of one fresh archive of each format; each test runs on each in a subTest."""
        out = []
        for name in FORMATS:
            folder = tempfile.mkdtemp(dir=self.dir)
            out.append((name, make(os.path.join(folder, name), {"a/b/c.txt": b"c", "top.txt": b"t"})))
        return out

    def content(self, uri, inner):
        out = tempfile.mkdtemp(dir=self.dir)
        got = arc.extract_members(uri, [inner], out)
        with open(got[0], "rb") as f:
            return f.read()

    def test_add_into_a_folder(self):
        p = self.file("new.txt", b"new")
        for name, uri in self.each():
            with self.subTest(name):
                self.assertEqual(arc.add(uri, [p], "a/b"), ["a/b/new.txt"])
                got = arc.listing(uri)
                self.assertIn("a/b/new.txt", got.members)
                self.assertIn("a/b/c.txt", got.members)
                self.assertIn("top.txt", got.members)
                self.assertEqual(self.content(uri, "a/b/new.txt"), b"new")

    def test_add_a_folder(self):
        self.file("dir/x/y.txt", b"y")
        for name, uri in self.each():
            with self.subTest(name):
                self.assertEqual(arc.add(uri, [os.path.join(self.dir, "src", "dir")], ""), ["dir"])
                self.assertIn("dir/x/y.txt", arc.listing(uri).members)

    def test_add_a_clashing_name_gets_another(self):
        p = self.file("c.txt", b"other")
        for name, uri in self.each():
            with self.subTest(name):
                self.assertEqual(arc.add(uri, [p], "a/b"), ["a/b/c (2).txt"])
                self.assertEqual(self.content(uri, "a/b/c.txt"), b"c")
                self.assertEqual(self.content(uri, "a/b/c (2).txt"), b"other")

    def test_delete_rename_move_mkdir(self):
        for name, uri in self.each():
            with self.subTest(name):
                arc.delete(uri, ["top.txt"])
                self.assertNotIn("top.txt", arc.listing(uri).members)
                self.assertEqual(arc.rename(uri, "a", "z"), "z")
                got = arc.listing(uri)
                self.assertIn("z/b/c.txt", got.members)
                self.assertNotIn("a/b/c.txt", got.members)
                self.assertEqual(arc.mkdir(uri, "z", "new"), "z/new")
                self.assertTrue(arc.listing(uri).members["z/new"].is_dir)
                self.assertEqual(arc.move(uri, ["z/b/c.txt"], "z/new"), ["z/new/c.txt"])
                got = arc.listing(uri)
                self.assertIn("z/new/c.txt", got.members)
                self.assertNotIn("z/b/c.txt", got.members)
                arc.delete(uri, ["z"])
                self.assertEqual(arc.listing(uri).children(""), [])

    def test_folders_without_entries_of_their_own(self):
        import zipfile
        path = os.path.join(self.dir, "implied.zip")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("a/b/c.txt", b"c")
            z.writestr("a/d.txt", b"d")
        uri = Gio.File.new_for_path(path).get_uri()
        self.assertEqual(arc.rename(uri, "a", "z"), "z")
        self.assertEqual(sorted(arc.listing(uri).members), ["z", "z/b", "z/b/c.txt", "z/d.txt"])
        arc.delete(uri, ["z/b"])
        self.assertEqual(sorted(arc.listing(uri).members), ["z", "z/d.txt"])

    def test_update_replaces_one_member(self):
        p = self.file("edited", b"edited")
        for name, uri in self.each():
            with self.subTest(name):
                arc.update(uri, "a/b/c.txt", p)
                self.assertEqual(self.content(uri, "a/b/c.txt"), b"edited")
                self.assertEqual(self.content(uri, "top.txt"), b"t")

    def test_a_failed_change_leaves_the_archive(self):
        uri = make(os.path.join(self.dir, "t.zip"), {"a.txt": b"a"})
        path = Gio.File.new_for_uri(uri).get_path()
        with open(path, "rb") as f:
            before = f.read()
        with mock.patch.object(arc, "run_7z", return_value=(2, "ERROR: disk full")):
            with self.assertRaises(arc.Unreadable):
                arc.delete(uri, ["a.txt"])
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(sorted(os.listdir(self.dir)), ["src", "t.zip"] if os.path.exists(
            os.path.join(self.dir, "src")) else ["t.zip"])

    def test_encrypted_stays_encrypted(self):
        p = self.file("n.txt", b"n")
        uri = make(os.path.join(self.dir, "e.7z"), {"x.txt": b"x"}, password="S", hide_names=True)
        with self.assertRaises(arc.NeedPassword):
            arc.add(uri, [p], "")
        arc.passwords[uri] = "S"
        arc.add(uri, [p], "")
        got = arc.listing(uri)
        self.assertTrue(got.members["n.txt"].encrypted)
        arc.passwords.clear()
        arc.forget(uri)
        with self.assertRaises(arc.NeedPassword):
            arc.listing(uri)
        zuri = make(os.path.join(self.dir, "e.zip"), {"x.txt": b"x"}, password="S")
        with self.assertRaises(arc.NeedPassword):
            arc.add(zuri, [p], "")
        arc.passwords[zuri] = "wrong"
        with self.assertRaises(arc.WrongPassword):
            arc.add(zuri, [p], "")
        self.assertNotIn("n.txt", arc.listing(zuri).members)
        arc.passwords[zuri] = "S"
        arc.add(zuri, [p], "")
        self.assertTrue(arc.listing(zuri).members["n.txt"].encrypted)

    def test_read_only_refuses(self):
        p = self.file("n.txt", b"n")
        with gzip.open(os.path.join(self.dir, "one.txt.gz"), "wb") as f:
            f.write(b"one")
        single = Gio.File.new_for_path(os.path.join(self.dir, "one.txt.gz")).get_uri()
        inner = os.path.join(self.dir, "in.zip")
        make(inner, {"z.txt": b"z"})
        with open(inner, "rb") as f:
            outer = make(os.path.join(self.dir, "out.zip"), {"in.zip": f.read()})
        nested = arc.make_uri(outer, "in.zip")
        for uri in (single, nested):
            self.assertFalse(arc.writable(uri))
            with self.assertRaises(arc.ReadOnly):
                arc.add(uri, [p], "")
            with self.assertRaises(arc.ReadOnly):
                arc.delete(uri, ["z.txt"])
        rar = arc.parse_listing("Path = x\nFolder = -\nSize = 1\n", "rar")
        self.assertFalse(rar.writable)

    def test_a_read_only_folder_makes_it_read_only(self):
        uri = make(os.path.join(self.dir, "t.zip"), {"a.txt": b"a"})
        os.chmod(self.dir, 0o555)
        self.addCleanup(os.chmod, self.dir, 0o755)
        if os.access(self.dir, os.W_OK):
            self.skipTest("root writes anywhere")
        arc.forget(uri)
        self.assertFalse(arc.writable(uri))

    def test_changes_at_once_to_one_archive_all_stay(self):
        import threading
        for name, uri in self.each():
            with self.subTest(name):
                big = self.file("big-" + name, os.urandom(20 * 1024 * 1024))
                errors = []

                def run(f):
                    try:
                        f()
                    except Exception as e:      # noqa: BLE001 (any is a failure here)
                        errors.append(e)
                one = threading.Thread(target=run, args=(lambda: arc.add(uri, [big], ""),))
                two = threading.Thread(target=run, args=(lambda: arc.delete(uri, ["top.txt"]),))
                one.start()
                two.start()
                one.join()
                two.join()
                self.assertEqual(errors, [])
                arc.forget(uri)
                names = {m.path for m in arc.listing(uri).members.values()}
                self.assertIn(os.path.basename(big), names)
                self.assertNotIn("top.txt", names)

    def test_windows_names_are_deleted_and_renamed(self):
        path = os.path.join(self.dir, "w.zip")
        import zipfile
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("dir\\back.txt", b"back")
            z.writestr("dir\\keep.txt", b"keep")
            z.writestr("cafX.txt", b"cafe")
        with open(path, "rb") as f:
            data = f.read().replace(b"cafX", b"caf\x82")
        with open(path, "wb") as f:
            f.write(data)
        uri = Gio.File.new_for_path(path).get_uri()
        odd = os.fsdecode(b"caf\x82.txt")
        arc.delete(uri, ["dir/back.txt"])
        arc.rename(uri, odd, "cafe.txt")
        arc.forget(uri)
        self.assertEqual(sorted(m.path for m in arc.listing(uri).members.values()),
                         ["cafe.txt", "dir", "dir/keep.txt"])

    def test_odd_names_go_in(self):
        p = self.file("-a*?.txt", b"odd")
        uri = make(os.path.join(self.dir, "t.7z"), {"x": b"x"})
        self.assertEqual(arc.add(uri, [p], ""), ["-a*?.txt"])
        self.assertEqual(self.content(uri, "-a*?.txt"), b"odd")


if __name__ == "__main__":
    unittest.main()
