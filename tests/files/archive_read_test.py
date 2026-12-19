import gzip, os, shutil, tempfile, time, unittest
from unittest import mock

from gi.repository import Gio

import lumen_files_archive as arc
from archive_fixtures import SEVEN, ZSTD, make

A = "file:///h/a%20b.zip"


class Addresses(unittest.TestCase):
    def test_uris_round_trip(self):
        self.assertEqual(arc.split_uri(arc.make_uri(A, "x/y.txt")), (A, "x/y.txt"))
        inner = arc.make_uri(A, "in.zip")
        self.assertEqual(arc.split_uri(arc.make_uri(inner, "z")), (inner, "z"))
        self.assertEqual(arc.parent_uri(arc.make_uri(A, "x")), arc.make_uri(A, ""))
        self.assertEqual(arc.parent_uri(arc.make_uri(A, "")), "file:///h")
        self.assertIsNone(arc.split_uri("file:///x"))
        self.assertEqual(arc.split_uri(arc.make_uri(A, "")), (A, ""))

    def test_chain_for_the_path_bar(self):
        labels = [label for label, _uri in arc.chain(arc.make_uri(A, "x/y"))]
        self.assertEqual(labels[-3:], ["a b.zip", "x", "y"])
        self.assertEqual(arc.chain(arc.make_uri(A, "x/y"))[-1][1], arc.make_uri(A, "x/y"))

    def test_what_is_an_archive(self):
        for t in ("application/zip", "application/x-7z-compressed", "application/vnd.rar",
                  "application/x-compressed-tar", "application/gzip"):
            self.assertTrue(arc.is_archive(t), t)
        for t in ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                  "application/vnd.oasis.opendocument.text", "application/epub+zip",
                  "application/vnd.android.package-archive", "application/x-java-archive",
                  "application/vnd.debian.binary-package", "application/x-rpm", "application/vnd.appimage", None, ""):
            self.assertFalse(arc.is_archive(t), t)


@unittest.skipUnless(SEVEN, "no 7z")
class Listing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(arc.passwords.clear)

    def path(self, name):
        return os.path.join(self.dir, name)

    def test_listing_has_implied_folders(self):
        uri = make(self.path("t.zip"), {"a/b/c.txt": b"hello"})
        os.chmod(self.path("t.zip"), 0o644)
        import zipfile            # only the file, no folder entries
        with zipfile.ZipFile(self.path("t2.zip"), "w") as z:
            z.writestr("a/b/c.txt", b"hello")
        for u in (uri, Gio.File.new_for_path(self.path("t2.zip")).get_uri()):
            got = arc.listing(u)
            self.assertEqual([(m.path, m.is_dir) for m in got.children("")], [("a", True)])
            self.assertEqual([(m.path, m.is_dir) for m in got.children("a")], [("a/b", True)])
            (c,) = got.children("a/b")
            self.assertEqual((c.path, c.is_dir, c.size), ("a/b/c.txt", False, 5))

    def test_formats_read(self):
        names = ["t.zip", "t.7z", "t.tar", "t.tar.gz", "t.tar.xz", "t.tar.bz2"] + (["t.tar.zst"] if ZSTD else [])
        for name in names:
            with self.subTest(name):
                got = arc.listing(make(self.path(name), {"a/c.txt": b"x"}))
                self.assertIn("a/c.txt", got.members)
                self.assertTrue(got.writable)
        with gzip.open(self.path("one.txt.gz"), "wb") as f:
            f.write(b"one")
        got = arc.listing(Gio.File.new_for_path(self.path("one.txt.gz")).get_uri())
        self.assertEqual([m.path for m in got.children("")], ["one.txt"])
        self.assertFalse(got.writable)

    def test_encrypted_names_need_the_password(self):
        uri = make(self.path("e.7z"), {"x.txt": b"secret"}, password="S", hide_names=True)
        with self.assertRaises(arc.NeedPassword) as caught:
            arc.listing(uri)
        self.assertNotIsInstance(caught.exception, arc.WrongPassword)
        arc.passwords[uri] = "wrong"
        with self.assertRaises(arc.WrongPassword):
            arc.listing(uri)
        arc.passwords[uri] = "S"
        got = arc.listing(uri)
        self.assertIn("x.txt", got.members)
        self.assertTrue(got.names_hidden)
        self.assertTrue(got.encrypted)

    def test_encrypted_contents_list_without_password(self):
        got = arc.listing(make(self.path("e.zip"), {"x.txt": b"secret"}, password="S"))
        self.assertTrue(got.encrypted)
        self.assertFalse(got.names_hidden)
        self.assertTrue(got.members["x.txt"].encrypted)

    def test_cache_follows_the_file(self):
        uri = make(self.path("t.zip"), {"a.txt": b"1"})
        real = arc._seven_listing
        with mock.patch.object(arc, "_seven_listing", side_effect=real) as runs:
            arc.listing(uri)
            arc.listing(uri)
            self.assertEqual(runs.call_count, 1)
            os.unlink(self.path("t.zip"))
            make(self.path("t.zip"), {"a.txt": b"1", "b.txt": b"22"})
            os.utime(self.path("t.zip"), (time.time() + 5, time.time() + 5))
            self.assertIn("b.txt", arc.listing(uri).members)
            self.assertEqual(runs.call_count, 2)

    def test_a_big_listing_is_fast(self):
        block = ("Path = d%d/f%d.txt\nFolder = -\nSize = 10\nModified = 2026-01-02 03:04:05.1\n"
                 "Attributes =  -rw-r--r--\nEncrypted = -\n\n")
        text = "".join(block % (i // 100, i) for i in range(100000))
        start = time.monotonic()
        got = arc.parse_listing(text, "zip")
        self.assertLess(time.monotonic() - start, 2)
        self.assertEqual(len(got.children("d5")), 100)
        self.assertEqual(len(got.children("")), 1000)

    def test_nested_archive(self):
        inner = self.path("in.zip")
        make(inner, {"z.txt": b"z"})
        with open(inner, "rb") as f:
            data = f.read()
        uri = make(self.path("out.zip"), {"in.zip": data})
        nested = arc.make_uri(uri, "in.zip")
        got = arc.listing(nested)
        self.assertIn("z.txt", got.members)
        self.assertFalse(got.writable)
        self.assertTrue(arc.listing(uri).writable)


if __name__ == "__main__":
    unittest.main()
