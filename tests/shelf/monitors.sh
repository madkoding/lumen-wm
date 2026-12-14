#!/bin/bash
# Test the room the shelf keeps on screens of several monitors: a maximised
# window stops above the shelf wherever its monitor ends, and on the other
# monitors it takes the whole height. Runs Lumen on Xvfb.
#
#   tests/shelf/monitors.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb, a C
# compiler, xterm, xdotool, xprop and xwininfo.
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
# what the shelf keeps from the bottom of its monitor
ROOM=80
# and what a maximised window keeps from the edge of a monitor without it
GAP=8

# rc SHELF_MONITOR
rc() {
    sed "0,/<enabled>no</s//<enabled>yes</
         s|<primaryMonitor>[^<]*<|<primaryMonitor>$1<|
         s|</keyboard>|<keybind key=\"W-m\"><action name=\"Maximize\"/></keybind></keyboard>|" \
        "$ROOT/data/rc.xml" >"$XDG_CONFIG_HOME/lumen/rc.xml"
}
# bottom X Y: maximise a window that starts at X,Y; print where its frame ends
bottom() {
    local w e y h
    xterm -class probe -geometry "20x5+$1+$2" >/dev/null 2>&1 &
    local pid=$!
    until_ sh -c 'xdotool search --onlyvisible --class "^probe$" >/dev/null 2>&1'
    w=$(xdotool search --onlyvisible --class '^probe$' | tail -1)
    sleep 0.5
    xdotool windowactivate --sync "$w" key super+m
    sleep 0.5
    y=$(xwininfo -id "$w" | sed -n 's/.*Absolute upper-left Y: *//p')
    h=$(xwininfo -id "$w" | sed -n 's/.*Height: *//p')
    e=$(xprop -id "$w" _NET_FRAME_EXTENTS | sed 's/.*, //')
    echo $((y + h + e))
    kill $pid 2>/dev/null
    wait $pid 2>/dev/null
}
# layout SHELF_MONITOR WxH+X+Y...: restart Lumen on those monitors
layout() {
    local shelf=$1
    shift
    [ -n "${WM:-}" ] && { kill "$WM"; wait "$WM" 2>/dev/null; }
    rc "$shelf"
    FAKE_MONITORS="$*" LD_PRELOAD="$WORK/monitors.so" \
        "$PREFIX/bin/lumen-wm" --sm-disable >/dev/null 2>&1 &
    WM=$!
    until_ sh -c 'xprop -root _NET_SUPPORTING_WM_CHECK | grep -q "window id"'
    sleep 1
}

${CC:-cc} -shared -fPIC -o "$WORK/monitors.so" "$ROOT/tests/shelf/monitors.c" ||
    { echo "Bail out! the fake monitors did not build"; exit 2; }
Xvfb "$DISPLAY" -screen 0 1400x1300x24 >/dev/null 2>&1 &
until_ xdotool getdisplaygeometry >/dev/null 2>&1 ||
    { echo "Bail out! no X server"; exit 2; }

# check TEXT X Y WANTED
check() {
    local got
    got=$(bottom "$2" "$3")
    [ "$got" = "$4" ]; ok $? "$1 (ends at $got, wanted $4)"
}

layout 1 700x600+0+0 500x900+700+0
check "beside a taller monitor, the shelf's keeps its room" 100 100 $((600 - ROOM))
check "and the taller one is left whole" 800 100 $((900 - GAP))

layout 2 700x600+0+0 500x900+700+0
check "with the shelf on the taller one, its room is there" 800 100 $((900 - ROOM))
check "and none on the shorter" 100 100 $((600 - GAP))

layout 1 700x400+0+0 500x1200+700+0
check "even beside a monitor three times as tall" 100 50 $((400 - ROOM))

layout 1 700x600+500+0 500x700+0+150
check "beside a monitor that sits lower" 600 100 $((600 - ROOM))
check "which is left whole" 100 300 $((850 - GAP))

layout 1 900x500+0+0 900x600+0+500
check "above another monitor" 100 100 $((500 - ROOM))
check "which is left whole too" 100 700 $((1100 - GAP))

echo "1..$n"
[ "$fails" = 0 ]
