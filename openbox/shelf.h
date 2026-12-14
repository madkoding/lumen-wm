/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   shelf.h for the Openbox window manager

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

#ifndef __shelf_h
#define __shelf_h

#include "geom.h"
#include "backend.h"

#include <glib.h>

/*! The colours of the shelf: its body, its text and its mark, as red, green
  and blue; the theme's, also when the shelf is off */
void shelf_colours(gdouble body[3], gdouble ink[3], gdouble accent[3]);

/*! What is left between the shelf and the work area above it */
#define SHELF_GAP 8

/*! The space the shelf takes from the work area (bottom edge only) */
extern StrutPartial shelf_strut;

/*! The screen y a submenu should not go below so the shelf stays clear, or
  -1 when the shelf is not shown */
gint shelf_menu_limit(void);

struct _ObMenuFrame;

/*! Paints a whole menu frame on its ARGB window with cairo: the rounded box
  with the theme's border and background, then every entry (the selected one
  on a rounded highlight, titles, separators, icons, submenu arrows). Its
  entries' windows only take input. */
void shelf_menu_paint(struct _ObMenuFrame *frame);

/*! The shelf is two floating islands at the bottom of the screen: a dock
  listing the running applications, and a clock with status glyphs. It is
  drawn by the window manager itself with cairo, and is off unless the
  <shelf> section of rc.xml enables it. */
void shelf_startup(gboolean reconfig);
void shelf_shutdown(gboolean reconfig);

struct _ObMenu;

/*! Opens a menu above the shelf, at x on the screen */
void shelf_menu_open(struct _ObMenu *menu, gint x);

/*! Registers the menu of the dock tiles (Pin, Unpin). Called by menu_startup */
void shelf_menu_startup(void);

/*! An application sent a notification: app is the name it gave, entry its
  desktop file's (or NULL), title the notification's. Its tile says so until
  the application gets the focus. */
void shelf_notified(const gchar *app, const gchar *entry, const gchar *title);

/*! Gives the shelf a chance to take an input event. Returns TRUE when it
  was over the shelf and must not be processed any further. */
gboolean shelf_input(const ObInputEvent *e);

struct _ObClient;

/*! A window is about to be out of sight, minimised or on another desktop:
  the last chance to see what it shows */
void shelf_client_hiding(struct _ObClient *c);

/*! A child of the window manager ended, perhaps one the shelf started */
void shelf_child_exited(GPid pid, gint status);

#endif
