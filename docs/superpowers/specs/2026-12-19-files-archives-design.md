# lumen-files handles archives (Engrampa no longer needed)

## Intent

The user wants Lumen's own way to work with compressed files, inside lumen-files, so that Engrampa (MATE's archive
manager, today the default for `.zip` and `.7z`) is no longer needed. Double-clicking an archive should show what is in
it, and from there everything Engrampa does: take out some or all of it, open one file, add, delete, rename, and work
with passwords. The user chose: everything inside lumen-files (not a separate `lumen-archive` window), with lumen-files'
own reader built on `7z` (not GVfs's read-only `archive://`, not FUSE mounts).

## Goals

1. **An archive is a folder.** A double click (or Enter) on an archive in lumen-files goes into it, in the same tab. The
   path bar shows the archive and the folders inside it (`Descargas › fotos.zip › 2024`); Back, Up and the path bar
   leave it. The views (icons, list, columns' sort and zoom), selection, keyboard, type-to-find and the filter of the
   current folder work as in any folder.
2. **Taking out.** Copy (Ctrl+C) then paste anywhere outside, drag out to another folder or to another program, and
   *Extract Here* / *Extract to…* on the selection or on the whole archive. Progress and Cancel through the existing job
   bar (`_run`, Progress). Name clashes follow what copying does today.
3. **Opening one file** inside: it is extracted alone into a private cache folder and opened with its default
   application. When it is an archive itself, lumen-files goes into it (archives inside archives).
4. **Edited files go back.** When a file opened from a writable archive is saved by its application, a bar in the tab
   says "*name* changed — Update in the archive / Ignore"; Update writes it back into the archive.
5. **Passwords.** An archive with encrypted contents (or encrypted names, which need the password just to list it) asks
   for the password in a dialog when it is needed; a wrong one asks again, saying so. The password is remembered for that
   archive until lumen-files quits, never written to disk. *Compress…* gets an optional password field: `.zip` uses
   AES-256, `.7z` also hides the names.
6. **Changing an archive** (`.zip`, `.7z`, `.tar` and compressed tars `.tar.gz/.tgz/.tar.bz2/.tar.xz/.tar.zst`):
   pasting or dropping files into an archive's folder adds them there; Delete removes entries (permanently, after
   asking, as there is no trash inside an archive); F2 renames; *New Folder* makes an empty folder. Each change is one job
   with progress, and the archive is replaced only when the change succeeded (written to a temporary file in the same
   folder, then renamed over it).
7. **Read-only formats** (`.rar`, `.iso`, `.cab`, `.deb`, `.rpm`, `.cpio`, `.jar` is zip so writable, and the rest 7z
   only reads): browsing, taking out and opening work; actions that change it are disabled, and a drop on it says "This
   kind of archive can only be read".
8. **lumen-files is the default** for archives: its `.desktop` declares the archive MIME types, `lumen-files
   --set-default` makes it the default for them too, and `lumen-files FILE.zip` (from a browser, the menu, `xdg-open`)
   opens a window inside that archive. Engrampa can then be uninstalled; nothing in Lumen uses it.

## Non-goals

- No search through an archive's subfolders (the current folder's filter is enough); global search skips archives.
- No thumbnails or content preview for files inside an archive: they show their type's icon.
- No "Recent" entries for files inside archives, and no bookmarks into archives.
- No multi-volume (`.7z.001`, `.part1.rar`) creation; reading them works where 7z reads them.
- Not writing `.rar` (no free tool can).
- No GVfs: other programs still see an archive as one file.

## Anti-goals (a failure even if it works)

- Extracting the whole archive to list it, or to take out one file.
- Writing anything outside the chosen destination: paths with `..`, absolute paths and links pointing outside are refused
  or kept inside, as `_resolves_inside` already does for *Extract Here*.
- A half-written archive: a failed or cancelled change must leave the original untouched.
- A frozen window: listing a big archive (100 000 entries), extracting and rewriting run off the main thread.
- Passwords on disk, in logs or on a command line (where `ps` shows them to every local user).

## Constraints

- Python 3 + GTK 3, like the rest of lumen-files; no new Python packages. `7z` (7-Zip; Debian `7zip`, Fedora `7zip`,
  Arch `7zip`, openSUSE `7zip`) is the one tool, already used and already optional; without it, archives show as files
  and a double click says 7z is needed (with the package name from `lumen_distro`). `tarfile` writes tars, as today.
  `.tar.zst` is written by piping through `zstd` where Python's `tarfile` has no zstd (3.13).
- 7z reads the password from its standard input when no `-p` is given (checked with 7-Zip 25.01: `echo secret | 7z x
  t.7z` extracts; a wrong one gives `Headers Error` / `Wrong password`), so the password always goes through stdin,
  never `-p`. An archive's need for one is found by running without it and with an empty stdin (7z then fails and says
  so), not by trying passwords.
- Distro-agnostic, as the rest of the suite (`lumen_distro`).
- Spanish strings in `po/es.po`; new files in `po/POTFILES.in`.
- Tests: unit tests in `tests/files/*_test.py` with real archives made in the test (zip, 7z with and without password,
  tar.gz, tar.zst, a rar fixture is not makeable — a small committed one is fine), and the GUI suite
  `tests/files/run.sh` (Xvfb) for going in, taking out by drag, opening, adding, deleting and the password dialog.

## Approaches considered

1. **GVfs `archive://`**: lumen-files lists through GIO, so this would show archives almost for free — but it is
   read-only, has no passwords, misses some rar, and is not installed everywhere. Everything else would still need 7z:
   two mechanisms. Rejected.
2. **Own reader on 7z (chosen)**: `7z l -slt` lists without extracting; a folder source like the existing `Recent`
   serves the listing; `7z x` with a file list takes out; `7z a/d/rn` (and `tarfile` for tars) change it. One mechanism
   for everything, one dependency that is already there.
3. **FUSE mount (`fuse-archive`, `archivemount`)**: an extra package on every distro and no password dialog. Rejected.

## Decisions

- **Addresses.** Inside an archive, an entry's URI is `lumen-archive:` + the archive's own URI percent-encoded as one
  segment + `/` + the path inside, e.g. `lumen-archive://file%3A%2F%2F%2Fhome%2Fm%2Fa.zip/2024/x.jpg`. Nested
  archives nest the same way (the inner archive's URI is itself a `lumen-archive:` URI). Helpers parse and build these;
  nothing else in lumen-files splits them by hand.
- **Listing** is read once per archive (keyed by path, size and mtime), parsed from `7z l -slt -ba`, into a tree with
  implied folders (an entry `a/b/c.txt` makes `a` and `a/b` even when the archive lists no folder entries). A change made
  by lumen-files, or the archive's file changing on disk, drops the cache and the open folder reloads.
- **The folder source** is a class with `Folder`'s interface (`load`, `cancel`, the on_batch/on_done/on_change/on_gone
  callbacks), chosen in `Tab._go` when the URI is a `lumen-archive:` one, as `Recent` is chosen today.
- **Taking out** extracts the selected entries (a folder with all below it) with one `7z x` into a temporary folder in
  the destination's own filesystem, then moves them into place with the usual clash handling.
- **Opened files** live in `~/.cache/lumen-files/archives/<hash of archive path>/<path inside>`, watched with
  `Gio.FileMonitor` while lumen-files runs; the folder is removed when lumen-files quits and stale ones (older than a
  day) at start.
- **Read-only** is decided by format (7z's "Type" in the listing), not by file permission; a writable format in a
  read-only folder is also read-only.

## Calls made after the builder check (the designer's, open to the user's correction)

- **What is an archive** is an explicit list of MIME types, matched exactly (not `Gio.content_type_is_a`, so `.docx`,
  `.odt`, `.epub`, `.apk`, `.jar` and other zip-based documents keep opening in their applications): `application/zip`,
  `x-7z-compressed`, `x-rar`/`vnd.rar`/`x-rar-compressed`, `x-tar`, the compressed tars (`x-compressed-tar`,
  `x-bzip-compressed-tar`, `x-xz-compressed-tar`, `x-zstd-compressed-tar`, `x-lzma-compressed-tar`), the single
  compressed files (`gzip`/`x-gzip`, `x-bzip2`, `x-xz`, `x-lzma`, `zstd`: one entry inside), `x-iso9660-image`/
  `x-cd-image`, `vnd.ms-cab-compressed`, `x-cpio`, `x-lha`, `x-arj`. `.deb` and `.rpm` stay packages (the Install
  dialog), AppImages stay programs. *Extract Here* keeps today's wider `can_extract`.
- **Edited files and quitting.** Closing the last window while a file taken from an archive changed and was not written
  back asks "Update *archive* with the changes to *file*?" (Update / Discard) before quitting. A file saved after
  lumen-files quit does not go back (as in Engrampa). The cache folder of opened files stays until the next start, which
  removes folders older than a day, so an editor that still has a file open does not lose it from under itself.
- **Archives inside archives are read-only**: browse, take out, open; no add, delete, rename or update.
- **Taking out to other programs.** Inside lumen-files (paste, drag to a folder, Extract) everything is a job off the
  main thread. A drag or Ctrl+C whose data another program asks for hands it real files: the selection is extracted to
  the cache when asked, with a cap of 200 MB; above it the drop is refused and the bar says to extract first.
- **Cut and move.** Cut is not offered inside an archive. Files cut outside and pasted into an archive are added, and the
  originals deleted only once the archive was written. Dropping outside files on an archive's folder or icon always
  adds (copy), whatever the modifier. A drag between folders of one writable archive moves there (`7z rn`; a tar
  rewrite).
- **Encrypted archives stay encrypted.** Adding, updating or making a folder in an archive that has encrypted entries
  uses its password (asked if not known yet), and for `.7z` with hidden names keeps them hidden (`-mhe=on`).
- **Defaults.** `lumen-files --set-default` claims the archive types above as well as folders, recording each one's
  previous default in its state file (a new format version, the old one read as folders only), and `--unset-default`
  gives each back. Users who ran it before run it once more; nothing changes defaults silently.

## Left to the builder

- The exact parsing of `7z -slt` output (and what 7z prints for encrypted entries and wrong passwords) — match on
  stable fields (`Path =`, `Folder =`, `Size =`, `Modified =`, `Encrypted =`, `Attributes =`), with `LC_ALL=C`.
- How rename and delete in compressed tars are done (rewrite through `tarfile` to a temp then rename is expected).
- Whether to keep a password in the process only (expected) and how to clear it.
- How dropping onto an archive's *icon* (not into its folder) behaves: expected to add into its root, as Engrampa
  does, for writable formats.
