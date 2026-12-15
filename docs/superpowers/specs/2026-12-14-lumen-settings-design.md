# Lumen Settings (`lumen-settings`)

## Why
obconf is ugly, knows nothing of Lumen's taskbar or snap layouts, and the settings menu opens ten
different programs. One window, in Lumen's colours, that covers them.

## Approaches
GTK 3 + Python like the rest of `desktop/` (chosen: native, themed, no new dependencies); a local web
page (needs a browser and a server); plugging into xfce4-settings (tied to XFCE).

## What it has
Sidebar with search; pages:
- Appearance: Lumen theme cards, GTK theme, icons, cursor, fonts, corners, frame width, shadows,
  blur, animations, menu rounding.
- Wallpaper; Displays (mode, rate, rotation, position, primary; a change reverts by itself unless kept).
- Windows (gap, snap, focus, placement, resistance, margins); Desktops; Taskbar.
- Keyboard shortcuts and mouse actions; Application rules.
- Keyboard and mouse; Sound; Bluetooth; Power; Notifications; Startup programs; Default applications.
- Advanced: the raw rc.xml, saved only when it parses.

## Rules
- Changes apply at once; "Undo" returns rc.xml to how it was when the window opened.
- rc.xml keeps its comments; a copy (`rc.xml.antes-ajustes`) is made before the first write.
- A page whose tool is missing says which, instead of failing.
- XFCE's daemons (xfsettingsd, power manager) keep running; only their windows are replaced.
- Not covered: networks (none on the menu today), NVIDIA driver options, pairing that asks for a PIN.
