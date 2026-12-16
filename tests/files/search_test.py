#!/usr/bin/python3
"""Searching by name in a folder and the folders below it, in lumen-files."""
import os, shutil, tempfile, threading, unittest
from unittest import mock

from gi.repository import Gio, GLib

import lumen_files_search
from lumen_files_search import folder_label, matches, mount_points, search


def uri(path):
    return Gio.File.new_for_path(path).get_uri()


def run_until(done, seconds=10):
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


def spin(seconds):
    run_until(lambda: False, seconds)


class Run:
    """One search and everything it told."""

    def __init__(self, test, root, text, hidden=False, on_batch=None, limit=None):
        self.batches, self.done, self.threads, self.full = [], [], set(), []
        self.cancellable = Gio.Cancellable()
        test.addCleanup(self.cancellable.cancel)

        def batch(entries):
            self.threads.add(threading.current_thread())
            self.batches.append(entries)
            if on_batch is not None:
                on_batch(self)

        def done():
            self.threads.add(threading.current_thread())
            self.done.append(True)
        def full():
            self.full.append(len(self.entries()))
            self.done and self.full.append("after done")
        search(uri(root), text, hidden, batch, done, self.cancellable, limit=limit, on_full=full)

    def entries(self):
        return [e for b in self.batches for e in b]

    def paths(self, root):
        return sorted(os.path.relpath(Gio.File.new_for_uri(e.uri).get_path(), root) for e in self.entries())


class Search(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="lumen-search-test-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def touch(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        return path

    def run_search(self, text, hidden=False):
        r = Run(self, self.root, text, hidden)
        self.assertTrue(run_until(lambda: r.done), "the search ends")
        return r

    def test_finds_in_subfolders_ignoring_case_and_accents(self):
        self.touch("Café.txt")
        self.touch("sub", "deep", "CAFE notes.txt")
        self.touch("sub", "naïve.txt")
        self.touch("other.txt")
        os.makedirs(os.path.join(self.root, "cafés"))
        for text in ("cafe", "CAFÉ", "Cafe"):
            self.assertEqual(self.run_search(text).paths(self.root),
                             ["Café.txt", "cafés", os.path.join("sub", "deep", "CAFE notes.txt")], text)
        self.assertEqual(self.run_search("naive").paths(self.root), [os.path.join("sub", "naïve.txt")])
        self.assertEqual(self.run_search("e n").paths(self.root), [os.path.join("sub", "deep", "CAFE notes.txt")])

    def test_entries_are_what_a_listing_gives(self):
        path = self.touch("sub", "found.txt")
        with open(path, "w") as f:
            f.write("12345")
        os.makedirs(os.path.join(self.root, "found dir"))
        r = self.run_search("found")
        by = {e.name: e for e in r.entries()}
        self.assertEqual(set(by), {"found.txt", "found dir"})
        e = by["found.txt"]
        self.assertEqual(e.uri, uri(path))
        self.assertEqual(e.size, 5)
        self.assertFalse(e.is_dir)
        self.assertTrue(e.content_type.startswith("text/"))
        self.assertTrue(by["found dir"].is_dir)

    def test_callbacks_come_in_the_main_thread(self):
        self.touch("a", "x.txt")
        r = self.run_search("x")
        self.assertEqual(r.threads, {threading.main_thread()})

    def test_the_root_itself_is_not_a_result(self):
        r = Run(self, os.path.join(self.root), os.path.basename(self.root))
        self.assertTrue(run_until(lambda: r.done))
        self.assertEqual(r.entries(), [])

    def test_hidden_only_when_asked(self):
        self.touch(".cafe")
        self.touch(".hid", "cafe.txt")
        self.touch("shown", "cafe.txt")
        self.touch("shown", ".hidden")      # hidden as GIO says, as when listed
        with open(os.path.join(self.root, "shown", ".hidden"), "w") as f:
            f.write("cafe old\n")
        self.touch("shown", "cafe old")
        self.assertEqual(self.run_search("cafe").paths(self.root), [os.path.join("shown", "cafe.txt")])
        self.assertEqual(self.run_search("cafe", hidden=True).paths(self.root),
                         [".cafe", os.path.join(".hid", "cafe.txt"), os.path.join("shown", "cafe old"),
                          os.path.join("shown", "cafe.txt")])

    def test_does_not_follow_links(self):
        self.touch("sub", "target.txt")
        os.symlink(".", os.path.join(self.root, "loop"))
        os.symlink("..", os.path.join(self.root, "sub", "up"))
        os.symlink("sub", os.path.join(self.root, "sublink"))
        self.assertEqual(self.run_search("target").paths(self.root), [os.path.join("sub", "target.txt")])
        r = self.run_search("link")
        self.assertEqual(r.paths(self.root), ["sublink"])
        self.assertTrue(r.entries()[0].is_link)
        self.assertEqual(self.run_search("loop").paths(self.root), ["loop"])
        self.assertEqual(self.run_search("up").paths(self.root), [os.path.join("sub", "up")])

    def test_names_that_are_not_utf8(self):
        raw = os.fsencode(self.root) + b"/caf\xe9-x.txt"
        open(raw, "w").close()
        r = self.run_search("caf")
        self.assertEqual(len(r.entries()), 1)
        e = r.entries()[0]
        self.assertEqual(os.fsencode(e.name), b"caf\xe9-x.txt")
        self.assertEqual(Gio.File.new_for_uri(e.uri).get_path(), raw.decode("utf-8", "surrogateescape"))
        self.assertEqual(self.run_search("-x").paths(self.root), [os.path.basename(os.fsdecode(raw))])
        # the bytes that are not UTF-8 are most likely Latin-1, as here: é
        self.assertEqual(self.run_search("cafe").paths(self.root), [os.path.basename(os.fsdecode(raw))])

    def test_unreadable_folders_are_passed_over(self):
        if os.geteuid() == 0:
            self.skipTest("root reads everything")
        self.touch("closed", "find.txt")
        self.touch("open", "find.txt")
        os.chmod(os.path.join(self.root, "closed"), 0)
        self.addCleanup(os.chmod, os.path.join(self.root, "closed"), 0o755)
        self.assertEqual(self.run_search("find").paths(self.root), [os.path.join("open", "find.txt")])

    def test_empty_text_finds_nothing(self):
        self.touch("a.txt")
        r = self.run_search("  ")
        self.assertEqual(r.entries(), [])

    def test_comes_in_batches(self):
        for i in range(1000):
            self.touch("d%d" % (i % 10), "f%04d.txt" % i)
        r = self.run_search("f")
        self.assertEqual(len(r.entries()), 1000)
        self.assertEqual(len({e.uri for e in r.entries()}), 1000)
        self.assertGreater(len(r.batches), 1)

    def test_cancel_stops_batches(self):
        for i in range(3000):
            self.touch("d%d" % (i % 30), "f%04d.txt" % i)
        r = Run(self, self.root, "f", on_batch=lambda run: run.cancellable.cancel())
        run_until(lambda: r.batches)
        spin(1.5)
        self.assertEqual(len(r.batches), 1)
        self.assertEqual(r.done, [])

    def test_stops_at_the_limit(self):
        for i in range(1000):
            self.touch("d%d" % (i % 10), "f%04d.txt" % i)
        r = Run(self, self.root, "f", limit=300)
        self.assertTrue(run_until(lambda: r.done))
        self.assertEqual(len(r.entries()), 300)
        self.assertEqual(r.full, [300])
        r = Run(self, self.root, "f", limit=1000)     # all there is: not full
        self.assertTrue(run_until(lambda: r.done))
        self.assertEqual((len(r.entries()), r.full), (1000, []))

    def test_stays_on_the_file_system(self):
        self.touch("here", "find.txt")
        self.touch("mounted", "find.txt")
        self.touch("mounted", "deeper", "find.txt")
        other = os.fsencode(os.path.join(self.root, "mounted"))
        with mock.patch.object(lumen_files_search, "mount_points", lambda: {other}):
            self.assertEqual(self.run_search("find").paths(self.root), [os.path.join("here", "find.txt")])
            # searched when it is where the search starts
            r = Run(self, os.path.join(self.root, "mounted"), "find")
            self.assertTrue(run_until(lambda: r.done))
            self.assertEqual(r.paths(self.root), [os.path.join("mounted", "deeper", "find.txt"),
                                                  os.path.join("mounted", "find.txt")])

    def test_stays_on_the_file_system_through_a_linked_folder(self):
        self.touch("real", "here", "find.txt")
        self.touch("real", "mounted", "find.txt")
        os.symlink("real", os.path.join(self.root, "link"))
        other = os.fsencode(os.path.join(self.root, "real", "mounted"))
        with mock.patch.object(lumen_files_search, "mount_points", lambda: {other}):
            r = Run(self, os.path.join(self.root, "link"), "find")
            self.assertTrue(run_until(lambda: r.done))
        # found where it was looked for: through the link
        self.assertEqual(r.paths(self.root), [os.path.join("link", "here", "find.txt")])

    def test_a_mount_point_found_is_not_asked(self):
        if os.geteuid() == 0:
            self.skipTest("root may look at anything")
        os.makedirs(os.path.join(self.root, "p", "find mount"))
        # its names can be read, but nothing in it looked at: as a drive that does not answer
        os.chmod(os.path.join(self.root, "p"), 0o444)
        self.addCleanup(os.chmod, os.path.join(self.root, "p"), 0o755)
        other = os.fsencode(os.path.join(self.root, "p", "find mount"))
        with mock.patch.object(lumen_files_search, "mount_points", lambda: {other}):
            r = self.run_search("find")
        self.assertEqual(r.paths(self.root), [os.path.join("p", "find mount")])
        e = r.entries()[0]
        self.assertTrue(e.is_dir)
        self.assertEqual((e.name, e.content_type, e.is_link), ("find mount", "inode/directory", False))

    def test_mount_points(self):
        text = ("22 1 8:1 / / rw - ext4 /dev/sda1 rw\n"
                "23 22 0:5 / /proc rw - proc proc rw\n"
                "24 22 0:40 / /media/a\\040b rw - vfat /dev/sdb1 rw\n")
        with mock.patch("builtins.open", mock.mock_open(read_data=text.encode())):
            self.assertEqual(mount_points(), {b"/", b"/proc", b"/media/a b"})
        self.assertIn(b"/", mount_points())

    def test_cancel_before_anything(self):
        self.touch("f.txt")
        r = Run(self, self.root, "f")
        r.cancellable.cancel()
        spin(0.5)
        self.assertEqual((r.batches, r.done), ([], []))

    def test_a_folder_that_is_not_there(self):
        r = Run(self, os.path.join(self.root, "nothing"), "x")
        self.assertTrue(run_until(lambda: r.done))
        self.assertEqual(r.entries(), [])

    def test_a_long_search_leaves_the_main_loop_free(self):
        for i in range(20000):
            self.touch("d%d" % (i % 20), "f%05d.txt" % i)
        ticks = []
        GLib.timeout_add(20, lambda: ticks.append(GLib.get_monotonic_time()) or True)
        r = Run(self, self.root, "f")
        self.assertTrue(run_until(lambda: r.done, 60))
        self.assertEqual(len(r.entries()), 20000)
        gaps = [b - a for a, b in zip(ticks, ticks[1:])]
        self.assertLess(max(gaps) / 1000, 250, "the longest the main loop waited, in ms")


class Matching(unittest.TestCase):
    def test_case_and_accents(self):
        self.assertTrue(matches("Ñandú.TXT", "nandu.t"))
        self.assertTrue(matches("resume.pdf", "résumé"))
        self.assertTrue(matches("Straße", "STRASSE"))
        self.assertFalse(matches("abc", "abd"))

    def test_names_that_are_not_utf8_and_spaces(self):
        self.assertTrue(matches("caf\udce9 menu", "f� m"))
        self.assertTrue(matches("a b c.txt", "b c"))
        self.assertTrue(matches("caf\udce9.txt", "CAFÉ"))
        self.assertTrue(matches("caf\udce9.txt", "cafe"))


class Label(unittest.TestCase):
    def test_where_a_result_is(self):
        root = "/tmp/lumen-root"
        self.assertEqual(folder_label(uri(root + "/a/b/x.txt"), uri(root)), "a/b")
        self.assertEqual(folder_label(uri(root + "/x.txt"), uri(root)), "lumen-root")
        self.assertEqual(folder_label(uri(root + "/caf\udce9/x"), uri(root)), "caf�")
        home = GLib.get_home_dir()
        self.assertEqual(folder_label(uri(home + "/Docs/x.txt"), None), "~/Docs")
        self.assertEqual(folder_label(uri("/etc/x.conf"), None), "/etc")


if __name__ == "__main__":
    unittest.main()
