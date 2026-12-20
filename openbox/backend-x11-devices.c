/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   backend-x11-devices.c for the Openbox window manager
   Copyright (c) 2026        Lumen contributors

   This program is free software; you can redistribute it and/or modify
   it under the terms of the GNU General Public License as published by
   the Free Software Foundation; either version 2 of the License, or
   (at your option) any later version.

   This program is distributed in the hope that it will be useful,
   but WITHOUT ANY WARRANTY; without even the implied warranty of
   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
   GNU General Public License for more details.

   See the COPYING file for a copy of the GNU General Public License.
*/

/* Second pointers (XInput 2 master devices beside the user's).

   A program that drives the desktop on its own, like an agent with a cursor
   of its own, adds a master pointer and keyboard. The window manager speaks
   core X, which knows one pointer and one keyboard: the user's. So that the
   second pointer's clicks and the windows it opens do not move the user's
   focus, it listens to raw presses of every master, in the order they come
   with the core events, and remembers whose the latest input was.

   While a second master is there, a core FocusIn or FocusOut may also be
   that master's keyboard: those are let through only when the user's
   keyboard really is in (or was in) the window. */

#include "backend-x11-int.h"
#include "obt/display.h"
#include "obt/xqueue.h"

#include <X11/extensions/XInput2.h>

static gint xi_opcode = -1;
/* the user's master pointer and keyboard: the core ones */
static gint user_pointer, user_keyboard;
/* the keyboard of the second master the latest input came from; 0 when it
   came from the user's */
static gint second_keyboard;
/* how many master pointers there are */
static gint n_masters = 1;
/* the client the user's keyboard focus is in, as far as accepted focus
   events go, while there are second masters */
static Window user_focus;

static gint paired_device(gint dev)
{
    XIDeviceInfo *info;
    gint n, paired = 0;

    obt_display_ignore_errors(TRUE);
    info = XIQueryDevice(obt_display, dev, &n);
    obt_display_ignore_errors(FALSE);
    if (info) {
        if (n == 1) paired = info[0].attachment;
        XIFreeDeviceInfo(info);
    }
    return paired;
}

static void count_masters(void)
{
    XIDeviceInfo *info;
    gint i, n;

    n_masters = 0;
    info = XIQueryDevice(obt_display, XIAllMasterDevices, &n);
    for (i = 0; info && i < n; ++i)
        if (info[i].use == XIMasterPointer) ++n_masters;
    if (info) XIFreeDeviceInfo(info);
    if (n_masters <= 1) {
        second_keyboard = 0;
        user_focus = None;
    }
}

/* At read time: keep the device of a raw press, the rest goes */
static gpointer read_cookie(const XGenericEventCookie *c)
{
    if (c->extension == xi_opcode &&
        (c->evtype == XI_RawButtonPress || c->evtype == XI_RawKeyPress))
        return GINT_TO_POINTER(((const XIRawEvent *)c->data)->deviceid);
    return NULL;
}

void x11_devices_startup(void)
{
    gint event, error, major = 2, minor = 2;
    guchar raw[XIMaskLen(XI_LASTEVENT)] = { 0 };
    guchar hier[XIMaskLen(XI_LASTEVENT)] = { 0 };
    XIEventMask masks[2];

    if (!XQueryExtension(obt_display, "XInputExtension", &xi_opcode,
                         &event, &error) ||
        XIQueryVersion(obt_display, &major, &minor) != Success)
    {
        xi_opcode = -1;
        return;
    }

    /* the core pointer is ours from now on, whatever a grab does */
    XIGetClientPointer(obt_display, None, &user_pointer);
    XISetClientPointer(obt_display, None, user_pointer);
    user_keyboard = paired_device(user_pointer);

    xqueue_set_cookie_reader(read_cookie);

    XISetMask(raw, XI_RawButtonPress);
    XISetMask(raw, XI_RawKeyPress);
    masks[0].deviceid = XIAllMasterDevices;
    masks[0].mask_len = sizeof(raw);
    masks[0].mask = raw;
    XISetMask(hier, XI_HierarchyChanged);
    masks[1].deviceid = XIAllDevices;
    masks[1].mask_len = sizeof(hier);
    masks[1].mask = hier;
    XISelectEvents(obt_display, DefaultRootWindow(obt_display), masks, 2);

    count_masters();
}

gboolean x11_devices_event(const XEvent *e)
{
    gint dev;

    if (e->type != GenericEvent || e->xcookie.extension != xi_opcode)
        return FALSE;

    if (e->xcookie.evtype == XI_HierarchyChanged)
        count_masters();
    else if (e->xcookie.evtype == XI_RawButtonPress ||
             e->xcookie.evtype == XI_RawKeyPress)
    {
        dev = GPOINTER_TO_INT(e->xcookie.data);
        if (!dev || dev == user_pointer || dev == user_keyboard)
            second_keyboard = 0;
        else if (e->xcookie.evtype == XI_RawKeyPress)
            second_keyboard = dev;
        else
            second_keyboard = paired_device(dev);
    }
    return TRUE;
}

gboolean x11_devices_input_second(void)
{
    return second_keyboard != 0;
}

void x11_devices_focus_second(Window w)
{
    if (!second_keyboard) return;
    obt_display_ignore_errors(TRUE);
    XISetFocus(obt_display, second_keyboard, w, CurrentTime);
    obt_display_ignore_errors(FALSE);
}

/* Whether the window w is win or holds it */
static gboolean holds(Window w, Window win)
{
    Window root = DefaultRootWindow(obt_display);

    while (win && win != root) {
        Window r, parent, *kids = NULL;
        guint n;

        if (win == w) return TRUE;
        if (!XQueryTree(obt_display, win, &r, &parent, &kids, &n))
            return FALSE;
        if (kids) XFree(kids);
        win = parent;
    }
    return FALSE;
}

gboolean x11_devices_user_focus_in(Window client)
{
    Window f = None;
    gboolean ok;

    if (n_masters <= 1 || xi_opcode < 0 || !client) return TRUE;

    obt_display_ignore_errors(TRUE);
    ok = XIGetFocus(obt_display, user_keyboard, &f) == Success &&
        holds(client, f);
    obt_display_ignore_errors(FALSE);
    if (ok) user_focus = client;
    return ok;
}

gboolean x11_devices_user_focus_out(Window client)
{
    if (n_masters <= 1 || xi_opcode < 0 || !client) return TRUE;
    /* a second keyboard leaving a window the user's was never in */
    if (client != user_focus) return FALSE;
    user_focus = None;
    return TRUE;
}
