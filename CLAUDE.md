# CLAUDE.md

## Repository

- This is a fork (formerly `madkoding/openbox`): `madkoding/lumen-wm`. Branches, pushes and pull requests always target
  `madkoding/lumen-wm` (base `main`), **never** the upstream Openbox repository.
- The project is **Lumen Window Manager** ("Lumen" for short), based on Openbox. It installs as `lumen-wm` (package
  and binary) with an `openbox` symlink, and reads `~/.config/lumen` before `~/.config/openbox`. Source dirs,
  theme dirs (`openbox-3`), XML root nodes and X properties keep the Openbox names.
- The look is based on LumaUI (https://hub.simplyluma.com/developer/agents/design-with-lumaui.md); keep that
  credit in the README when touching branding.
- X11 and Wayland: the core is moving behind `openbox/backend.h` (plan and steps in `docs/design/backends.md`).
  Don't add new Xlib calls to core files; put them in the X11 backend.
- `subprojects/picom` is picom 12.5 with Lumen's changes, built as `lumen-compositor` (`subprojects/picom/LUMEN.md` says
  what changed; keep it up to date). `tools/lumen-smoothmouse` is the pointer's stabilizer, a system service.
- Commits and pull request titles are semantic (`feat(shelf): …`, `fix(menu): …`, `docs: …`).

## Checks

- Build: `meson setup build --prefix=$PREFIX && meson install -C build` (`meson test -C build` runs the unit
  tests).
- Window manager behaviour: `tests/contract/run.sh $PREFIX` (after the build above)
  runs the contract cases (`tests/contract/`) on Xvfb. Every refactor towards the Wayland backend keeps
  them green; a new behaviour gets a case first.
- Status icons (`openbox/tray.c`): `tests/tray/run.sh $PREFIX`, on a session bus of its own.
- The shelf's transparency: `tests/shelf/run.sh $PREFIX` (needs picom); its marks for attention and notifications:
  `tests/shelf/attention.sh $PREFIX`; the windows over a tile: `tests/shelf/preview.sh $PREFIX` (needs picom);
  the weather's lines against the clock's: `tests/shelf/weather.sh $PREFIX`; the room it keeps on several
  monitors: `tests/shelf/monitors.sh $PREFIX`.
- The settings window (`desktop/lumen-settings.py.in` and its `lumen_*` modules): `tests/settings/run.sh $PREFIX`
  (`SHOTS=dir` keeps a picture of each page).
- The start menu, the wallpaper and the player's script, in `desktop/`: `tests/desktop/run.sh $PREFIX`.
- The programs that replace XFCE's, each on Xvfb: `tests/settingsd/run.sh $PREFIX` (needs `xset`), `tests/power/run.sh $PREFIX`,
  `tests/terminal/run.sh $PREFIX` (needs `gir1.2-vte-2.91`), `tests/shot/run.sh $PREFIX` (needs `xclip`, `xterm`),
  `tests/tasks/run.sh $PREFIX`, `tests/edit/run.sh $PREFIX` (needs `gir1.2-gtksource-4`), `tests/notes/run.sh $PREFIX` (Markdown: `desktop/lumen_md.py.in`), `tests/thumbd/run.sh $PREFIX`. CI runs all of them but `edit`
  (Ctrl+S through xdotool is flaky); the file manager's (`tests/files/run.sh $PREFIX`; `KEEP_LOG=file` keeps the program's stderr) is not in CI; its archives
  (`desktop/lumen_files_archive.py.in`, needs `7z`): `tests/files/archive_{read,out,write}_test.py`. Its AUR builds (`desktop/lumen_aur.py.in`): `tests/files/aur_test.py`, and `tests/files/aur_arch.sh /usr USER` in CI's Arch container (as root).
- The first setup (`desktop/lumen-setup.py.in`): `tests/setup/run.sh $PREFIX`.
- The pointer's stabilizer: `tests/smoothmouse/run.sh $PREFIX` (as root: it makes test mice through uinput).
- The pictures of the README: `tools/readme-shots.sh $PREFIX` (a made-up desktop on Xvfb; `ONLY="hero snap"` shoots some).
- Snap layouts and the gap around maximised windows (`openbox/snap.c`): `tests/snap/run.sh $PREFIX` (the zones alone:
  `meson test -C build`).
- Notifications (`desktop/lumen-notify.py.in`): `tests/notify/run.sh $PREFIX` (its position over the shelf needs picom; HTML in them: `markup_test.py`; links and their pages, `desktop/lumen_link.py.in`: `link_test.py`).
- The compositor's partial repaints (`use-damage`) under the curtain wobble and the dust:
  `tests/compositor/damage.sh $PREFIX` (Xvfb with Mesa's GLX; `KEEP=dir` keeps the screenshots).
- Beyond Debian: `tools/install-deps [build] [desktop] [tests]` installs the packages on Debian/Ubuntu, Fedora,
  openSUSE and Arch; `desktop/lumen_distro.py.in` is what the programs know of each (package names, package files).
  `.github/workflows/distros.yml` builds and tests in their containers, and the packages of `dist/`. A new runtime
  dependency goes in `tools/install-deps` (and in `_NAMES` of `lumen_distro` when lumen-setup suggests it) for every family.
- Shelf and menus: `tools/shelf-themes.sh $PREFIX` shoots every bundled theme and checks contrast;
  `COMPOSITOR=1` runs picom so the menus take the cairo path. CI runs it
  (`.github/workflows/shelf-themes.yml`).
