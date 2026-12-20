/* Lumen contract tests: the driver interface.

   The contract cases (cases.c) say what the window manager must do, in terms
   a client can see. They never touch a display protocol themselves: a driver
   creates the windows, sends the requests and reads back what the window
   manager did. driver-x11.c is the X11 driver; a Wayland driver implements the
   same functions, and a case that needs something a backend cannot offer
   asks for it with CT_REQUIRE(). */

#ifndef lumen__contract_driver_h
#define lumen__contract_driver_h

#include <stdbool.h>
#include <stdint.h>

typedef struct { int x, y, w, h; } ct_rect;

typedef struct ct_win ct_win;

/* What a backend lets a client do or see. X11 has them all; xdg-shell, for
   one, does not let a client place itself. */
typedef enum {
    CT_CAP_CLIENT_POSITION = 1 << 0, /* a client can ask for a position */
    CT_CAP_DESKTOPS        = 1 << 1, /* virtual desktops (workspaces) */
    CT_CAP_STRUTS          = 1 << 2, /* docks that reserve screen edges */
    CT_CAP_STACKING        = 1 << 3, /* the full stacking order is visible */
    CT_CAP_CLIENT_FOCUS    = 1 << 4, /* a client can take the focus itself */
    CT_CAP_INPUT           = 1 << 5, /* the driver can type and click */
    CT_CAP_SYNC_RESIZE     = 1 << 6, /* clients can sync resizes (XSync) */
    CT_CAP_OPACITY         = 1 << 7, /* clients can ask to be see-through */
    CT_CAP_CLIENT_DESKTOP  = 1 << 8, /* a client can ask for a desktop */
    CT_CAP_PIXELS          = 1 << 9, /* the driver can read the screen */
    CT_CAP_CLOSE_MARK      = 1 << 10, /* frames say when they are closing */
    CT_CAP_WHEEL_DESKTOP   = 1 << 11, /* the wheel over the desktop switches desktops */
    CT_CAP_SECOND_POINTER  = 1 << 12, /* a second pointer and keyboard (X11: MPX) */
} ct_caps;

typedef enum {
    CT_STATE_MAXIMIZED,
    CT_STATE_FULLSCREEN,
    CT_STATE_ICONIC,
    CT_STATE_ABOVE,
} ct_state;

typedef enum {
    CT_WIN_NORMAL,
    CT_WIN_DOCK,   /* a panel; give it a strut with ct_window_set_strut() */
    CT_WIN_DIALOG, /* give it a parent with ct_window_set_parent() */
    CT_WIN_POPUP,  /* not managed: a menu or tooltip that places itself */
} ct_win_type;

/* Connect to the running window manager. Returns false when there is none. */
bool ct_driver_open(void);
void ct_driver_close(void);
const char *ct_driver_name(void);
ct_caps ct_driver_caps(void);

/* Handle what the window manager sent: configure, close requests... */
void ct_pump(void);

/* title may be NULL for a window that gives none */
ct_win *ct_window_new(ct_win_type type, const char *title, ct_rect want);
void ct_window_set_min_size(ct_win *w, int minw, int minh);
void ct_window_set_parent(ct_win *w, ct_win *parent);
void ct_window_set_title(ct_win *w, const char *title);
/* The application it belongs to (WM_CLASS on X11, app_id on Wayland). */
void ct_window_set_app_id(ct_win *w, const char *app_id);
/* Ask for no decorations from the window manager (Motif hints on X11, no
   xdg-decoration on Wayland). */
void ct_window_set_undecorated(ct_win *w);
/* Reserve this many pixels at the top of the screen (a dock). */
void ct_window_set_strut(ct_win *w, int top);
/* Before mapping: ask to show up in this state, or on this desktop
   (CT_CAP_CLIENT_DESKTOP). */
void ct_window_set_initial_state(ct_win *w, ct_state s);
void ct_window_set_initial_desktop(ct_win *w, int d);
/* Before mapping: the client draws each size the window manager asks for
   and says when it is done (CT_CAP_SYNC_RESIZE), as toolkits do. */
void ct_window_set_sync(ct_win *w);
void ct_window_map(ct_win *w);
/* The client gives itself the focus (CT_CAP_CLIENT_FOCUS). */
void ct_window_take_focus(ct_win *w);
/* The client hides the window by itself (ICCCM withdraw). */
void ct_window_withdraw(ct_win *w);
/* The handle stays valid, to ask what the window manager did. */
void ct_window_destroy(ct_win *w);

/* What the window manager did with the window. */
bool ct_window_managed(ct_win *w);
bool ct_window_viewable(ct_win *w);
bool ct_window_focused(ct_win *w);
/* No client has the focus: keys go to the window manager. */
bool ct_nothing_focused(void);
/* How many menus and popups the window manager shows. */
int ct_popup_count(void);
/* The window manager says it runs and what it supports, as pagers and
   panels look for (X11: WM_Sn, _NET_SUPPORTING_WM_CHECK, _NET_SUPPORTED;
   Wayland: it is the compositor). */
bool ct_wm_announced(void);
bool ct_window_has_state(ct_win *w, ct_state s);
/* the client area, in root coordinates */
ct_rect ct_window_client(ct_win *w);
/* the client area plus the decorations */
ct_rect ct_window_frame(ct_win *w);
/* the title shown to taskbars is exactly this */
bool ct_window_title_is(ct_win *w, const char *title);
/* -1 for a window on every desktop */
int ct_window_desktop(ct_win *w);
/* position in the stacking order of managed windows, 0 being the bottom;
   -1 when it is not there */
int ct_window_stack_index(ct_win *w);
/* the window asked to close itself and is gone */
bool ct_window_closed(ct_win *w);
/* when it was asked to close, its frame already said it was closing */
bool ct_window_close_announced(ct_win *w);

/* Requests, as a pager or a taskbar would send them. */
void ct_request_state(ct_win *w, ct_state s, bool on);
/* The window asks to go below every other window. */
void ct_request_lower(ct_win *w);
/* A pager raises the window, or moves and resizes it. */
void ct_pager_raise(ct_win *w);
void ct_pager_move_resize(ct_win *w, ct_rect r);
/* Turn the state off when it is on, on when it is off. */
void ct_request_toggle_state(ct_win *w, ct_state s);
void ct_request_activate(ct_win *w);
void ct_request_close(ct_win *w);
void ct_request_move_resize(ct_win *w, ct_rect r);
void ct_request_desktop(int d);
void ct_request_window_desktop(ct_win *w, int d);

/* What the user does (CT_CAP_INPUT). keys are the window manager's own
   syntax: modifiers C, A, S and W, then a key name, as in "C-A-Right". */
void ct_input_keys(const char *keys);
/* Press (down) or let go of mods ("A", "C-S" style letters without the
   dashes), to hold them across ct_input_keys() calls. */
void ct_input_mods(const char *mods, bool down);
/* Hold mods ("A", or "" for none), press the first button over the middle of
   the window, drag it by dx, dy and let go. */
void ct_input_drag(ct_win *w, const char *mods, int dx, int dy);
/* Where a client starts an interactive move or resize from. */
typedef enum {
    CT_EDGE_MOVE,
    CT_EDGE_BOTTOM_RIGHT,
} ct_edge;

/* Press the first button in the middle of the window; the client asks the
   window manager to move or resize it from there (a client-side title bar
   or border), and the user drags by dx, dy and lets go. */
void ct_input_client_drag(ct_win *w, ct_edge edge, int dx, int dy);
/* A quick click in the middle of the window: the client asks the window
   manager to move it only after the button is already up (a client-side
   title bar that answers late). */
void ct_input_client_late_move(ct_win *w);
/* The client asks for a move with the keyboard (_NET_WM_MOVERESIZE
   MOVE_KEYBOARD); type with ct_input_keys() to move it. */
void ct_request_keyboard_move(ct_win *w);
/* Move the pointer to the middle of the window, or of the desktop away
   from any window when w is NULL. */
void ct_input_point(ct_win *w);
/* Click the first button at x, y in the window. */
void ct_input_click(ct_win *w, int x, int y);
/* Click the first button on the window's title bar, count times in a
   row. */
void ct_input_title_click(ct_win *w, int count);
/* Click this button on the desktop, away from any window. */
void ct_input_root_click(int button);
/* How many times the window manager asked a syncing client to tell it
   when it has drawn a new size. */
int ct_window_sync_requests(ct_win *w);
/* The client asks to be shown this opaque, from 0 to 1, or for nothing in
   particular when opacity < 0 (_NET_WM_WINDOW_OPACITY, CT_CAP_OPACITY). */
void ct_window_set_opacity(ct_win *w, double opacity);
/* How opaque the window manager shows it, frame and all, from 0 to 1; < 0
   when it leaves that to the compositor. */
double ct_window_shown_opacity(ct_win *w);
/* Whether the client saw a click since it was made. */
bool ct_window_clicked(ct_win *w);
/* Whether the user's own keyboard types into the window (X11: the core
   input focus), whatever the window manager says is active. */
bool ct_window_typed_into(ct_win *w);

/* A second pointer and keyboard beside the user's, as a program that drives
   the desktop on its own has (X11: another master device;
   CT_CAP_SECOND_POINTER). Its input must never move the user's focus. */
void ct_second_pointer_add(void);
void ct_second_pointer_remove(void);
/* Click the first button at x, y in the window with the second pointer. */
void ct_second_click(ct_win *w, int x, int y);
/* Drag the window's title bar by dx, dy with the second pointer. */
void ct_second_title_drag(ct_win *w, int dx, int dy);
/* Whether the second keyboard types into the window. */
bool ct_second_focused(ct_win *w);

ct_rect ct_screen(void);
/* The color on screen at x, y as 0xRRGGBB (CT_CAP_PIXELS). */
uint32_t ct_screen_pixel(int x, int y);
ct_rect ct_workarea(void);
int ct_desktop_count(void);
int ct_current_desktop(void);

#endif
