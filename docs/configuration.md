# Configuring Lumen

Everything lives in `~/.config/lumen/rc.xml` (Lumen falls back to `~/.config/openbox/rc.xml`). If you don't
have one, copy `/etc/xdg/openbox/rc.xml`. The shelf options go inside `<shelf>`; after a change, run
`lumen-wm --reconfigure`. The same file works on X11 and on Wayland.

How the shelf is built (sizes, islands, drawing without a compositor) is in [`doc/shelf.md`](../doc/shelf.md).

## The settings window

`lumen-settings` holds it all in one window, in the theme's colours: appearance, wallpaper, displays,
windows, desktops, the taskbar, keyboard shortcuts and mouse actions, application rules, keyboard and
mouse, sound, Bluetooth, power, notifications, **Kitty** (the desktop assistant: whether she lives in the taskbar, her
emergency key and the model server she talks to; it edits her `~/.config/kitty/config.toml` and tells a running
Kitty to read it again), startup programs and default applications, and an
**Advanced** page with `rc.xml` itself. `lumen-settings taskbar` opens a given page.

Changes apply at once. **Undo changes** puts `rc.xml` back as it was when the window opened, and the
first change ever keeps a copy in `rc.xml.antes-ajustes`. A page that needs a program you do not have
says which: it uses `xrandr`, `nitrogen`, `wpctl`, `bluetoothctl`, `xinput` and, if present, `wmctrl` and `xdpyinfo` (to number the screens as the wallpaper does). Everything below can also be written by hand.

With more than one monitor, **Displays and wallpaper** can give each its own picture, the same one to all, or
**one across all**: the picture is fitted to the whole arrangement and each screen gets its part, cut again when
you move them. The parts are kept in `~/.local/share/lumen-wm/span/`.

**Work environment** drives the `work` command where it is installed (work applications run apart from your own
files): turning it on adds its window rules (`<mark>`, its desktop) and its menu, and sets the hours of its
`work-start.timer` and `work-stop.timer`. What it opens and when is kept in `~/.config/lumen/work.conf`.

## Make it yours

### Pick a look

The shelf takes the colours of your window theme. Change the theme (for example with `obconf`) and the shelf
changes with it. These are the themes that come with Lumen:

![The shelf under each bundled theme](screenshots/shelf-themes.png)

If you prefer fixed colours, choose a material:

```xml
<material>dark</material>    <!-- theme (default) | dark | light -->
```

Or use your own colours. Fill in any of them and leave the rest empty:

```xml
<colors>
  <body>#21252b</body>      <!-- the background of the islands -->
  <text>#e7e9e8</text>      <!-- the text and icons -->
  <hover>#3a3f47</hover>    <!-- the tile under the mouse -->
  <accent>#7aa2f7</accent>  <!-- the mark under the focused app -->
</colors>
```

To see the desktop through the islands, lower their opacity (in percent; it needs a compositor):

```xml
<opacity>70</opacity>
```

picom can blur what shows through. Behind each island there is an empty window of class `lumen-backdrop` to aim it
at, so that nothing else is blurred, not even the islands' shadows. In `picom.conf`, with the `glx` backend:

```
blur-method = "dual_kawase";
blur-strength = 6;
blur-background-exclude = [ "class_g != 'lumen-backdrop'" ];
corner-radius-rules = [ "16:class_g = 'lumen-backdrop'" ];
```

If a theme's colour would be hard to read, the shelf picks black or white instead.

The outline Alt-Tab draws around the next window also comes from the theme. Set these in its `themerc`
(they default to white on black):

```
focus.cycle.border.color: #7aa2f7
focus.cycle.bg.color: #21252b
```

### Pin your apps

Right click any open app in the dock and choose **Pin to dock**. Choose **Unpin from dock** to remove it.
A web app installed from the browser has a tile of its own, and can be pinned like any other.
Drag a pinned app onto another to change the order.

To keep your pins after a restart, tell the shelf where to save them:

```xml
<pinsFile>~/.config/lumen/pins</pinsFile>
```

You can also list them by hand:

```xml
<pins>
  <pin>
    <name>Files</name>
    <icon>system-file-manager</icon>  <!-- an icon name, or the path to an image -->
    <command>pcmanfm</command>        <!-- what runs when you click it -->
  </pin>
</pins>
```

Clicking a pin opens the app, and its icon hops until it has a window, for half a minute at most. If it is already open, the click brings it to the front, and a second click
minimises it. To have another one, right click it and choose **New window**; an application that only runs once
shows the window it has.

### Snap layouts
Drag a window to the top of a monitor and a bar of layouts appears there. Move onto a part of a drawing to see where
the window would go, and let go to put it there. Dragged away again, it gets its own size back. The layouts depend on
the monitor's shape: halves, 2/3 + 1/3 and a half with two quarters; thirds and 1/4 + 1/2 + 1/4 too on very wide ones
(twice as wide as tall); stacked ones on portrait monitors. Each has the whole screen as well, which is an ordinary
maximise.

```xml
<snap>
  <enabled>yes</enabled>  <!-- no: no bar -->
  <gap>8</gap>            <!-- kept around maximised and snapped windows; 0 for none -->
</snap>
```

### See an app's windows

Leave the pointer on an open app for a moment and its windows show above it, the minimised ones too. Click one to go
to it. `<previews>no</previews>` turns this off.

On X11 the pictures need a compositor such as picom; a minimised window shows as it was when you minimised it. Without
one, on Wayland, and for a window minimised since before Lumen started, its icon and title show instead.

### Fonts and icons

```xml
<font>Sansation</font>        <!-- any font installed on your system; empty = the default -->
<iconTheme>Papirus</iconTheme> <!-- the icon theme to look up pin icons in -->
```

### Menus

When the shelf is on, every menu gets rounded corners and more space. With a compositor running (picom,
xcompmgr…), the corners are smooth and there is a soft shadow. Without one, the corners still round but less
smoothly.

![The shelf menus under each bundled theme](screenshots/shelf-themes-menus.png)

```xml
<menuRadius>12</menuRadius>    <!-- how round the corners are; 0 = square -->
<menuPadding>8</menuPadding>   <!-- space around and inside the menus -->
```

## Optional extras

Each extra is a small section inside `<shelf>`. They use common tools (`nmcli`, `wpctl`, `playerctl`), so
install those first.

**Wifi, volume and battery work out of the box.** With the shelf on, Lumen shows the wifi signal (`nmcli`), the
volume (`wpctl`, PipeWire; `pactl` when there is no `wpctl`) and the battery charge as percentages under their icons, without any of the sections
below. Add a section only to use other commands; `<battery>no</battery>` hides the battery. A machine with no
wireless card shows no wifi icon, unless `<network>` gives a `<list>`.

**A wired network shows its speed.** While a cable is connected there is a network icon with the download and upload
rates beside it; click it for the interface, the link speed and the address. `<lan>no</lan>` hides it.

**Applications put their status icons there too** (Discord, Steam, Unity Hub, Bluetooth…), beside the clock. Left click
opens the application, right click its menu. Lumen shows the ones that use the StatusNotifierItem protocol, what
KDE, Qt, Electron and libappindicator speak; old applications that only know the XEmbed tray need a separate one, such as
`stalonetray`. `<tray>no</tray>` turns it off, for instance to use another panel's.

### Wifi

Click the wifi icon to see nearby networks and connect to one. The default is the `<list>` and `<connect>`
below; add `<secured>` and `<password>` to join networks with a password.

```xml
<network>
  <list>nmcli -t -f IN-USE,SIGNAL,SECURITY,SSID dev wifi</list>
  <connect>nmcli dev wifi connect %s</connect>
  <secured>nmcli dev wifi connect %s password %p</secured>
  <password>zenity --entry --hide-text --text=Password</password>
</network>
```

For networks with a password, it asks you for it in a small window. The password is passed to `nmcli` on its
command line, so other users of the machine could see it while it connects.

### Volume

Click for a menu, scroll to change the volume, middle click to mute. The default reads the level with
`wpctl get-volume`; this example uses `pamixer` instead.

```xml
<volume>
  <level>pamixer --get-volume-human</level>
  <up>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+</up>
  <down>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-</down>
  <toggle>wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle</toggle>
</volume>
```

### The programs of the session

Lumen does not need XFCE: its own programs do what XFCE's did.

- `lumen-settingsd` applies what Lumen Settings keeps in `~/.config/lumen/settings.json`: the theme, icons, cursor
  and fonts of GTK programs (it is the XSETTINGS manager, so a change reaches the programs that are open), the
  keyboard (repeat, layout, Num Lock) and the pointers (speed, left-handed, natural scrolling; needs `xinput`). What
  XFCE had set (`~/.config/xfce4/xfconf`) is taken over the first time. Only one settings manager can run: stop
  `xfsettingsd` first.
- `lumen-power` sets the screen to go black and the monitors to sleep (`xset`), suspends after the minutes in the Power
  page, takes the power button from logind (bind `XF86PowerOff` to `lumen-power --button`; `lumen-setup` does) and
  answers for `org.freedesktop.ScreenSaver`, so that a video player can keep the screen on. It tells when the
  battery is at 15 % and 5 % (needs `upower`).
- `lumen-terminal`: a window for each terminal, in the theme's colours and the fixed-width font of the settings;
  `-e COMMAND`, `--working-directory`, `--title`, `--hold`. Ctrl+Shift+C and V copy and paste, Ctrl+click opens a link.
  It needs VTE for GTK 3 (`gir1.2-vte-2.91` on Debian, `vte291` on Fedora, `vte3` on Arch). On Debian and Ubuntu,
  `sudo update-alternatives --set x-terminal-emulator /usr/bin/lumen-terminal` makes it the system's.
- `lumen-thumbd` makes the thumbnails of the shared cache (the service tumbler was): it runs the programs that
  `/usr/share/thumbnailers/*.thumbnailer` name and is started by D-Bus when `lumen-files` asks. Copy
  `/usr/share/doc/lumen-wm/examples/org.freedesktop.thumbnails.Thumbnailer1.service` to
  `/usr/share/dbus-1/services/` once tumbler is gone. Drives that come in are mounted by `lumen-settingsd`
  (`/automount` = `false` in the `removable` channel turns it off).
- `lumen-notes` opens Markdown (`.md`) to be read: only the text, formatted, with its pictures (local ones; nothing is
  downloaded), tables, links that open on a click and task boxes that tick. Ctrl+E (or the pencil) edits on that same
  text: Markdown's signs show on the cursor's line only, and a toolbar adds headings, bold, italic, strikethrough,
  code, links, pictures, lists, tasks, quotes, code blocks and separators (Ctrl+B, Ctrl+I, Ctrl+K). It saves plain
  Markdown and keeps the encoding, line ends and mode. It is the default for Markdown; *Default applications* in
  lumen-settings changes that.
- `lumen-edit` (a window for each file; keeps encoding, line ends and mode), `lumen-tasks` and `lumen-shot` (`--region`,
  `--full`, `--window`, `--delay`; saved in `Pictures/Screenshots` and copied). After a drag (or a click, for the whole
  monitor) `lumen-shot` shows a bar: keep the picture (Enter), copy it (Ctrl+C) or record that part of the screen (R) to
  `Videos/Screencasts`, with the microphone and the desktop's sound or without (remembered in
  `~/.config/lumen/shot.json`). Running it again while it records stops the recording. Recording needs `ffmpeg` (it
  uses NVENC when there is an NVIDIA card), the sound `pactl`.

### Power and battery

```xml
<power>
  <item><name>Log out</name><command>lumen-wm --exit</command></item>
  <item><name>Restart</name><command>systemctl reboot</command></item>
  <item><name>Shut down</name><command>systemctl poweroff</command></item>
</power>
<battery>yes</battery>   <!-- the default; only appears on machines with a battery -->
```

### Music player

The player shows what your music app is playing, whichever it is (it has to support MPRIS; most do, browsers too).
Lumen installs `lumen-media` for it, which needs `playerctl`, and `curl` and ImageMagick for the covers. Any other
program will do: it prints the status, the title, the artist and the cover's file, one a line.

```xml
<media>
  <command>lumen-media</command>
  <previous>lumen-media previous</previous>
  <toggle>lumen-media play-pause</toggle>
  <next>lumen-media next</next>
  <interval>2</interval>
</media>
```

### Start menu

`lumen-start` is a start menu with a search, categories, pinned applications and the session's buttons, in the
colours of your theme. Each call opens or closes it. It is for X11, and needs `python3-gi` and `gir1.2-gtk-3.0`.

```xml
<launcher>lumen-start</launcher>   <!-- inside <shelf>; the right button still opens the old menu -->
```

```xml
<keybind key="C-A-space">          <!-- inside <keyboard> -->
  <action name="Execute"><command>lumen-start</command></action>
</keybind>
```

Run `lumen-start --daemon &` from your autostart so that it opens at once. With `xcape` a tap on the Super key opens
it too: see the [example](../desktop/examples/autostart). The right button on an application pins it to Home.

### Notifications

`lumen-notify` shows the notifications in the colours of your theme. The cards rise from the taskbar, over its clock
and status icons; with the shelf off or solid, from the bottom centre of the screen. The pointer over a card stops its
time, critical ones stay until closed, and a volume or brightness one is updated in place. It is for X11, and needs
`python3-gi`, `python3-gi-cairo` and `gir1.2-gtk-3.0`; finding the clock also needs `xwininfo`. With a compositor the
cards are as translucent as the taskbar, and blurred.

A bell among the status icons (with `<tray>` on) counts what is pending. A click on it opens the list, to dismiss
them one by one or all at once. A click on a notification, on its card or in the list, goes to the program that sent it
(with `xdotool` installed). One that offers to be opened stays open for its program until you click or dismiss it.

Run `lumen-notify &` from your autostart, and no other notification daemon. If one is installed, D-Bus may
start it for a notification sent before `lumen-notify` runs: copy the
[service file](../desktop/examples/org.freedesktop.Notifications.service) to `~/.local/share/dbus-1/services/`. `lumen-notify --dnd toggle` switches "do
not disturb", when only critical ones show. The list keeps the last 50 until you log out; volume and brightness ones
are not kept. HTML from web apps is shown as text, with a
thumbnail for a picture that is a local file or comes inside the
message; video and sound are only named, and a picture on the web is not downloaded.

A link in a notification shows as what it leads to, as chats show it: the page's picture, site, title and description
(its Open Graph, or else its title), in place of the link itself. A click on it opens the link. Only the first link of
each notification is read, over http or https, and only from hosts on the internet: a link to this machine or its
network is left as it is (`LUMEN_LINK_ALLOW="host …"` in lumen-notify's environment names hosts that are read anyway).
Reading a link tells its site that someone opened it, as a chat's preview does.

### Files

`lumen-files` is a file manager in the colours of your theme: an icon sidebar, the files on a ground that is translucent with picom (which needs
its blur rule, as in the [example](../desktop/examples/picom.conf)), a grid or a list grouped by kind, date or size,
a preview on the space bar, search as you type and undo, with Nautilus's keys (but with a window for each folder instead
of tabs). It needs `python3-gi` and
`gir1.2-gtk-3.0`; `tumbler` for thumbnails, `mpv` for videos and `7z` for archives are optional.

A new window opens as big as, and where, the last one was left.

Dropping a package of the system's own (a `.deb` on Debian and Ubuntu, an `.rpm` on Fedora and openSUSE, a
`.pkg.tar.zst` on Arch) or an AppImage on `~/Applications` installs it, after asking: the package with `apt-get`, `dnf`,
`zypper` or `pacman`, as administrator (through `pkexec`, or `sudo`), leaving a link to its application there; the AppImage is moved there, allowed
to run and added to the start menu. In that folder applications show by their name alone, and a double click runs them.

An AppImage is looked at first: an empty file, a web page saved by mistake or a download that did not finish is not
installed, and the window says to download it again. Its entry in the start menu takes the name, icon, categories and
kinds of files of the AppImage's own `.desktop` file, read with `unsquashfs` (from `squashfs-tools`, which `lumen-setup`
offers) without running anything of it; without `unsquashfs` the entry has the file's name and a plain icon. One whose
runtime needs FUSE 2, where the system has only FUSE 3, runs extracted (`APPIMAGE_EXTRACT_AND_RUN=1`). AppImages copied
into `~/Applications` by hand join the start menu when the folder is opened.

Before a package is installed, its window says what else comes with it and what it would remove (on Debian and Arch;
on Fedora and openSUSE, which can't tell without being administrator, the installed packages it says it conflicts
with). Nothing is removed unless you tick *Remove them to install it*. Its optional dependencies not installed yet show
with boxes: Debian's Recommends and the weak dependencies rpm recommends ticked, as they were installed before, the
suggested ones and Arch's optdepends not. The ticked ones are installed with it, as dependencies.

On Arch, a `PKGBUILD`, a folder with one (a `git clone` of an AUR package) or the AUR's snapshot of one (the `.tar.gz`
of its page) dropped on `~/Applications` is built and installed. Its `.SRCINFO` (or, lacking it, the PKGBUILD's
arrays, read without running anything) says what it needs: what isn't installed comes from the repositories, or else
from the AUR (aur.archlinux.org, asked only then). Each PKGBUILD shows in a tab, with its install script and its
local files; *Build and Install* stays off until every tab was seen. Then the repositories' packages are installed as
dependencies, the AUR ones are built with `makepkg` as you, in `~/.cache/lumen-files/aur`, those that others need
first, and each group is installed with `pacman -U` (the AUR dependencies as dependencies). It needs `base-devel`.

Archives are folders in `lumen-files`, in place of Engrampa (it needs `7z`, from `7zip` or `p7zip-full`; `zstd` to
write `.tar.zst`). A double click on a `.zip`, `.7z`, `.rar`, a tar (`.tar.gz`, `.tar.xz`, `.tar.bz2`, `.tar.zst`), an
`.iso` or a single compressed file goes into it, with the archive in the path bar; Up and Back leave it. What is in
it is taken out by Copy and Paste, a drag to a folder or another program, *Extract Here* and *Extract To…*; it
changes by Paste, a drop (also on the archive's icon), F2, New Folder and Delete (asked first: it can't be undone).
A file opened from an archive is a copy in `~/.cache/lumen-files/archives` (gone after a day); once it changes, a
bar offers to put it back, and quitting asks about the changes not put back. Archives with a password ask for it,
again if it was wrong; it is kept in memory until `lumen-files` quits, never written anywhere. *Compress…* makes a
`.zip` (AES-256) or `.7z` (its names hidden too) with a password if one is typed. These can only be read: `.rar`,
`.iso`, `.cab`, `.cpio`, `.lha`, `.arj`, single compressed files, archives inside archives, and archives in a folder
you can't write; nothing in an archive is written outside the folder it goes to, by its name or by a link.
Programs given a file from an archive (by a drag, the clipboard or *Open With*) get it taken out first, up to 200 MB.

`lumen-files --set-default` makes it your file manager, for you alone: folders and archives open in it
(`inode/directory` and the archive types in `~/.config/mimeapps.list`), and "show in folder" from browsers and other applications
(`org.freedesktop.FileManager1`) opens it with the file selected, through a service file in
`~/.local/share/dbus-1/services`. `lumen-files --unset-default` puts back what was there before, and leaves
anything you changed since. Run both as yourself, not with `sudo`. If your desktop has its own list
(`~/.config/<desktop>-mimeapps.list`) that picks another application for folders, `--set-default` names it, since it wins. Thunar stays installed and keeps working; if its daemon (`thunar --daemon`) is running it
keeps answering "show in folder" until it quits: run `thunar -q`, and remove it from your autostart, or log out and
in again.

### Wallpaper

`lumen-wallpaper photo.jpg` shows a picture on every monitor, and with `--here` only on the one with the pointer. It
is for X11 and needs `nitrogen`, `xrandr` and, for `--here`, `xdotool`; `nitrogen --restore &` in your autostart
brings it back. Thunar's own "Set as wallpaper" only works in XFCE and GNOME: the
[example actions](../desktop/examples/uca.xml) add Lumen's to its menu.

### Shadows, round corners, blur and animations

They are the compositor's on X11: there is a [configuration for picom](../desktop/examples/picom.conf) that also
animates opening, closing, minimising and maximising windows, and leaves out full-screen windows, games and VR. It
needs `lumen-compositor` or picom 12. With it, set `<animateIconify>no</animateIconify>` inside `<theme>`, or
minimising is animated twice. These examples are installed in `share/doc/lumen-wm/examples`.

`lumen-compositor` is picom 12 with Lumen's changes, built and installed with Lumen (the `compositor` option; it needs
picom's build dependencies). It reads the same `~/.config/picom/picom.conf`, and adds to it:

- `smooth-move = true;` and `smooth-move-time = 15;` (milliseconds): a dragged window glides along evenly, frame after
  frame, a little behind the mouse.
- `wobbly-windows = true;`, `wobbly-style = "curtain";` (or `"sheet"`) and `wobbly-strength = 1.0;` (0 to 3): dragged
  windows flow like silk, hanging from their title bar, and settle flat a second after.

On NVIDIA with monitors of different refresh rates it keeps pace with the fastest; add
`nvidia-settings -a AllowFlipping=0` to the autostart too, or the driver flips them all at the first one's pace. What
changed from picom is in [`subprojects/picom/LUMEN.md`](../subprojects/picom/LUMEN.md).

### A steady pointer

`lumen-smoothmouse` takes the mice and gives the session a virtual one whose pointer follows the path of the mice's
reports, then a stabilizer evens out the hand's jerks (it trails the hand by about 30 ms; clicks bring it to the hand
first). Being a system service, it is turned on once: `sudo systemctl enable --now lumen-smoothmouse`, and
`systemctl stop lumen-smoothmouse` gives the mice back as they were. `--stabilize` (ms, 0 to 200) and `--smooth`
(report intervals, 0.5 to 6) on its `ExecStart` line set how much (`systemctl edit lumen-smoothmouse`).

### Attention

When a window asks for attention, or its application sends a notification, its tile in the dock hops for a moment and
keeps an orange mark until you use it. A window on another desktop shows in the dock to do so, and clicking it takes you
there. The notifications of a music player that only tell the new track don't count.

```xml
<attention>yes</attention>          <!-- no: no marks at all -->
<notifications>yes</notifications>  <!-- no: only windows that ask for it, not notifications -->
```

An application is recognised by its name or that of its desktop file, which has to match its windows' class or its
pin. Lumen only looks at who sent a notification and its title, and keeps neither.

### Weather

The weather area shows whatever a script of yours prints: the temperature, the sky, then up to three
`day|temperature|icon` lines. The icon is one of `sun`, `cloud`, `cloud-sun`, `rain`, `snow`, `storm` or
`fog`.

```
59°
Light rain
Fri|74°|cloud-sun
Sat|69°|sun
Sun|67°|cloud
```

```xml
<weather>
  <command>~/.local/bin/shelf-weather</command>
  <interval>900</interval>   <!-- refresh every 15 minutes -->
</weather>
```

### Kitty

Kitty, the desktop assistant of the Lumen suite, can live in the shelf as an island between the dock and the
clock. It is off until you ask:

```xml
<shelf>
  <kitty><enabled>yes</enabled></kitty>
</shelf>
```

The island shows her face. A bar under it means she is working on something, and a dot means a task failed or the
model server does not answer. It fades while Kitty is not running. A left click opens or closes her bubble next to
the island (the first click starts her if she is not running, once `kitty --install-service` has been run), a right
click offers **Stop task** and **Quit Kitty**. The shelf and Kitty talk over the session bus (`org.lumen.Kitty`);
nothing else is shared.

## Troubleshooting

- **The shelf doesn't show up.** Check that `<enabled>yes</enabled>` is inside `<shelf>` and run
  `lumen-wm --reconfigure`. It also hides itself while a window is fullscreen.
- **The menus have rough corners and no shadow.** On X11, start a compositor, such as `picom`. On Wayland Lumen
  is the compositor and draws them round already.
- **A pin shows a letter instead of an icon.** That icon name doesn't exist in your `<iconTheme>`. Try another
  name, or give the path to an image.
- **The player or weather is missing.** Run its command in a terminal. If it prints nothing, the shelf hides
  that area.
- **The colours are hard to read with my theme.** Use `<material>dark</material>` or set your own `<colors>`.

## Full configuration

<details>
<summary>Every shelf option in one place</summary>

```xml
<shelf>
  <enabled>yes</enabled>              <!-- off by default -->
  <material>theme</material>          <!-- theme | dark | light -->
  <opacity>100</opacity>              <!-- of the islands, in percent -->
  <previews>yes</previews>            <!-- the pointer on a tile shows its windows -->
  <attention>yes</attention>          <!-- mark the tiles of windows that ask for attention... -->
  <notifications>yes</notifications>  <!-- ...and of applications that send notifications -->
  <colors>                            <!-- optional #rrggbb; empty keeps the material's -->
    <body></body><text></text><hover></hover><accent></accent>
  </colors>
  <font></font>                       <!-- empty = the system's sans font -->
  <clock>%H:%M</clock>                <!-- strftime formats: %H:%M:%S shows seconds, -->
  <date>%a %-d %b</date>              <!-- %a %-d %b %Y the year -->
  <launcher></launcher>               <!-- the first tile's command; empty = the root menu, which the right
                                           button always opens. $LUMEN_SHELF_X and $LUMEN_SHELF_Y tell it
                                           where: its bottom left corner -->
  <iconTheme></iconTheme>             <!-- where bare icon names are looked up -->

  <pins>
    <pin>
      <name>Files</name>
      <icon>system-file-manager</icon>
      <command>pcmanfm</command>
      <class>Pcmanfm</class>          <!-- the window's class; default: the command's first word -->
    </pin>
  </pins>
  <pinsFile>~/.config/lumen/pins</pinsFile>  <!-- pins saved from the dock; replaces <pins> once it exists -->

  <network>
    <list>nmcli -t -f IN-USE,SIGNAL,SECURITY,SSID dev wifi</list>
    <connect>nmcli dev wifi connect %s</connect>          <!-- %s: the network's name -->
    <secured>nmcli dev wifi connect %s password %p</secured> <!-- %p: what <password> prints -->
    <password>zenity --entry --hide-text --text=Password</password>
  </network>
  <volume>
    <level>pamixer --get-volume-human</level>
    <up>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+</up>
    <down>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-</down>
    <toggle>wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle</toggle>
  </volume>
  <power>
    <item><name>Log out</name><command>lumen-wm --exit</command></item>
  </power>
  <battery>yes</battery>              <!-- default yes with the shelf on -->
  <lan>yes</lan>                      <!-- default yes with the shelf on -->
  <tray>yes</tray>                    <!-- status icons; default yes with the shelf on -->
  <lanDir></lanDir>                   <!-- default: found in /sys/class/net -->
  <batteryDir></batteryDir>           <!-- default: found in /sys/class/power_supply -->

  <menuRadius>12</menuRadius>         <!-- 12 with the shelf on, 0 with it off -->
  <menuPadding>8</menuPadding>        <!-- 8 with the shelf on, 0 with it off -->

  <media>
    <command>lumen-media</command>
    <previous>lumen-media previous</previous>
    <toggle>lumen-media play-pause</toggle>
    <next>lumen-media next</next>
    <interval>3</interval>            <!-- seconds -->
  </media>
  <weather>
    <command>~/.local/bin/shelf-weather</command>
    <interval>900</interval>          <!-- seconds -->
  </weather>
</shelf>
```

Commands run in the background, so a slow one never freezes the desktop.

</details>
