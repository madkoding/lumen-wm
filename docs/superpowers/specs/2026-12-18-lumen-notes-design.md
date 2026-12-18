# lumen-notes: a Markdown reader that also edits

## Intent

Read and write `.md` files without seeing Markdown's code. Reading shows only the formatted text; editing is on the
formatted text itself, live, with a toolbar. Today `.md` opens in lumen-edit as plain text.

## Goals

- **Reader mode** (the default for an existing file): only the text. No toolbar, no Markdown signs; bullets,
  numbers, check boxes, pictures (local files), tables as a grid, separators, code blocks. Links open on a click; a
  task's box toggles on a click (and marks the file changed).
- **Edit mode** (Ctrl+E or the pencil in the title bar; a new or empty file starts in it): the same text styled live
  as you type (headings large, bold bold…). Markdown's signs show dimmed on the line of the cursor and are hidden on
  the others, as Typora does. The toolbar: undo, redo | H1 H2 H3 | bold, italic, strikethrough, code | link, picture |
  list, numbered list, task list, quote, code block, separator. Ctrl+B, Ctrl+I, Ctrl+K (link), Ctrl+S, Ctrl+Z.
- The file is saved as plain Markdown; what was not touched stays byte for byte (encoding, line ends and mode too).
- Theme colours of Lumen; a comfortable reading width, centred.

## Non-goals

- No web engine: tables are a grid of labels, HTML inside the Markdown is shown as text.
- No pictures from the internet (privacy): a remote picture shows as its link.
- lumen-edit stays the editor for plain text and code.

## Approaches

1. **Native GTK text with formatting (picked).** GtkSourceView (already a dependency of lumen-edit) for edit mode,
   with tags from our own Markdown analyzer; reader mode is a second, read-only buffer rendered from the same
   analysis, which can carry real bullets, pictures and widgets (tables, separators). No new dependencies, so it
   works the same on every distribution.
2. Code on the left and a WebKit preview on the right: closer rendering, but no editing on the formatted text, and
   ~100 MB of WebKit, named differently on every distribution.
3. A WYSIWYG web editor (WebKit + JavaScript): loses formatting going back to Markdown. Discarded.

## How it is built

- `desktop/lumen_md.py.in`, no GTK: `analyze(text)` gives the blocks and the spans (offsets, kind, url, and the
  Markdown signs as "mark" spans, some with a replacement such as "• " or a check box). Also the toolbar's edits as
  pure functions on (text, selection) → (text, selection): toggling a wrap (`**`) and toggling a line prefix
  (`# `, `- `, `1. `, `- [ ] `, `> `).
- `desktop/lumen-notes.py.in`: a `Gtk.Application` like lumen-edit (one window per file, `lumen_textio` to read and
  save, asks before closing with changes). Edit mode re-tags the source buffer after each change (on idle); reader
  mode builds its own buffer from the analysis.
- `data/lumen-notes.desktop` (text/markdown), a "Markdown notes" row among the default applications of
  lumen-settings.
- Tests: `tests/notes/md_test.py` (the analyzer and the toolbar's edits) and `tests/notes/run.sh` on Xvfb, in CI's
  loop of programs. Spanish strings in `po/es.po`.

## Builder's calls

- The analyzer covers CommonMark's common part plus GFM tables, task lists and strikethrough; nesting of blocks
  beyond lists inside quotes is not attempted.
- The position kept between the two modes is the source line at the top of the window.
