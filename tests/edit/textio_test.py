import os, stat, tempfile, unittest

import lumen_textio as tio


class TextIO(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)

    def path(self, data, name="f.txt"):
        p = os.path.join(self.d.name, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_utf8_comes_back_as_it_was(self):
        p = self.path("¿Qué tal? ñandú 日本語\n".encode())
        text, enc, nl, bom = tio.read_text(p)
        self.assertEqual((text, enc, nl, bom), ("¿Qué tal? ñandú 日本語\n", "utf-8", "\n", False))
        tio.write_text(p, text, enc, nl, bom)
        self.assertEqual(open(p, "rb").read(), "¿Qué tal? ñandú 日本語\n".encode())

    def test_windows_line_ends_and_the_mark_are_kept(self):
        p = self.path(b"\xef\xbb\xbfa\r\nb\r\n")
        text, enc, nl, bom = tio.read_text(p)
        self.assertEqual((text, nl, bom), ("a\nb\n", "\r\n", True))
        text += "c\n"
        tio.write_text(p, text, enc, nl, bom)
        self.assertEqual(open(p, "rb").read(), b"\xef\xbb\xbfa\r\nb\r\nc\r\n")

    def test_what_is_not_utf8_is_read_and_kept_as_latin1(self):
        p = self.path("caf\xe9\n".encode("latin-1"))
        text, enc, nl, bom = tio.read_text(p)
        self.assertEqual((text, enc), ("café\n", "latin-1"))
        tio.write_text(p, text, enc, nl, bom)
        self.assertEqual(open(p, "rb").read(), "caf\xe9\n".encode("latin-1"))

    def test_what_latin1_cannot_hold_is_saved_as_utf8(self):
        p = self.path(b"x\n")
        self.assertEqual(tio.write_text(p, "日本\n", "latin-1"), "utf-8")
        self.assertEqual(open(p, "rb").read(), "日本\n".encode())

    def test_the_mode_and_a_link_are_kept(self):
        p = self.path(b"#!/bin/sh\n", "run.sh")
        os.chmod(p, 0o755)
        link = os.path.join(self.d.name, "link")
        os.symlink(p, link)
        tio.write_text(link, "echo\n")
        self.assertTrue(os.path.islink(link))
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o755)
        self.assertEqual(open(p).read(), "echo\n")
        self.assertEqual(os.listdir(self.d.name).count("run.sh.lumen-edit.new"), 0)


if __name__ == "__main__":
    unittest.main()
