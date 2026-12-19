#!/usr/bin/python3
"""lumen-files' thumbnails in the shared cache, and the command that plays a video in the preview."""
import hashlib, os, tempfile, unittest

import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

import lumen_files_thumbs
from lumen_files_thumbs import cached_path
from lumen_files_preview import mpv_argv, mpv_command


def _thumb(path, mtime, uri=None):
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 4, 4)
    pixbuf.fill(0xff0000ff)
    keys, values = [], []
    if mtime is not None:
        keys.append("tEXt::Thumb::MTime"); values.append(str(mtime))
    if uri is not None:
        keys.append("tEXt::Thumb::URI"); values.append(uri)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pixbuf.savev(path, "png", keys, values)


class CachedPath(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.old = os.environ.get("XDG_CACHE_HOME")
        os.environ["XDG_CACHE_HOME"] = self.dir.name
        self.uri = "file:///home/u/photo%20one.png"
        self.path = os.path.join(self.dir.name, "thumbnails", "large",
                                 hashlib.md5(self.uri.encode()).hexdigest() + ".png")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("XDG_CACHE_HOME", None)      # a test may have taken it away already
        else:
            os.environ["XDG_CACHE_HOME"] = self.old
        self.dir.cleanup()

    def test_large_thumbnail_named_after_the_uri(self):
        _thumb(self.path, 1700000000, self.uri)
        self.assertEqual(cached_path(self.uri, 1700000000), self.path)

    def test_rejected_when_the_file_changed(self):
        _thumb(self.path, 1700000000, self.uri)
        self.assertIsNone(cached_path(self.uri, 1700000001))

    def test_rejected_without_a_time(self):
        _thumb(self.path, None, self.uri)
        self.assertIsNone(cached_path(self.uri, 1700000000))

    def test_rejected_for_another_uri(self):
        _thumb(self.path, 1700000000, "file:///elsewhere.png")
        self.assertIsNone(cached_path(self.uri, 1700000000))

    def test_fractional_time_as_tumbler_writes_it(self):
        _thumb(self.path, "1700000000.892170", self.uri)
        self.assertEqual(cached_path(self.uri, 1700000000), self.path)

    def test_none_when_missing_or_broken(self):
        self.assertIsNone(cached_path(self.uri, 1700000000))
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "wb") as f:
            f.write(b"not a png")
        self.assertIsNone(cached_path(self.uri, 1700000000))

    def test_the_cache_folder_follows_xdg(self):
        os.environ.pop("XDG_CACHE_HOME")
        self.assertTrue(lumen_files_thumbs.cache_dir().endswith("/.cache/thumbnails/large"))


class MpvCommand(unittest.TestCase):
    def test_the_path_comes_after_double_dash(self):
        argv = mpv_command("-rf.mp4", 1234, 3)
        self.assertEqual(argv[-2:], ["--", "-rf.mp4"])
        self.assertEqual(argv.count("--"), 1)

    def test_embedded_kept_open_and_controlled_over_a_descriptor(self):
        argv = mpv_command("/v/a.mp4", 0x1e00007, 3)
        self.assertEqual(argv[0], "mpv")
        for flag in ("--wid=31457287", "--keep-open=yes", "--input-ipc-client=fd://3", "--no-config"):
            self.assertIn(flag, argv)
        self.assertFalse([a for a in argv if a.startswith("--input-ipc-server")])

    def test_nothing_but_the_file_is_opened(self):
        # a "video" that is a playlist or an EDL must not make mpv fetch what it names
        argv = mpv_command("/v/evil.mp4", 1, 3)
        for flag in ("--access-references=no", "--ytdl=no", "--load-scripts=no"):
            self.assertIn(flag, argv[:argv.index("--")])

    def test_a_name_that_is_not_utf8_reaches_mpv_as_its_bytes(self):
        argv = mpv_argv(os.fsdecode(b"/v/latin\xe9.mp4"), 1)
        self.assertEqual(argv[-2:], [b"--", b"/v/latin\xe9.mp4"])
        self.assertIn(b"--input-ipc-client=fd://3", argv)


if __name__ == "__main__":
    unittest.main()
