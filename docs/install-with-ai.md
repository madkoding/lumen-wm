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
`rc.xml` and themes). Both prompts work on Debian, Ubuntu, Fedora, openSUSE and Arch (and the distributions made from
them): the repository's `tools/install-deps` installs the packages with the distribution's own package manager.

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
2. Install git with the distribution's package manager if it is missing, then clone and install the build
   dependencies (tools/install-deps knows Debian/Ubuntu, Fedora, openSUSE and Arch; on another, set
   LUMEN_DISTRO to the family it comes from, or map the names it lists yourself):
   git clone https://github.com/madkoding/lumen-wm ~/src/lumen-wm && cd ~/src/lumen-wm
   tools/install-deps build
3. Build, without the compositor and the smooth-mouse service:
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
lumen-terminal, lumen-edit, lumen-notes, lumen-tasks, lumen-shot, lumen-power, lumen-settingsd). Follow the README's "Install" and
"First run" sections.

Rules:
- Before every command that uses sudo, show it and say in one line what it does; wait for my yes.
- Never delete or overwrite a configuration file of mine: copy it to <file>.bak first. Do not use
  "lumen-setup --force" unless I ask for it.
- If a step fails, stop, show me the error and propose a fix; do not skip the step.

Steps:
1. Check the system: distribution and version, whether the session is X11 or Wayland (echo $XDG_SESSION_TYPE), the
   GPU (lspci | grep -i vga), and whether ~/.config/lumen or ~/.config/openbox exist. Tell me what you found.
2. Install git with the distribution's package manager if it is missing, then clone and install the build
   dependencies of the window manager, lumen-compositor and the Wayland session (tools/install-deps knows
   Debian/Ubuntu, Fedora, openSUSE and Arch; on another, set LUMEN_DISTRO to the family it comes from):
   git clone https://github.com/madkoding/lumen-wm ~/src/lumen-wm && cd ~/src/lumen-wm
   tools/install-deps build
   (the build uses Wayland only when wlroots 0.17 is found; Arch has no such wlroots, so there it is X11 only).
3. Build with the default options:
   meson setup build --prefix=/usr --sysconfdir=/etc
   In meson's summary, check that lumen-compositor will be built; if it will not, tell me which dependency is
   missing before going on.
   meson compile -C build && sudo meson install -C build
   Then run: lumen-wm --version
4. Install what the desktop uses at run time: tools/install-deps desktop, and then, with the distribution's
   package manager, NetworkManager, WirePlumber and playerctl if they are missing (skip the ones that are not
   available, and tell me which: Fedora has no xcape, and Arch has nitrogen in the AUR only).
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
