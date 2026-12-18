#!/usr/bin/python3
"""lumen_md: the spans of a Markdown text, the reader's text and the toolbar's edits."""
import json, sys, time, unittest

sys.path.insert(0, sys.argv.pop(1))
from lumen_md import OBJECT, analyze, insert_block, plain, render, task_toggled, toggle_prefix, toggle_wrap


def kinds(text, kind):
    """The pieces of text that are of a kind, in order."""
    return [text[s.start:s.end] for s in sorted(analyze(text), key=lambda s: s.start) if s.kind == kind]


def reader(text):
    return render(text, analyze(text))[0]


class Blocks(unittest.TestCase):
    def test_headings(self):
        self.assertEqual(kinds("# One\n### Three ###\n#not", "h1"), ["One"])
        self.assertEqual(kinds("# One\n### Three ###\n#not", "h3"), ["Three"])
        self.assertEqual(reader("# One\n### Three ###\n#not"), "One\nThree\n#not")

    def test_setext_headings(self):
        self.assertEqual(kinds("Title\n=====\ntext", "h1"), ["Title"])
        self.assertEqual(reader("Title\n=====\ntext"), "Title\ntext")
        self.assertEqual(kinds("Sub\n---", "h2"), ["Sub"])

    def test_a_rule_is_not_a_list(self):
        self.assertEqual(reader("a\n\n- - -\n\nb"), "a\n\n" + OBJECT + "\n\nb")
        self.assertEqual(kinds("***", "hr"), ["***"])

    def test_lists_show_bullets_and_numbers(self):
        self.assertEqual(reader("- one\n  - two\n3. three"), "• one\n◦ two\n3. three")
        depth = [s.data for s in analyze("- one\n  - two") if s.kind == "list"]
        self.assertEqual(sorted(depth), [0, 1])

    def test_tasks(self):
        text = "- [ ] buy\n- [x] done"
        self.assertEqual(reader(text), "☐ buy\n☑ done")
        tasks = sorted((s.start, s.data) for s in analyze(text) if s.kind == "task")
        self.assertEqual(tasks, [(3, " "), (13, "x")])
        self.assertEqual(task_toggled(text, 3), "- [x] buy\n- [x] done")
        self.assertEqual(task_toggled(text, 13), "- [ ] buy\n- [ ] done")
        moved = [s for s in render(text, analyze(text))[1] if s.kind == "task"]
        self.assertEqual(sorted((s.start, s.origin) for s in moved), [(0, 3), (6, 13)])

    def test_quotes(self):
        self.assertEqual(reader("> said\n> - item"), "said\n• item")
        self.assertEqual(kinds("> said", "quote"), ["said"])

    def test_fenced_code_keeps_its_signs(self):
        text = "```python\nx = **1**\n```\nafter"
        self.assertEqual(kinds(text, "codeblock"), ["x = **1**"])
        self.assertEqual(kinds(text, "bold"), [])
        self.assertEqual(reader(text), "x = **1**\nafter")

    def test_an_unclosed_fence_runs_to_the_end(self):
        self.assertEqual(kinds("```\na\n# b", "codeblock"), ["a", "# b"])

    def test_tables(self):
        text = "| a | **b** |\n|---|:-:|\n| 1 | 2 |\n\nafter"
        tables = [s for s in analyze(text) if s.kind == "table"]
        self.assertEqual(json.loads(tables[0].data), [["a", "b"], ["1", "2"]])
        self.assertEqual(reader(text), OBJECT + "\n\nafter")

    def test_crlf_text_is_given_with_newlines(self):
        # lumen_textio gives "\n" for any line end: offsets are in that text
        self.assertEqual(kinds("# a\nb **c**", "bold"), ["c"])


class Inline(unittest.TestCase):
    def test_emphasis(self):
        text = "**bold** *it* _it2_ ~~gone~~ snake_case_name"
        self.assertEqual(kinds(text, "bold"), ["bold"])
        self.assertEqual(kinds(text, "italic"), ["it", "it2"])
        self.assertEqual(kinds(text, "strike"), ["gone"])
        self.assertEqual(reader(text), "bold it it2 gone snake_case_name")

    def test_nesting(self):
        self.assertEqual(kinds("**a *b* c**", "italic"), ["b"])
        self.assertEqual(reader("**a *b* c**"), "a b c")

    def test_code_hides_what_is_inside(self):
        self.assertEqual(kinds("`a **b**` c", "code"), ["a **b**"])
        self.assertEqual(kinds("`a **b**` c", "bold"), [])
        self.assertEqual(reader("`a **b**` c"), "a **b** c")

    def test_links_and_pictures(self):
        text = "see [the site](https://x.org) and ![a cat](img/cat.png) <https://y.org> https://z.org."
        links = [(text[s.start:s.end], s.data) for s in sorted(analyze(text), key=lambda s: s.start)
                 if s.kind == "link"]
        self.assertEqual(links, [("the site", "https://x.org"), ("https://y.org", "https://y.org"),
                                 ("https://z.org", "https://z.org")])
        images = [(s.data, s.replace) for s in analyze(text) if s.kind == "image"]
        self.assertEqual(images, [("img/cat.png", "a cat")])
        self.assertEqual(reader(text), "see the site and %s https://y.org https://z.org." % OBJECT)

    def test_escapes(self):
        self.assertEqual(reader(r"\*not\* it"), "*not* it")
        self.assertEqual(kinds(r"\*not\* it", "italic"), [])

    def test_unclosed_signs_stay(self):
        self.assertEqual(reader("**open and `tick"), "**open and `tick")

    def test_plain(self):
        self.assertEqual(plain("**a** [b](c)"), "a b")

    def test_spans_land_on_the_reader_text(self):
        text = "# Hi **there**\n- [x] [go](http://a.b) now"
        out, spans = render(text, analyze(text))
        got = sorted((s.kind, out[s.start:s.end]) for s in spans if s.kind in ("bold", "link", "h1"))
        self.assertEqual(got, [("bold", "there"), ("h1", "Hi there"), ("link", "go")])

    def test_a_megabyte_is_quick(self):
        text = ("# Title\n\nSome **bold** and *it* with [a link](https://x.org) and `code`.\n- item\n" * 16000)[:1 << 20]
        t = time.monotonic()
        render(text, analyze(text))
        self.assertLess(time.monotonic() - t, 2.5)


class Edits(unittest.TestCase):
    def test_wrap_on_and_off(self):
        self.assertEqual(toggle_wrap("a word b", 2, 6, "**"), ("a **word** b", 4, 8))
        self.assertEqual(toggle_wrap("a **word** b", 4, 8, "**"), ("a word b", 2, 6))
        self.assertEqual(toggle_wrap("a **word** b", 2, 10, "**"), ("a word b", 2, 6))
        self.assertEqual(toggle_wrap("ab", 1, 1, "*"), ("a**b", 2, 2))
        self.assertEqual(toggle_wrap("a word  b", 2, 8, "_"), ("a _word_  b", 3, 7))

    def test_prefix_on_off_and_replaced(self):
        self.assertEqual(toggle_prefix("title", 0, 0, "# ")[0], "# title")
        self.assertEqual(toggle_prefix("# title", 3, 3, "# ")[0], "title")
        self.assertEqual(toggle_prefix("# title", 3, 3, "## ")[0], "## title")
        self.assertEqual(toggle_prefix("a\nb\nc", 0, 5, "- ")[0], "- a\n- b\n- c")
        self.assertEqual(toggle_prefix("- a\n- b", 0, 7, "- ")[0], "a\nb")
        self.assertEqual(toggle_prefix("- a\n- b", 0, 7, "1. ")[0], "1. a\n2. b")
        self.assertEqual(toggle_prefix("- a", 0, 0, "- [ ] ")[0], "- [ ] a")
        self.assertEqual(toggle_prefix("- [ ] a", 0, 0, "- [ ] ")[0], "a")
        self.assertEqual(toggle_prefix("a\n\nb", 0, 4, "> ")[0], "> a\n\n> b")

    def test_prefix_keeps_the_cursor_on_its_word(self):
        text, start, end = toggle_prefix("x\nhello", 4, 4, "## ")
        self.assertEqual((text, start, end), ("x\n## hello", 7, 7))

    def test_blocks(self):
        self.assertEqual(insert_block("ab", 1, 1, "code"), ("a\n```\n```\nb", 6, 6))
        self.assertEqual(insert_block("go now", 0, 2, "link"), ("[go](https://) now", 5, 13))
        self.assertEqual(insert_block("x", 1, 1, "image", "pic.png"), ("x![](pic.png)", 13, 13))
        self.assertEqual(insert_block("a", 1, 1, "rule"), ("a\n\n---\n", 7, 7))


unittest.main()
