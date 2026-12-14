# lumen-notify: notifications in Lumen's look

## Intent
Notifications come from xfce4-notifyd with its Default theme and clash with the rest of the desktop. Show them in the
same style as the start menu, following the active Lumen theme.

## Goals
- A `desktop/lumen-notify` daemon (Python, GTK 3) serving `org.freedesktop.Notifications`, replacing xfce4-notifyd.
- Cards rise from the taskbar, over its clock and status island, so they are seen on a very wide monitor; newer
  ones stack upwards. Without a shelf to find (off, or opaque): bottom centre of the primary monitor. Look: theme colours, 16 px corners, own shadow, icon, app name, summary,
  body, close button, bar with the remaining time.
- Slide up; at most 4 on screen, the rest wait.
- Hovering pauses the timeout. Critical ones have an accent border and stay until dismissed.
- Buttons for the actions an application offers.
- Replacing (`replaces_id`, synchronous hints) updates the card in place, with a level bar for volume or brightness.
- A simple do not disturb: nothing is shown except critical ones.

## Added after first use (user's request)
- Cards as translucent as the taskbar, blurred behind like its islands.
- A status icon with the number pending; a click lists them over the clock, to dismiss. In memory, at most 50;
  passing ones (transient, volume, brightness) are not kept.

## Non-goals
History kept across sessions, per-application settings, a settings window, Wayland.

## Anti-goals
Stealing keyboard focus; breaking the shelf's notification marks (openbox/notify.c watches Notify on D-Bus).

## Approaches
- Theme xfce4-notifyd: little work, keeps history and do not disturb, but limited layout and animation.
- Own daemon (chosen): same look as the start menu; more code, and history would have to be written.
- dunst: light and configurable, but flatter and configured apart.

## Left to the builder
Animation timings, sizes, how do not disturb is switched.
