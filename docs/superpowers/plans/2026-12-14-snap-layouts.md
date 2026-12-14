# Snap Layouts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A bar of layouts shown while a window is dragged to the top of a monitor, and a gap around snapped and
maximised windows.

**Architecture:** Zone geometry is a pure module with unit tests. `openbox/snap.c` draws the bar and the preview
on backend canvases; `moveresize.c` feeds it the pointer. The gap is applied to the work area where windows are
maximised or snapped, not to `screen_area()`.

**Tech Stack:** C, GLib, cairo/pango, `ObBackend` canvases, meson, bash tests on Xvfb.

**Spec:** `docs/superpowers/specs/2026-12-14-snap-layouts-design.md`

**Precondition:** `fix/shelf-strut` (it has `tests/shelf/monitors.c` and the per-monitor work area) is merged to
`main`, and this branch is rebased on it.

## Global Constraints

- Gap: 8 px by default, `<snap><gap>`; above the shelf it is the 8 px the shelf already keeps, never twice.
- Bar: shown while moving with the mouse (not resizing, not by keyboard), pointer within 32 px of a monitor's top.
- `<snap><enabled>` (default yes) turns the bar off; `gap` still applies to maximising.
- Fullscreen windows and windows that cannot be resized are not padded or offered the bar.
- No new Xlib calls in core files (CLAUDE.md); everything goes through `ob_backend`.
- Semantic commit messages; every behaviour gets a failing test first.

## Review Focus

- A terminal (size increments) snapped: it stays inside its zone.
- A window whose minimum size exceeds the zone: placed at the zone's corner, not off the screen.
- A dialog or fixed-size window dragged to the top: no bar.
- Escape with the bar up: window back where it was, no bar or preview left.
- The window closes, or Lumen reconfigures, mid-drag: bar and preview gone, no crash.

---

### Task 1: Zone geometry

**Files:** Create `openbox/snap-geometry.c`, `openbox/snap-geometry.h`, `tests/snap/geometry.c`; modify
`meson.build` (source of `lumen-wm`; `test('snap-geometry', …)` next to `test('obt', …)`).

**Interfaces — Produces:**
```c
typedef struct { gint x, y, w, h; } SnapCell;                 /* in twelfths of the area */
typedef struct { const SnapCell *cells; guint n; } SnapLayout;
const SnapLayout *snap_layouts(gint width, gint height, guint *n);
void snap_cell_rect(const Rect *area, const SnapCell *cell, gint gap, Rect *out);
gboolean snap_cell_is_whole(const SnapCell *cell);
/* cards: n rects; bar: what holds them */
void snap_bar_rects(const Rect *area, guint n, Rect *bar, Rect *cards);
```
Layouts, in order. Portrait (`height > width`): halves stacked, thirds stacked, 8+4 stacked, whole. Landscape:
halves, 8+4, left half + two quarters, whole. Very wide (`width >= 2*height`): halves, 8+4, thirds, 3+6+3,
left half + two quarters, whole. A cell's edge is `area.x + (area.width + gap) * edge / 12`, rounded, the far one
less `gap`. Bar: cards 60 high, `60*w/h` wide clamped to 40..128, padding 12, spacing 10, centred, top at
`area.y + 8`.

- [ ] **Step 1: Write the failing tests** (`g_test`): `/snap/shapes` asserts 4 layouts for 1200x800, 6 for
  3440x1440 and for 1600x800, 4 for 900x1600, and that the last of each is whole. `/snap/halves` with area
  (8,8,1184,784), gap 8: (8,8,588,784) and (604,8,588,784). `/snap/thirds` with area (8,8,1984,784): widths 656,
  656, 656, the last ending at x 1992. `/snap/tiles` for every layout of the three shapes: cells cover 144
  twelfths without overlap. `/snap/bar` area (0,0,1200,800), n 4: bar (393,8,414,84), first card (405,20,90,60),
  second at x 505.
- [ ] **Step 2: Run** `meson test -C build snap-geometry` — FAIL (does not build).
- [ ] **Step 3: Implement** the module.
- [ ] **Step 4: Run** `meson test -C build` — PASS.
- [ ] **Step 5: Commit** `feat(snap): the zones of the snap layouts`.

### Task 2: The gap, and the settings

**Files:** Modify `openbox/config.c`, `openbox/config.h`, `openbox/screen.c`, `openbox/screen.h`,
`openbox/shelf.h`, `openbox/shelf.c`, `openbox/client.c` (the `max_horz || max_vert` branch), `data/rc.xml`,
`data/rc.xsd`, `tests/contract/cases.c`; create `tests/snap/run.sh`.

**Interfaces — Produces:** `extern gboolean config_snap_enabled; extern gint config_snap_gap;`,
`#define SHELF_GAP 8` in `shelf.h` (replaces `ISLAND_GAP` in the strut), and
`void screen_pad_area(Rect *a, gint gap)`: insets every side by `gap`; a bottom edge that is the shelf's is inset
by `MAX(0, gap - SHELF_GAP)`. `client.c` pads only the maximised axes.

- [ ] **Step 1: Write the failing tests.** In the contract cases that compare with `ct_workarea()` after
  maximising (`maximize_fills_workarea`, the dock strut one, the title double click), expect the work area less
  8 on each side. `tests/snap/run.sh` (copy the helpers and fake monitors of `tests/shelf/monitors.sh`), on one
  1200x800 monitor: a maximised frame is (8,8,1184,784); with the shelf, (8,8,1184,712); with `<gap>0</gap>`,
  (0,0,1200,800); with `<gap>20</gap>` and the shelf, bottom edge 800-72-20 = 708; fullscreen is (0,0,1200,800).
- [ ] **Step 2: Run** `tests/snap/run.sh $PREFIX` and `tests/contract/run.sh $PREFIX` — FAIL (no gap).
- [ ] **Step 3: Implement** `parse_snap` beside `parse_resistance`, `screen_pad_area`, and the call.
- [ ] **Step 4: Run** both, plus `tests/shelf/monitors.sh` (its expected maximised edges gain the gap) — PASS.
- [ ] **Step 5: Commit** `feat(snap): keep a gap around maximised windows`.

### Task 3: The bar, the preview and the drop

**Files:** Create `openbox/snap.c`, `openbox/snap.h`; modify `openbox/moveresize.c`, `openbox/client.c`,
`openbox/client.h`, `openbox/shelf.c`, `openbox/shelf.h`, `meson.build`, `tests/snap/run.sh`.

**Interfaces — Consumes:** Task 1 and 2. **Produces:**
```c
void snap_drag_motion(struct _ObClient *c, gint x, gint y);   /* shows, lights up or hides */
gboolean snap_drag_take(Rect *frame, gboolean *whole);        /* the zone under the pointer */
void snap_drag_end(void);                                     /* frees the canvases */
gboolean snap_bar_shown(void);
void client_snap(ObClient *c, const Rect *frame);             /* moves and sizes its frame */
void shelf_colours(gdouble body[3], gdouble ink[3], gdouble accent[3]);
```
Canvases as in `focus_cycle_indicator.c` (layer `OB_CANVAS_OVERLAY`, `OB_CANVAS_ALPHA`, no input), painted with
cairo. Without alpha the preview is an outline (`canvas_set_outline`). The area of the zones is
`screen_area()` of that monitor, then `screen_pad_area`. On release over a zone, `moveresize_end` first puts the
window back where the drag began, then maximises it (whole) or `client_snap`s it, so restoring returns there.
`client_snap` converts the frame as `actions/moveresizeto.c` does. No north edge warp while the bar shows.

- [ ] **Step 1: Write the failing tests** in `tests/snap/run.sh`, dragging an xterm by its title bar with
  `xdotool mousedown/mousemove/mouseup` on a 1200x800 monitor without the shelf: released on the left half of the
  first card, its frame is within (8,8,588,784) and at (8,8); on the right half, x 604; on the whole card, it is
  maximised (`_NET_WM_STATE`) and restoring gives the old place; released away from the bar, a plain move; with
  Escape, back where it was; the screen at (600,40) differs while dragging and is as before afterwards; with
  `<enabled>no`, no bar; a fixed-size window gets no bar; with two monitors (1200x800, 900x1400 beside it) the
  second offers stacked halves; a window with a 1000 px minimum width snaps to x 8; killing the window mid-drag
  leaves Lumen running and the screen clean.
- [ ] **Step 2: Run** `tests/snap/run.sh $PREFIX` — the new cases FAIL.
- [ ] **Step 3: Implement** `snap.c` and the hooks in `moveresize.c` (motion, release, `moveresize_end`,
  `moveresize_shutdown`).
- [ ] **Step 4: Run** the test, `tests/contract/run.sh`, `tests/contract/run-wayland.sh` — PASS.
- [ ] **Step 5: Commit** `feat(snap): a bar of layouts while dragging a window to the top`.

### Task 4: Dragging a snapped window away

**Files:** Modify `openbox/client.h`, `openbox/client.c`, `openbox/moveresize.c`, `tests/snap/run.sh`.

**Interfaces — Produces:** in `ObClient`, `Rect snapped_to, snapped_from;` (frame rects; zero when never
snapped). A move that starts on a window whose size is still `snapped_to`'s takes `snapped_from`'s size, keeping
the pointer at the same fraction of the title bar's width.

- [ ] **Step 1: Failing tests:** snap left, drag away: the old size, and the pointer still over the title bar;
  snap, resize by hand, drag: the resized size is kept; snap, drag away, Escape: the snapped place again.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement** in `moveresize_start`/`moveresize_end`. **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(snap): a snapped window gets its size back when dragged away`.

### Task 5: Documentation and CI

**Files:** Modify `docs/configuration.md`, `README.md`, `CLAUDE.md` (Checks: `tests/snap/run.sh $PREFIX`),
`.github/workflows/shelf-themes.yml` (run it in the x11 contract job).

- [ ] **Step 1:** Describe the bar, the layouts by monitor shape, and `<snap>`.
- [ ] **Step 2: Run** every suite of CLAUDE.md — PASS.
- [ ] **Step 3: Commit** `docs: snap layouts`.
