# Lumen Archivos (`lumen-files`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A file manager in the Lumen suite: icon-only sidebar, sorting, grouping, previews, safe file operations.

**Architecture:** Python modules in `desktop/`, installed like the start menu. Logic without GTK (sort, group,
layout, operations) is separate and unit tested. The file area is one drawing area that paints only what is visible,
because GTK 3's IconView cannot group and FlowBox does not scale.

**Tech Stack:** Python 3, GTK 3 (PyGObject), Gio/GVfs, tumbler over D-Bus, `mpv`, `7z`, meson, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-16-lumen-files-design.md`

## Global Constraints

- Python 3, GTK 3 and GObject. No GTK 4. No Xlib.
- Colours from `lumen_theme.theme()`; sidebar at 75 % opacity with a compositor, everything opaque without; file area opaque.
- UI strings in English through gettext domain `@domain@`, listed in `po/POTFILES.in`, complete Spanish in `po/es.po`.
- Never overwrite or delete without asking. The window stays responsive while listing, copying, searching, thumbnailing.
- Keyboard shortcuts are Nautilus's. Window manager title bar, WM_CLASS `lumen-files` / `Lumen-files`.
- Semantic commits `feat(files): …`, each ending `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Work as user `madkoding` in `/home/madkoding/src/lumen-wm-files`; nothing is pushed.

## Review Focus

1. Names that are not UTF-8, contain newlines or start with `-`: listed, copied, compressed, previewed (Tasks 1, 6, 8).
2. A folder with 20 000 files: the window answers while it loads and scrolls (Task 3).
3. Copying or moving a folder into itself, or a file onto itself: refused, nothing changes (Task 6).
4. A symlink to a folder: delete, copy and trash act on the link, never follow it (Task 6).
5. The shown folder or drive disappears: the view goes to the nearest existing parent with a message (Task 2).

## Files

All in `desktop/`, installed to `pkgdatadir` (the program to `bindir`), added to `meson.build` with the existing `tools` data.

| File | Holds |
|---|---|
| `lumen-files.py.in` | `Gtk.Application` `org.lumen.Files`, arguments |
| `lumen_files_model.py.in` | `Entry`, sort, group, per-folder preferences (no GTK) |
| `lumen_files_layout.py.in` | geometry of grid and list (no GTK) |
| `lumen_files_list.py.in` | async listing and monitoring |
| `lumen_files_view.py.in` | drawing, selection, keyboard, drag and drop |
| `lumen_files_window.py.in` | tabs, toolbar, path bar, menus, CSS |
| `lumen_files_side.py.in` | icon sidebar, bookmarks, volumes |
| `lumen_files_thumbs.py.in`, `lumen_files_preview.py.in` | thumbnails; space-bar preview |
| `lumen_files_ops.py.in`, `lumen_files_dialogs.py.in` | operations and undo (no GTK); progress, conflicts |
| `lumen_files_search.py.in`, `lumen_files_dbus.py.in` | search; FileManager1 |

Tests: `tests/files/run.sh [PREFIX]` (same bus, Xvfb and `ok`/`not ok` pattern as `tests/desktop/run.sh`) first runs
`python3 -m unittest discover -s tests/files -p '*_test.py'` with `PYTHONPATH=$PREFIX/share/lumen-wm`, then drives the window.

Every task ends with: `meson install -C build && tests/files/run.sh $PREFIX` all `ok`, then commit. Set up once:
`meson setup build --prefix=/tmp/lumen-files-prefix`.

---

## Stage 1: browse, sort, group, preview

### Task 1: Model

**Files:** Create `desktop/lumen_files_model.py.in`, `tests/files/model_test.py`, `tests/files/run.sh`; modify `meson.build`.

**Interfaces — produces:**
- `Entry(uri: str, name: str, is_dir: bool, size: int, mtime: int, created: int | None, content_type: str, hidden: bool, is_link: bool)`, frozen dataclass
- `sort_entries(entries, key: str, descending: bool = False) -> list[Entry]`; key in `name mtime created size type`
- `group_entries(entries, by: str | None, now: datetime) -> list[Group]`; by in `None type date size`; `Group(id: str, title: str, entries: list)`
- `View(mode='grid', sort='name', descending=False, group=None, collapsed=[], zoom=1)`; `Prefs(path).get(uri) -> View`, `.set(uri, View)`

- [ ] **Step 1: Failing tests** (`e(name, **kw)` builds an Entry):
  - `test_folders_first_and_natural`: names `file10, file2, Zdir(dir)` sort to `Zdir, file2, file10`; descending keeps `Zdir` first.
  - `test_created_missing_sorts_last` in both directions.
  - `test_date_groups`: with `now=datetime(2026,12,16,12)` (Wednesday), mtimes on 16, 15, 14, 2 December and 30 November give ids `today, yesterday, week, month, earlier`; empty groups are absent.
  - `test_size_groups`: ids `folders, small (<1 MB), medium (<100 MB), large (<1 GB), huge`.
  - `test_type_groups`: ids `folders, images, videos, audio, documents, archives, other`, in that order.
  - `test_group_keeps_sort_order`; `test_non_utf8_name` (`'a\udcff\n-x'` sorts and groups without error).
  - `test_prefs_roundtrip`, `test_prefs_corrupt_file_gives_defaults`.
- [ ] **Step 2:** run, expect import failure.
- [ ] **Step 3:** implement. Prefs is JSON at `$XDG_STATE_HOME/lumen-files.json`, written atomically.
- [ ] **Step 4:** run, pass. **Step 5:** commit `feat(files): model, sorting and grouping`.

### Task 2: Listing

**Files:** Create `desktop/lumen_files_list.py.in`, `tests/files/list_test.py`.

**Interfaces — produces:** `Folder(uri, on_batch(list[Entry]), on_done(error: str | None), on_change(added, removed_uris, changed), on_gone(parent_uri))`, `.load()`, `.cancel()`; `nearest_parent(uri) -> str`.

- [ ] **Step 1: Failing tests** with a `GLib.MainLoop`: lists a temp dir with a hidden file, a link and a non-UTF-8 name; 450 files arrive in batches of at most 200; a created and a removed file reach `on_change`; removing the folder calls `on_gone` with its parent; unreadable folder gives `on_done(error)`.
- [ ] **Step 2–5:** fail; implement with `enumerate_children_async` and `Gio.FileMonitor`; pass; commit `feat(files): async listing`.

### Task 3: Window and view

**Files:** Create `lumen-files.py.in`, `lumen_files_layout.py.in`, `lumen_files_view.py.in`, `lumen_files_window.py.in`, `tests/files/layout_test.py`; modify `tests/files/run.sh`.

**Interfaces — produces:**
- `layout(groups, collapsed: set[str], width: int, mode: str, zoom: int) -> Layout(height, boxes)`; `Box(kind: 'head'|'item', x, y, w, h, group_id, index)`; `visible(layout, top, bottom) -> list[Box]`; `hit(layout, x, y) -> Box | None`; `neighbor(layout, index, direction: 'up'|'down'|'left'|'right') -> int`
- `View.selection() -> list[Entry]`; signals `activated(entry)`, `selection-changed`, `context(entry_or_none, event)`
- `Window.open(uri, select: list[str] = (), new_tab=False)`
- Arguments: `lumen-files [--new-window] [URI|PATH…]`

- [ ] **Step 1: Failing tests:** columns follow width; a collapsed group has a head and no items; `neighbor` down crosses a group head into the same column (or the last of a shorter row); `visible` on 20 000 entries returns under 200 boxes and `layout` takes under 0.5 s. In `run.sh`: the window opens on a given folder; Ctrl+L path + Enter navigates; Alt+Left returns; Ctrl+T opens a tab; Ctrl+H shows hidden; on 20 000 files the window reacts to Ctrl+T within 1 s.
- [ ] **Step 2–4:** fail; implement; pass. The view is a `Gtk.DrawingArea` with its own `Gtk.Adjustment` and scrollbar (not one tall widget: X limits its height). Grid and list; click, Ctrl, Shift, rubber band; type-to-select until Task 9 replaces it with search; toolbar with back, forward, path segments, view, sort and group menus; group heads fold on click.
- [ ] **Step 5:** commit `feat(files): browse with grid, list, groups and tabs`.

### Task 4: Sidebar and look

**Files:** Create `lumen_files_side.py.in`; modify window, `desktop/examples/picom.conf`, `run.sh`.

**Interfaces — produces:** `Sidebar(on_open(uri, new_tab))`, `.set_current(uri)`, `.add_bookmark(uri)`; bookmarks in `~/.config/gtk-3.0/bookmarks`.

- [ ] **Step 1: Failing tests** in `run.sh`: each place is a button with a tooltip and no label; a line in the bookmarks file appears and right-click removes it; with picom on a striped background, a screenshot pixel in the empty sidebar varies with the background and one in the file area equals the theme's `bg`; without picom both are opaque.
- [ ] **Step 2–4:** fail; implement (icons only; `Gio.VolumeMonitor` for open, mount, unmount, eject; drop a folder to bookmark it); pass. In the picom example add `!(class_g = 'Lumen-files')` to the blur exclusion at line 29.
- [ ] **Step 5:** commit `feat(files): icon sidebar, translucent`.

### Task 5: Thumbnails and preview

**Files:** Create `lumen_files_thumbs.py.in`, `lumen_files_preview.py.in`, `tests/files/thumbs_test.py`; modify view.

**Interfaces — produces:** `Thumbs(on_ready(uri)).get(entry) -> GdkPixbuf.Pixbuf | None`; `cached_path(uri, mtime) -> str | None`; `Preview(window).show(entries, index)`; `mpv_command(path, xid, socket) -> list[str]`.

- [ ] **Step 1: Failing tests:** cache path is `$XDG_CACHE_HOME/thumbnails/large/<md5(uri)>.png` and is rejected when its `Thumb::MTime` differs; `mpv_command` puts `--` before the path (names starting `-`). In `run.sh`, with stand-in `mpv`: Space opens and closes the preview; Right shows the next file; closing or moving on kills `mpv`.
- [ ] **Step 2:** fail.
- [ ] **Step 3:** run `sudo apt-get install ffmpegthumbnailer` (told to the user in the design discussion). Implement: request only visible items through `org.freedesktop.thumbnails.Thumbnailer1` (flavor `large`); preview shows images with zoom (GIF animated), video with `mpv --wid` and `--keep-open=yes` (click pauses over IPC; without an X11 window id, offer to open it), first 64 KB of text, large thumbnail for PDF, else icon and data.
- [ ] **Step 4–5:** pass; check real thumbnails of a PNG, an MP4 and a PDF by screenshot; commit `feat(files): thumbnails and space-bar preview`.

## Stage 2: operations

### Task 6: Operations engine

**Files:** Create `lumen_files_ops.py.in`, `tests/files/ops_test.py`.

**Interfaces — produces:**
- `Callbacks(ask_conflict(src, dst) -> (answer: 'replace'|'skip'|'keep_both'|'cancel', all: bool), ask_error(uri, message) -> 'retry'|'skip'|'cancel', confirm_unrecoverable(uris) -> bool, progress(done, total, name))`
- `Ops(callbacks, journal)`: `copy(uris, dir)`, `move(uris, dir)`, `trash(uris)`, `delete(uris)`, `restore(uris)`, `rename(uri, name)`, `rename_many(uris, names)`, `mkdir(dir, name)`, `mkfile(dir, name)`, `link(uris, dir)`; each takes `cancellable=None`
- `Journal().undo(callbacks)`, `.redo(callbacks)`, `.can_undo`, `.can_redo`

- [ ] **Step 1: Failing tests**, on temp dirs under `$HOME` so the Trash works:
  - each conflict answer; folders merge; `keep_both` gives `name (2).ext`
  - replace sends the old file to Trash and undo brings it back; no Trash → `confirm_unrecoverable`, `False` changes nothing
  - folder into itself and file onto itself raise `ValueError`, tree unchanged
  - link to a folder: delete, copy, trash leave the target intact
  - a failure or cancel halfway through a cross-device move keeps every source not fully copied, and leaves no partial destination
  - undo of copy skips a copy modified since; undo of move, rename, batch rename (including a swap `a↔b`), trash, mkdir
  - non-UTF-8, newline and leading `-` names survive copy and rename
- [ ] **Step 2–5:** fail; implement with `Gio.File` (`NOFOLLOW_SYMLINKS`; copy to a temporary name, then rename); pass; commit `feat(files): file operations with undo`.

### Task 7: Operations in the window

**Files:** Create `lumen_files_dialogs.py.in`; modify window, view, `run.sh`.

**Interfaces — consumes** Task 6. Operations run in a worker thread; callbacks cross to GTK with `GLib.idle_add` and a `threading.Event`.

- [ ] **Step 1: Failing tests** in `run.sh`: Ctrl+C/V, Ctrl+X/V, F2, Ctrl+Shift+N, Delete, Shift+Delete (asks), Ctrl+Z, Ctrl+Shift+Z have the expected effect on disk; a conflict shows the dialog; closing the window during a slowed copy lets it finish.
- [ ] **Step 2–5:** fail; implement clipboard as `x-special/gnome-copied-files` and `text/uri-list` (works with Thunar), drag and drop both ways, progress bar with speed and cancel, batch rename (find/replace and numbering, preview, duplicates refused), Trash view with restore and empty; `application.hold()` while working; pass; commit `feat(files): copy, move, trash, rename and drag and drop`.

## Stage 3: search and the rest

### Task 8: Menus, properties, archives

**Files:** Create `tests/files/archive_test.py`; modify ops, dialogs, window.

**Interfaces — produces:** `Ops.compress(uris, dest_uri)`, `Ops.extract(uri, dir)` (always into a new folder).

- [ ] **Step 1: Failing tests:** round trip with odd names through `.zip`, `.7z`, `.tar.gz`; an archive with `../x` writes nothing outside the new folder.
- [ ] **Step 2–5:** fail; implement with `7z … -- files` and, for tar, `tarfile` with `filter='data'`; add context menu (open with, set default, open terminal here, `lumen-wallpaper PATH`, compress, extract) and properties with permissions; pass; commit `feat(files): menus, properties and archives`.

### Task 9: Search

**Files:** Create `lumen_files_search.py.in`, `tests/files/search_test.py`; modify window.

**Interfaces — produces:** `search(root_uri, text, hidden: bool, on_batch(list[Entry]), on_done(), cancellable)`.

- [ ] **Step 1: Failing tests:** finds in subfolders ignoring case and accents; does not follow links (a link loop ends); cancel stops batches.
- [ ] **Step 2–5:** fail; implement in a thread; typing in the view opens the search, Esc leaves it; Recent (`recent:///`) verified in the sidebar; pass; commit `feat(files): search as you type`.

## Stage 4: integration

### Task 10: Default, "show in folder", translations, docs

**Files:** Create `lumen_files_dbus.py.in`, `data/lumen-files.desktop`; modify program, `po/es.po`, `po/POTFILES.in`, `meson.build`, `README.md`, `docs/configuration.md`, `tests/files/run.sh`.

**Interfaces — produces:** `lumen-files --set-default` / `--unset-default`; D-Bus `org.freedesktop.FileManager1` `ShowFolders`, `ShowItems`, `ShowItemProperties` `(as, s)`.

- [ ] **Step 1: Failing tests:** `ShowItems` opens the folder with the file selected; `--set-default` writes `inode/directory=lumen-files.desktop` in `$XDG_CONFIG_HOME/mimeapps.list` and `$XDG_DATA_HOME/dbus-1/services/org.freedesktop.FileManager1.service`; `--unset-default` restores what was there before; `msgfmt --check` passes and `po/es.po` has no untranslated `lumen-files` string.
- [ ] **Step 2–4:** fail; implement; pass, plus `tests/desktop/run.sh`.
- [ ] **Step 5:** commit `feat(files): default file manager and FileManager1`.
- [ ] **Step 6:** on this machine, after the user agrees: `sudo meson install` of the new files only into `/usr` (the installed Lumen mixes branches: copy just `lumen-files` and `lumen_files_*`, plus `lumen_theme.py`, to matching paths, overwriting nothing else without a `.antes-files` backup), add `!(class_g = 'Lumen-files')` to `~/.config/picom/picom.conf`, run `lumen-files --set-default` as `madkoding`.
