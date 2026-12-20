#!/usr/bin/python3
"""The model of lumen-files: sorting, grouping and the preferences of each folder."""
import json, locale, os, tempfile, unittest
from datetime import datetime
from unittest import mock

from lumen_files_model import Entry, Prefs, View, group_entries, sort_entries, folder_icon

NOW = datetime(2026, 12, 16, 12)    # a Wednesday


def e(name, **kw):
    f = dict(uri="file:///x/" + name, name=name, is_dir=False, size=0, mtime=0, created=None,
             content_type="application/octet-stream", hidden=False, is_link=False)
    f.update(kw)
    return Entry(**f)


def at(month, day, hour=10):
    return int(datetime(2026, month, day, hour).timestamp())


def names(entries):
    return [x.name for x in entries]


def ids(groups):
    return [g.id for g in groups]


class Sort(unittest.TestCase):
    def test_folders_first_and_natural(self):
        files = [e("file10"), e("file2"), e("Zdir", is_dir=True)]
        self.assertEqual(names(sort_entries(files, "name")), ["Zdir", "file2", "file10"])
        self.assertEqual(names(sort_entries(files, "name", True)), ["Zdir", "file10", "file2"])

    def test_accents_and_the_locale(self):
        self.addCleanup(locale.setlocale, locale.LC_COLLATE, locale.setlocale(locale.LC_COLLATE))
        for name in ("es_CL.utf8", "es_ES.utf8", "es_MX.utf8", "es_AR.utf8", "es_US.utf8"):
            try:
                locale.setlocale(locale.LC_COLLATE, name)
                break
            except locale.Error:
                pass
        else:
            self.skipTest("no Spanish locale")
        want = ["Árbol", "arco", "boda", "Éxito", "nube", "ñandú", "oso", "zorro"]
        files = [e(n) for n in sorted(want)] + [e("zz\udcff\n-x")]
        self.assertEqual(names(sort_entries(files, "name")), want + ["zz\udcff\n-x"])
        self.assertEqual(names(sort_entries([e("ñ10"), e("ñ2")], "name")), ["ñ2", "ñ10"])

    def test_created_missing_sorts_last(self):
        files = [e("none"), e("new", created=20), e("old", created=10)]
        self.assertEqual(names(sort_entries(files, "created")), ["old", "new", "none"])
        self.assertEqual(names(sort_entries(files, "created", True)), ["new", "old", "none"])

    def test_by_mtime_size_and_type_with_ties_by_name(self):
        files = [e("b", mtime=1, size=5, content_type="text/plain"),
                 e("c", mtime=2, size=1, content_type="audio/ogg"),
                 e("a", mtime=1, size=5, content_type="text/plain")]
        self.assertEqual(names(sort_entries(files, "mtime")), ["a", "b", "c"])
        self.assertEqual(names(sort_entries(files, "mtime", True)), ["c", "a", "b"])
        self.assertEqual(names(sort_entries(files, "size")), ["c", "a", "b"])
        self.assertEqual(names(sort_entries(files, "type")), ["c", "a", "b"])

    def test_folders_by_size_go_by_name(self):
        files = [e("b", is_dir=True, size=1), e("a", is_dir=True, size=4096)]
        self.assertEqual(names(sort_entries(files, "size")), ["a", "b"])


class Group(unittest.TestCase):
    def test_no_grouping(self):
        files = [e("b"), e("a")]
        self.assertEqual([(g.id, names(g.entries)) for g in group_entries(files, None, NOW)], [("all", ["b", "a"])])
        self.assertEqual(group_entries([], None, NOW), [])

    def test_date_groups(self):
        files = [e(str(i), mtime=m) for i, m in enumerate([at(11, 30), at(12, 2), at(12, 14), at(12, 15), at(12, 16)])]
        groups = group_entries(files, "date", NOW)
        self.assertEqual(ids(groups), ["today", "yesterday", "week", "month", "earlier"])
        self.assertEqual([names(g.entries) for g in groups], [["4"], ["3"], ["2"], ["1"], ["0"]])
        self.assertEqual(ids(group_entries(files[:1], "date", NOW)), ["earlier"])

    def test_date_groups_at_the_edges(self):
        self.assertEqual(ids(group_entries([e("a", mtime=at(12, 16, 0))], "date", NOW)), ["today"])
        self.assertEqual(ids(group_entries([e("a", mtime=at(12, 15, 0))], "date", NOW)), ["yesterday"])
        self.assertEqual(ids(group_entries([e("a", mtime=2 ** 62)], "date", NOW)), ["today"])
        # on a Tuesday the 1st, Monday is yesterday and Sunday the month before
        tuesday = datetime(2026, 12, 1, 12)
        self.assertEqual(ids(group_entries([e("a", mtime=at(11, 30))], "date", tuesday)), ["yesterday"])
        self.assertEqual(ids(group_entries([e("a", mtime=at(11, 29))], "date", tuesday)), ["earlier"])

    def test_size_groups(self):
        sizes = [10 ** 9, 10 ** 8, 10 ** 6, 10 ** 6 - 1]
        files = [e(str(s), size=s) for s in sizes] + [e("d", is_dir=True, size=10 ** 10)]
        groups = group_entries(files, "size", NOW)
        self.assertEqual(ids(groups), ["folders", "small", "medium", "large", "huge"])
        self.assertEqual([names(g.entries) for g in groups],
                         [["d"], ["999999"], ["1000000"], ["100000000"], ["1000000000"]])

    def test_type_groups(self):
        types = ["application/octet-stream", "application/zip", "application/pdf", "audio/ogg", "video/mp4",
                 "image/png"]
        files = [e(t, content_type=t) for t in types] + [e("d", is_dir=True, content_type="inode/directory")]
        self.assertEqual(ids(group_entries(files, "type", NOW)),
                         ["folders", "images", "videos", "audio", "documents", "archives", "other"])
        self.assertEqual(ids(group_entries([e("a.deb", content_type="application/vnd.debian.binary-package")],
                                           "type", NOW)), ["packages"])

    def test_documents_and_archives(self):
        def kind(t):
            return group_entries([e("a", content_type=t)], "type", NOW)[0].id
        for t in ("text/plain", "application/vnd.oasis.opendocument.text", "application/epub+zip",
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/msword"):
            self.assertEqual(kind(t), "documents", t)
        for t in ("application/x-compressed-tar", "application/x-7z-compressed", "application/vnd.rar",
                  "application/vnd.ms-cab-compressed"):
            self.assertEqual(kind(t), "archives", t)

    def test_packages_are_not_archives(self):
        def kind(name, t):
            return group_entries([e(name, content_type=t)], "type", NOW)[0].id
        for name, t in (("a.deb", "application/vnd.debian.binary-package"), ("a.rpm", "application/x-rpm"),
                        ("A.AppImage", "application/vnd.appimage"), ("b.snap", "application/vnd.snap"),
                        ("c.flatpakref", "application/vnd.flatpak.ref"), ("odd.DEB", "application/octet-stream")):
            self.assertEqual(kind(name, t), "packages", name)
        self.assertEqual(kind("a.zip", "application/zip"), "archives")

    def test_group_keeps_sort_order(self):
        files = sort_entries([e("x10"), e("x2"), e("x1")], "name", True)
        self.assertEqual(names(group_entries(files, "type", NOW)[0].entries), ["x10", "x2", "x1"])

    def test_every_group_has_a_title(self):
        for by in ("type", "date", "size"):
            self.assertTrue(group_entries([e("a")], by, NOW)[0].title)

    def test_non_utf8_name(self):
        files = [e("a\udcff\n-x"), e("a"), e("-a²")]
        for key in ("name", "mtime", "created", "size", "type"):
            for by in (None, "type", "date", "size"):
                got = group_entries(sort_entries(files, key), by, NOW)
                self.assertEqual(sum(len(g.entries) for g in got), 3)


class Preferences(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.path = os.path.join(d.name, "state", "lumen-files.json")

    def test_prefs_roundtrip(self):
        view = View("list", "size", True, "date", ["today"], 3)
        Prefs(self.path).set("file:///a", view)
        Prefs(self.path).set("file:///b\udcff", View(zoom=2))
        self.assertEqual(Prefs(self.path).get("file:///a"), view)
        self.assertEqual(Prefs(self.path).get("file:///b\udcff"), View(zoom=2))
        self.assertEqual(Prefs(self.path).get("file:///c"), View())
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["lumen-files.json"])

    def test_views_are_not_shared(self):
        prefs = Prefs(self.path)
        view = View()
        prefs.set("file:///a", view)
        view.collapsed.append("today")
        prefs.get("file:///a").collapsed.append("week")
        prefs.get("file:///b").collapsed.append("month")
        self.assertEqual(prefs.get("file:///a"), View())
        self.assertEqual(prefs.get("file:///b"), View())

    def write(self, text):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "wb") as f:
            f.write(text)

    def test_prefs_corrupt_file_gives_defaults(self):
        for text in (b"", b"{", b"\xff\xfe", b"[1]", b"null", b"[" * 100000, b'{"file:///a": 7}'):
            self.write(text)
            self.assertEqual(Prefs(self.path).get("file:///a"), View(), text[:20])
        Prefs(self.path).set("file:///a", View("list"))
        self.assertEqual(Prefs(self.path).get("file:///a").mode, "list")
        p = Prefs(self.path)
        p.set("file:///m", View(mode="masonry"))
        self.assertEqual(Prefs(self.path).get("file:///m").mode, "masonry")

    def test_prefs_bad_values_give_defaults(self):
        self.write(json.dumps({"file:///a": {"mode": "x", "sort": [], "descending": "no", "group": {},
                                             "collapsed": [1], "zoom": True, "extra": 1}}).encode())
        self.assertEqual(Prefs(self.path).get("file:///a"), View())
        self.write(b'{"file:///a": {"sort": "mtime", "zoom": "big"}}')
        self.assertEqual(Prefs(self.path).get("file:///a"), View(sort="mtime"))

    def test_default_path_is_in_the_state_directory(self):
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": self.dir}):
            Prefs().set("file:///a", View(zoom=2))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "lumen-files.json")))
        with mock.patch.dict(os.environ, {"HOME": self.dir, "XDG_STATE_HOME": ""}):
            self.assertEqual(Prefs().path, self.dir + "/.local/state/lumen-files.json")



class FolderIcon(unittest.TestCase):
    SPECIAL = [("/h/Descargas", "folder-download"), ("/h/Documentos", "folder-documents"),
               ("/h", "folder-templates"), (None, "folder-music")]

    def test_a_folder_of_the_users_has_its_own_icon(self):
        self.assertEqual(folder_icon("/h/Descargas", "/h", self.SPECIAL), "folder-download")
        self.assertEqual(folder_icon("/h", "/h", self.SPECIAL), "user-home")

    def test_any_other_folder_is_a_folder(self):
        for path in ("/h/models", "/h/Descargas/x", None):
            self.assertEqual(folder_icon(path, "/h", self.SPECIAL), "folder")

    def test_a_folder_is_known_by_its_name(self):
        for path, icon in (("/h/src", "folder-code"), ("/h/SRC", "folder-code"),
                           ("/h/STL", "folder-3d"), ("/h/Unity", "folder-unity"),
                           ("/h/Proyectos", "folder-projects"), ("/h/work", "folder-projects"),
                           ("/h/x/Música", "folder-music"), ("/h/x/Vídeos", "folder-videos")):
            self.assertEqual(folder_icon(path, "/h", self.SPECIAL), icon)

    def test_a_folder_of_the_users_wins_over_its_name(self):
        special = [("/h/Docs", "folder-templates")]
        self.assertEqual(folder_icon("/h/Docs", "/h", special), "folder-templates")

if __name__ == "__main__":
    unittest.main()
