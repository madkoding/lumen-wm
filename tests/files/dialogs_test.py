#!/usr/bin/python3
"""What lumen-files' dialogs work out without showing anything: batch names and the clipboard's formats."""
import unittest

from lumen_files_dialogs import (archive_filename, archive_name, clipboard_data, mode_text, name_problems, number_names,
                                 parse_clipboard, replace_names, split_name, takes_password, with_mode)


class Properties(unittest.TestCase):
    def test_mode_text(self):
        self.assertEqual(mode_text(0o754), "rwxr-xr--")
        self.assertEqual(mode_text(0o100600), "rw-------")
        self.assertEqual(mode_text(0o4755), "rwsr-xr-x")

    def test_with_mode_changes_one_bit_and_keeps_the_rest(self):
        self.assertEqual(with_mode(0o100644, "group", "w", True), 0o100664)
        self.assertEqual(with_mode(0o4755, "others", "x", False), 0o4754)
        self.assertEqual(with_mode(0o600, "owner", "r", False), 0o200)
        self.assertEqual(with_mode(0o600, "owner", "r", True), 0o600)


class Archives(unittest.TestCase):
    def test_archive_name(self):
        self.assertEqual(archive_name(["/d/report.txt"], False, "Archive"), "report")
        self.assertEqual(archive_name(["/d/photos.d"], True, "Archive"), "photos.d")
        self.assertEqual(archive_name(["/d/a", "/d/b"], False, "Archive"), "Archive")
        self.assertEqual(archive_name(["/d/x.tar.gz"], False, "Archive"), "x")

    def test_only_zip_and_7z_take_a_password(self):
        for end in (".zip", ".7z"):
            self.assertTrue(takes_password(end), end)
        for end in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar", ".tar.zst", None):
            self.assertFalse(takes_password(end), end)

    def test_archive_filename_keeps_an_end_typed(self):
        self.assertEqual(archive_filename("foo", ".zip"), "foo.zip")
        self.assertEqual(archive_filename("foo.zip", ".zip"), "foo.zip")
        self.assertEqual(archive_filename("foo.TAR.GZ", ".zip"), "foo.TAR.GZ")
        self.assertEqual(archive_filename("foo.7z", ".tar.xz"), "foo.7z")
        self.assertEqual(archive_filename("foo.txt", ".7z"), "foo.txt.7z")


class Names(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split_name("a.txt"), ("a", ".txt"))
        self.assertEqual(split_name("x.tar.gz"), ("x", ".tar.gz"))
        self.assertEqual(split_name(".hidden"), (".hidden", ""))
        self.assertEqual(split_name("noext"), ("noext", ""))

    def test_replace(self):
        self.assertEqual(replace_names(["b1.txt", "b2.txt", "x.png"], "b", "c"), ["c1.txt", "c2.txt", "x.png"])
        self.assertEqual(replace_names(["a.txt"], "", "z"), ["a.txt"])

    def test_numbering_keeps_the_extension_and_pads(self):
        self.assertEqual(number_names(["a.jpg", "b.png"], "Trip [n]"), ["Trip 1.jpg", "Trip 2.png"])
        names = ["f%d.txt" % i for i in range(12)]
        got = number_names(names, "[name]-[n]", start=1)
        self.assertEqual(got[0], "f0-01.txt")
        self.assertEqual(got[11], "f11-12.txt")
        self.assertEqual(number_names(["a"], "x", start=5), ["x 5"])

    def test_problems(self):
        old = ["a", "b", "c"]
        self.assertEqual(name_problems(old, ["a", "b", "c"], {"a", "b", "c"}), [None, None, None])
        # a swap is fine: each name is freed by the other
        self.assertEqual(name_problems(old, ["b", "a", "c"], {"a", "b", "c", "d"}), [None, None, None])
        p = name_problems(old, ["x", "x", "c"], {"a", "b", "c"})
        self.assertTrue(p[0] and p[1])
        self.assertIsNone(p[2])
        p = name_problems(old, ["d", "b", "c"], {"a", "b", "c", "d"})
        self.assertTrue(p[0])
        for bad in ("", ".", "..", "a/b", "a\0b"):
            self.assertTrue(name_problems(["a"], [bad], {"a"})[0], bad)

    def test_problems_by_folder(self):
        old = ["a", "a", "b"]
        folders = ["f1", "f2", "f1"]
        existing = {"f1": {"a", "b"}, "f2": {"a", "x"}}
        # the same new name in two folders is fine
        self.assertEqual(name_problems(old, ["y", "y", "b"], existing, folders), [None, None, None])
        # a name taken in its own folder only
        p = name_problems(old, ["x", "x", "b"], existing, folders)
        self.assertIsNone(p[0])
        self.assertTrue(p[1])
        # twice in one folder
        p = name_problems(old, ["z", "a", "z"], existing, folders)
        self.assertTrue(p[0] and p[2])
        self.assertIsNone(p[1])

    def test_names_that_are_not_utf8(self):
        self.assertEqual(replace_names(["latin\udce9.txt"], "latin", "x"), ["x\udce9.txt"])
        self.assertEqual(name_problems(["latin\udce9"], ["y"], {"latin\udce9"}), [None])


class Clipboard(unittest.TestCase):
    URIS = ["file:///tmp/a%20b", "file:///tmp/latin%E9", "file:///tmp/new%0Aline"]

    def test_gnome_and_thunar_format(self):
        data = clipboard_data(self.URIS, cut=True)
        self.assertEqual(data["x-special/gnome-copied-files"],
                         b"cut\nfile:///tmp/a%20b\nfile:///tmp/latin%E9\nfile:///tmp/new%0Aline")
        self.assertEqual(clipboard_data(self.URIS, cut=False)["x-special/gnome-copied-files"].split(b"\n")[0],
                         b"copy")
        self.assertEqual(data["text/uri-list"], b"file:///tmp/a%20b\r\nfile:///tmp/latin%E9\r\n"
                                                b"file:///tmp/new%0Aline\r\n")
        data["UTF8_STRING"].decode("utf-8")

    def test_round_trip(self):
        for cut in (True, False):
            data = clipboard_data(self.URIS, cut)
            self.assertEqual(parse_clipboard("x-special/gnome-copied-files", data["x-special/gnome-copied-files"]),
                             (self.URIS, cut))
            self.assertEqual(parse_clipboard("text/uri-list", data["text/uri-list"]), (self.URIS, False))

    def test_others(self):
        self.assertEqual(parse_clipboard("x-special/gnome-copied-files", b"copy\nfile:///x\n"), (["file:///x"], False))
        self.assertEqual(parse_clipboard("text/uri-list", b"# comment\r\nfile:///x\r\n"), (["file:///x"], False))
        # what Nautilus puts as text
        self.assertEqual(parse_clipboard("UTF8_STRING", b"x-special/nautilus-clipboard\ncut\nfile:///x\n"),
                         (["file:///x"], True))
        self.assertIsNone(parse_clipboard("UTF8_STRING", b"just some text"))
        self.assertIsNone(parse_clipboard("x-special/gnome-copied-files", b"move\nfile:///x"))
        self.assertIsNone(parse_clipboard("text/uri-list", b""))


if __name__ == "__main__":
    unittest.main()
