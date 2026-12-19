#!/usr/bin/python3
"""Listing a folder in lumen-files, and following what happens to it."""
import os, shutil, tempfile, unittest
from unittest import mock

from gi.repository import Gio, GLib

from lumen_files_list import Folder, nearest_parent


def uri(path):
    return Gio.File.new_for_path(path).get_uri()


def run_until(done, seconds=5):
    """Run the main loop until done() is true or the time is up; return done()."""
    loop = GLib.MainLoop()
    end = GLib.get_monotonic_time() + seconds * 10 ** 6

    def check():
        if done() or GLib.get_monotonic_time() > end:
            loop.quit()
            return False
        return True
    GLib.timeout_add(10, check)
    loop.run()
    return done()


class Seen:
    """A Folder and everything it told us."""

    def __init__(self, test, where):
        self.batches, self.done, self.gone = [], [], []
        self.added, self.removed, self.changed = {}, [], {}
        self.folder = Folder(where, self.batches.append, self.done.append, self.on_change, self.gone.append)
        test.addCleanup(self.folder.cancel)
        self.folder.load()

    def on_change(self, added, removed, changed):
        self.added.update((e.name, e) for e in added)
        self.removed += removed
        self.changed.update((e.name, e) for e in changed)

    def entries(self):
        return {e.name: e for batch in self.batches for e in batch}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dir = os.path.join(self.tmp, "shown")
        os.mkdir(self.dir)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, data=b""):
        with open(self.path(name), "wb") as f:
            f.write(data)

    def loaded(self, where=None):
        seen = Seen(self, where or uri(self.dir))
        self.assertTrue(run_until(lambda: seen.done))
        return seen


class Listing(Case):
    def test_entries(self):
        odd = os.fsdecode(b"odd\xff\n.txt")
        self.write("plain.txt", b"hello")
        self.write(".hidden")
        self.write(odd)
        os.mkdir(self.path("sub"))
        os.symlink("sub", self.path("link"))
        os.symlink("nowhere", self.path("broken"))
        os.utime(self.path("plain.txt"), (1000, 1000))
        seen = self.loaded()
        self.assertEqual(seen.done, [None])
        found = seen.entries()
        self.assertEqual(sorted(found), sorted(["plain.txt", ".hidden", odd, "sub", "link", "broken"]))
        plain = found["plain.txt"]
        self.assertEqual((plain.uri, plain.size, plain.mtime, plain.content_type),
                         (uri(self.path("plain.txt")), 5, 1000, "text/plain"))
        self.assertEqual((plain.is_dir, plain.hidden, plain.is_link), (False, False, False))
        self.assertTrue(plain.created is None or plain.created > 1000)
        self.assertTrue(found[".hidden"].hidden)
        self.assertTrue(found[odd].uri.endswith("/odd%FF%0A.txt"), found[odd].uri)
        self.assertEqual((found["sub"].is_dir, found["sub"].is_link), (True, False))
        self.assertEqual((found["link"].is_dir, found["link"].is_link), (True, True))
        self.assertEqual((found["broken"].is_dir, found["broken"].is_link), (False, True))

    def test_batches(self):
        for i in range(450):
            self.write("f%d" % i)
        seen = self.loaded()
        self.assertEqual(len(seen.entries()), 450)
        self.assertGreater(len(seen.batches), 2)
        self.assertTrue(all(0 < len(b) <= 200 for b in seen.batches))
        self.assertEqual(sum(map(len, seen.batches)), 450)

    def test_an_empty_folder(self):
        seen = self.loaded()
        self.assertEqual((seen.batches, seen.done), ([], [None]))

    def test_errors(self):
        # tests run as root, which reads anything: a file is not a folder, and denied access is made up
        self.write("file")
        seen = self.loaded(uri(self.path("file")))
        self.assertTrue(seen.done[0])
        self.assertEqual((seen.batches, seen.gone), ([], []))
        denied = GLib.Error.new_literal(Gio.io_error_quark(), "denied", Gio.IOErrorEnum.PERMISSION_DENIED)
        with mock.patch.object(Gio.File, "enumerate_children_finish", side_effect=denied):
            seen = self.loaded()
        self.assertEqual((seen.done, seen.gone), (["denied"], []))

    def test_an_error_midway_keeps_watching(self):
        self.write("a")
        broken = GLib.Error.new_literal(Gio.io_error_quark(), "broken", Gio.IOErrorEnum.FAILED)
        with mock.patch.object(Gio.FileEnumerator, "next_files_finish", side_effect=broken):
            seen = self.loaded()
        self.assertEqual((seen.done, seen.gone), (["broken"], []))
        self.write("new")
        self.assertTrue(run_until(lambda: "new" in seen.added))
        shutil.rmtree(self.dir)
        self.assertTrue(run_until(lambda: seen.gone))

    def test_cancel(self):
        self.write("a")
        seen = Seen(self, uri(self.dir))
        seen.folder.cancel()
        self.write("b")
        run_until(lambda: False, 0.5)
        self.assertEqual((seen.batches, seen.done, seen.added, seen.gone), ([], [], {}, []))


class Changes(Case):
    def test_created_changed_removed(self):
        self.write("old")
        self.write("kept")
        seen = self.loaded()
        self.write("new", b"123")
        os.unlink(self.path("old"))
        self.write("kept", b"12345")
        self.assertTrue(run_until(lambda: "new" in seen.added and seen.removed and "kept" in seen.changed))
        self.assertEqual(seen.added["new"].size, 3)
        self.assertEqual(seen.removed, [uri(self.path("old"))])
        self.assertEqual(seen.changed["kept"].size, 5)
        self.assertNotIn("kept", seen.added)

    def test_renamed_and_moved(self):
        self.write("a")
        self.write("b")
        seen = self.loaded()
        os.rename(self.path("a"), self.path("c"))
        os.rename(self.path("b"), os.path.join(self.tmp, "b"))
        self.assertTrue(run_until(lambda: "c" in seen.added and len(seen.removed) == 2))
        self.assertEqual(sorted(seen.removed), [uri(self.path("a")), uri(self.path("b"))])

    def test_many_at_once(self):
        seen = self.loaded()
        for i in range(450):
            self.write("f%d" % i)
        self.assertTrue(run_until(lambda: len(seen.added) == 450, 20))

    def test_changes_while_listing_are_not_repeated(self):
        for i in range(450):
            self.write("f%d" % i)
        have, repeated = set(), []

        def batch(entries):
            if not have:
                os.unlink(self.path("f0"))
                self.write("late")
            repeated.extend(e.uri for e in entries if e.uri in have)
            have.update(e.uri for e in entries)

        def change(added, removed, changed):
            repeated.extend(e.uri for e in added if e.uri in have)
            have.update(e.uri for e in added)
            have.difference_update(removed)
        folder = Folder(uri(self.dir), batch, lambda error: None, change, self.fail)
        self.addCleanup(folder.cancel)
        folder.load()
        want = lambda: {uri(self.path(n)) for n in os.listdir(self.dir)}
        run_until(lambda: False, 1)
        self.assertEqual((have, repeated), (want(), []))


class Gone(Case):
    def assert_gone_to(self, seen, path):
        self.assertTrue(run_until(lambda: seen.gone))
        run_until(lambda: False, 0.3)
        self.assertEqual(seen.gone, [uri(path)])

    def test_removed(self):
        self.write("a")
        seen = self.loaded()
        shutil.rmtree(self.dir)
        self.assert_gone_to(seen, self.tmp)

    def test_renamed(self):
        seen = self.loaded()
        os.rename(self.dir, self.dir + "2")
        self.assert_gone_to(seen, self.tmp)

    def test_removed_while_somebody_is_inside(self):
        seen = self.loaded()
        fd = os.open(self.dir, os.O_RDONLY)    # as a terminal open there would
        self.addCleanup(os.close, fd)
        os.rmdir(self.dir)
        self.assert_gone_to(seen, self.tmp)

    def test_an_ancestor_further_up_renamed(self):
        deep = self.path("a/b/c")
        os.makedirs(deep)
        seen = self.loaded(uri(deep))
        os.rename(self.path("a"), self.path("a2"))
        self.assert_gone_to(seen, self.dir)

    def test_gone_before_it_was_loaded(self):
        seen = Seen(self, uri(self.path("missing/deeper")))
        self.assert_gone_to(seen, self.dir)
        self.assertEqual(seen.done, [])

    def test_gone_midway_through_the_listing(self):
        self.write("a")

        def pulled(*args):
            shutil.rmtree(self.dir)
            raise GLib.Error.new_literal(Gio.io_error_quark(), "pulled", Gio.IOErrorEnum.FAILED)
        with mock.patch.object(Gio.FileEnumerator, "next_files_finish", side_effect=pulled):
            seen = Seen(self, uri(self.dir))
            self.assert_gone_to(seen, self.tmp)
        self.assertEqual(seen.done, [])

    def test_nearest_parent(self):
        deep = uri(os.path.join(self.dir, "a", "b"))
        self.assertEqual(nearest_parent(deep), uri(self.dir))
        self.assertEqual(nearest_parent(uri(self.dir)), uri(self.tmp))
        self.assertEqual(nearest_parent("file:///"), "file:///")
        self.write("file")
        self.assertEqual(nearest_parent(uri(self.path("file/x"))), uri(self.dir))


if __name__ == "__main__":
    unittest.main()


class ArchiveListing(unittest.TestCase):
    """A folder inside an archive, as ArchiveFolder serves it."""

    def setUp(self):
        import lumen_files_archive as arc
        from archive_fixtures import SEVEN, make
        if not SEVEN:
            self.skipTest("no 7z")
        self.arc, self.make = arc, make
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(arc.passwords.clear)
        self.zip = os.path.join(self.tmp, "t.zip")

    def seen(self, where, ask=None):
        from lumen_files_list import ArchiveFolder
        s = Seen.__new__(Seen)
        s.batches, s.done, s.gone = [], [], []
        s.added, s.removed, s.changed = {}, [], {}
        s.folder = ArchiveFolder(where, s.batches.append, s.done.append, lambda a, r, c: Seen.on_change(s, a, r, c),
                                 s.gone.append, ask=ask)
        self.addCleanup(s.folder.cancel)
        s.folder.load()
        return s

    def test_archive_folder_lists_in_batches(self):
        self.make(self.zip, {"d/f%04d.txt" % i: b"x" for i in range(1200)})
        top = self.arc.make_uri(uri(self.zip), "")
        s = self.seen(self.arc.make_uri(uri(self.zip), "d"))
        self.assertTrue(run_until(lambda: s.done))
        self.assertEqual(s.done, [None])
        self.assertEqual(len(s.batches), 3)
        got = s.entries()
        self.assertEqual(len(got), 1200)
        e = got["f0007.txt"]
        self.assertEqual(e.uri, self.arc.make_uri(uri(self.zip), "d/f0007.txt"))
        self.assertFalse(e.is_dir)
        self.assertEqual(e.size, 1)
        self.assertEqual(e.content_type, "text/plain")
        t = self.seen(top)
        self.assertTrue(run_until(lambda: t.done))
        (d,) = t.entries().values()
        self.assertTrue(d.is_dir)
        self.assertEqual(d.content_type, "inode/directory")

    def test_a_changed_archive_is_listed_again(self):
        self.make(self.zip, {"a.txt": b"a"})
        s = self.seen(self.arc.make_uri(uri(self.zip), ""))
        self.assertTrue(run_until(lambda: s.done))
        os.unlink(self.zip)
        self.make(self.zip, {"a.txt": b"aa", "b.txt": b"b"})
        self.assertTrue(run_until(lambda: "b.txt" in s.added))
        self.assertEqual(s.changed["a.txt"].size, 2)

    def test_a_change_while_it_is_read_is_read_too(self):
        import threading, time
        from unittest import mock
        self.make(self.zip, {"a.txt": b"a"})
        s = self.seen(self.arc.make_uri(uri(self.zip), ""))
        self.assertTrue(run_until(lambda: s.done))
        reading, real = threading.Event(), self.arc.listing

        def slow(*args, **kwargs):      # the first read again takes its time, after it read
            got = real(*args, **kwargs)
            if not reading.is_set():
                reading.set()
                time.sleep(1.5)
            return got
        with mock.patch.object(self.arc, "listing", slow):
            os.unlink(self.zip)
            self.make(self.zip, {"a.txt": b"a", "b.txt": b"b"})
            self.assertTrue(run_until(reading.is_set))
            os.unlink(self.zip)
            self.make(self.zip, {"a.txt": b"a", "b.txt": b"b", "c.txt": b"c"})   # while that read goes on
            self.assertTrue(run_until(lambda: "c.txt" in s.added, 6))

    def test_a_removed_archive_is_gone(self):
        self.make(self.zip, {"a.txt": b"a"})
        s = self.seen(self.arc.make_uri(uri(self.zip), ""))
        self.assertTrue(run_until(lambda: s.done))
        os.unlink(self.zip)
        self.assertTrue(run_until(lambda: s.gone))
        self.assertEqual(s.gone, [uri(self.tmp)])

    def test_a_password_is_asked_and_the_listing_goes_on(self):
        self.make(self.zip[:-4] + ".7z", {"x.txt": b"x"}, password="S", hide_names=True)
        archive = uri(self.zip[:-4] + ".7z")
        asked = []

        def ask(archive_uri, wrong, then):
            asked.append(wrong)
            self.arc.passwords[archive_uri] = "no" if len(asked) == 1 else "S"
            then()
        s = self.seen(self.arc.make_uri(archive, ""), ask=ask)
        self.assertTrue(run_until(lambda: s.done))
        self.assertEqual(asked, [False, True])
        self.assertIn("x.txt", s.entries())

    def test_a_missing_member_folder_is_gone(self):
        self.make(self.zip, {"a.txt": b"a"})
        s = self.seen(self.arc.make_uri(uri(self.zip), "nope"))
        self.assertTrue(run_until(lambda: s.gone))
        self.assertEqual(s.gone, [self.arc.make_uri(uri(self.zip), "")])
