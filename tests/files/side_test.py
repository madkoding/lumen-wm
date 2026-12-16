#!/usr/bin/python3
"""The bookmarks of lumen-files' sidebar, as GTK keeps them in ~/.config/gtk-3.0/bookmarks."""
import os, tempfile, unittest

from lumen_files_side import (add_bookmark, bookmark_file, parse_bookmarks, read_bookmarks, remove_bookmark,
                              unparse_bookmarks, write_bookmarks)


class Bookmarks(unittest.TestCase):
    def test_lines_are_a_uri_and_maybe_a_name(self):
        text = "file:///home/u/Music\nfile:///home/u/a%20b Work things\n\n  \nsftp://host/x Server\n"
        self.assertEqual(parse_bookmarks(text), [("file:///home/u/Music", None),
                                                 ("file:///home/u/a%20b", "Work things"),
                                                 ("sftp://host/x", "Server")])

    def test_written_back_as_read(self):
        marks = [("file:///a", None), ("file:///b%E9", "Bé")]
        self.assertEqual(unparse_bookmarks(marks), "file:///a\nfile:///b%E9 Bé\n")
        self.assertEqual(parse_bookmarks(unparse_bookmarks(marks)), marks)

    def test_other_programs_names_stay_verbatim(self):
        text = "file:///a  two  spaces \nfile:///b caf\udce9\nfile:///c a b\n"
        self.assertEqual(unparse_bookmarks(parse_bookmarks(text)), text)

    def test_a_uri_with_bytes_that_are_not_utf8_is_no_file_but_stays(self):
        marks = parse_bookmarks("file:///caf\udce9 x\nfile:///a\n")
        self.assertIsNone(bookmark_file(marks[0][0]))
        self.assertEqual(bookmark_file(marks[1][0]).get_uri(), "file:///a")
        self.assertEqual(remove_bookmark(add_bookmark(marks, "file:///b"), "file:///a"),
                         [("file:///caf\udce9", "x"), ("file:///b", None)])

    def test_a_name_never_breaks_the_line(self):
        self.assertEqual(unparse_bookmarks([("file:///a", "one\ntwo")]), "file:///a one two\n")

    def test_add_once_at_the_end(self):
        marks = [("file:///a", None)]
        self.assertEqual(add_bookmark(marks, "file:///b"), [("file:///a", None), ("file:///b", None)])
        self.assertEqual(add_bookmark(marks, "file:///a"), marks)

    def test_remove_only_that_one(self):
        marks = [("file:///a", None), ("file:///b", "B")]
        self.assertEqual(remove_bookmark(marks, "file:///b"), [("file:///a", None)])
        self.assertEqual(remove_bookmark(marks, "file:///c"), marks)


class File(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.d = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def test_no_file_is_no_bookmarks(self):
        self.assertEqual(read_bookmarks(os.path.join(self.d, "none")), [])

    def test_a_file_that_cannot_be_read_is_an_error_not_empty(self):
        os.mkdir(os.path.join(self.d, "bookmarks"))
        with self.assertRaises(OSError):
            read_bookmarks(os.path.join(self.d, "bookmarks"))

    def test_bytes_that_are_not_utf8_survive_a_rewrite(self):
        path = os.path.join(self.d, "bookmarks")
        raw = b"file:///x%E9 caf\xe9 \xff\nfile:///y\n"
        with open(path, "wb") as f:
            f.write(raw)
        write_bookmarks(read_bookmarks(path), path)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), raw)

    def test_a_linked_file_is_written_through_the_link(self):
        real = os.path.join(self.d, "real")
        link = os.path.join(self.d, "bookmarks")
        with open(real, "w") as f:
            f.write("file:///a\n")
        os.symlink(real, link)
        write_bookmarks(add_bookmark(read_bookmarks(link), "file:///b"), link)
        self.assertTrue(os.path.islink(link))
        with open(real) as f:
            self.assertEqual(f.read(), "file:///a\nfile:///b\n")


if __name__ == "__main__":
    unittest.main()
