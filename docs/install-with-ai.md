# Install Lumen with an AI agent

Copy one of the two prompts below into an AI coding agent that can run commands on your computer (Claude Code, for
instance), from a terminal on the machine where Lumen should go. Each prompt says what to build, what to configure and
what to leave alone; the agent asks before each `sudo` command.

- **[Only the dock](#only-the-dock)**: Lumen as the window manager with its shelf (the dock, the clock, wifi, volume and
  battery), and nothing else: no compositor, no settings window, no session programs.
- **[The full suite](#the-full-suite)**: the desktop in the README's pictures: the shelf, the start menu,
  notifications, `lumen-compositor` (dust, curtain, blur), `lumen-settings`, the file manager, the terminal and the
  rest of the session's programs.

The dock is drawn by Lumen itself, so in both cases Lumen becomes your window manager (it is compatible with Openbox's
`rc.xml` and themes). Both prompts are written for Debian and Ubuntu (`apt`); on another distribution the agent maps
the package names.

## Only the dock

```text
Install Lumen Window Manager (https://github.com/madkoding/lumen-wm), an Openbox fork, with only its dock (the
"shelf") turned on. Do not install the compositor, the smooth-mouse service or the desktop extras, and do not run
lumen-setup.

Rules:
- Before every command that uses sudo, show it and say in one line what it does; wait for my yes.
- Never delete or overwrite a configuration file of mine: copy it to <file>.bak first.
- If a step fails, stop, show me the error and propose a fix; do not skip the step.

Steps:
1. Check the system: distribution and version, whether the session is X11 or Wayland (echo $XDG_SESSION_TYPE), and
   whether ~/.config/lumen/rc.xml or ~/.config/openbox/rc.xml exists. Tell me what you found.
2. Install the build dependencies (on Debian/Ubuntu; map the names on another distribution):
   sudo apt-get install build-essential meson ninja-build pkg-config gettext git \
     libglib2.0-dev libxml2-dev libpango1.0-dev libcairo2-dev libx11-dev libxft-dev \
     libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libsm-dev librsvg2-dev libimlib2-dev
3. Clone and build, without the compositor and the smooth-mouse service:
   git clone https://github.com/madkoding/lumen-wm ~/src/lumen-wm && cd ~/src/lumen-wm
   meson setup build --prefix=/usr --sysconfdir=/etc -Dcompositor=disabled -Dsmoothmouse=disabled
   meson compile -C build && sudo meson install -C build
   Then run: lumen-wm --version
4. Configuration: if ~/.config/lumen/rc.xml does not exist, create it by copying ~/.config/openbox/rc.xml when that
   exists (so my Openbox settings are kept), or /etc/xdg/openbox/rc.xml otherwise.
5. In ~/.config/lumen/rc.xml, inside <openbox_config>, turn the shelf on. If a <shelf> section is there, set its
   <enabled> to yes; otherwise add:
   <shelf>
     <enabled>yes</enabled>
     <material>theme</material>
   </shelf>
   Check that the file is still valid XML (xmllint --noout, if installed).
6. If Lumen (or Openbox) is the running window manager, apply it with: lumen-wm --reconfigure
   If not, do not replace my window manager yourself: tell me to log out and pick "Lumen" in the login screen, or
   to run "lumen-wm --replace" from my current X11 session.
7. Finish with a short list: what was installed, the files you changed (and their .bak copies), and how to pin apps
   (right click an open app in the dock, "Pin to dock") and where the shelf's options are documented
   (docs/configuration.md in the repository).
```

## The full suite

```text
Install Lumen Window Manager (https://github.com/madkoding/lumen-wm), an Openbox fork, with its full desktop: the
shelf (dock), start menu, notifications, lumen-compositor, lumen-settings and the session's programs (lumen-files,
lumen-terminal, lumen-edit, lumen-tasks, lumen-shot, lumen-power, lumen-settingsd). Follow the README's "Install" and
"First run" sections.

Rules:
- Before every command that uses sudo, show it and say in one line what it does; wait for my yes.
- Never delete or overwrite a configuration file of mine: copy it to <file>.bak first. Do not use
  "lumen-setup --force" unless I ask for it.
- If a step fails, stop, show me the error and propose a fix; do not skip the step.

Steps:
1. Check the system: distribution and version, whether the session is X11 or Wayland (echo $XDG_SESSION_TYPE), the
   GPU (lspci | grep -i vga), and whether ~/.config/lumen or ~/.config/openbox exist. Tell me what you found.
2. Install the build dependencies of the window manager and of lumen-compositor (on Debian/Ubuntu; map the names on
   another distribution):
   sudo apt-get install build-essential meson ninja-build pkg-config gettext git \
     libglib2.0-dev libxml2-dev libpango1.0-dev libcairo2-dev libx11-dev libxft-dev \
     libxrandr-dev libxinerama-dev libxcursor-dev libxi-dev libsm-dev librsvg2-dev libimlib2-dev \
     libstartup-notification0-dev libev-dev libconfig-dev libepoxy-dev libpcre2-dev uthash-dev libdbus-1-dev \
     libx11-xcb-dev libxcb-composite0-dev libxcb-damage0-dev libxcb-glx0-dev libxcb-image0-dev \
     libxcb-present-dev libxcb-randr0-dev libxcb-render0-dev libxcb-render-util0-dev libxcb-shape0-dev \
     libxcb-sync-dev libxcb-util-dev libxcb-xfixes0-dev libpixman-1-dev
   Ask me whether I also want the Wayland session; if so, also install:
     libwlroots-dev libwayland-dev wayland-protocols libxkbcommon-dev libxcb-icccm4-dev libxcb-ewmh-dev
   (the build uses Wayland only when wlroots 0.17 is found).
3. Clone and build with the default options:
   git clone https://github.com/madkoding/lumen-wm ~/src/lumen-wm && cd ~/src/lumen-wm
   meson setup build --prefix=/usr --sysconfdir=/etc
   In meson's summary, check that lumen-compositor will be built; if it will not, tell me which dependency is
   missing before going on.
   meson compile -C build && sudo meson install -C build
   Then run: lumen-wm --version
4. Install what the desktop uses at run time:
   sudo apt-get install picom nitrogen xcape xdotool xinput x11-xserver-utils x11-xkb-utils upower \
     papirus-icon-theme python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-gtksource-4 \
     network-manager wireplumber playerctl
   (skip the ones that are not available, and tell me which).
5. Run "lumen-setup" once, as my user (not with sudo). It turns the shelf on, pins a terminal, a file manager and a
   browser, picks the Lumen-Mocha theme, puts the start menu on the Super key and writes the autostart, the menu and
   the compositor's configuration. If it says that a configuration of mine is left alone, tell me and ask whether to
   run "lumen-setup --force" (it keeps copies).
6. Ask me whether I want the steady pointer (lumen-smoothmouse, a system service). If yes:
   sudo systemctl enable --now lumen-smoothmouse
7. Ask me whether lumen-files should be my default file manager; if yes, run: lumen-files --set-default
8. Do not replace my running window manager yourself: tell me to log out and pick "Lumen" (or "Lumen (Wayland)") in
   the login screen.
9. Finish with a short list: what was installed, the files you changed (and their .bak copies), what was skipped and
   why, and where to change things afterwards (lumen-settings, and docs/configuration.md in the repository).
```
