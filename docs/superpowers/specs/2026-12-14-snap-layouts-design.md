# Snap layouts

## Why
Put a dragged window into a part of the screen without sizing it by hand, as on Windows 11. It matters most on a
very wide monitor and on portrait ones.

## Goals
- Dragging a window (mouse move, not resize) to within 32 px of the top of a monitor shows a bar, centred at the
  top of that monitor's work area, with a small drawing of each layout.
- Over a zone of a drawing, the zone lights up and a translucent rectangle shows where the window will go.
- Releasing over a zone places the window there. Releasing anywhere else is an ordinary move. Escape cancels the
  drag as today. Leaving the bar hides it.
- Dragging a snapped window away gives it back the size it had before.
- Snapped and maximised windows keep a gap from the edges of the work area, and snapped ones from each other:
  8 px. Above the shelf the gap is the one it already leaves (8 px), not twice that. Fullscreen has none.

## Layouts, by the shape of the monitor
| Monitor | Layouts |
|---|---|
| landscape | halves; 2/3 + 1/3; one half + two quarters; whole |
| very wide (width at least twice the height) | the above, plus thirds and 1/4 + 1/2 + 1/4 |
| portrait | halves and thirds, stacked; 2/3 + 1/3, stacked; whole |

"Whole" is an ordinary maximise, gap included, so the maximise button restores it.

## Settings (rc.xml)
`<snap><enabled>yes</enabled><gap>8</gap></snap>`. On by default; `enabled` is about the bar, `gap` also
applies to maximising with it off.

## Non-goals
Snapping on the side edges and corners; keyboard shortcuts for zones; layouts defined by the user; filling the
other zones with other windows after a snap; resizing neighbours together.

## Approaches
- **A. A bar of layouts while dragging (chosen).** Every layout is visible and thirds are possible.
- B. Edges and corners only. Much less work, no thirds.
- A separate program watching the pointer was set aside: it cannot tell reliably that a window is being dragged.

## How
- In the window manager, shared by X11 and Wayland: a new `openbox/snap.c` draws with the backend's canvases and
  cairo, in the theme's colours; `moveresize.c` tells it where the pointer is and asks it for the zone on release.
- The geometry of the zones is separate from the drawing, and has unit tests.
- Without a compositor the preview is an outline.
- While the bar shows, the pointer at the top edge does not switch desktops.

## Checks
Unit tests of the zones for the three shapes; `tests/snap/run.sh` drags windows on Xvfb, with several monitors.
It builds on the `fix/shelf-strut` work area, which has to be merged first.
