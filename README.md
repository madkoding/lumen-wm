<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/lumen-dark.svg">
    <img src="docs/logo/lumen-light.svg" alt="Lumen Window Manager" width="440">
  </picture>
</p>

# Lumen Window Manager

**A light and fast window manager for X11 and Wayland, with colour themes and a floating shelf.** Lumen is a
heavily modified fork of [Openbox](http://openbox.org): it keeps Openbox's speed, themes and `rc.xml`, and adds a
dock, a music player, the weather and a status area with wifi, volume and power menus.

![Lumen's desktop: a file manager, a terminal and an editor over the shelf, which holds the pinned applications, the music player, the weather and the clock](docs/screenshots/desktop.png)

*Lumen on X11 with its Lumen-Mocha theme, Sansation, Papirus and the [picom example](desktop/examples/picom.conf).*

| Start menu | Windows over a tile |
| --- | --- |
| ![The start menu: search, categories, pinned and most used applications](docs/screenshots/start-menu.png) | ![The pointer on the terminal's tile shows pictures of its two windows, one of them minimised](docs/screenshots/previews.png) |

<details>
<summary>On Wayland</summary>

![Lumen on Wayland: the launcher menu open over the shelf, with a terminal and an editor](docs/screenshots/lumen-wayland.png)

*The shelf's launcher menu, foot and Mousepad, with the Onyx theme.*

</details>

## Features

- **One settings window** (`lumen-settings`) for the look, the screens, the taskbar, shortcuts and the rest.
- 🚀 **Dock**: pinned apps and open windows; click to open, focus or minimise, drag to reorder. Web apps installed
  from Chrome get a tile of their own.
- 🪄 **Snap layouts**: drag a window to the top of a monitor and drop it into a half, a third or a quarter.
- 🖼️ **Window previews** (X11): the pointer on a tile shows pictures of its windows, the minimised ones too.
- 🔔 **Attention**: a tile hops while its app starts, and is marked when the app calls for you or sends a notification.
- 🎵 **Music player** and ⛅ **weather**, fed by small scripts; each hides while it has nothing to show.
- 🕒 **Status area**: clock, date, tray icons, network speed, and wifi, volume, power and battery menus.
- 🎨 **Follows your theme**: the shelf and the rounded menus take the colours of your Openbox theme.
- 💬 **Notifications** (X11): cards in your theme's colours that rise from the taskbar.
- 🧭 **Start menu** and **wallpaper** for X11, with six themes of its own (Amber, Forest, Mocha, Nord, Paper, Tokyo).
  [See every theme](docs/screenshots/shelf-themes.png).
- ✨ **Effects** (X11, with picom 12): blur behind the shelf, shadows, round corners and window animations.
- 🪟 **X11 and Wayland**: one binary, one `rc.xml`; layer-shell, foreign-toplevel and XWayland on Wayland.
- 🧩 **Openbox compatible**: installs `lumen-wm` with an `openbox` command, and reads `~/.config/openbox` when
  `~/.config/lumen` is missing. The shelf is off by default, so Lumen starts out as plain Openbox.

## Install

On Debian or Ubuntu:

```sh
sudo apt-get install build-essential meson ninja-build pkg-config gettext \
  libglib2.0-dev libxml2-dev libpango1.0-dev libcairo2-dev libx11-dev libxft-dev \
  libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libsm-dev librsvg2-dev libimlib2-dev
# Wayland (optional): wlroots 0.17
sudo apt-get install libwlroots-dev libwayland-dev wayland-protocols libxkbcommon-dev \
  libxcb-icccm4-dev libxcb-ewmh-dev

git clone https://github.com/madkoding/lumen-wm && cd lumen-wm
meson setup build --prefix=/usr --sysconfdir=/etc
meson compile -C build && sudo meson install -C build
```

## Run

Pick **Lumen** or **Lumen (Wayland)** in your display manager, or run `lumen-wm`. It runs on X11 when `DISPLAY`
is set and as a Wayland compositor otherwise; `LUMEN_BACKEND=x11` or `wayland` forces one.

## First setup

For the desktop of the picture above, on X11, install what it uses and run `lumen-setup` once, as your user:

```sh
sudo apt-get install picom nitrogen xfce4-settings xcape xdotool thunar xfce4-terminal \
  papirus-icon-theme python3-gi gir1.2-gtk-3.0
lumen-setup
```

It turns on the shelf with a terminal, a file manager and a browser pinned, picks the Lumen-Mocha theme, puts the
start menu on the Super key and writes the autostart, the menu and picom's configuration. It uses only what is
installed, and leaves a configuration of your own alone (`lumen-setup --force` replaces it, keeping copies).

### By hand

Turn the shelf on in `~/.config/lumen/rc.xml` (copy `/etc/xdg/openbox/rc.xml` if you don't have it) and apply:

```xml
<shelf>
  <enabled>yes</enabled>
</shelf>
```

```sh
lumen-wm --reconfigure
```

## Documentation

- [Configuration](docs/configuration.md): themes, pins, fonts and icons, menus, wifi, volume, power, music,
  weather, troubleshooting and every shelf option.
- [Shelf internals](doc/shelf.md) and [screenshots for r/unixporn](doc/screenshots.md).
- [X11 and Wayland backends](docs/design/backends.md) and the [roadmap](docs/design/roadmap.md).
- Development: the contract tests in [`tests/contract`](tests/contract) check the same behaviour on X11
  (`run.sh`) and Wayland (`run-wayland.sh`); [`tools/shelf-themes.sh`](tools/shelf-themes.sh) shoots every
  theme and checks contrast. Building from git: [`README.GIT`](README.GIT).
- [Kitties](https://github.com/madkoding/kitties) ships Lumen with the shelf already set up.

## Design

Lumen's look is based on [LumaUI](https://hub.simplyluma.com/developer/agents/design-with-lumaui.md), Luma's
design system: content sits in rounded **islands**, colours come from a few tokens with one accent per view, and
text keeps at least 4.5:1 contrast.

## License and credits

Lumen is based on Openbox and, like it, is free software under the GNU General Public License, version 2 or
(at your option) any later version. See [`COPYING`](COPYING). Lumen keeps the original copyright notices and
[`AUTHORS`](AUTHORS), and its own changes, the shelf included, are released under the same licence.

- Openbox: Copyright (C) 2004 Mikael Magnusson, Copyright (C) 2002 Dana Jansens, and all the contributors in
  `AUTHORS`. Upstream: <http://openbox.org>.
- Design: Lumen's look (islands, menus, colour tokens and contrast) is based on
  [LumaUI](https://hub.simplyluma.com/developer/agents/design-with-lumaui.md), Luma's design system. Lumen reimplements that design in C on Openbox; it does not ship Luma
  code, logos or artwork. Lumen is not affiliated with Luma or Openbox.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the
implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
