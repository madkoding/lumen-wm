#!/usr/bin/python3
"""How lumen-files shows a name: whatever bytes it has, as text GTK takes."""
import os, shutil, tempfile, unittest

from gi.repository import Gio, GLib

from lumen_files_view import drop_plan, in_trash, is_trash, label


class Label(unittest.TestCase):
    def test_bytes_that_are_not_utf8(self):
        self.assertEqual(label("latin\udce9.txt"), "latin�.txt")
        label("latin\udce9.txt").encode("utf-8")

    def test_control_characters_and_odd_surrogates(self):
        self.assertEqual(label("a\nb\tc"), "a�b�c")
        label("\ud800x").encode("utf-8")

    def test_plain_names_stay(self):
        for name in ("ñandú.txt", "-rf", "a b", "日本"):
            self.assertEqual(label(name), name)


def _uri(path):
    return Gio.File.new_for_path(path).get_uri()


class Drop(unittest.TestCase):
    """What a drop does: the same rule for the pointer's look while dragging and for the drop."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="lumen-view-test-")
        self.a, self.b = os.path.join(self.dir, "a"), os.path.join(self.dir, "b")
        os.mkdir(self.a)
        os.mkdir(self.b)
        for n in ("x", "y"):
            open(os.path.join(self.a, n), "w").close()
        self.trash = os.path.join(GLib.get_user_data_dir(), "Trash")
        self.files = os.path.join(self.trash, "files")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_the_trash(self):
        self.assertTrue(is_trash(_uri(self.files)))
        self.assertTrue(is_trash("trash:///"))
        self.assertFalse(is_trash(_uri(os.path.join(self.files, "tf"))))
        self.assertTrue(in_trash(_uri(os.path.join(self.files, "tf"))))
        self.assertTrue(in_trash(_uri(os.path.join(self.trash, "info"))))
        self.assertTrue(in_trash("trash:///x"))
        self.assertFalse(in_trash(_uri(self.trash + "x")))
        self.assertFalse(in_trash(_uri(self.a)))
        uid = os.getuid()
        self.assertTrue(in_trash(_uri("/media/usb/.Trash-%d/files/x" % uid)))
        self.assertTrue(in_trash(_uri("/media/usb/.Trash/%d/files" % uid)))
        self.assertFalse(in_trash(_uri("/media/usb/.Trash-%d0/files" % uid)))
        self.assertFalse(in_trash(_uri("/media/usb/.Trash/x%d" % uid)))

    def test_archives_are_added_to_and_taken_out_of(self):
        import lumen_files_archive as arc
        z = arc.make_uri(_uri(os.path.join(self.a, "t.zip")), "")
        inside = [arc.make_uri(_uri(os.path.join(self.a, "t.zip")), "x")]
        other = arc.make_uri(_uri(os.path.join(self.a, "o.zip")), "d")
        files = [_uri(os.path.join(self.a, "x"))]
        for how in ("default", "move", "copy"):
            self.assertEqual(drop_plan(files, z, how, True), "copy", how)       # added; the files stay
            self.assertEqual(drop_plan(inside, _uri(self.b), how, True), "copy", how)   # taken out; it stays
            self.assertEqual(drop_plan(inside, arc.make_uri(_uri(os.path.join(self.a, "t.zip")), "d"), how, True),
                             "move", how)       # within one archive
            self.assertEqual(drop_plan(inside, other, how, True), "copy", how)
        self.assertIsNone(drop_plan(files, z, "link", True))
        self.assertIsNone(drop_plan(inside, _uri(self.b), "link", True))

    def test_same_drive_moves_unless_it_cannot(self):
        srcs = [_uri(os.path.join(self.a, n)) for n in ("x", "y")]
        self.assertEqual(drop_plan(srcs, _uri(self.b), "default", True), "move")
        self.assertEqual(drop_plan(srcs, _uri(self.b), "default", False), "copy")
        for how in ("copy", "move", "link"):
            self.assertEqual(drop_plan(srcs, _uri(self.b), how, True), how)

    def test_another_drive_copies_if_any_is_there(self):
        shm = "/dev/shm"
        if not os.path.isdir(shm):
            self.skipTest("no /dev/shm")
        fs = lambda p: Gio.File.new_for_path(p).query_info("id::filesystem", 0, None).get_attribute_string(
            "id::filesystem")
        if fs(shm) == fs(self.dir):
            self.skipTest("/dev/shm is on the same drive")
        other = tempfile.mkdtemp(prefix="lumen-view-test-", dir=shm)
        try:
            open(os.path.join(other, "z"), "w").close()
            srcs = [_uri(os.path.join(self.a, "x")), _uri(os.path.join(other, "z"))]
            self.assertEqual(drop_plan(srcs, _uri(self.b), "default", True), "copy")
        finally:
            shutil.rmtree(other)

    def test_nothing_goes_below_the_trash(self):
        srcs = [_uri(os.path.join(self.a, "x"))]
        for how in ("default", "copy", "move", "link"):
            self.assertIsNone(drop_plan(srcs, _uri(os.path.join(self.files, "tf")), how, True))
            self.assertIsNone(drop_plan(srcs, _uri(os.path.join(self.trash, "info")), how, True))
            self.assertEqual(drop_plan(srcs, _uri(self.files), how, True), "trash")
            self.assertEqual(drop_plan(srcs, "trash:///", how, True), "trash")

    def test_what_is_in_the_trash_is_not_trashed_again(self):
        srcs = [_uri(os.path.join(self.files, "x"))]
        self.assertIsNone(drop_plan(srcs, _uri(self.files), "default", True))

    def test_out_of_the_trash_is_a_copy(self):
        srcs = [_uri(os.path.join(self.files, "x")), _uri(os.path.join(self.a, "x"))]
        for how in ("default", "move", "copy"):
            self.assertEqual(drop_plan(srcs, _uri(self.b), how, True), "copy")
        self.assertIsNone(drop_plan(srcs, _uri(self.b), "link", True))


class Names(unittest.TestCase):
    """What a folder is called in the title, its tab and the path bar."""

    def test_the_trash_is_called_trash(self):
        from lumen_files_window import display_name
        for u in ("trash:///", "trash:"):
            self.assertEqual(display_name(Gio.File.new_for_uri(u)), "Trash")
        self.assertEqual(display_name(Gio.File.new_for_uri("trash:///a%20b")), "a b")
        self.assertEqual(display_name(Gio.File.new_for_path("/")), "/")
        self.assertEqual(display_name(Gio.File.new_for_uri("recent:///")), "Recent")


if __name__ == "__main__":
    unittest.main()
