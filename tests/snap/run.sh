#!/bin/bash
# Test the snap layouts and the gap around maximised and snapped windows. Runs
# Lumen on Xvfb, on monitors faked as for tests/shelf/monitors.sh.
#
#   tests/snap/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb, a C
# compiler, xterm, xdotool, xprop, xwininfo, ImageMagick and GTK 3 for Python.
set -u
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:93}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config
mkdir -p "$XDG_CONFIG_HOME/lumen"

n=0
fails=0
ok() {
    n=$((n + 1))
    if [ "$1" = 0 ]; then echo "ok $n - $2"
    else echo "not ok $n - $2"; fails=$((fails + 1)); fi
}
until_() {
    local i
    for i in $(seq 50); do "$@" && return 0; sleep 0.1; done
    return 1
}

# rc [SED...]: the configuration, with a key to maximise and one for fullscreen
rc() {
    sed "s|</keyboard>|<keybind key=\"W-m\"><action name=\"ToggleMaximize\"/></keybind><keybind key=\"W-f\"><action name=\"ToggleFullscreen\"/></keybind></keyboard>|
         $*" "$ROOT/data/rc.xml" >"$XDG_CONFIG_HOME/lumen/rc.xml"
}
SHELF='s/<enabled>no</<enabled>yes</'
# start WxH+X+Y...: restart Lumen on those monitors, with the rc written
start() {
    stop_windows
    [ -n "${WM:-}" ] && { kill "$WM"; wait "$WM" 2>/dev/null; }
    FAKE_MONITORS="$*" LD_PRELOAD="$WORK/monitors.so" \
        "$PREFIX/bin/lumen-wm" --sm-disable >>"$WORK/wm.log" 2>&1 &
    WM=$!
    until_ sh -c 'xprop -root _NET_SUPPORTING_WM_CHECK | grep -q "window id"'
    sleep 1
}
APPS=
stop_windows() {
    [ -n "$APPS" ] && { kill $APPS 2>/dev/null; wait $APPS 2>/dev/null; }
    APPS=
}
# window X Y [XTERM OPTIONS...]: an xterm there; sets W to its id
window() {
    local x=$1 y=$2
    shift 2
    stop_windows
    xterm -class probe -geometry "20x5+$x+$y" "$@" >/dev/null 2>&1 &
    APPS=$!
    until_ sh -c 'xdotool search --onlyvisible --class "^probe$" >/dev/null 2>&1'
    W=$(xdotool search --onlyvisible --class '^probe$' | tail -1)
    xdotool windowactivate --sync "$W"
    sleep 0.3
}
# the frame of W: "x y width height"
frame() {
    local l r t b x y w h
    read -r l r t b <<<"$(xprop -id "$W" _NET_FRAME_EXTENTS | sed 's/.*= //; s/,/ /g')"
    eval "$(xwininfo -id "$W" | sed -n 's/.*Absolute upper-left X: */x=/p; s/.*Absolute upper-left Y: */y=/p; s/.*Width: */w=/p; s/.*Height: */h=/p')"
    echo "$((x - l)) $((y - t)) $((w + l + r)) $((h + t + b))"
}
framed() { [ "$(frame)" = "$*" ]; }
# check TEXT WANTED_FRAME
check() {
    local t=$1
    shift
    until_ framed "$@"
    ok $? "$t (is $(frame), wanted $*)"
}
key() { xdotool key "$1"; sleep 0.3; }

${CC:-cc} -shared -fPIC -o "$WORK/monitors.so" "$ROOT/tests/shelf/monitors.c" ||
    { echo "Bail out! the fake monitors did not build"; exit 2; }
Xvfb "$DISPLAY" -screen 0 2400x1400x24 >/dev/null 2>&1 &
until_ xdotool getdisplaygeometry >/dev/null 2>&1 ||
    { echo "Bail out! no X server"; exit 2; }

# ---- the gap around a maximised window
ONE=1200x800+0+0
rc; start $ONE
window 100 100; before=$(frame); key super+m
check "a maximised window keeps a gap from the edges" 8 8 1184 784
key super+m
check "and goes back where it was" $before
key super+f
check "fullscreen has no gap" 0 0 1200 800
key super+f
rc "$SHELF"; start $ONE
window 100 100; key super+m
check "above the shelf the gap is the one it leaves" 8 8 1184 712
rc "s|<gap>8<|<gap>0<|"; start $ONE
window 100 100; key super+m
check "a gap of 0 fills the work area" 0 0 1200 800
rc "s|<gap>8<|<gap>20<|; $SHELF"; start $ONE
window 100 100; key super+m
check "a wider gap is wider above the shelf too" 20 20 1160 688

# the sides and bottom of a frame: "left right bottom"
borders() { xprop -id "$W" _NET_FRAME_EXTENTS | sed 's/.*= //; s/,//g' | awk '{ print $1, $2, $4 }'; }
rc; start $ONE
window 100 100; framed_=$(borders); key super+m
# the bottom one without the resize handle, which a maximised window has not
[ "$(borders)" = "$(echo "$framed_" | awk '{ print $1, $2, $1 }')" ] && [ "${framed_%% *}" != 0 ]
ok $? "maximised with a gap, it keeps all its borders (is $(borders), was $framed_)"
rc "s|<gap>8<|<gap>0<|"; start $ONE
window 100 100; key super+m
[ "$(borders | cut -d' ' -f1,2)" = "0 0" ]; ok $? "against the edges it drops the side ones, as before"

# ---- the bar of layouts
# gtk ARGS...: the window of tests/snap/window.py
gtk() {
    stop_windows
    python3 "$ROOT/tests/snap/window.py" "$@" 2>>"$WORK/gtk.log" &
    APPS=$!
    until_ sh -c 'xdotool search --onlyvisible --class "^probe$" >/dev/null 2>&1'
    W=$(xdotool search --onlyvisible --class '^probe$' | tail -1)
    xdotool windowactivate --sync "$W"
    sleep 0.3
}
move() { xdotool mousemove "$1" "$2"; sleep 0.15; }
# hold the title bar of W, and take it where the arguments say, one point at a time
hold() {
    local x y w h
    read -r x y w h <<<"$(frame)"
    move $((x + 60)) $((y + 10))
    xdotool mousedown 1
    move $((x + 60)) $((y + 40))
    while [ $# -gt 1 ]; do move "$1" "$2"; shift 2; done
}
release() { xdotool mouseup 1; sleep 0.4; }
drag() { hold "$@"; release; }
# within X Y WIDTH HEIGHT: W is at X Y, no larger and at most a cell smaller
within() {
    local x y w h
    read -r x y w h <<<"$(frame)"
    [ "$x" = "$1" ] && [ "$y" = "$2" ] && [ "$w" -le "$3" ] && [ "$w" -gt $(($3 - 24)) ] &&
        [ "$h" -le "$4" ] && [ "$h" -gt $(($4 - 24)) ]
}
pixel() { import -window root -crop "1x1+$1+$2" txt:- | tail -1 | grep -o '#[0-9A-F]*'; }
maximised() { xprop -id "$W" _NET_WM_STATE | grep -q MAXIMIZED_VERT; }
alive() { kill -0 "$WM" && xprop -root _NET_SUPPORTING_WM_CHECK | grep -q 'window id'; }

# on a 1200x800 monitor the bar is at 393,8, 414x84; its cards are 90x60 from
# 405,20, one every 100
TOP="600 20"
LEFT="428 50"
RIGHT="472 50"
WHOLE="750 50"

rc; start $ONE
window 300 300
bg=$(pixel 400 40)
hold $TOP
[ "$(pixel 400 40)" != "$bg" ]; ok $? "a bar shows near the top"
move 600 400
[ "$(pixel 400 40)" = "$bg" ]; ok $? "and goes when the pointer leaves it"
release
window 300 300; drag $TOP $LEFT
within 8 8 588 784; ok $? "the left half (is $(frame))"
window 300 300; drag $TOP $RIGHT
within 604 8 588 784; ok $? "the right half (is $(frame))"
window 300 300; before=$(frame); drag $TOP $WHOLE
maximised; ok $? "the whole maximises"
check "with its gap" 8 8 1184 784
key super+m
check "and restoring goes back to where the drag began" $before
window 300 300; before=$(frame); drag 600 300 700 400
! maximised && [ "$(frame | cut -d' ' -f3,4)" = "$(echo $before | cut -d' ' -f3,4)" ] &&
    [ "$(frame)" != "$before" ]
ok $? "away from the bar it is a plain move"
window 300 300; before=$(frame); hold $TOP $LEFT; key Escape; release
check "Escape puts it back" $before
[ "$(pixel 400 40)" = "$bg" ]; ok $? "and takes the bar away"

gtk fixed; hold $TOP
[ "$(pixel 400 40)" = "$bg" ]; ok $? "a fixed size window has no bar"
release
gtk min 1000; drag $TOP $LEFT
[ "$(frame | cut -d' ' -f1)" = 8 ] && [ "$(frame | cut -d' ' -f3)" -ge 1000 ]
ok $? "a window wider than its zone starts at its corner (is $(frame))"

window 300 300; hold $TOP
kill $APPS; wait $APPS 2>/dev/null; APPS=; sleep 0.5; release
alive && [ "$(pixel 400 40)" = "$bg" ]; ok $? "a window that closes mid-drag takes the bar with it"
window 300 300; hold $TOP
"$PREFIX/bin/lumen-wm" --reconfigure; sleep 1; release
alive && [ "$(pixel 400 40)" = "$bg" ]; ok $? "so does reconfiguring"

rc '/<snap>/,/<\/snap>/s/<enabled>yes</<enabled>no</'; start $ONE
window 300 300; hold $TOP
[ "$(pixel 400 40)" = "$bg" ]; ok $? "it can be switched off"
release

# a portrait monitor beside: its bar is at 1543,8, its first card at 1555,20, 40x60
rc; start $ONE 900x1400+1200+0
window 300 300; drag 1650 20 1575 35
within 1208 8 884 688; ok $? "a portrait monitor stacks its halves (is $(frame))"
window 300 300; drag 1650 20 1575 65
within 1208 704 884 688; ok $? "the lower one too (is $(frame))"

# ---- dragging a snapped window away
size() { frame | cut -d' ' -f3,4; }
rc; start $ONE
window 300 300; small=$(size); drag $TOP $LEFT
snapped=$(frame)
drag 700 400 800 450
[ "$(size)" = "$small" ]; ok $? "dragged away, it gets its size back (is $(size), was $small)"
read -r x y w h <<<"$(frame)"
[ 800 -ge "$x" ] && [ 800 -lt $((x + w)) ]; ok $? "and stays under the pointer ($(frame))"
window 300 300; drag $TOP $LEFT; snapped=$(frame)
hold 700 400; key Escape; release
check "Escape returns it to its zone" $snapped
drag 700 400
[ "$(size)" = "$small" ]; ok $? "from where it can be dragged away again"
window 300 300; drag $TOP $LEFT
xdotool windowsize "$W" 400 300; sleep 0.4; resized=$(size)
drag 700 400
[ "$(size)" = "$resized" ]; ok $? "a size given to it since is kept"
window 300 300; drag $TOP $LEFT; drag $TOP $RIGHT; drag 700 400
[ "$(size)" = "$small" ]; ok $? "snapped twice, it still remembers the first size"

# ---- found in review
rc; start $ONE 900x1400+1200+0
window 300 300; before=$(frame); drag 1650 20 1725 50
check "the whole of another monitor maximises there" 1208 8 884 1384
key super+m
check "and restoring goes back to where the drag began" $before
gtk tall 900; drag 1650 20 1575 65
read -r x y w h <<<"$(frame)"
[ $((y + h)) -le 1392 ]; ok $? "too tall for the lower half, it stays on its monitor ($(frame))"
rc; start $ONE
gtk min 1000; drag $TOP $RIGHT
read -r x y w h <<<"$(frame)"
[ "$x" -ge 0 ] && [ $((x + w)) -le 1192 ]; ok $? "nor past the right edge ($(frame))"
gtk dialog; hold $TOP
[ "$(pixel 400 40)" = "$bg" ]; ok $? "a dialog has no bar"
release
# a window already at the top, taken sideways
window 300 0
read -r x y w h <<<"$(frame)"
move $((x + 60)) $((y + 10)); xdotool mousedown 1
move 600 $((y + 14)); move 700 $((y + 12))
[ "$(pixel 400 40)" = "$bg" ]; ok $? "dragging a window at the top does not call the bar"
move 700 300; move 600 20
[ "$(pixel 400 40)" != "$bg" ]; ok $? "leaving the top and coming back does"
release
window 300 0
read -r x y w h <<<"$(frame)"
move $((x + 60)) $((y + 16)); xdotool mousedown 1
move 500 $((y + 16)); move 600 2
[ "$(pixel 400 40)" != "$bg" ]; ok $? "and so does pushing it up"
release

echo "1..$n"
[ "$fails" = 0 ]
