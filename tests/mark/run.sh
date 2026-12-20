#!/bin/bash
# Test the <mark> of an application rule: a coloured border on the frame and a
# ring on the tile of the shelf. Runs Lumen on Xvfb.
#
#   tests/mark/run.sh [PREFIX]
#
# Needs Xvfb, xterm, xdotool, bwrap and ImageMagick.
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
sed -e '0,/<enabled>no</s//<enabled>yes</' -e 's|<applications>|<applications><application class="Marked"><mark>#ff00ff</mark></application><application machine="trabajo"><mark>#ff00ff</mark></application>|' \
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
# pixels of the mark's colour on the whole screen
count() {
    import -window root "$WORK/s.png"
    convert "$WORK/s.png" -fill black +opaque '#ff00ff' -fill white -opaque '#ff00ff' \
        -format '%[fx:int(mean*w*h+0.5)]' info:
}
# $1 = label, $2 = at least (or "none"), rest = command that opens a window
window() {
    local label=$1 want=$2 pid got
    shift 2
    "$@" >/dev/null 2>&1 &
    pid=$!
    sleep 1.2
    got=$(count)
    if [ "$want" = none ]; then [ "$got" -eq 0 ]; else [ "$got" -ge "$want" ]; fi
    ok $? "$label ($got pixels)"
    kill $pid 2>/dev/null
    sleep 0.6
}
term() { exec xterm -geometry 60x15+100+100 "$@" -e sleep 30; }

window "a window with no rule has no mark" none term
window "a marked class has a border" 1500 term -class Marked
window "a marked machine has a border" 1500 \
    bwrap --die-with-parent --dev-bind / / --unshare-uts --hostname trabajo xterm -geometry 60x15+100+100 -e sleep 30

# without decorations, and maximized
term -class Marked & pid=$!
sleep 1.2
id=$(xdotool search --class Marked | tail -1)
xprop -id "$id" -f _MOTIF_WM_HINTS 32c -set _MOTIF_WM_HINTS "2, 0, 0, 0, 0"
sleep 0.6
got=$(count); [ "$got" -ge 1500 ]; ok $? "it keeps the border without decorations ($got pixels)"
xdotool windowsize "$id" 100% 100%
wmctrl -i -r "$id" -b add,maximized_vert,maximized_horz
sleep 0.8
got=$(count); [ "$got" -ge 3000 ]; ok $? "and maximized ($got pixels)"
wmctrl -i -r "$id" -b add,fullscreen
sleep 0.8
got=$(count); [ "$got" -eq 0 ]; ok $? "but not in fullscreen ($got pixels)"
# minimized, only its tile on the shelf is left to show it
wmctrl -i -r "$id" -b remove,fullscreen
xdotool windowminimize "$id"
sleep 1
got=$(count); [ "$got" -ge 100 ] && [ "$got" -lt 1000 ]; ok $? "its tile on the shelf has a ring ($got pixels)"
kill $pid 2>/dev/null

echo "1..$n"
[ $fails = 0 ]
