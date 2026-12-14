# lumen-notify Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace xfce4-notifyd with `lumen-notify`, notification cards in the start menu's look.

**Architecture:** One GTK 3 Python daemon serving `org.freedesktop.Notifications`, one override-redirect window per card.
The theme reader moves out of lumen-start into a module both use.

**Tech Stack:** Python 3, PyGObject (Gtk, Gdk, Gio), Meson, bash tests on Xvfb.

**Spec:** docs/superpowers/specs/2026-12-14-lumen-notify-design.md

## Global Constraints

- Scripts start with `#!/usr/bin/python3 -I`; X11 only; no new dependencies.
- No history, per-application settings or settings window.
- Cards never take keyboard focus. Theme colours, 16 px corners, own shadow (margin 22).
- Card width 360, gap 10, at most 4 on screen, over the taskbar's clock island (changed while building, at the user's request).
- `openbox/notify.c` is not touched. Semantic commit messages.

## Review Focus

- Body with broken markup (`a < b & c`): shown as plain text, daemon keeps running.
- Very long or unbroken text: card stays 360 wide; summary 2 lines, body 4, ellipsized.
- Another daemon owns the name: exit status 1 with a message on stderr.
- Icon name or path that doesn't exist: fallback icon, no traceback.
- A burst over 4: queued cards start their timeout when shown, none is lost.

---

### Task 1: Shared theme module

**Files:**
- Create: `desktop/lumen_theme.py.in`
- Modify: `desktop/lumen-start.py.in`, `meson.build` (near line 539)
- Test: `tests/desktop/run.sh` (existing)

**Interfaces:**
- Produces: `theme() -> dict[str, str]` with keys `bg fg accent on border`, installed as
  `<datadir>/lumen-wm/lumen_theme.py`; scripts add `@pkgdatadir@` to `sys.path` and `from lumen_theme import theme`.

- [ ] **Step 1:** Move `theme()` unchanged into the module; configure and install it; import it in lumen-start.
- [ ] **Step 2:** Build into a scratch prefix and run `tests/desktop/run.sh $PREFIX`. Expected: every line `ok`.
- [ ] **Step 3:** Commit `refactor(desktop): share the theme reader`.

### Task 2: Service and basic card

**Files:**
- Create: `desktop/lumen-notify.py.in`, `tests/notify/run.sh` (set up like `tests/desktop/run.sh`)
- Modify: `meson.build`

**Interfaces:**
- Consumes: `theme()`.
- Produces: `Server` (D-Bus methods `Notify`, `CloseNotification`, `GetCapabilities`, `GetServerInformation`),
  `Card(Gtk.Window)` with title `lumen-notify: <summary>`, `Server.close(nid: int, reason: int)`.
  Reasons: 1 expired, 2 dismissed, 3 closed by call. Timeout -1 means 5000 ms, 0 means none.
  Capabilities: `body body-markup actions icon-static`. Server name `lumen-notify`, vendor `Lumen`, spec `1.2`.

- [ ] **Step 1:** Write tests: `a notification shows a card`; `a second one gets another id`;
  `CloseNotification removes it and signals reason 3`; `it expires with reason 1`; `the x button gives reason 2`;
  `focus stays where it was` (xdotool getwindowfocus unchanged); `broken markup is shown`;
  `long text keeps the card 404 wide` (360 plus margins); `a second daemon exits 1`; no `Traceback` in the log.
- [ ] **Step 2:** Run `tests/notify/run.sh $PREFIX`. Expected: `not ok` (no lumen-notify).
- [ ] **Step 3:** Implement. Window type `Gtk.WindowType.POPUP`, hint `NOTIFICATION`, RGBA visual; own the name with
  `DO_NOT_QUEUE`; markup checked with `Pango.parse_markup`, else escaped.
- [ ] **Step 4:** Run again. Expected: every line `ok`.
- [ ] **Step 5:** Commit `feat(notify): serve notifications in Lumen's look`.

### Task 3: Stack, timing and urgency

**Files:** Modify `desktop/lumen-notify.py.in`, `tests/notify/run.sh`

**Interfaces:**
- Produces: `Server.restack()`, `Card.pause()`, `Card.resume()`.

- [ ] **Step 1:** Tests: `cards stack 10 px apart without overlapping`; `a fifth waits, then shows`;
  `a queued card gets its full timeout`; `hovering keeps it`; `a critical one does not expire`.
- [ ] **Step 2:** Run, expect the new lines `not ok`.
- [ ] **Step 3:** Implement: slide in over 180 ms, remaining-time bar, accent border for urgency 2.
- [ ] **Step 4:** Run, expect all `ok`. Commit `feat(notify): stack, pause and urgency`.

### Task 4: Actions, replacing, level and icons

**Files:** Modify `desktop/lumen-notify.py.in`, `tests/notify/run.sh`

**Interfaces:**
- Produces: `Card.update(n: dict) -> None`; signal `ActionInvoked(id, key)`.

- [ ] **Step 1:** Tests: `a button signals its action`; `clicking the card signals default`;
  `replaces_id updates the same window`; `an unknown replaces_id makes a card with that id`;
  `the same x-canonical-private-synchronous reuses the card`; `value 150 draws a full bar without error`;
  `a missing icon is no error`.
- [ ] **Step 2:** Run, expect the new lines `not ok`.
- [ ] **Step 3:** Implement. Also honour `x-dunst-stack-tag`, `image-data`, `image-path`, `resident`;
  clamp `value` to 0..100.
- [ ] **Step 4:** Run, expect all `ok`. Commit `feat(notify): actions, updates, levels and icons`.

### Task 5: Do not disturb, autostart and docs

**Files:** Modify `desktop/lumen-notify.py.in`, `tests/notify/run.sh`, `desktop/examples/autostart`, `README.md`,
`CLAUDE.md` (Checks)

**Interfaces:**
- Produces: `lumen-notify --dnd on|off|toggle`, kept in `$XDG_STATE_HOME/lumen-notify.json`.

- [ ] **Step 1:** Tests: `do not disturb hides a normal one`; `a critical one still shows`; `it survives a restart`.
- [ ] **Step 2:** Run, expect `not ok`.
- [ ] **Step 3:** Implement; a hidden one gets its id and is closed with reason 1. Replace xfce4-notifyd with
  `lumen-notify &` in the example autostart and document it.
- [ ] **Step 4:** Run `tests/notify/run.sh`, `tests/desktop/run.sh`, `tests/shelf/attention.sh`. Expected: all `ok`.
- [ ] **Step 5:** Commit `feat(notify): do not disturb and autostart`.
- [ ] **Step 6 (this machine, ask first):** copy the two installed files to `/usr/local`, edit
  `~/.config/lumen/autostart` (backup first), stop the running xfce4-notifyd, start lumen-notify, send a sample.
