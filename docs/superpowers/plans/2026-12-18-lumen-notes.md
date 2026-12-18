# lumen-notes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Markdown reader (only the text) that edits live on the formatted text with a toolbar.

**Architecture:** a GTK-free analyzer (`lumen_md`) gives blocks and spans; edit mode tags a GtkSource buffer of the
source with them, reader mode builds a read-only buffer (bullets, pictures, tables) from them.

**Tech Stack:** Python 3, GTK 3, GtkSourceView 4 (as lumen-edit), meson.

**Spec:** `docs/superpowers/specs/2026-12-18-lumen-notes-design.md`

## Global Constraints

- No new runtime dependencies beyond lumen-edit's (python3-gi, GTK 3, GtkSourceView 4).
- No network: remote pictures are shown as their link.
- Saving keeps encoding, line ends and mode (`lumen_textio`); text not touched stays byte for byte.
- User-visible strings through gettext, with Spanish in `po/es.po`.

## Review Focus

- A file with CRLF line ends: offsets of spans must be in the "\n" text `lumen_textio` gives — test in md_test.
- Unclosed `**` or a fence never closed: no crash, the rest of the file still styled — test in md_test.
- A very large file (~1 MB): re-tagging on idle, not per keystroke — the analyzer runs under 0.5 s on 1 MB, timed in md_test.
- A relative picture path (`![](img/a.png)`) resolves against the file's folder; a missing one shows its alt — Xvfb test.
- Toggling a task in reader mode changes only that `[ ]`, marks the window changed — Xvfb test.

---

### Task 1: the analyzer and the toolbar's edits

**Files:** Create `desktop/lumen_md.py.in`, `tests/notes/md_test.py`; modify `meson.build` (module list).

**Interfaces — Produces:**
- `analyze(text: str) -> list[Span]`; `Span(start: int, end: int, kind: str, data: str|None, replace: str|None)`.
  kinds: `h1`…`h6`, `bold`, `italic`, `strike`, `code`, `codeblock`, `quote`, `link` (data=url), `image` (data=url,
  the span covers the whole `![alt](url)`), `mark` (a Markdown sign; `replace` is what reader mode shows instead,
  e.g. "• ", "3. ", "☐ ", "☑ "), `task` (data="x" or " ", start = offset of the char inside the brackets),
  `hr`, `table` (data = JSON rows), `list` (data = depth).
- `toggle_wrap(text, start, end, sign) -> (text, start, end)`; `toggle_prefix(text, start, end, prefix) -> (text, start, end)`
  (prefix "# ", "## ", "### ", "- ", "1. ", "- [ ] ", "> "; headings replace another heading level).
- `insert_block(text, pos, block) -> (text, cursor)` for code block, separator, link and picture templates.

- [ ] Tests: headings, emphasis nesting, code spans hide inner signs, links/images, lists with depth and numbers,
  tasks, quotes, fences (closed and unclosed), tables, hr vs list `- - -`, toggles on and off, timing on 1 MB.
- [ ] Implement; run `python3 tests/notes/md_test.py build-prefix/share/lumen-wm`; commit.

### Task 2: the window

**Files:** Create `desktop/lumen-notes.py.in`, `data/lumen-notes.desktop`; modify `meson.build`, `po/POTFILES.in`.

**Interfaces — Consumes:** Task 1; `lumen_textio.read_text/write_text`; `lumen_theme.theme`.

- [ ] Application `org.lumen.Notes`, prgname `lumen-notes`, one window per file, ask before closing with changes.
- [ ] Edit mode: GtkSource.View, word wrap, centred column of at most 760 px; re-tag on idle after changes; marks
  dimmed, hidden off the cursor's lines; toolbar row; accels Ctrl+B/I/K/S/E/Z, Ctrl+Shift+Z.
- [ ] Reader mode: read-only buffer from the spans; pictures (local, relative to the file), tables as Gtk.Grid,
  hr as Gtk.Separator, links and tasks clickable; no toolbar.
- [ ] Commit.

### Task 3: tests on Xvfb, CI, settings, docs, Spanish

**Files:** Create `tests/notes/run.sh`; modify `.github/workflows/shelf-themes.yml` (loop), `desktop/lumen_pages_system.py.in`
(default app row), `po/es.po`, `README.md`/`docs/configuration.md`, `CLAUDE.md`.

- [ ] run.sh: opens in reader (title, typing changes nothing), Ctrl+E shows the toolbar, typing + Ctrl+B + Ctrl+S
  writes `**…**`, CRLF kept, a task click in reader toggles it, closing with changes asks, no Traceback.
- [ ] Commit, push, PR.
