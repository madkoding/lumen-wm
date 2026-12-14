#!/usr/bin/python3
"""The HTML that senders put in a notification, made fit for a card."""
import os, sys, tempfile, unittest
from urllib.parse import quote

sys.path.insert(0, sys.argv.pop(1))
import gi
gi.require_version("Pango", "1.0")
from gi.repository import Pango
from lumen_markup import clean


def shown(text):
    """What a card would read: the markup parsed by Pango."""
    markup, images = clean(text)
    return Pango.parse_markup(markup, -1, "\0")[2], images


class Clean(unittest.TestCase):
    def test_plain_text_is_left_alone(self):
        self.assertEqual(shown("a < b & c")[0], "a < b & c")
        self.assertEqual(shown("<jorge> hola <3")[0], "<jorge> hola <3")

    def test_bold_and_italic_stay(self):
        self.assertEqual(clean("<b>a</b> <i>b</i> <strong>c</strong>")[0], "<b>a</b> <i>b</i> <b>c</b>")

    def test_the_origin_line_of_a_web_app_goes(self):
        self.assertEqual(shown('<a href="https://web.whatsapp.com/">web.whatsapp.com</a>\n\nHola')[0], "Hola")

    def test_other_links_keep_their_text(self):
        self.assertEqual(shown('see <a href="http://x.org/a">this page</a> now')[0], "see this page now")

    def test_blocks_become_lines_and_other_tags_go(self):
        self.assertEqual(shown('<div class="x"><p>one</p><p><span style="a">two</span><br/>three</p></div>')[0],
                         "one\ntwo\nthree")

    def test_entities_are_read(self):
        self.assertEqual(shown("a&nbsp;&amp;&nbsp;b &lt;ok&gt;")[0], "a\xa0&\xa0b <ok>")

    def test_scripts_and_styles_are_dropped(self):
        self.assertEqual(shown("<style>p{x:1}</style>hi<script>alert(1)</script>")[0], "hi")

    def test_a_local_image_is_returned_and_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a b.png")
            open(path, "w").close()
            text, images = shown('look <img src="file://%s" alt="photo">' % quote(path))
        self.assertEqual((text, images), ("look", [path]))

    def test_a_remote_image_is_named_and_never_fetched(self):
        self.assertEqual(shown('<img src="https://x.org/a.png" alt="sticker">'), ("📷 sticker", []))

    def test_a_picture_inside_the_text_is_decoded(self):
        self.assertEqual(shown('<img src="data:image/png;base64,aGVsbG8=" alt="x">'), ("", [b"hello"]))

    def test_broken_or_huge_data_is_only_named(self):
        self.assertEqual(shown('<img src="data:image/png;base64,***">'), ("📷", []))
        self.assertEqual(shown('<img src="data:image/png;base64,%s">' % ("A" * 8_000_000)), ("📷", []))

    def test_a_video_or_audio_is_named(self):
        self.assertEqual(shown('<video src="a.mp4"><source src="a.mp4">no video</video> mira')[0], "🎬 mira")
        self.assertEqual(shown('<audio src="a.ogg"></audio>')[0], "🎵")

    def test_broken_nesting_still_parses(self):
        self.assertEqual(shown("<b>bold <i>both</b> end")[0], "bold both end")


unittest.main()
