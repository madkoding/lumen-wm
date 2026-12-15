# Lumen Settings plan
Spec: ../specs/2026-12-14-lumen-settings-design.md. Executed natively, test first for the two layers
without a window; one review of the whole branch at the end.

1. `desktop/lumen_config.py.in` — rc.xml: values, lists, shortcuts, mouse actions, rules; comments kept,
   backup, atomic write. Test: `tests/settings/config_test.py`.
2. `desktop/lumen_system.py.in` — picom, themerc, xrandr, wpctl, bluetoothctl, xfconf, wallpaper,
   autostart, default applications. Test: `tests/settings/system_test.py`.
3. `desktop/lumen-settings.py.in` with `lumen_ui`, `lumen_pages_*` — the window. Test:
   `tests/settings/run.sh PREFIX` builds every page on Xvfb and changes settings through the widgets.
4. meson install, `.desktop` file, default menu, docs.
