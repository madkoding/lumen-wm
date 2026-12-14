/* -*- indent-tabs-mode: nil; tab-width: 4; c-basic-offset: 4; -*-

   notify.h for the Lumen window manager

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
/* Tells the shelf which application sent a desktop notification, by watching
   the session bus: the notification server shows them as ever. */

#ifndef __notify_h
#define __notify_h

/*! Start watching; does nothing when it is already or without a bus. */
void notify_startup(void);
void notify_shutdown(void);

#endif
