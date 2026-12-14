#!/bin/bash
# Test the shelf's island of marked windows: they are on it from every desktop,
# and a click goes to them. Runs Lumen on Xvfb.
#
#   tests/mark/island.sh [PREFIX]
#
# Needs Xvfb, xterm, xdotool, wmctrl and ImageMagick. SHOT=file keeps a
# picture of the shelf.
set -u
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:94}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
mkdir -p "$WORK/home"
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config
Xvfb $DISPLAY -screen 0 1000x600x24 -nolisten tcp >"$WORK/x.log" 2>&1 &
sleep 1
sed -e '0,/<enabled>no</s//<enabled>yes</' \
    -e 's|<shelf>|<shelf><markedLabel>Trabajo</markedLabel>|' \
    -e 's|<applications>|<applications><application class="Marked"><mark>#ff00ff</mark></application>|' \
    "$ROOT/data/rc.xml" >"$WORK/rc.xml"
XDG_DATA_DIRS=$PREFIX/share:/usr/share "$PREFIX/bin/lumen-wm" --sm-disable \
    --config-file "$WORK/rc.xml" >"$WORK/wm.log" 2>&1 &
sleep 1.5

n=0 fails=0
ok() {
    n=$((n + 1))
    if [ "$1" = 0 ]; then echo "ok $n - $2"
    else echo "not ok $n - $2"; fails=$((fails + 1)); fi
}
# the mark's colour on the bottom 80 pixels, where the shelf is
strip() {
    import -window root -crop 1000x80+0+520 +repage "$WORK/s.png"
    convert "$WORK/s.png" -fill black +opaque '#ff00ff' -fill white -opaque '#ff00ff' "$WORK/m.png"
}
count() { strip; convert "$WORK/m.png" -format '%[fx:int(mean*w*h+0.5)]' info:; }
open() { xterm -geometry 40x8+100+100 -class "$1" -e sleep 60 >/dev/null 2>&1 & sleep 1.2; }
desktop() { xdotool get_desktop; }

open Marked
wmctrl -i -r "$(xdotool search --class Marked | tail -1)" -t 1
sleep 1
one=$(count)
[ "$(desktop)" = 0 ] && [ "$one" -ge 100 ]; ok $? "a marked window of another desktop has a tile ($one pixels)"
open Marked
two=$(count); [ "$one" -ge 100 ] && [ "$two" -ge $((one * 2 - 40)) ]; ok $? "each marked window has its own ($two pixels)"
[ -n "${SHOT:-}" ] && cp "$WORK/s.png" "$SHOT"
# click the first of the two tiles, counted from the right end of the island
# (its label is in the mark's colour too)
strip
box=$(convert "$WORK/m.png" -format '%@' info:)   # WxH+X+Y
IFS='x+' read -r w h bx by <<<"$box"
xdotool mousemove $((bx + w - 20 - 48)) $((520 + by + h / 2)) click 1
sleep 1
[ "$(desktop)" = 1 ]; ok $? "a click on it goes to its desktop ($(desktop))"
for p in $(jobs -p | tail -n +3); do kill "$p"; done
sleep 1
xdotool set_desktop 0
sleep 1
got=$(count); [ "$got" -eq 0 ]; ok $? "the island goes with its windows ($got pixels)"

echo "1..$n"
[ $fails = 0 ]
