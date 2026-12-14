/* Monitors of any size and place, for tests/shelf/monitors.sh: preloaded into
   the window manager, it answers Xinerama's query from FAKE_MONITORS,
   "WxH+X+Y ...", which a virtual X server cannot be told. */
#include <stdio.h>
#include <stdlib.h>

typedef struct { /* as XineramaScreenInfo */
    int screen_number;
    short x_org, y_org, width, height;
} Head;

Head *XineramaQueryScreens(void *display, int *number)
{
    const char *p = getenv("FAKE_MONITORS");
    Head *heads = calloc(16, sizeof *heads);
    int n = 0, used;

    (void)display;
    while (p && n < 16 &&
           sscanf(p, " %hdx%hd+%hd+%hd%n", &heads[n].width, &heads[n].height,
                  &heads[n].x_org, &heads[n].y_org, &used) == 4) {
        heads[n].screen_number = n;
        p += used;
        ++n;
    }
    *number = n;
    return heads;
}
