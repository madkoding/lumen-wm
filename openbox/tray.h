/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   tray.h for the Lumen window manager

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
#ifndef __tray_h
#define __tray_h

#include "obrender/render.h"

#include <glib.h>

/* The applications' status icons (StatusNotifierItem, what KDE, Electron, Qt
   and libappindicator use), over D-Bus. Lumen is the watcher they register
   with and the host that shows them; the shelf draws them. */

typedef struct _ObTrayItem ObTrayItem;

/*! Whether there is a session bus, without starting one */
gboolean tray_have_bus(void);

/*! Starts listening, or when it already does looks the icons up again. Does
  nothing without a session bus. */
void tray_startup(void);
void tray_shutdown(void);

/*! Changes whenever what tray_items() says does */
guint tray_revision(void);
/*! How many icons there are to show, and each of them */
guint tray_count(void);
ObTrayItem *tray_nth(guint n);

/*! The icon, or NULL when the application gave none that can be read.
  @param symbolic is set when only its shape matters, not its colours */
RrImage *tray_item_icon(const ObTrayItem *self, gboolean *symbolic);
/*! What to call it, never NULL */
const gchar *tray_item_title(const ObTrayItem *self);

/*! A click or the wheel on an icon at (x, y) on the screen: opens the
  application, its menu, or whatever it does with it */
void tray_item_button(ObTrayItem *self, guint button, gint x, gint y);

#endif
