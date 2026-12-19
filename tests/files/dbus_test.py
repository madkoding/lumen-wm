#!/usr/bin/python3
"""lumen-files as the default file manager (--set-default, --unset-default), what it takes from callers of
org.freedesktop.FileManager1, and the Spanish translation of every string it shows."""
import os, re, shutil, subprocess, tempfile, unittest
from urllib.parse import quote

from gi.repository import Gio, GLib

import lumen_files_dbus
from lumen_files_dbus import Default, MAX_FOLDERS, MAX_ITEMS, folders_to_show, items_to_show

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERVICE = "org.freedesktop.FileManager1.service"


def uri(path):
    return Gio.File.new_for_path(path).get_uri()


class Home(unittest.TestCase):
    """A HOME of its own: config, data and state directories in a temporary folder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.config = os.path.join(self.dir, "config")
        self.data = os.path.join(self.dir, "data")
        self.state = os.path.join(self.dir, "state")
        self.mimeapps = os.path.join(self.config, "mimeapps.list")
        self.service = os.path.join(self.data, "dbus-1", "services", SERVICE)

    def default(self):
        return Default(self.config, self.data, self.state)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def read(self, path):
        with open(path) as f:
            return f.read()


class SetDefault(Home):
    def test_writes_the_directory_type_and_the_service(self):
        self.default().set()
        self.assertIn("[Default Applications]\ninode/directory=lumen-files.desktop\n", self.read(self.mimeapps))
        service = self.read(self.service)
        self.assertIn("[D-BUS Service]\n", service)
        self.assertIn("Name=org.freedesktop.FileManager1\n", service)
        # the program where it is installed, whatever runs this
        self.assertIn("Exec=%s --service\n" % lumen_files_dbus.PROGRAM, service)
        self.assertTrue(os.path.isabs(lumen_files_dbus.PROGRAM))
        self.assertTrue(self.default().is_set())

    def test_unset_with_nothing_before_leaves_nothing(self):
        self.default().set()
        self.default().unset()
        self.assertFalse(os.path.exists(self.mimeapps))
        self.assertFalse(os.path.exists(self.service))
        self.assertFalse(self.default().is_set())

    def test_unset_restores_the_file_as_it_was(self):
        before = ("# mine\n[Added Associations]\ntext/plain=gedit.desktop;\n\n"
                  "[Default Applications]\ntext/html=firefox.desktop\ninode/directory=thunar.desktop\n"
                  "image/png=eog.desktop\n")
        self.write(self.mimeapps, before)
        self.default().set()
        text = self.read(self.mimeapps)
        self.assertIn("inode/directory=lumen-files.desktop\n", text)
        self.assertNotIn("thunar", text)
        for line in ("# mine", "text/plain=gedit.desktop;", "text/html=firefox.desktop", "image/png=eog.desktop"):
            self.assertIn(line + "\n", text)
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), before)

    def test_a_file_without_the_section_gets_it(self):
        before = "[Added Associations]\ntext/plain=gedit.desktop;\n"
        self.write(self.mimeapps, before)
        self.default().set()
        self.assertTrue(self.read(self.mimeapps).startswith(
            before + "\n[Default Applications]\ninode/directory=lumen-files.desktop\n"))
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), before)

    def test_twice_keeps_the_first_before(self):
        before = "[Default Applications]\ninode/directory=thunar.desktop\n"
        self.write(self.mimeapps, before)
        self.write(self.service, "[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/opt/mine\n")
        self.default().set()
        self.default().set()
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), before)
        self.assertEqual(self.read(self.service),
                         "[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/opt/mine\n")
        self.assertFalse(self.default().is_set())

    def test_changes_made_since_stay(self):
        self.write(self.mimeapps, "[Default Applications]\ninode/directory=thunar.desktop\n")
        self.default().set()
        # another program adds an association meanwhile
        with open(self.mimeapps, "a") as f:
            f.write("video/mp4=mpv.desktop\n")
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps),
                         "[Default Applications]\ninode/directory=thunar.desktop\nvideo/mp4=mpv.desktop\n")

    def test_another_choice_made_since_is_left(self):
        self.default().set()
        self.write(self.mimeapps, "[Default Applications]\ninode/directory=nautilus.desktop\n")
        self.write(self.service, "[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/usr/bin/nautilus\n")
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), "[Default Applications]\ninode/directory=nautilus.desktop\n")
        self.assertIn("nautilus", self.read(self.service))

    def test_it_is_the_default_for_archives_too_and_gives_them_back(self):
        from lumen_files_archive import ARCHIVE_TYPES
        before = ("[Default Applications]\ninode/directory=thunar.desktop\napplication/zip=engrampa.desktop\n"
                  "application/x-7z-compressed=engrampa.desktop\n")
        self.write(self.mimeapps, before)
        self.default().set()
        text = self.read(self.mimeapps)
        for mime in sorted(ARCHIVE_TYPES):
            self.assertIn("%s=lumen-files.desktop\n" % mime, text)
        self.assertNotIn("engrampa", text)
        # another program adds something meanwhile: each type is given back on its own
        with open(self.mimeapps, "a") as f:
            f.write("video/mp4=mpv.desktop\n")
        self.default().unset()
        text = self.read(self.mimeapps)
        self.assertIn("application/zip=engrampa.desktop\n", text)
        self.assertIn("application/x-7z-compressed=engrampa.desktop\n", text)
        self.assertIn("inode/directory=thunar.desktop\n", text)
        self.assertIn("video/mp4=mpv.desktop\n", text)
        self.assertNotIn("lumen-files", text)

    def test_untouched_since_comes_back_to_the_byte(self):
        before = "[Default Applications]\ninode/directory=thunar.desktop\napplication/zip=engrampa.desktop\n"
        self.write(self.mimeapps, before)
        self.default().set()
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), before)

    def test_a_record_of_before_archives_gives_back_the_folders_only(self):
        # what an older lumen-files kept: the folders' default alone
        import base64, json
        before = "[Default Applications]\ninode/directory=thunar.desktop\n"
        now = ("[Default Applications]\ninode/directory=lumen-files.desktop\n"
               "application/zip=lumen-files.desktop\n")
        self.write(self.mimeapps, now)
        self.write(os.path.join(self.state, "lumen-files", "default.json"), json.dumps(
            {"mimeapps": base64.b64encode(before.encode()).decode(), "default": "thunar.desktop", "service": None}))
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps),
                         "[Default Applications]\ninode/directory=thunar.desktop\n"
                         "application/zip=lumen-files.desktop\n")

    def test_the_desktop_file_names_every_archive_type(self):
        from lumen_files_archive import ARCHIVE_TYPES
        with open(os.path.join(ROOT, "data", "lumen-files.desktop")) as f:
            line = next(l for l in f if l.startswith("MimeType="))
        listed = set(line.strip()[len("MimeType="):].split(";")) - {""}
        self.assertEqual(listed, {"inode/directory"} | set(ARCHIVE_TYPES))

    def test_unset_without_set_changes_nothing(self):
        before = "[Default Applications]\ninode/directory=thunar.desktop\n"
        self.write(self.mimeapps, before)
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), before)
        self.assertFalse(os.path.exists(self.service))

    def test_a_linked_mimeapps_stays_a_link(self):
        real = os.path.join(self.dir, "dotfiles", "mimeapps.list")
        self.write(real, "[Default Applications]\n")
        os.makedirs(self.config)
        os.symlink(real, self.mimeapps)
        self.default().set()
        self.assertTrue(os.path.islink(self.mimeapps))
        self.assertIn("inode/directory=lumen-files.desktop", self.read(real))
        self.default().unset()
        self.assertEqual(self.read(real), "[Default Applications]\n")

    def test_other_sections_with_the_same_key_are_not_touched(self):
        before = "[Added Associations]\ninode/directory=thunar.desktop;\n"
        self.write(self.mimeapps, before)
        self.default().set()
        self.assertIn("[Added Associations]\ninode/directory=thunar.desktop;\n", self.read(self.mimeapps))
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), before)


class Review(Home):
    """What the review of Task 10 found."""

    def test_another_choice_between_two_sets_is_what_comes_back(self):
        self.write(self.mimeapps, "[Default Applications]\ninode/directory=thunar.desktop\n")
        self.default().set()
        # the user picks another file manager, with its own service, then lumen-files again
        self.write(self.mimeapps, "[Default Applications]\ninode/directory=nautilus.desktop\n")
        mine = "[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/usr/bin/nautilus --gapplication-service\n"
        self.write(self.service, mine)
        self.default().set()
        self.default().unset()
        self.assertEqual(self.read(self.mimeapps), "[Default Applications]\ninode/directory=nautilus.desktop\n")
        self.assertEqual(self.read(self.service), mine)

    def test_its_service_is_known_wherever_it_was_installed(self):
        self.default().set()
        old = "[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/somewhere/else/bin/lumen-files --service\n"
        self.write(self.service, old)
        self.default().set()
        self.default().unset()
        self.assertFalse(os.path.exists(self.service))
        self.assertFalse(os.path.exists(self.mimeapps))

    def test_a_dangling_link_stays(self):
        real = os.path.join(self.dir, "dotfiles", "mimeapps.list")
        os.makedirs(self.config)
        os.symlink(real, self.mimeapps)
        self.default().set()
        self.assertIn("inode/directory=lumen-files.desktop", self.read(real))
        self.default().unset()
        self.assertTrue(os.path.islink(self.mimeapps))
        self.assertEqual(os.readlink(self.mimeapps), real)
        self.assertFalse(os.path.exists(real))

    def test_a_failed_set_changes_nothing(self):
        before = "[Default Applications]\ninode/directory=thunar.desktop\n"
        service = "[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/opt/mine\n"
        self.write(self.mimeapps, before)
        self.write(self.service, service)
        real = lumen_files_dbus._write

        def failing(path, data):
            if path == self.mimeapps:
                raise PermissionError(13, "Permission denied", path)
            real(path, data)
        lumen_files_dbus._write = failing
        try:
            with self.assertRaises(OSError):
                self.default().set()
        finally:
            lumen_files_dbus._write = real
        self.assertEqual(self.read(self.mimeapps), before)
        self.assertEqual(self.read(self.service), service)
        self.assertFalse(os.path.exists(os.path.join(self.state, "lumen-files", "default.json")))
        self.assertFalse(self.default().is_set())

    def test_a_damaged_record_is_a_clean_error(self):
        self.default().set()
        saved = os.path.join(self.state, "lumen-files", "default.json")
        for damage in ("{not json", "[1, 2]", '{"mimeapps": 3}', '{"mimeapps": "@@@", "default": null, "service": null}',
                       "\xff"):
            with open(saved, "w", encoding="latin-1") as f:
                f.write(damage)
            with self.assertRaises(ValueError):
                self.default().unset()
            with self.assertRaises(ValueError):
                self.default().set()

    def test_is_set_is_false_when_unreadable(self):
        os.makedirs(self.mimeapps)      # a folder where the file should be
        self.assertFalse(self.default().is_set())

    def test_a_desktops_own_list_that_wins_is_named(self):
        from lumen_files_dbus import overriding
        self.write(os.path.join(self.config, "xfce-mimeapps.list"),
                   "[Default Applications]\ninode/directory=thunar.desktop\n")
        self.write(os.path.join(self.config, "lumen-mimeapps.list"), "[Default Applications]\ntext/plain=x\n")
        self.assertEqual(overriding(self.config, "XFCE:Lumen"), [os.path.join(self.config, "xfce-mimeapps.list")])
        self.assertEqual(overriding(self.config, "Lumen"), [])
        self.assertEqual(overriding(self.config, ""), [])
        self.assertEqual(overriding(self.config, "../x"), [])


class Refuse(unittest.TestCase):
    """--set-default and --unset-default are for the user who runs them, not root through sudo."""

    def test_sudo_and_other_homes(self):
        from lumen_files_dbus import refusal
        with tempfile.TemporaryDirectory() as home:
            me = os.stat(home).st_uid
            self.assertIsNone(refusal({"HOME": home}, me))
            self.assertIsNotNone(refusal({"HOME": home, "SUDO_USER": "madkoding"}, 0))
            self.assertIsNotNone(refusal({"HOME": home}, me + 1))
            self.assertIsNotNone(refusal({"HOME": os.path.join(home, "missing")}, me))

    def test_xdg_folders_of_another_user(self):
        from lumen_files_dbus import refusal
        with tempfile.TemporaryDirectory() as home:
            me = os.stat(home).st_uid
            for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
                if me != 0:     # / is root's, another user's for anyone else
                    self.assertIsNotNone(refusal({"HOME": home, key: "/"}, me), key)
                    self.assertIsNotNone(refusal({"HOME": home, key: "/nonexistent/x"}, me), key)
                # one that does not exist yet is judged by the folder it would be made in
                self.assertIsNone(refusal({"HOME": home, key: os.path.join(home, "not", "yet")}, me), key)
                self.assertIsNone(refusal({"HOME": home, key: "relative"}, me), key)

    def test_the_command_refuses_with_a_message(self):
        from lumen_files_dbus import command
        import contextlib, io
        with tempfile.TemporaryDirectory() as home:
            err = io.StringIO()
            env = dict(os.environ)
            try:
                os.environ.update(HOME=home, XDG_CONFIG_HOME=home + "/c", XDG_DATA_HOME=home + "/d",
                                  XDG_STATE_HOME=home + "/s")
                os.environ["SUDO_USER"] = "someone"
                with contextlib.redirect_stderr(err):
                    r = command("--set-default", euid=0)
            finally:
                os.environ.clear()
                os.environ.update(env)
            self.assertEqual(r, 1)
            self.assertIn("lumen-files", err.getvalue())
            self.assertEqual(os.listdir(home), [])


class OtherOwner(unittest.TestCase):
    """--set-default says when another program, such as Thunar's daemon, holds FileManager1 already: it keeps it
    until it quits."""

    def test_the_program_that_holds_the_name_is_named(self):
        from lumen_files_dbus import NAME, other_owner
        env = dict(os.environ)
        bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)      # a bus of its own, ended here
        bus.up()
        try:
            flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
            mine = Gio.DBusConnection.new_for_address_sync(bus.get_bus_address(), flags, None, None)
            other = Gio.DBusConnection.new_for_address_sync(bus.get_bus_address(), flags, None, None)
            self.assertIsNone(other_owner(mine))
            other.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "RequestName", GLib.Variant("(su)", (NAME, 4)), None, Gio.DBusCallFlags.NONE, 2000, None)
            with open("/proc/self/comm") as f:
                comm = f.read().strip()
            self.assertEqual(other_owner(mine), comm)
            mine.close_sync(None)
            other.close_sync(None)
        finally:
            bus.down()
            os.environ.clear()
            os.environ.update(env)

    def test_set_default_tells_what_to_do(self):
        import contextlib, io
        from unittest import mock
        with tempfile.TemporaryDirectory() as home:
            out, err, env = io.StringIO(), io.StringIO(), dict(os.environ)
            try:
                os.environ.update(HOME=home, XDG_CONFIG_HOME=home + "/c", XDG_DATA_HOME=home + "/d",
                                  XDG_STATE_HOME=home + "/s")
                os.environ.pop("SUDO_USER", None)
                with mock.patch.object(lumen_files_dbus, "other_owner", lambda bus: "Thunar"), \
                        mock.patch.object(lumen_files_dbus, "_session", lambda: object()), \
                        mock.patch.object(lumen_files_dbus, "_reload", lambda: None), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    r = lumen_files_dbus.command("--set-default", euid=os.geteuid())
            finally:
                os.environ.clear()
                os.environ.update(env)
            self.assertEqual(r, 0)
            self.assertIn("Thunar", err.getvalue())
            self.assertIn("thunar -q", err.getvalue())


class Untrusted(unittest.TestCase):
    """What callers of FileManager1 send is checked: local files that exist, and not too many."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        for d in ("a", "b", "a/sub"):
            os.makedirs(os.path.join(self.dir, d))
        for f in ("a/1.txt", "a/2.txt", "b/3.txt"):
            open(os.path.join(self.dir, f), "w").close()

    def p(self, rel):
        return os.path.join(self.dir, rel)

    def test_items_by_folder_in_order(self):
        got = items_to_show([uri(self.p("a/1.txt")), uri(self.p("b/3.txt")), uri(self.p("a/2.txt"))])
        self.assertEqual(got, [(uri(self.p("a")), [uri(self.p("a/1.txt")), uri(self.p("a/2.txt"))]),
                               (uri(self.p("b")), [uri(self.p("b/3.txt"))])])

    def test_a_folder_as_item_is_selected_in_its_parent(self):
        self.assertEqual(items_to_show([uri(self.p("a/sub"))]), [(uri(self.p("a")), [uri(self.p("a/sub"))])])

    def test_what_is_not_a_local_file_that_exists_is_left_out(self):
        bad = ["http://example.com/x", "sftp://host/a", "smb://h/s", "trash:///x", "", "/etc/passwd",
               "file://otherhost/etc/passwd", "file:///nonexistent/x", uri(self.p("a/missing.txt")),
               "javascript:alert(1)", "file:///" + "x" * 5000, "file:///a\x00b", "-rf"]
        self.assertEqual(items_to_show(bad + [uri(self.p("a/1.txt"))]),
                         [(uri(self.p("a")), [uri(self.p("a/1.txt"))])])
        self.assertEqual(items_to_show(bad), [])
        self.assertEqual(folders_to_show(bad), [])

    def test_unescaped_and_odd_uris_are_normalised(self):
        odd = "file://" + quote(self.p("a")) + "/./sub/../1.txt"
        self.assertEqual(items_to_show([odd]), [(uri(self.p("a")), [uri(self.p("a/1.txt"))])])
        raw = os.fsencode(self.p("a")) + b"/caf\xe9.txt"
        open(raw, "w").close()
        self.assertEqual(items_to_show([uri(raw)]), [(uri(self.p("a")), [uri(raw)])])

    def test_folders_in_order_without_repeats(self):
        self.assertEqual(folders_to_show([uri(self.p("b")), uri(self.p("a")), uri(self.p("b")) + "/"]),
                         [uri(self.p("b")), uri(self.p("a"))])

    def test_a_file_given_as_folder_is_shown_selected_in_its_own(self):
        self.assertEqual(folders_to_show([uri(self.p("a/1.txt"))]), [uri(self.p("a/1.txt"))])

    def test_many_are_cut(self):
        many = os.path.join(self.dir, "many")
        os.makedirs(many)
        uris = []
        for i in range(MAX_ITEMS + 50):
            open(os.path.join(many, "%d" % i), "w").close()
            uris.append(uri(os.path.join(many, "%d" % i)))
        got = items_to_show(uris * 3)
        self.assertEqual(len(got), 1)
        self.assertEqual(len(got[0][1]), MAX_ITEMS)
        folders = []
        for i in range(MAX_FOLDERS + 5):
            os.makedirs(os.path.join(self.dir, "f%d" % i, "x"))
            folders.append(uri(os.path.join(self.dir, "f%d" % i, "x")))
        self.assertEqual(len(folders_to_show(folders)), MAX_FOLDERS)
        self.assertEqual(len(items_to_show(folders)), MAX_FOLDERS)

    def test_only_so_many_are_looked_at(self):
        from lumen_files_dbus import MAX_INPUT
        self.assertEqual(MAX_INPUT, 50000)
        uris = ["file:///nonexistent/%d" % i for i in range(MAX_INPUT)] + [uri(self.p("a/1.txt"))]
        self.assertEqual(items_to_show(uris), [])
        self.assertEqual(folders_to_show(uris), [])

    def test_startup_ids(self):
        from lumen_files_dbus import startup_id
        self.assertEqual(startup_id("lumen_TIME1234"), "lumen_TIME1234")
        for bad in ("", "a\nb", "x" * 300, "é"):
            self.assertIsNone(startup_id(bad))


class Spanish(unittest.TestCase):
    """po/es.po passes msgfmt --check and translates every string of lumen-files."""

    def test_check(self):
        r = subprocess.run(["msgfmt", "--check", "-o", os.devnull, os.path.join(ROOT, "po", "es.po")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_every_lumen_files_string(self):
        desktop = os.path.join(ROOT, "desktop")
        sources = sorted(os.path.join(desktop, n) for n in os.listdir(desktop)
                         if n == "lumen-files.py.in" or (n.startswith("lumen_files_") and n.endswith(".py.in")))
        self.assertIn(os.path.join(desktop, "lumen_files_dbus.py.in"), sources)
        with open(os.path.join(ROOT, "po", "POTFILES.in")) as f:
            listed = set(f.read().split())
        for s in sources:
            with open(s) as f:
                if re.search(r"\b_\(|N_\(|C_\(", f.read()):
                    self.assertIn(os.path.relpath(s, ROOT), listed)
        with tempfile.TemporaryDirectory() as d:
            pot, po = os.path.join(d, "files.pot"), os.path.join(d, "es.po")
            subprocess.run(["xgettext", "-L", "Python", "--from-code=UTF-8", "-o", pot, "--keyword=_",
                            "--keyword=N_:1,1t", "--keyword=N_:1,2,3t", "--keyword=C_:1c,2"] + sources, check=True)
            subprocess.run(["msgmerge", "-q", "--no-fuzzy-matching", "-o", po,
                            os.path.join(ROOT, "po", "es.po"), pot], check=True)
            missing = subprocess.run(["msgattrib", "--untranslated", "--no-obsolete", po],
                                     capture_output=True, text=True, check=True).stdout
            fuzzy = subprocess.run(["msgattrib", "--only-fuzzy", "--no-obsolete", po],
                                   capture_output=True, text=True, check=True).stdout
        self.assertNotIn("msgid", missing, missing)
        self.assertNotIn("msgid", fuzzy, fuzzy)


if __name__ == "__main__":
    unittest.main()
