#!/usr/bin/python3
"""lumen-files' file operations and their undo, on temporary folders.

The operations move files to the Trash and delete them, so they run only in a child process whose home folder and
XDG_DATA_HOME (and with it the Trash) are a fresh temporary folder: GLib remembers the first home folder it sees,
so it cannot be changed in this process. The child refuses to run anywhere else."""
import os, shutil, stat, subprocess, sys, tempfile, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = "lumen-ops-test-"
MARK = ".lumen-ops-test"
SANDBOX = os.environ.get("LUMEN_OPS_TEST_HOME")


def _in_tmp(path):
    """path is a folder of ours right inside the temporary folder."""
    return (os.path.isabs(path) and os.path.dirname(path) == tempfile.gettempdir()
            and os.path.basename(path).startswith(PREFIX) and not os.path.islink(path))


def _writable(top):
    """Let rmtree remove top even where a test took away the right to write."""
    for root, dirs, _files in os.walk(top):
        for d in dirs:
            p = os.path.join(root, d)
            if not os.path.islink(p):
                os.chmod(p, stat.S_IRWXU)


if SANDBOX is None:
    class InASandbox(unittest.TestCase):
        def test_operations(self):
            home = tempfile.mkdtemp(prefix=PREFIX)
            self.assertTrue(_in_tmp(home))
            try:
                open(os.path.join(home, MARK), "w").close()
                env = dict(os.environ, HOME=home, LUMEN_OPS_TEST_HOME=home, GIO_USE_VFS="local",
                           XDG_DATA_HOME=os.path.join(home, ".local", "share"),
                           XDG_CONFIG_HOME=os.path.join(home, ".config"),
                           XDG_CACHE_HOME=os.path.join(home, ".cache"),
                           XDG_STATE_HOME=os.path.join(home, ".local", "state"),
                           PYTHONPATH=os.pathsep.join(filter(None, (HERE, os.environ.get("PYTHONPATH")))))
                p = subprocess.run([sys.executable, "-m", "unittest", "-v", "ops_test"], cwd=HERE, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
                out = p.stdout.decode("utf-8", "replace")
                if p.returncode != 0:
                    self.fail("the operations' tests failed:\n" + out)
                sys.stderr.write("\n  operations: " + (out.strip().splitlines() or ["?"])[-1] + "  ")
            finally:
                if _in_tmp(home):
                    _writable(home)
                    shutil.rmtree(home)
else:
    from gi.repository import Gio, GLib

    def _sandboxed():
        h = SANDBOX
        return (_in_tmp(h) and os.path.isfile(os.path.join(h, MARK)) and os.environ.get("HOME") == h
                and GLib.get_home_dir() == h and os.lstat(h).st_uid == os.getuid()
                and os.environ.get("XDG_DATA_HOME") == os.path.join(h, ".local", "share")
                and GLib.get_user_data_dir() == os.path.join(h, ".local", "share"))

    if not _sandboxed():
        raise SystemExit("ops_test: refusing to run: HOME and XDG_DATA_HOME are not a fresh temporary folder")

    import lumen_files_ops
    from lumen_files_ops import Callbacks, Journal, Ops

    TRASH = os.path.join(SANDBOX, ".local", "share", "Trash")

    def uri(path):
        return Gio.File.new_for_path(path).get_uri()

    def put(path, content=b""):
        with open(path, "wb") as f:
            f.write(content)

    def read(path):
        with open(path, "rb") as f:
            return f.read()

    def tree(path):
        """Everything under path, by bytes name: b'd' for a folder, (b'l', target) for a link, else the content."""
        out = {}
        top = os.fsencode(path)

        def walk(d, rel):
            for e in os.scandir(d):
                r = rel + e.name
                if e.is_symlink():
                    out[r] = (b"l", os.readlink(e.path))
                elif e.is_dir():
                    out[r] = b"d"
                    walk(e.path, r + b"/")
                else:
                    out[r] = read(e.path)
        walk(top, b"")
        return out

    def trashed():
        """What is in the Trash: name -> content (as tree())."""
        files = os.path.join(TRASH, "files")
        return tree(files) if os.path.isdir(files) else {}

    def gio_error(code, message="injected"):
        return GLib.Error.new_literal(Gio.io_error_quark(), message, code)

    class Answers(Callbacks):
        """Answers given in advance; each question asked is kept."""
        def __init__(self, conflict=("cancel", False), error="cancel", unrecoverable=False, on_progress=None):
            super().__init__()
            self.conflict, self.error, self.unrecoverable = conflict, error, unrecoverable
            self.conflicts, self.errors, self.confirms, self.progresses = [], [], [], []
            self.on_progress = on_progress

        def ask_conflict(self, src, dst):
            self.conflicts.append((src, dst))
            return self.conflict.pop(0) if isinstance(self.conflict, list) else self.conflict

        def ask_error(self, uri, message):
            self.errors.append((uri, message))
            return self.error.pop(0) if isinstance(self.error, list) else self.error

        def confirm_unrecoverable(self, uris):
            self.confirms.append(list(uris))
            return self.unrecoverable

        def progress(self, done, total, name):
            self.progresses.append((done, total, name))
            if self.on_progress:
                self.on_progress(done, total, name)

    class Case(unittest.TestCase):
        def setUp(self):
            self.assertTrue(_sandboxed())
            self.dir = tempfile.mkdtemp(dir=SANDBOX)
            self.assertTrue(self.dir.startswith(SANDBOX + os.sep))
            self.src = os.path.join(self.dir, "src")
            self.dst = os.path.join(self.dir, "dst")
            os.mkdir(self.src)
            os.mkdir(self.dst)
            self.journal = Journal()

        def tearDown(self):
            self.assertTrue(self.dir.startswith(SANDBOX + os.sep))
            _writable(self.dir)
            shutil.rmtree(self.dir)
            if os.path.isdir(TRASH):
                _writable(TRASH)
                shutil.rmtree(TRASH)

        def ops(self, **answers):
            self.answers = Answers(**answers)
            return Ops(self.answers, self.journal)

        def no_temporaries(self, *dirs):
            for d in dirs or (self.src, self.dst):
                for root, ds, fs in os.walk(d):
                    for n in ds + fs:
                        self.assertNotIn(".lumen-files-", n, os.path.join(root, n))

    class Copy(Case):
        def test_copies_files_and_folders(self):
            put(os.path.join(self.src, "a.txt"), b"a")
            os.makedirs(os.path.join(self.src, "d", "e"))
            put(os.path.join(self.src, "d", "e", "f"), b"f")
            got = self.ops().copy([uri(os.path.join(self.src, "a.txt")), uri(os.path.join(self.src, "d"))],
                                  uri(self.dst))
            self.assertEqual(tree(self.dst), tree(self.src))
            self.assertEqual(sorted(got), sorted([uri(os.path.join(self.dst, "a.txt")),
                                                  uri(os.path.join(self.dst, "d"))]))
            self.assertEqual(self.answers.conflicts, [])
            self.no_temporaries()

        def test_progress_counts_bytes(self):
            put(os.path.join(self.src, "a"), b"x" * 1000)
            put(os.path.join(self.src, "b"), b"y" * 500)
            self.ops().copy([uri(os.path.join(self.src, n)) for n in "ab"], uri(self.dst))
            self.assertTrue(self.answers.progresses)
            self.assertTrue(all(t == 1500 for _d, t, _n in self.answers.progresses))
            self.assertEqual(self.answers.progresses[-1][0], 1500)

        def conflict(self, answer, **kw):
            put(os.path.join(self.src, "a.txt"), b"new")
            put(os.path.join(self.dst, "a.txt"), b"old")
            ops = self.ops(conflict=answer, **kw)
            ops.copy([uri(os.path.join(self.src, "a.txt"))], uri(self.dst))
            self.assertEqual(self.answers.conflicts,
                             [(uri(os.path.join(self.src, "a.txt")), uri(os.path.join(self.dst, "a.txt")))])
            self.assertEqual(read(os.path.join(self.src, "a.txt")), b"new")
            return ops

        def test_skip(self):
            self.conflict(("skip", False))
            self.assertEqual(tree(self.dst), {b"a.txt": b"old"})
            self.no_temporaries()

        def test_cancel_stops_everything(self):
            put(os.path.join(self.src, "b.txt"), b"b")
            put(os.path.join(self.src, "a.txt"), b"new")
            put(os.path.join(self.dst, "a.txt"), b"old")
            self.ops(conflict=("cancel", False)).copy(
                [uri(os.path.join(self.src, "a.txt")), uri(os.path.join(self.src, "b.txt"))], uri(self.dst))
            self.assertEqual(tree(self.dst), {b"a.txt": b"old"})
            self.no_temporaries()

        def test_keep_both(self):
            self.conflict(("keep_both", False))
            self.assertEqual(tree(self.dst), {b"a.txt": b"old", b"a (2).txt": b"new"})
            self.ops(conflict=("keep_both", False)).copy([uri(os.path.join(self.src, "a.txt"))], uri(self.dst))
            self.assertEqual(read(os.path.join(self.dst, "a (3).txt")), b"new")
            self.no_temporaries()

        def test_keep_both_names(self):
            for name, second in (("x.tar.gz", "x (2).tar.gz"), (".hidden", ".hidden (2)"), ("noext", "noext (2)"),
                                 ("b (2).txt", "b (3).txt")):
                put(os.path.join(self.src, name), b"new")
                put(os.path.join(self.dst, name), b"old")
                self.ops(conflict=("keep_both", False)).copy([uri(os.path.join(self.src, name))], uri(self.dst))
                self.assertEqual(read(os.path.join(self.dst, second)), b"new", name)

        def test_replace_trashes_the_old_one_and_undo_brings_it_back(self):
            self.conflict(("replace", False))
            self.assertEqual(tree(self.dst), {b"a.txt": b"new"})
            self.assertEqual(list(trashed().values()), [b"old"])
            self.no_temporaries()
            self.assertTrue(self.journal.can_undo)
            self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {b"a.txt": b"old"})
            self.assertNotIn(b"old", trashed().values())
            self.assertTrue(self.journal.can_redo)

        def test_replace_a_folder_with_a_file(self):
            put(os.path.join(self.src, "a"), b"file")
            os.mkdir(os.path.join(self.dst, "a"))
            put(os.path.join(self.dst, "a", "in"), b"kept")
            self.ops(conflict=("replace", False)).copy([uri(os.path.join(self.src, "a"))], uri(self.dst))
            self.assertEqual(tree(self.dst), {b"a": b"file"})
            self.assertEqual(list(trashed().values()).count(b"kept"), 1)

        def test_without_trash_replace_asks_and_no_changes_nothing(self):
            with mock.patch.object(lumen_files_ops, "_trash_file",
                                   side_effect=gio_error(Gio.IOErrorEnum.NOT_SUPPORTED)):
                self.conflict(("replace", False), unrecoverable=False)
            self.assertEqual(self.answers.confirms, [[uri(os.path.join(self.dst, "a.txt"))]])
            self.assertEqual(tree(self.dst), {b"a.txt": b"old"})
            self.assertEqual(trashed(), {})
            self.no_temporaries()

        def test_without_trash_replace_yes_replaces(self):
            with mock.patch.object(lumen_files_ops, "_trash_file",
                                   side_effect=gio_error(Gio.IOErrorEnum.NOT_SUPPORTED)):
                self.conflict(("replace", False), unrecoverable=True)
            self.assertEqual(tree(self.dst), {b"a.txt": b"new"})

        def test_replace_all_asks_once(self):
            for n in "abc":
                put(os.path.join(self.src, n), b"new")
                put(os.path.join(self.dst, n), b"old")
            self.ops(conflict=("replace", True)).copy([uri(os.path.join(self.src, n)) for n in "abc"],
                                                      uri(self.dst))
            self.assertEqual(len(self.answers.conflicts), 1)
            self.assertEqual(tree(self.dst), {b"a": b"new", b"b": b"new", b"c": b"new"})

        def test_folders_merge(self):
            os.makedirs(os.path.join(self.src, "d", "sub"))
            put(os.path.join(self.src, "d", "x"), b"x")
            put(os.path.join(self.src, "d", "y"), b"new")
            put(os.path.join(self.src, "d", "sub", "s"), b"s")
            os.makedirs(os.path.join(self.dst, "d"))
            put(os.path.join(self.dst, "d", "y"), b"old")
            put(os.path.join(self.dst, "d", "z"), b"z")
            self.ops(conflict=("skip", False)).copy([uri(os.path.join(self.src, "d"))], uri(self.dst))
            self.assertEqual(tree(self.dst), {b"d": b"d", b"d/x": b"x", b"d/y": b"old", b"d/z": b"z",
                                              b"d/sub": b"d", b"d/sub/s": b"s"})
            self.assertEqual(self.answers.conflicts,
                             [(uri(os.path.join(self.src, "d", "y")), uri(os.path.join(self.dst, "d", "y")))])
            # undo takes away what was copied, and only that
            self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {b"d": b"d", b"d/y": b"old", b"d/z": b"z"})

        def test_error_skip_and_retry(self):
            for n in "abc":
                put(os.path.join(self.src, n), n.encode())
            real = Ops._copy_file
            failed = []

            def flaky(ops, src, dst, run):
                if src.get_basename() in ("a", "b") and src.get_basename() not in failed:
                    failed.append(src.get_basename())
                    raise gio_error(Gio.IOErrorEnum.NO_SPACE, "full")
                return real(ops, src, dst, run)
            with mock.patch.object(Ops, "_copy_file", flaky):
                self.ops(error=["skip", "retry"]).copy([uri(os.path.join(self.src, n)) for n in "abc"],
                                                       uri(self.dst))
            self.assertEqual(tree(self.dst), {b"b": b"b", b"c": b"c"})
            self.assertEqual([u for u, _m in self.answers.errors],
                             [uri(os.path.join(self.src, "a")), uri(os.path.join(self.src, "b"))])
            self.assertIn("full", self.answers.errors[0][1])
            self.no_temporaries()

        def test_cancellable(self):
            put(os.path.join(self.src, "a"), b"a")
            c = Gio.Cancellable()
            c.cancel()
            self.ops().copy([uri(os.path.join(self.src, "a"))], uri(self.dst), cancellable=c)
            self.assertEqual(tree(self.dst), {})
            self.assertFalse(self.journal.can_undo)

    class Itself(Case):
        def setUp(self):
            super().setUp()
            os.makedirs(os.path.join(self.src, "d", "sub"))
            put(os.path.join(self.src, "d", "f"), b"f")
            put(os.path.join(self.src, "file"), b"file")
            os.symlink(os.path.join(self.src, "d", "sub"), os.path.join(self.dst, "into"))
            self.before = tree(self.dir)

        def refused(self, op, uris, into):
            with self.assertRaises(ValueError):
                getattr(self.ops(conflict=("replace", True)), op)([uri(u) for u in uris], uri(into))
            self.assertEqual(tree(self.dir), self.before)
            self.assertEqual(self.answers.conflicts, [])
            self.assertFalse(self.journal.can_undo)

        def test_folder_into_itself(self):
            d = os.path.join(self.src, "d")
            for op in ("copy", "move"):
                self.refused(op, [d], d)
                self.refused(op, [d], os.path.join(d, "sub"))
                self.refused(op, [d], os.path.join(self.dst, "into"))   # a link to inside it
                # nothing happens to the others either
                self.refused(op, [os.path.join(self.src, "file"), d], os.path.join(d, "sub"))

        def test_file_onto_itself(self):
            for op in ("copy", "move"):
                self.refused(op, [os.path.join(self.src, "file")], self.src)
                self.refused(op, [os.path.join(self.src, "d")], self.src)

        def test_folder_over_a_folder_holding_it(self):
            os.makedirs(os.path.join(self.dir, "p", "x", "x"))
            self.before = tree(self.dir)
            for op in ("copy", "move"):
                self.refused(op, [os.path.join(self.dir, "p", "x", "x")], os.path.join(self.dir, "p"))

    class Links(Case):
        def setUp(self):
            super().setUp()
            self.target = os.path.join(self.dir, "target")
            os.mkdir(self.target)
            put(os.path.join(self.target, "precious"), b"keep me")
            self.link = os.path.join(self.src, "link")
            os.symlink(self.target, self.link)
            os.mkdir(os.path.join(self.src, "holder"))
            os.symlink(self.target, os.path.join(self.src, "holder", "inner"))

        def intact(self):
            self.assertEqual(tree(self.target), {b"precious": b"keep me"})

        def test_delete(self):
            self.ops(unrecoverable=True).delete([uri(self.link), uri(os.path.join(self.src, "holder"))])
            self.assertEqual(tree(self.src), {})
            self.intact()

        def test_copy(self):
            self.ops().copy([uri(self.link), uri(os.path.join(self.src, "holder"))], uri(self.dst))
            self.assertEqual(tree(self.dst), {b"link": (b"l", os.fsencode(self.target)), b"holder": b"d",
                                              b"holder/inner": (b"l", os.fsencode(self.target))})
            self.intact()
            self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {})
            self.intact()

        def test_trash(self):
            self.ops().trash([uri(self.link), uri(os.path.join(self.src, "holder"))])
            self.assertEqual(tree(self.src), {})
            self.intact()
            self.assertTrue(os.path.islink(os.path.join(TRASH, "files", "link")))
            self.journal.undo(Answers())
            self.assertTrue(os.path.islink(self.link))
            self.assertTrue(os.path.islink(os.path.join(self.src, "holder", "inner")))
            self.intact()

        def test_move(self):
            self.ops().move([uri(self.link)], uri(self.dst))
            self.assertTrue(os.path.islink(os.path.join(self.dst, "link")))
            self.intact()

        def test_link(self):
            got = self.ops().link([uri(os.path.join(self.target, "precious"))], uri(self.dst))
            p = os.path.join(self.dst, "precious")
            self.assertEqual(got, [uri(p)])
            self.assertEqual(os.readlink(p), os.path.join(self.target, "precious"))
            # in the same folder it takes another name, without asking
            self.ops().link([uri(os.path.join(self.target, "precious"))], uri(self.target))
            self.assertEqual(os.readlink(os.path.join(self.target, "precious (2)")),
                             os.path.join(self.target, "precious"))
            self.assertEqual(self.answers.conflicts, [])
            self.journal.undo(Answers())
            self.journal.undo(Answers())
            self.assertFalse(os.path.lexists(p))
            self.intact()

    class CrossDevice(Case):
        """Moves between this folder and one in /dev/shm, another file system."""
        def setUp(self):
            super().setUp()
            if not os.path.isdir("/dev/shm") or os.stat("/dev/shm").st_dev == os.stat(self.dir).st_dev:
                self.skipTest("no /dev/shm on another file system")
            self.shm = tempfile.mkdtemp(prefix=PREFIX, dir="/dev/shm")
            self.assertTrue(self.shm.startswith("/dev/shm/" + PREFIX))
            put(os.path.join(self.shm, "one"), b"1" * 10)
            os.mkdir(os.path.join(self.shm, "two"))
            for n in "abc":
                put(os.path.join(self.shm, "two", n), n.encode() * 100)
            put(os.path.join(self.shm, "big"), os.urandom(16 << 20))
            self.before = tree(self.shm)

        def tearDown(self):
            if getattr(self, "shm", None) and self.shm.startswith("/dev/shm/" + PREFIX):
                _writable(self.shm)
                shutil.rmtree(self.shm)
            super().tearDown()

        def items(self, *names):
            return [uri(os.path.join(self.shm, n)) for n in names]

        def test_move_and_undo(self):
            self.ops().move(self.items("one", "two"), uri(self.dst))
            self.assertEqual(tree(self.dst), {k: v for k, v in self.before.items() if k != b"big"})
            self.assertEqual(tree(self.shm), {b"big": self.before[b"big"]})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.shm), self.before)
            self.assertEqual(tree(self.dst), {})

        def test_failure_halfway(self):
            real = Ops._copy_file

            def broken(ops, src, dst, run):
                if src.get_basename() == "b":
                    raise gio_error(Gio.IOErrorEnum.FAILED, "the drive went away")
                return real(ops, src, dst, run)
            with mock.patch.object(Ops, "_copy_file", broken):
                self.ops(error="cancel").move(self.items("one", "two", "big"), uri(self.dst))
            self.assertEqual(tree(self.dst), {b"one": self.before[b"one"]})
            self.assertEqual(tree(self.shm), {k: v for k, v in self.before.items() if k != b"one"})
            self.no_temporaries(self.dst)

        def test_failure_skipped_keeps_what_was_not_copied(self):
            real = Ops._copy_file

            def broken(ops, src, dst, run):
                if src.get_basename() == "b":
                    raise gio_error(Gio.IOErrorEnum.FAILED, "unreadable")
                return real(ops, src, dst, run)
            with mock.patch.object(Ops, "_copy_file", broken):
                self.ops(error="skip").move(self.items("two"), uri(self.dst))
            self.assertEqual(tree(self.shm)[b"two/b"], self.before[b"two/b"])
            self.assertNotIn(b"two/a", tree(self.shm))
            self.assertEqual(tree(self.dst), {b"two": b"d", b"two/a": self.before[b"two/a"],
                                              b"two/c": self.before[b"two/c"]})

        def test_cancel_halfway(self):
            c = Gio.Cancellable()

            def cancel(done, total, name):
                if name == "big" and done > (1 << 20):
                    c.cancel()
            ops = self.ops(on_progress=cancel)
            ops.move(self.items("one", "big", "two"), uri(self.dst), cancellable=c)
            self.assertTrue(c.is_cancelled())
            self.assertEqual(tree(self.dst), {b"one": self.before[b"one"]})
            self.assertEqual(tree(self.shm), {k: v for k, v in self.before.items() if k != b"one"})
            self.no_temporaries(self.dst)
            # what was done can be undone
            self.journal.undo(Answers())
            self.assertEqual(tree(self.shm), self.before)

        def test_a_source_changed_while_copying_stays(self):
            real = Ops._copy_file

            def meddle(ops, src, dst, run):
                r = real(ops, src, dst, run)
                if src.get_basename() == "a":
                    put(os.path.join(self.shm, "two", "a"), b"changed meanwhile")
                return r
            with mock.patch.object(Ops, "_copy_file", meddle):
                self.ops().move(self.items("two"), uri(self.dst))
            self.assertEqual(read(os.path.join(self.shm, "two", "a")), b"changed meanwhile")
            self.assertEqual(sorted(tree(self.shm)), [b"big", b"one", b"two", b"two/a"])

    class Undo(Case):
        def test_copy_skips_a_modified_copy(self):
            for n in "ab":
                put(os.path.join(self.src, n), n.encode())
            self.ops().copy([uri(os.path.join(self.src, n)) for n in "ab"], uri(self.dst))
            put(os.path.join(self.dst, "b"), b"edited")
            skipped = self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {b"b": b"edited"})
            self.assertEqual(skipped, [uri(os.path.join(self.dst, "b"))])
            self.assertEqual(tree(self.src), {b"a": b"a", b"b": b"b"})
            self.assertFalse(self.journal.can_undo)

        def test_copy_of_a_folder_changed_inside(self):
            os.mkdir(os.path.join(self.src, "d"))
            put(os.path.join(self.src, "d", "f"), b"f")
            self.ops().copy([uri(os.path.join(self.src, "d"))], uri(self.dst))
            put(os.path.join(self.dst, "d", "new"), b"mine")
            self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {b"d": b"d", b"d/f": b"f", b"d/new": b"mine"})

        def test_move_and_redo(self):
            put(os.path.join(self.src, "a"), b"a")
            os.mkdir(os.path.join(self.src, "d"))
            self.ops().move([uri(os.path.join(self.src, n)) for n in ("a", "d")], uri(self.dst))
            self.assertEqual(tree(self.src), {})
            self.assertEqual(tree(self.dst), {b"a": b"a", b"d": b"d"})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"a": b"a", b"d": b"d"})
            self.assertEqual(tree(self.dst), {})
            self.assertFalse(self.journal.can_undo)
            self.assertTrue(self.journal.can_redo)
            self.journal.redo(Answers())
            self.assertEqual(tree(self.dst), {b"a": b"a", b"d": b"d"})
            self.assertTrue(self.journal.can_undo)
            self.assertFalse(self.journal.can_redo)

        def test_move_merged(self):
            os.makedirs(os.path.join(self.src, "d"))
            put(os.path.join(self.src, "d", "x"), b"x")
            os.makedirs(os.path.join(self.dst, "d"))
            put(os.path.join(self.dst, "d", "z"), b"z")
            self.ops().move([uri(os.path.join(self.src, "d"))], uri(self.dst))
            self.assertEqual(tree(self.src), {})
            self.assertEqual(tree(self.dst), {b"d": b"d", b"d/x": b"x", b"d/z": b"z"})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"d": b"d", b"d/x": b"x"})
            self.assertEqual(tree(self.dst), {b"d": b"d", b"d/z": b"z"})

        def test_move_replace(self):
            put(os.path.join(self.src, "a"), b"new")
            put(os.path.join(self.dst, "a"), b"old")
            self.ops(conflict=("replace", False)).move([uri(os.path.join(self.src, "a"))], uri(self.dst))
            self.assertEqual(tree(self.dst), {b"a": b"new"})
            self.assertEqual(tree(self.src), {})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {b"a": b"old"})
            self.assertEqual(tree(self.src), {b"a": b"new"})

        def test_rename(self):
            put(os.path.join(self.src, "a"), b"a")
            got = self.ops().rename(uri(os.path.join(self.src, "a")), "b")
            self.assertEqual(got, uri(os.path.join(self.src, "b")))
            self.assertEqual(tree(self.src), {b"b": b"a"})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"a": b"a"})
            self.journal.redo(Answers())
            self.assertEqual(tree(self.src), {b"b": b"a"})

        def test_rename_onto_another_asks(self):
            put(os.path.join(self.src, "a"), b"a")
            put(os.path.join(self.src, "b"), b"b")
            self.assertIsNone(self.ops(error="skip").rename(uri(os.path.join(self.src, "a")), "b"))
            self.assertEqual(tree(self.src), {b"a": b"a", b"b": b"b"})
            self.assertEqual(len(self.answers.errors), 1)

        def test_bad_names(self):
            put(os.path.join(self.src, "a"), b"a")
            for name in ("", ".", "..", "x/y", "x\0y"):
                with self.assertRaises(ValueError):
                    self.ops().rename(uri(os.path.join(self.src, "a")), name)
                with self.assertRaises(ValueError):
                    self.ops().mkdir(uri(self.src), name)
            self.assertEqual(tree(self.src), {b"a": b"a"})

        def test_batch_rename_swap(self):
            put(os.path.join(self.src, "a"), b"A")
            put(os.path.join(self.src, "b"), b"B")
            put(os.path.join(self.src, "c"), b"C")
            names = self.ops().rename_many([uri(os.path.join(self.src, n)) for n in "abc"], ["b", "a", "d"])
            self.assertEqual(tree(self.src), {b"b": b"A", b"a": b"B", b"d": b"C"})
            self.assertEqual(names, [uri(os.path.join(self.src, n)) for n in "bad"])
            self.no_temporaries()
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"a": b"A", b"b": b"B", b"c": b"C"})
            self.no_temporaries()

        def test_batch_rename_chain_and_cycle(self):
            for n in "abcxy":
                put(os.path.join(self.src, n), n.upper().encode())
            self.ops().rename_many([uri(os.path.join(self.src, n)) for n in "abcxy"], list("bcayz"))
            self.assertEqual(tree(self.src), {b"b": b"A", b"c": b"B", b"a": b"C", b"y": b"X", b"z": b"Y"})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {n.encode(): n.upper().encode() for n in "abcxy"})

        def test_batch_rename_refuses_two_alike(self):
            put(os.path.join(self.src, "a"), b"A")
            put(os.path.join(self.src, "b"), b"B")
            with self.assertRaises(ValueError):
                self.ops().rename_many([uri(os.path.join(self.src, n)) for n in "ab"], ["c", "c"])
            self.assertEqual(tree(self.src), {b"a": b"A", b"b": b"B"})

        def test_batch_rename_onto_a_stranger(self):
            for n in "abs":
                put(os.path.join(self.src, n), n.encode())
            self.ops(error="skip").rename_many([uri(os.path.join(self.src, n)) for n in "ab"], ["s", "z"])
            self.assertEqual(tree(self.src), {b"a": b"a", b"z": b"b", b"s": b"s"})

        def test_trash_and_restore(self):
            put(os.path.join(self.src, "a"), b"a")
            os.mkdir(os.path.join(self.src, "d"))
            put(os.path.join(self.src, "d", "in"), b"in")
            self.ops().trash([uri(os.path.join(self.src, n)) for n in ("a", "d")])
            self.assertEqual(tree(self.src), {})
            self.assertEqual(trashed(), {b"a": b"a", b"d": b"d", b"d/in": b"in"})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"a": b"a", b"d": b"d", b"d/in": b"in"})
            self.assertEqual(trashed(), {})
            self.assertEqual(os.listdir(os.path.join(TRASH, "info")), [])
            self.journal.redo(Answers())
            self.assertEqual(tree(self.src), {})

        def test_restore(self):
            put(os.path.join(self.src, "a"), b"a")
            self.ops().trash([uri(os.path.join(self.src, "a"))])
            got = self.ops().restore([uri(os.path.join(TRASH, "files", "a"))])
            self.assertEqual(got, [uri(os.path.join(self.src, "a"))])
            self.assertEqual(tree(self.src), {b"a": b"a"})
            self.assertEqual(os.listdir(os.path.join(TRASH, "info")), [])
            self.journal.undo(Answers())      # back to the Trash
            self.assertEqual(tree(self.src), {})
            self.assertEqual(trashed(), {b"a": b"a"})
            self.journal.redo(Answers())
            self.assertEqual(tree(self.src), {b"a": b"a"})

        def test_restore_into_a_folder_gone(self):
            os.mkdir(os.path.join(self.src, "d"))
            put(os.path.join(self.src, "d", "a"), b"a")
            self.ops().trash([uri(os.path.join(self.src, "d", "a"))])
            os.rmdir(os.path.join(self.src, "d"))
            self.ops().restore([uri(os.path.join(TRASH, "files", "a"))])
            self.assertEqual(tree(self.src), {b"d": b"d", b"d/a": b"a"})

        def test_trash_without_a_trash(self):
            put(os.path.join(self.src, "a"), b"a")
            with mock.patch.object(lumen_files_ops, "_trash_file",
                                   side_effect=gio_error(Gio.IOErrorEnum.NOT_SUPPORTED)):
                self.ops(unrecoverable=False).trash([uri(os.path.join(self.src, "a"))])
                self.assertEqual(self.answers.confirms, [[uri(os.path.join(self.src, "a"))]])
                self.assertEqual(tree(self.src), {b"a": b"a"})
                self.ops(unrecoverable=True).trash([uri(os.path.join(self.src, "a"))])
                self.assertEqual(tree(self.src), {})

        def test_delete_asks(self):
            os.mkdir(os.path.join(self.src, "d"))
            put(os.path.join(self.src, "d", "in"), b"in")
            self.ops(unrecoverable=False).delete([uri(os.path.join(self.src, "d"))])
            self.assertEqual(tree(self.src), {b"d": b"d", b"d/in": b"in"})
            self.ops(unrecoverable=True).delete([uri(os.path.join(self.src, "d"))])
            self.assertEqual(tree(self.src), {})
            self.assertEqual(trashed(), {})
            self.assertFalse(self.journal.can_undo)

        def test_mkdir(self):
            got = self.ops().mkdir(uri(self.src), "new")
            self.assertEqual(got, uri(os.path.join(self.src, "new")))
            self.assertTrue(os.path.isdir(os.path.join(self.src, "new")))
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {})
            self.journal.redo(Answers())
            put(os.path.join(self.src, "new", "mine"), b"m")
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"new": b"d", b"new/mine": b"m"})

        def test_mkdir_exists(self):
            os.mkdir(os.path.join(self.src, "new"))
            self.assertIsNone(self.ops(error="skip").mkdir(uri(self.src), "new"))
            self.assertEqual(len(self.answers.errors), 1)

        def test_mkfile(self):
            got = self.ops().mkfile(uri(self.src), "empty.txt")
            self.assertEqual(tree(self.src), {b"empty.txt": b""})
            self.assertEqual(got, uri(os.path.join(self.src, "empty.txt")))
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {})
            self.journal.redo(Answers())
            put(os.path.join(self.src, "empty.txt"), b"written")
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"empty.txt": b"written"})

        def test_new_operation_clears_redo(self):
            self.ops().mkdir(uri(self.src), "a")
            self.journal.undo(Answers())
            self.ops().mkdir(uri(self.src), "b")
            self.assertFalse(self.journal.can_redo)

    class Names(Case):
        NAMES = [b"latin\xe9.txt", b"line\nbreak", b"-rf", b"--", b"carpeta\xf1"]

        def setUp(self):
            super().setUp()
            for n in self.NAMES[:-1]:
                put(os.path.join(os.fsencode(self.src), n), n)
            os.mkdir(os.path.join(os.fsencode(self.src), self.NAMES[-1]))
            put(os.path.join(os.fsencode(self.src), self.NAMES[-1], b"-in\xff"), b"in")

        def uris(self):
            return [uri(os.fsdecode(os.path.join(os.fsencode(self.src), n))) for n in self.NAMES]

        def test_copy(self):
            self.ops().copy(self.uris(), uri(self.dst))
            self.assertEqual(tree(self.dst), tree(self.src))
            self.assertEqual(self.answers.errors, [])

        def test_move_trash_and_back(self):
            before = tree(self.src)
            self.ops().move(self.uris(), uri(self.dst))
            self.assertEqual(tree(self.dst), before)
            self.journal.undo(Answers())
            self.ops().trash(self.uris())
            self.assertEqual(tree(self.src), {})
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), before)

        def test_rename(self):
            ops = self.ops()
            for n, new in zip(self.NAMES, (b"nuevo\xf1", b"-n\nx", b"--x", b"\xe9", b"dir\nname")):
                got = ops.rename(uri(os.fsdecode(os.path.join(os.fsencode(self.src), n))), os.fsdecode(new))
                self.assertEqual(Gio.File.new_for_uri(got).get_basename(), os.fsdecode(new))
            self.assertEqual(sorted(tree(self.src)),
                             sorted([b"nuevo\xf1", b"-n\nx", b"--x", b"\xe9", b"dir\nname", b"dir\nname/-in\xff"]))
            self.assertEqual(self.answers.errors, [])

    class Review(Case):
        """What the review of the first version found."""

        def cancelling(self):
            c = Gio.Cancellable()

            def cancel(done, total, name):
                c.cancel()
            return c, cancel

        def test_cancel_during_batch_rename(self):
            for n in "abc":
                put(os.path.join(self.src, n), n.upper().encode())
            c, cancel = self.cancelling()
            self.ops(on_progress=cancel).rename_many([uri(os.path.join(self.src, n)) for n in "cab"],
                                                     ["d", "b", "a"], cancellable=c)
            self.assertTrue(c.is_cancelled())
            self.no_temporaries()
            self.assertEqual(sorted(tree(self.src).values()), [b"A", b"B", b"C"])
            self.assertTrue(self.journal.can_undo)
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"a": b"A", b"b": b"B", b"c": b"C"})
            self.no_temporaries()

        def test_cancel_during_undo_of_a_batch_rename(self):
            for n in "abcef":
                put(os.path.join(self.src, n), n.upper().encode())
            self.ops().rename_many([uri(os.path.join(self.src, n)) for n in "abcef"], ["b", "a", "d", "g", "h"])
            c, cancel = self.cancelling()
            self.journal.undo(Answers(on_progress=cancel), cancellable=c)
            self.assertTrue(c.is_cancelled())
            self.no_temporaries()
            self.assertEqual(sorted(tree(self.src).values()), [b"A", b"B", b"C", b"E", b"F"])
            self.assertTrue(self.journal.can_undo)       # the rest is still to undo
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {n.encode(): n.upper().encode() for n in "abcef"})
            self.no_temporaries()

        def test_an_error_or_cancel_in_undo_keeps_the_action(self):
            for n in "ab":
                put(os.path.join(self.src, n), n.encode())
            self.ops().copy([uri(os.path.join(self.src, n)) for n in "ab"], uri(self.dst))
            with mock.patch.object(lumen_files_ops, "_signature",
                                   side_effect=gio_error(Gio.IOErrorEnum.PERMISSION_DENIED, "Permission denied")):
                self.journal.undo(Answers(error="cancel"))
            self.assertTrue(self.journal.can_undo)
            self.journal.undo(Answers())
            self.assertEqual(tree(self.dst), {})

        def test_rename_onto_a_hard_link_of_itself_asks(self):
            put(os.path.join(self.src, "a"), b"a")
            os.link(os.path.join(self.src, "a"), os.path.join(self.src, "b"))
            got = []
            t = threading.Thread(target=lambda: got.append(
                self.ops(error="skip").rename(uri(os.path.join(self.src, "a")), "b")), daemon=True)
            t.start()
            t.join(10)
            self.assertFalse(t.is_alive(), "it loops")
            self.assertEqual(got, [None])
            self.assertEqual(len(self.answers.errors), 1)
            self.assertEqual(tree(self.src), {b"a": b"a", b"b": b"a"})
            self.no_temporaries()

        def unreadable(self, folder):
            """folder can be neither listed nor entered, also for root."""
            os.chmod(folder, 0)
            real = lumen_files_ops._children

            def children(f, attributes, cancellable):
                if f.get_path() == folder:
                    raise gio_error(Gio.IOErrorEnum.PERMISSION_DENIED, "Permission denied")
                return real(f, attributes, cancellable)
            return mock.patch.object(lumen_files_ops, "_children", children)

        def test_an_unreadable_folder_inside_is_told_and_the_rest_copied(self):
            os.makedirs(os.path.join(self.src, "f", "u"))
            put(os.path.join(self.src, "f", "u", "secret"), b"s")
            put(os.path.join(self.src, "f", "ok"), b"ok")
            u = os.path.join(self.src, "f", "u")
            with self.unreadable(u):
                self.ops(error="skip").copy([uri(os.path.join(self.src, "f"))], uri(self.dst))
            os.chmod(u, 0o700)
            self.assertEqual(tree(self.dst), {b"f": b"d", b"f/ok": b"ok"})
            self.assertEqual([e for e, _m in self.answers.errors], [uri(u)])
            self.no_temporaries()

        def test_an_unreadable_folder_inside_stays_in_a_move(self):
            if not os.path.isdir("/dev/shm") or os.stat("/dev/shm").st_dev == os.stat(self.dir).st_dev:
                self.skipTest("no /dev/shm on another file system")
            shm = tempfile.mkdtemp(prefix=PREFIX, dir="/dev/shm")
            self.assertTrue(shm.startswith("/dev/shm/" + PREFIX))
            try:
                os.makedirs(os.path.join(shm, "f", "u"))
                put(os.path.join(shm, "f", "u", "secret"), b"s")
                put(os.path.join(shm, "f", "ok"), b"ok")
                u = os.path.join(shm, "f", "u")
                with self.unreadable(u):
                    self.ops(error="skip").move([uri(os.path.join(shm, "f"))], uri(self.dst))
                os.chmod(u, 0o700)
                self.assertEqual(tree(self.dst), {b"f": b"d", b"f/ok": b"ok"})
                self.assertEqual(tree(shm), {b"f": b"d", b"f/u": b"d", b"f/u/secret": b"s"})
                self.assertEqual([e for e, _m in self.answers.errors], [uri(u)])
            finally:
                _writable(shm)
                shutil.rmtree(shm)

        def other_drive(self, *paths):
            real = lumen_files_ops._device

            def device(f, cancellable=None):
                return 12345 if f.get_path() in paths else real(f, cancellable)
            return mock.patch.object(lumen_files_ops, "_device", device)

        def test_delete_does_not_empty_a_drive_mounted_there(self):
            m = os.path.join(self.src, "mnt")
            os.mkdir(m)
            put(os.path.join(m, "theirs"), b"t")
            with self.other_drive(m):
                self.ops(unrecoverable=True, error="skip").delete([uri(m)])
            self.assertEqual(tree(self.src), {b"mnt": b"d", b"mnt/theirs": b"t"})
            self.assertEqual([e for e, _m in self.answers.errors], [uri(m)])

        def test_delete_does_not_go_into_a_drive_mounted_below(self):
            m = os.path.join(self.src, "d", "mnt")
            os.makedirs(m)
            put(os.path.join(m, "theirs"), b"t")
            with self.other_drive(m):
                self.ops(unrecoverable=True, error="skip").delete([uri(os.path.join(self.src, "d"))])
            self.assertEqual(tree(m), {b"theirs": b"t"})

        def mounted(self, *paths):
            """paths as mount points of the same drive, as a bind mount is; nothing is mounted"""
            return mock.patch.object(lumen_files_ops, "mount_points",
                                     lambda: {os.fsencode(os.path.realpath(p)) for p in paths} | {b"/"})

        def test_delete_does_not_empty_a_bind_mount_there(self):
            m = os.path.join(self.src, "mnt")
            os.mkdir(m)
            put(os.path.join(m, "theirs"), b"t")
            with self.mounted(m):
                self.ops(unrecoverable=True, error="skip").delete([uri(m)])
            self.assertEqual(tree(self.src), {b"mnt": b"d", b"mnt/theirs": b"t"})
            self.assertEqual([e for e, _m in self.answers.errors], [uri(m)])

        def test_delete_does_not_go_into_a_bind_mount_below(self):
            m = os.path.join(self.src, "d", "e", "mnt")
            os.makedirs(m)
            put(os.path.join(m, "theirs"), b"t")
            with self.mounted(m):
                self.ops(unrecoverable=True, error="skip").delete([uri(os.path.join(self.src, "d"))])
            self.assertEqual(tree(m), {b"theirs": b"t"})

        def test_a_bind_mount_reached_through_a_link_is_known(self):
            m = os.path.join(self.dst, "mnt")
            os.mkdir(m)
            put(os.path.join(m, "theirs"), b"t")
            os.symlink(self.dst, os.path.join(self.src, "via"))
            with self.mounted(m):
                self.ops(unrecoverable=True, error="skip").delete([uri(os.path.join(self.src, "via", "mnt"))])
            self.assertEqual(tree(m), {b"theirs": b"t"})

        def test_a_link_over_what_it_links_to_is_refused(self):
            put(os.path.join(self.dst, "precious"), b"keep me")
            os.symlink(os.path.join(self.dst, "precious"), os.path.join(self.src, "precious"))
            before = tree(self.dir)
            for op in ("copy", "move"):
                with self.assertRaises(ValueError):
                    getattr(self.ops(conflict=("replace", True)), op)(
                        [uri(os.path.join(self.src, "precious"))], uri(self.dst))
                self.assertEqual(tree(self.dir), before)
            self.assertEqual(trashed(), {})

        def test_errors_reading_are_asked_not_raised(self):
            put(os.path.join(self.src, "a"), b"a")
            real = lumen_files_ops._info

            def info(f, cancellable=None):
                if f.get_basename() in ("a", "b"):
                    raise gio_error(Gio.IOErrorEnum.PERMISSION_DENIED, "Permission denied")
                return real(f, cancellable)
            with mock.patch.object(lumen_files_ops, "_info", info):
                ops = self.ops(error="skip")
                self.assertEqual(ops.copy([uri(os.path.join(self.src, "a"))], uri(self.dst)), [None])
                self.assertEqual(ops.move([uri(os.path.join(self.src, "a"))], uri(self.dst)), [None])
                self.assertEqual(ops.rename(uri(os.path.join(self.src, "a")), "b"), None)
            self.assertEqual(len(self.answers.errors), 3)
            self.assertEqual(tree(self.src), {b"a": b"a"})
            self.assertEqual(tree(self.dst), {})

    class Duplicate(Case):
        """Pasting a copy into the folder it came from: a copy beside it, as Nautilus does."""

        def test_a_file_gets_a_free_name_beside_it(self):
            put(os.path.join(self.src, "a.txt"), b"a")
            ops = self.ops()
            got = ops.duplicate([uri(os.path.join(self.src, "a.txt"))])
            self.assertEqual(got, [uri(os.path.join(self.src, "a (2).txt"))])
            got = ops.duplicate([uri(os.path.join(self.src, "a.txt"))])
            self.assertEqual(got, [uri(os.path.join(self.src, "a (3).txt"))])
            self.assertEqual(tree(self.src), {b"a.txt": b"a", b"a (2).txt": b"a", b"a (3).txt": b"a"})
            self.assertEqual(self.answers.conflicts, [])
            self.no_temporaries()

        def test_a_folder_and_a_link(self):
            os.makedirs(os.path.join(self.src, "d", "e"))
            put(os.path.join(self.src, "d", "e", "f"), b"f")
            os.symlink("d", os.path.join(self.src, "l"))
            self.ops().duplicate([uri(os.path.join(self.src, "d")), uri(os.path.join(self.src, "l"))])
            t = tree(self.src)
            self.assertEqual(t[b"d (2)/e/f"], b"f")
            self.assertEqual(t[b"l (2)"], (b"l", b"d"))
            self.no_temporaries()

        def test_undo_and_redo(self):
            put(os.path.join(self.src, "a.txt"), b"a")
            self.ops().duplicate([uri(os.path.join(self.src, "a.txt"))])
            self.journal.undo(Answers())
            self.assertEqual(tree(self.src), {b"a.txt": b"a"})
            self.assertEqual(list(trashed().values()), [b"a"])
            self.journal.redo(Answers())
            self.assertEqual(tree(self.src), {b"a.txt": b"a", b"a (2).txt": b"a"})

        def test_gone_is_asked(self):
            self.assertEqual(self.ops(error="skip").duplicate([uri(os.path.join(self.src, "nothing"))]), [None])
            self.assertEqual(len(self.answers.errors), 1)
            self.assertEqual(tree(self.src), {})

    class Callbacks_(unittest.TestCase):
        def test_defaults_are_safe(self):
            c = Callbacks()
            self.assertEqual(c.ask_conflict("a", "b")[0], "cancel")
            self.assertEqual(c.ask_error("a", "m"), "cancel")
            self.assertFalse(c.confirm_unrecoverable(["a"]))
            c.progress(1, 2, "x")

        def test_functions(self):
            c = Callbacks(ask_conflict=lambda s, d: ("skip", True), confirm_unrecoverable=lambda u: True)
            self.assertEqual(c.ask_conflict("a", "b"), ("skip", True))
            self.assertTrue(c.confirm_unrecoverable(["a"]))


if __name__ == "__main__":
    unittest.main()
