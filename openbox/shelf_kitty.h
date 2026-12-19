/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   shelf_kitty.h for the Lumen window manager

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

#ifndef __shelf_kitty_h
#define __shelf_kitty_h

#include <glib.h>

/*! Kitty's island talks to the program over the session bus: it watches the
  name org.lumen.Kitty and keeps what it publishes (State, Face). Every call
  is asynchronous and gives up after two seconds, so a Kitty that hangs never
  stalls the window manager. */

#define SHELF_KITTY_NAME  "org.lumen.Kitty"
#define SHELF_KITTY_PATH  "/org/lumen/Kitty"

/*! Starts watching. changed is called, from the main loop, whenever what the
  island shows may have changed. Does nothing when called twice. */
void shelf_kitty_start(void (*changed)(void));
void shelf_kitty_stop(void);

/*! TRUE while a Kitty owns the name */
gboolean shelf_kitty_present(void);

/*! "idle", "working", "error" or "confused"; "offline" when no Kitty runs */
const gchar *shelf_kitty_state(void);

/*! The face to draw: Kitty's own while it runs, a fixed sleeping one when
  not. Never NULL. */
const gchar *shelf_kitty_face(void);

/*! Her 8-bit sprite: rows of characters separated by newlines, each character
  a colour ('.' is none; see kitty/sprites.py). The sleeping one when not
  running. Never NULL. */
const gchar *shelf_kitty_sprite(void);

/*! Opens or closes Kitty's bubble next to the rectangle (the island, on the
  screen). The bus starts Kitty if it is not running. */
void shelf_kitty_toggle(gint x, gint y, gint w, gint h);

/*! The shell command that calls a method of Kitty without arguments (for a
  menu entry); free it with g_free */
gchar *shelf_kitty_command(const gchar *method);

#endif
