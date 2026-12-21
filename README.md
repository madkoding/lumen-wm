> [!IMPORTANT]
> **This repository has moved.** The window manager now lives in
> [**lumen-session/lumen-wm**](https://github.com/lumen-session/lumen-wm), and each other part of Lumen has its own
> repository. To install the whole desktop, start at
> [**lumen-session/lumen-session**](https://github.com/lumen-session/lumen-session).
> This one is archived and gets no more changes.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/lumen-dark.svg">
    <img src="docs/logo/lumen-light.svg" alt="Lumen Window Manager" width="440">
  </picture>
</p>

<p align="center"><b>A light, fast window manager for X11 and Wayland, with a floating shelf and colour themes.</b><br>
A fork of <a href="http://openbox.org">Openbox</a>: same speed, themes and <code>rc.xml</code>, plus a dock, notifications, a start menu and one settings window.</p>

![Lumen's desktop: a terminal, a file manager and an editor over the shelf, with the pinned apps, the music player, the weather and the clock](docs/screenshots/hero.jpg)

## Features

| | |
| --- | --- |
| ![The start menu](docs/screenshots/start-menu.jpg) | ![Dragging a window to the top of the screen shows the snap layouts and the zone it will take](docs/screenshots/snap.jpg) |
| **Start menu.** Search apps and settings, browse by category, pinned and most used. The Super key opens it. | **Snap layouts.** Drag a window to the top of a monitor and drop it in a half, a third or a quarter. Works on any monitor size. |
| ![The pointer on the terminal's tile shows its two windows, one of them minimised](docs/screenshots/previews.jpg) | ![Three notification cards rising from the shelf](docs/screenshots/notifications.jpg) |
| **Window previews.** The pointer on a tile shows its windows, the minimised ones too. Click to bring one back. | **Notifications.** Cards in your theme's colours that rise from the shelf, with images and HTML parsed, and links shown as their page's preview. The bell keeps what is pending. |
| ![Maximised editor: round corners and a gap all around, above the shelf](docs/screenshots/maximized.jpg) | ![The wifi, volume and power menus](docs/screenshots/menus.jpg) |
| **Round corners, always.** Windows keep them when maximised, with a gap that leaves the shelf free. | **Shelf menus.** Wifi, volume, power and battery, plus music and weather islands that hide when they have nothing to show. |

The shelf also **hops** a tile while its app starts and marks the ones that call for you, takes **drag-to-reorder** pins, and
gives each web app installed from Chrome a tile of its own.

### One settings window

`lumen-settings` replaces the Openbox configuration tool: look, screens and wallpaper, shelf, shortcuts, mouse, sound,
Bluetooth, power, notifications, startup and more. It edits your `rc.xml` in place and keeps a backup of the original.

| | |
| --- | --- |
| ![Appearance: a live preview and the themes to choose from](docs/screenshots/settings-appearance.jpg) | ![Displays and wallpaper: drag the monitors, choose a picture for each or one across all](docs/screenshots/settings-displays.jpg) |
| ![The shelf: opacity, font, icons and what it shows](docs/screenshots/settings-taskbar.jpg) | ![Keyboard shortcuts](docs/screenshots/settings-shortcuts.jpg) |

### Effects

`lumen-compositor`, picom 12 with Lumen's changes, built with it, draws the windows (on X11):

| | |
| --- | --- |
| ![A file manager window blowing away as dust while it closes](docs/screenshots/dust.jpg) | ![An editor bending like a curtain while it is dragged by its title bar](docs/screenshots/curtain.jpg) |
| **Dust.** A closing window crumbles into dust from one side to the other, with what it showed until the last grain, and without a blank frame first. A new window comes in with a plain fade. | **Curtain.** A dragged window bends and ripples like cloth hanging from where you hold it, and settles back in a second when you let go (`wobbly-windows = true`). |

Minimising takes a window down to its tile in one animation, and dragged windows glide along evenly, behind the pointer
by a few milliseconds. On NVIDIA a 75 Hz monitor keeps its own pace beside a 60 Hz one, without tearing. The blur behind
the shelf, the shadows and the round corners come from it too; a picom 12 of your own gives those, but not the dust or
the curtain.

### Files

![lumen-files: the home folder with the icon sidebar and the breadcrumb](docs/screenshots/files.jpg)

`lumen-files` is Lumen's file manager: an icon sidebar, a breadcrumb, groups, previews on the space bar, undo,
folders that open when files are held over them, and your own picture on any folder. Each folder opens in a window
of its own, that comes back where you left it; a `.deb` or an AppImage dropped on `~/Applications` is installed. Archives
(`.zip`, `.7z`, `.rar`, tars, `.iso`) open as folders, to take files out, change them and put edits back, with
passwords: no Engrampa needed. `lumen-files --set-default` makes
it yours for folders, archives and "show in folder"; [more about it](docs/configuration.md).

### No XFCE needed

The session has its own programs where it used to borrow XFCE's: `lumen-settingsd` applies the look of GTK programs, the
keyboard and the pointers from the settings; `lumen-power` keeps the screen, suspends the computer, takes the power
button and warns of a low battery; `lumen-terminal`, `lumen-files`, `lumen-edit`, `lumen-tasks` (task manager) and
`lumen-shot` (screenshots and screen recordings) are the terminal, file manager, text editor, task manager and screenshot
tool. `lumen-notes` reads Markdown as formatted text and edits it on that same text, with a toolbar.
[More](docs/configuration.md#the-programs-of-the-session).

### Themes

Six themes of its own (Amber, Forest, Mocha, Nord, Paper, Tokyo) and eleven more that come along (Onyx, Onyx-Citrus,
Natura, Clearlooks…), and every Openbox theme works.
The shelf and the menus take their colours from the theme, with text at 4.5:1 contrast or better.
[See them all](docs/screenshots/shelf-themes.png).

### More of the shelf

- **Attention.** When a window asks for you, or its app sends a notification, its tile hops and keeps an orange mark
  until you use it; a window on another desktop shows up in the dock and a click takes you there.
- **A bell and Do Not Disturb.** The status island's bell counts what is pending and opens the list; click a card to
  go to the program that sent it. `lumen-notify --dnd toggle` lets only critical ones through.
- **Islands that appear when needed.** Music (any MPRIS player, with its cover and controls), weather (a script of
  yours prints it) and **Kitty**, the suite's desktop assistant, with a bar while she works.
- **Status icons and cable rates.** StatusNotifierItem apps live in the status island; with a network cable, it
  shows download and upload rates.
- **Your look, your pins.** Opacity, fonts, icon themes (Lucide, Papirus…), custom colours and a material (theme, dark
  or light); every setting writes to `rc.xml` and applies at once, with **Undo changes**.

### Screens and wallpaper

Each monitor can have its own wallpaper, the same one on all, or **one picture across all of them**, cut again when you
drag the monitors in the settings. Snap layouts and the gap around windows adapt to each monitor's shape: halves,
thirds and 1/4 + 1/2 + 1/4 on ultrawides, stacked layouts on portrait screens.

### The file manager, in more detail

- **Install by dropping.** A `.deb`, `.rpm`, Arch package or AppImage dropped on `~/Applications` is looked at, shows
  what it would add or remove, asks, and installs; an AppImage joins the start menu with its own name and icon. On Arch
  a `PKGBUILD` (or an AUR snapshot) is built there, after you have read it.
- **Archives are folders.** `.zip`, `.7z`, `.rar`, tars and `.iso` open in place; edit inside and put the changes back;
  make AES-256 `.zip` and `.7z` with a password. Passwords are kept in memory only.
- **Thumbnails and previews.** `lumen-thumbd` makes thumbnails for images, video, PDFs and more; the space bar previews.
- **Default for the system.** `lumen-files --set-default` takes folders, archives and "show in folder" from browsers.

### Capture and record

`lumen-shot` takes a region, a window or the full screen, then offers to keep it (Enter), copy it (Ctrl+C) or **record
it** (R) to `Videos/Screencasts`, with or without microphone and desktop sound (NVENC on NVIDIA).

### Also

- **A steady pointer**: `lumen-smoothmouse`, a system service, draws the pointer along the path of the mouse's reports
  and evens out the hand's jerks, so a line drawn with the mouse comes out straight.
- **X11 and Wayland**: one binary and one `rc.xml`. On Wayland it is a compositor with layer-shell, foreign-toplevel and
  XWayland. [See it](docs/screenshots/lumen-wayland.png).
- **Openbox compatible**: installs `lumen-wm` with an `openbox` command and reads `~/.config/openbox` when there is no
  `~/.config/lumen`. The shelf is off by default, so Lumen starts out as plain Openbox.

## Install

Lumen builds on any Linux with X11 (and wlroots 0.17 for Wayland). `tools/install-deps` installs what it needs with
your distribution's own package manager: Debian, Ubuntu and Mint (`apt`), Fedora and RHEL (`dnf`), openSUSE
(`zypper`), Arch, Manjaro and EndeavourOS (`pacman`). CI builds and tests it on Debian/Ubuntu, Fedora, Arch and openSUSE.

```sh
git clone https://github.com/madkoding/lumen-wm && cd lumen-wm
tools/install-deps build
meson setup build --prefix=/usr --sysconfdir=/etc
meson compile -C build && sudo meson install -C build
```

Or let an AI agent do it: [two prompts to copy and paste](docs/install-with-ai.md), one for only the dock and one for
the full suite.

<details>
<summary>As a package: Arch, Fedora, Debian</summary>

- **Arch** (and Manjaro, EndeavourOS…): `cd dist/arch && makepkg -si` builds `lumen-wm-git` from this repository.
- **Fedora** (and RHEL, Rocky, Alma…): the steps are at the top of [`dist/fedora/lumen-wm.spec`](dist/fedora/lumen-wm.spec)
  (`git archive`, `dnf builddep`, `rpmbuild -bb`).
- **Debian and Ubuntu**: `dpkg-buildpackage` with [`debian/`](debian/).
</details>

<details>
<summary>The packages by hand</summary>

`tools/install-deps` lists them for each distribution. On Fedora and openSUSE, the build's are meson's pkg-config names,
as `sudo dnf install 'pkgconfig(x11)' 'pkgconfig(pangocairo)' …`. On Debian and Ubuntu:

```sh
sudo apt-get install build-essential meson ninja-build pkg-config gettext \
  libglib2.0-dev libxml2-dev libpango1.0-dev libcairo2-dev libx11-dev libxft-dev \
  libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libsm-dev librsvg2-dev libimlib2-dev
```

On Arch:

```sh
sudo pacman -Syu --needed base-devel meson ninja gettext glib2 libxml2 pango cairo libx11 libxext \
  libxrandr libxinerama libxcursor libxkbcommon imlib2 librsvg libsm libice libxtst
```
</details>

<details>
<summary>Wayland</summary>

The build includes the Wayland backend when wlroots 0.17 is found, and skips it otherwise. Debian, Ubuntu 24.04 and
Fedora 44 (`wlroots0.17-devel`) have it, and `tools/install-deps build` installs it there; Arch's repositories have only newer
wlroots, so there Lumen is built for X11 alone.
</details>

## First run

Pick **Lumen** (or **Lumen (Wayland)**) in your display manager, or run `lumen-wm`. It runs on X11 when `DISPLAY` is set
and as a Wayland compositor otherwise; `LUMEN_BACKEND=x11` or `wayland` forces one.

For the desktop in the pictures, install what it uses and run `lumen-setup` once, as your user:

```sh
tools/install-deps desktop
lumen-setup
```

`lumen-setup` says what is still missing, by the names your distribution gives those packages. Not every one is in
every distribution: Fedora has no `xcape` (the Super key alone then does not open the start menu; a shortcut still
does), and Arch has `nitrogen`, which sets the wallpaper, in the AUR only.

It turns the shelf on with a terminal, a file manager and a browser pinned, picks Lumen-Mocha, puts the start menu on
the Super key, and writes the autostart, the menu and picom's configuration, using only what is installed. A
configuration of your own is left alone (`lumen-setup --force` replaces it and keeps copies). When Lumen was built with
`lumen-compositor` (it is, when picom's build dependencies are there), it starts that and picom isn't needed.

The steady pointer is a system service, off until you turn it on:
`sudo systemctl enable --now lumen-smoothmouse` (the Debian package turns it on itself).

By hand: set `<shelf><enabled>yes</enabled></shelf>` in `~/.config/lumen/rc.xml` (copy `/etc/xdg/openbox/rc.xml`) and run
`lumen-wm --reconfigure`.

## Documentation

- [Install with an AI agent](docs/install-with-ai.md): prompts to paste for only the dock or the full suite.
- [Configuration](docs/configuration.md): themes, pins, fonts and icons, menus, wifi, volume, power, music, weather,
  troubleshooting and every shelf option.
- [Shelf internals](doc/shelf.md), [screenshots for r/unixporn](doc/screenshots.md), [backends](docs/design/backends.md)
  and the [roadmap](docs/design/roadmap.md).
- Development: the contract tests in [`tests/contract`](tests/contract) check the same behaviour on X11 (`run.sh`) and
  Wayland (`run-wayland.sh`); [`tools/shelf-themes.sh`](tools/shelf-themes.sh) shoots every theme and checks contrast, and
  [`tools/readme-shots.sh`](tools/readme-shots.sh) takes the pictures above on a made-up desktop. Building from git:
  [`README.GIT`](README.GIT).
- [Kitties](https://github.com/madkoding/kitties) ships Lumen with the shelf already set up.

## Design

Lumen's look is based on [LumaUI](https://hub.simplyluma.com/developer/agents/design-with-lumaui.md), Luma's design
system: content sits in rounded **islands**, colours come from a few tokens with one accent per view, and text keeps at
least 4.5:1 contrast. Lumen reimplements that design in C on Openbox; it ships no Luma code, logos or artwork, and is not
affiliated with Luma or Openbox.

## License

Free software under the GNU General Public License, version 2 or (at your option) any later version: see
[`COPYING`](COPYING). Lumen is based on Openbox, Copyright (C) 2004 Mikael Magnusson and (C) 2002 Dana Jansens, and all
the contributors in [`AUTHORS`](AUTHORS); it keeps their notices, and its own changes, the shelf included, are released
under the same licence. Upstream: <http://openbox.org>.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
