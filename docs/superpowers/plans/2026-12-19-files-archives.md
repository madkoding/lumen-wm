# Archives in lumen-files Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** lumen-files goes into archives as folders and does all Engrampa does (take out, open, edit back, add, delete,
rename, passwords), and becomes the default for archives.

**Architecture:** a GTK-free module `lumen_files_archive` reads archives with `7z l -slt`, takes members out with
`7z x`, changes them with `7z a/d/rn` (tars through `tarfile`), always atomically and with passwords on stdin. An
`ArchiveFolder` source with `Folder`'s interface serves `lumen-archive:` URIs to the existing views; the window routes
open, paste, drop, delete, rename and new folder to the module when the tab is inside an archive.

**Tech Stack:** Python 3.13, GTK 3 (PyGObject), 7-Zip 25 (`7z`), `tarfile`, `zstd` (for `.tar.zst` writes).

**Spec:** `docs/superpowers/specs/2026-12-19-files-archives-design.md`

## Global Constraints

- Only external tool: `7z` (or `7zz`/`7za`, as `lumen_files_ops._seven`); `zstd` only to write `.tar.zst`.
- Passwords go to 7z through stdin, never `-p<secret>`; kept in memory per archive until quit; never logged or saved.
- 7z runs with `LC_ALL=C.UTF-8`, `cwd="/"`, `-spd`, `-bd`, `--` before paths (as `_run_7z` does).
- A change replaces the archive only after it succeeded: write `.<_TEMP>…` beside it, then rename over it.
- Nothing is written outside a chosen destination: reuse `_resolves_inside`/`_check_7z_listing`/`_check_links`.
- Archive types: the exact list in the spec's "What is an archive" call, matched exactly (not `content_type_is_a`).
- Read-only: rar/rar5, iso/udf, cab, cpio, lha, arj, single compressed files, archives inside archives, archives in a
  folder not writable by the user.
- Taking out to other programs: cap 200 MB (`OUT_CAP = 200 * 1024 * 1024`).
- Opened files: `~/.cache/lumen-files/archives/<sha1 of archive URI>[:16]/<inner path>`; startup removes folders older
  than a day.
- Strings through gettext; Spanish in `po/es.po`; new files in `po/POTFILES.in`; new module in `meson.build`'s Python list.
- Commits: semantic, end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

- **An archive whose names use `\`, `..`, absolute paths or links out** must list (shown safely) but never write outside:
  pinned in Task 2's `test_members_outside_are_refused`.
- **An archive changed on disk while open** (re-downloaded): the listing cache is keyed by size+mtime and the folder
  reloads: pinned in Task 1's `test_cache_follows_the_file` and Task 4's GUI case.
- **Names with spaces, `*`, `?`, `-` at the start, non-UTF-8 bytes**: 7z gets `-spd` and `--`; pinned in Task 2's
  `test_odd_names_come_out` and Task 3's `test_odd_names_go_in`.
- **A wrong password, then the right one**: asks again saying it was wrong, no half-extracted files left: Task 2's
  `test_wrong_password_leaves_nothing` and Task 6's GUI case.
- **A huge listing (100 000 entries)**: listed off the main thread, served in batches: Task 1's
  `test_a_big_listing_is_fast` (under 2 s to parse) and Task 4's source batches.

---

### Task 1: Addresses, listing and the tree (`lumen_files_archive`)

**Files:**
- Create: `desktop/lumen_files_archive.py.in`
- Modify: `meson.build` (Python module list), `po/POTFILES.in`
- Test: `tests/files/archive_read_test.py`

**Interfaces:**
- Produces:
  - `SCHEME = "lumen-archive"`; `make_uri(archive_uri: str, inner: str = "") -> str`;
    `split_uri(uri: str) -> tuple[str, str] | None` (archive URI, inner path without leading `/`; None if not ours);
    `parent_uri(uri) -> str` (the archive's own folder's URI when inner is ""); `chain(uri) -> list[tuple[str, str]]`
    ((label, uri) from the outermost real folder's archive down, for the path bar).
  - `ARCHIVE_TYPES: frozenset[str]`; `is_archive(content_type: str) -> bool`.
  - `class NeedPassword(Exception)`, `class WrongPassword(NeedPassword)`, `class Unreadable(Exception)`.
  - `@dataclass(frozen=True) class Member: path: str; is_dir: bool; size: int; mtime: int; encrypted: bool; link: str | None`
  - `class Listing: kind: str (7z "Type"); members: dict[str, Member] (implied folders added); encrypted: bool;
    names_hidden: bool; children(inner: str) -> list[Member]; writable: bool`
  - `passwords: dict[str, str]` (archive URI → password, process-wide); `listing(archive_uri: str, cancellable=None) -> Listing`
    (cached by path, size, mtime; raises NeedPassword/WrongPassword/Unreadable); `forget(archive_uri)` drops cache.
  - `local_path(archive_uri, cancellable=None) -> str` (a real path for 7z; for a nested one, the inner archive
    extracted into the cache once).

- [ ] **Step 1: Write the failing tests** (`tests/files/archive_read_test.py`, archives built in `setUp` with `7z a` and
  `tarfile`; skip all when `7z` is missing):
  - `test_uris_round_trip`: `split_uri(make_uri("file:///h/a b.zip", "x/y.txt")) == ("file:///h/a b.zip", "x/y.txt")`;
    a nested `make_uri(make_uri(A, "in.zip"), "z")` splits to `(make_uri(A, "in.zip"), "z")`;
    `parent_uri(make_uri(A, "x")) == make_uri(A, "")`; `parent_uri(make_uri(A, "")) == "file:///h"`;
    `split_uri("file:///x") is None`.
  - `test_chain_for_the_path_bar`: labels of `chain(make_uri(A, "x/y"))` end with `["a b.zip", "x", "y"]`.
  - `test_what_is_an_archive`: True for `application/zip`, `application/x-7z-compressed`, `application/vnd.rar`,
    `application/x-compressed-tar`, `application/gzip`; False for
    `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `application/vnd.oasis.opendocument.text`,
    `application/epub+zip`, `application/vnd.android.package-archive`, `application/x-java-archive`,
    `application/vnd.debian.binary-package`, `application/x-rpm`, `application/vnd.appimage`.
  - `test_listing_has_implied_folders`: a zip made from `a/b/c.txt` only (no folder entries) lists `children("")` ==
    folder `a`, `children("a")` == folder `a/b`, `children("a/b")` == file `c.txt` with its size.
  - `test_formats_read`: zip, 7z, tar, tar.gz, tar.xz, tar.zst (made with `tarfile` + `zstd` when present) all list
    `c.txt`; `listing(...).writable` True for each; a `.gz` single file lists one member, not writable.
  - `test_encrypted_names_need_the_password`: `7z a -pS -mhe=on` → `listing` raises `NeedPassword`; with
    `passwords[A] = "wrong"` raises `WrongPassword`; with `"S"` lists, `.names_hidden` and `.encrypted` True.
  - `test_encrypted_contents_list_without_password`: zip with `-pS` lists, `.encrypted` True, `.names_hidden` False.
  - `test_cache_follows_the_file`: listing twice runs 7z once (patch the runner and count); after the file is rewritten
    with another member and a new mtime, the new member is listed.
  - `test_a_big_listing_is_fast`: parsing a synthetic `-slt` text of 100 000 entries takes < 2 s.
  - `test_nested_archive`: a zip holding `in.zip` (holding `z.txt`): `listing(make_uri(make_uri(A, ""), "in.zip"))`
    — i.e. `make_uri(A, "in.zip")` as an archive URI — lists `z.txt`, and its `writable` is False.

- [ ] **Step 2: Run them to see them fail:** `PYTHONPATH=$P/share/lumen-wm python3 -m unittest archive_read_test` from
  `tests/files` → ImportError.
- [ ] **Step 3: Implement** the interfaces above. Parse `7z l -slt -ba -spd -- PATH` (stdin: the password or empty)
  splitting on blank lines, fields `Path`, `Folder`, `Size`, `Modified`, `Encrypted`, `Symbolic Link`, `Type` (from the
  header block, run once without `-ba`, or `-slt` without `-ba` and skip until `----------`). 7z's "Can not open
  encrypted archive. Wrong password?" with an empty stdin → NeedPassword; with a password → WrongPassword.
- [ ] **Step 4: Run the tests:** expected OK.
- [ ] **Step 5: Commit** `feat(files): read archives with 7z: addresses, listing, passwords`.

### Task 2: Taking members out

**Files:**
- Modify: `desktop/lumen_files_archive.py.in`
- Test: `tests/files/archive_out_test.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `extract_members(archive_uri: str, inners: list[str], dest_dir: str, cancellable=None, on_progress=None) -> list[str]`
    (paths placed in `dest_dir`, each member under its own base name, a folder with all below it; clashes renamed
    "name (2)"; nothing left on failure or cancel).
  - `open_copy(archive_uri: str, inner: str, cancellable=None) -> str` (path of the member extracted into the opened
    files' cache, at `<cache>/<key>/<inner>`; returns the existing copy if unchanged).
  - `cache_root() -> str`; `clean_cache(now: float | None = None)` (removes folders older than a day).
  - `selection_size(listing, inners) -> int`.

- [ ] **Step 1: Failing tests:**
  - `test_one_file_out`: `extract_members(A, ["a/b/c.txt"], D)` → `[D + "/c.txt"]`, same bytes, nothing else in `D`.
  - `test_a_folder_out_with_all_below`: `["a"]` → `D/a/b/c.txt`.
  - `test_clash_gets_another_name`: an existing `D/c.txt` stays; the new one is `D/c (2).txt`.
  - `test_odd_names_come_out`: members `-x`, `a*b`, `q?`, `sp ace` come out with those names.
  - `test_members_outside_are_refused`: zip (written with `zipfile`) holding `../evil` and `/abs`: `extract_members`
    raises ValueError and nothing exists outside `D`; a tar with a link `l -> ../../etc` and `l/x` raises too.
  - `test_wrong_password_leaves_nothing`: encrypted zip, `passwords[A]="no"` → WrongPassword and `D` empty; `"S"` works.
  - `test_cancel_leaves_nothing`: a cancelled `Gio.Cancellable` → GLib error CANCELLED, `D` empty.
  - `test_open_copy_and_cache_cleaning`: `open_copy` path is under `cache_root()`, same bytes; `clean_cache(now=+2 days)`
    removes it; a fresh one stays.
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement**: `7z x -o<tmp beside dest> -aou -spd -bd -- PATH member…` (for a folder, `member` and
  `member/*` with `-r-`? — use the listing to pass the folder's own members explicitly, so no wildcard matching), check
  the listing for those members with `_check_7z_listing`, `_check_links` on the tmp, then move each top item into
  `dest_dir` with free names; tmp removed in `finally`.
- [ ] **Step 4: Run, OK.** **Step 5: Commit** `feat(files): take members out of archives`.

### Task 3: Changing archives

**Files:**
- Modify: `desktop/lumen_files_archive.py.in`
- Test: `tests/files/archive_write_test.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces (each raises `ReadOnly(Exception)` for a read-only archive; each replaces the archive atomically and calls
  `forget`):
  - `add(archive_uri, paths: list[str], inner_dir: str, cancellable=None) -> list[str]` (inner paths added; an existing
    name in `inner_dir` gets a free name).
  - `delete(archive_uri, inners: list[str], cancellable=None)`; `rename(archive_uri, inner, new_name, cancellable=None) -> str`;
    `move(archive_uri, inners, inner_dir, cancellable=None) -> list[str]`; `mkdir(archive_uri, inner_dir, name, cancellable=None) -> str`;
    `update(archive_uri, inner, path, cancellable=None)` (replace one member by the file at path).
  - `writable(archive_uri) -> bool` (format, not nested, folder writable).

- [ ] **Step 1: Failing tests** (for zip, 7z, tar, tar.gz, tar.zst where tools exist — a loop with `subTest`):
  - `test_add_into_a_folder`: `add(A, [p], "a/b")` → listing has `a/b/<name>` with p's bytes; existing names kept.
  - `test_add_a_clashing_name_gets_another`: adding `c.txt` into `a/b` twice gives `c (2).txt`.
  - `test_delete_rename_move_mkdir`: each reflected in a fresh `listing`; a renamed folder takes its children.
  - `test_update_replaces_one_member`.
  - `test_a_failed_change_leaves_the_archive`: patch the 7z runner to fail mid-way → archive bytes unchanged, no temp
    file left beside it.
  - `test_encrypted_stays_encrypted`: 7z `-pS -mhe=on` + `add` with `passwords` set → new member encrypted and names
    still hidden (a listing without password raises NeedPassword); zip `-pS` + `add` → `Encrypted = +` for the new one;
    without a known password `add` raises NeedPassword before writing.
  - `test_read_only_refuses`: a `.rar` fixture (`tests/files/data/probe.rar`, committed, a few hundred bytes),
    a nested archive and a single `.gz` raise ReadOnly; `writable` False.
  - `test_odd_names_go_in`: a file named `-a*?.txt` is added under that name.
- [ ] **Step 2: Run, see failures.**
- [ ] **Step 3: Implement**: zip/7z: copy the archive to `.<_TEMP>…` beside it, run `7z a|d|rn` on the copy
  (`7z a` from a staging folder laid out as `inner_dir/name` so the member path is right; encrypted: `-p` read from
  stdin with `-mem=AES256` for zip, `-mhe=on` for 7z with hidden names), then `os.replace`. Tars: read with `tarfile`,
  write a new tar to the temp with members changed (zstd through a `zstd -q -c` pipe), `os.replace`.
- [ ] **Step 4: Run, OK.** **Step 5: Commit** `feat(files): add, delete, rename and update inside archives`.

### Task 4: Going into archives in the window

**Files:**
- Modify: `desktop/lumen_files_list.py.in` (class `ArchiveFolder`), `desktop/lumen_files_window.py.in`
  (`Tab._go`, `Tab._activated`, `Window.open`, `Window._path`, `go_up`), `desktop/lumen-files.py.in` (command-line files)
- Test: `tests/files/run.sh` (new section "archives"), `tests/files/list_test.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `ArchiveFolder(uri, on_batch, on_done, on_change, on_gone)` with `load()`/`cancel()` as `Folder`; lists in a
  thread, batches of 500 `Entry` (content type from `Gio.content_type_guess(name)`, `uri=make_uri(...)`); watches the
  archive file with a `Gio.FileMonitor` and reloads on change; on NeedPassword calls `window.ask_password(archive_uri,
  wrong: bool, then)`; on the archive gone calls on_gone.
  `Window.ask_password(archive_uri, wrong, then)` — a modal dialog with a hidden entry; OK stores `passwords[...]` and
  calls `then()`; Cancel goes back to the archive's folder.

- [ ] **Step 1: Failing tests:** `list_test.py::test_archive_folder_lists_in_batches` (GLib main loop; a zip of 1 200
  files → 3 batches, then done); run.sh cases: double click on `t.zip` shows its members ("going into an archive shows
  what is in it"), the path bar has `t.zip` then a folder, Back returns to the folder with `t.zip` selected,
  `lumen-files --new-window t.zip` opens inside it, an encrypted `-mhe` 7z asks for the password and lists after it,
  a wrong one asks again saying so, rewriting the zip on disk reloads the tab.
- [ ] **Step 2: Run** `tests/files/run.sh $P` → the new cases fail.
- [ ] **Step 3: Implement.** `Tab._go`: `ArchiveFolder` when `split_uri(uri)`; `_activated`: an entry whose
  `is_archive(content_type)` (outside or inside an archive) navigates to `make_uri(entry.uri, "")`; `Window.open`: an
  archive file navigates into it; `_path` uses `chain()` for archive URIs; `go_up`/`go_back` use `parent_uri`.
  Disable search-in-subfolders, bookmarks, Properties' permissions, thumbnails for archive URIs.
- [ ] **Step 4: Run, OK.** **Step 5: Commit** `feat(files): go into archives as folders`.

### Task 5: Taking out from the window

**Files:**
- Modify: `desktop/lumen_files_window.py.in` (`transfer`, `dropped`, `_extract`, `context_menu`),
  `desktop/lumen_files_view.py.in` (`_drag_get`), `desktop/lumen_files_dialogs.py.in` (`Clipboard._get`)
- Test: `tests/files/run.sh`

**Interfaces:**
- Consumes: Tasks 2 and 4.
- Produces: `Window.take_out(tab, uris, folder)` — a `_run` job calling `extract_members`; `real_files(uris) -> list[str]`
  in `lumen_files_archive` (extracts into the cache for other programs, raises `TooBig` over `OUT_CAP`).

- [ ] **Step 1: Failing run.sh cases:** Ctrl+C on a member then Ctrl+V in a folder writes it; a drag of a folder member
  to the side bar's Home writes it with its contents; *Extract Here* on a member inside the archive writes beside the
  archive; *Extract to…* picks a folder; `xclip -o -t text/uri-list` after Ctrl+C gives a `file://` under the cache;
  Cut is not in the menu inside an archive.
- [ ] **Step 2: Run, fail.** **Step 3: Implement** — `transfer` with `lumen-archive:` sources calls `take_out`;
  `_drag_get`/`Clipboard._get` map such URIs through `real_files`, and on `TooBig` give nothing and say
  "It is too big to hand over: extract it first". **Step 4: Run, OK.** **Step 5: Commit**
  `feat(files): take files out of archives by copy, drag and Extract`.

### Task 6: Changing archives from the window

**Files:**
- Modify: `desktop/lumen_files_window.py.in` (`transfer`, `dropped`, `_delete`, `_trash`, `_rename`, `_new_folder`,
  `_new_file`, `context_menu`, `_update`), `desktop/lumen_files_view.py.in` (`drop_plan` for archive targets)
- Test: `tests/files/run.sh`

**Interfaces:**
- Consumes: Tasks 3–5.
- Produces: in an archive tab, paste/drop → `add` (cut from outside: originals deleted after success); Delete and the
  Trash key → confirm "Delete permanently from the archive?" → `delete`; F2 → `rename`; New Folder → `mkdir`; a drag
  inside one archive → `move`; a drop on an archive's icon outside → `add` into its root. Read-only archives: these
  actions insensitive, a drop says "This kind of archive can only be read". `ask_password` before writes that need it.

- [ ] **Step 1: Failing run.sh cases:** paste a file into `t.zip/a` → listed there; Delete on it + confirm → gone; F2
  renames; New Folder makes one; dropping a file on `t.zip`'s icon adds it at its root; on `p.rar` the bar says it can
  only be read and the archive's bytes are unchanged; cut outside + paste inside removes the original.
- [ ] **Step 2: Run, fail.** **Step 3: Implement.** **Step 4: Run, OK.** **Step 5: Commit**
  `feat(files): add, delete and rename inside archives from the window`.

### Task 7: Opening files from archives and writing edits back

**Files:**
- Modify: `desktop/lumen_files_window.py.in` (`_activated`, `_open_selected`, a bar in `Tab`, quit),
  `desktop/lumen-files.py.in` (`clean_cache()` at start, quit prompt)
- Test: `tests/files/run.sh`

**Interfaces:**
- Consumes: Tasks 2–3.
- Produces: `Opened` registry in the window module: `{cache path: (archive_uri, inner, mtime at extraction)}`, a
  `Gio.FileMonitor` per file; a change in a writable archive shows the tab bar "“%s” changed — Update in the archive /
  Ignore"; Update runs `update` as a job. Closing the last window with pending changes asks "Update “%(archive)s” with
  the changes to “%(file)s”?" (Update / Discard) for each.

- [ ] **Step 1: Failing run.sh cases:** double click on `t.zip/a/n.txt` opens it with the default app (a stand-in
  `.desktop` handler script that records its argument, as the suite does for mpv); writing to that path shows the bar;
  Update puts the new bytes in the zip; closing the window with a pending change asks; a member that is an archive
  goes into it instead of opening.
- [ ] **Step 2: Run, fail.** **Step 3: Implement.** **Step 4: Run, OK.** **Step 5: Commit**
  `feat(files): open files from archives and write edits back`.

### Task 8: Compress with a password

**Files:**
- Modify: `desktop/lumen_files_dialogs.py.in` (`compress_dialog`: a password entry, sensitive for `.zip`/`.7z` only),
  `desktop/lumen_files_ops.py.in` (`compress(uris, dest_uri, cancellable=None, password=None)`;
  `_compress_once` adds `-mem=AES256` for zip, `-mhe=on` for 7z, password on stdin)
- Test: `tests/files/archive_write_test.py::test_compress_with_a_password`, `tests/files/dialogs_test.py`

- [ ] **Step 1: Failing tests:** compressing with password "S" to `.zip` gives an archive whose members are
  `Encrypted = +` and that `7z x` with an empty stdin fails; to `.7z` the listing needs the password; the dialog's
  password entry is insensitive for `.tar.gz`. **Step 2: fail. Step 3: implement. Step 4: OK. Step 5: Commit**
  `feat(files): compress with a password`.

### Task 9: The default for archives, docs and install

**Files:**
- Modify: `data/lumen-files.desktop.in` (or the `.desktop` that ships: `MimeType=inode/directory;` + `ARCHIVE_TYPES`),
  `desktop/lumen_files_dbus.py.in` (`Default`: state version 2 `{"version": 2, "before": {mime: desktop_id|null}}`,
  version 1 read as `{"inode/directory": …}`; `set()` claims all, `unset()` gives each back),
  `docs/configuration.md`, `README.md`, `CLAUDE.md` (the archive tests), `po/es.po`
- Test: `tests/files/dbus_test.py`

- [ ] **Step 1: Failing tests:** `set()` then `unset()` restores `engrampa.desktop` for `application/zip` and the old
  folder handler for `inode/directory`; an old version-1 state file unsets the folder only; the shipped `.desktop`
  lists every type in `ARCHIVE_TYPES`.
- [ ] **Step 2: fail. Step 3: implement. Step 4: OK.**
- [ ] **Step 5:** `msgfmt -c po/es.po`; ruff (`--select E9,F,B904`); the whole `tests/files/run.sh $P`.
- [ ] **Step 6: Commit** `feat(files): lumen-files is the default for archives`; push; PR to `madkoding/lumen-wm`
  (`main`) with the PR body ending in the Claude Code line.
