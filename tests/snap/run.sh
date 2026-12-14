#!/bin/bash
# Test the snap layouts and the gap around maximised and snapped windows. Runs
# Lumen on Xvfb, on monitors faked as for tests/shelf/monitors.sh.
#
#   tests/snap/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb, a C
# compiler, xterm, xdotool, xprop, xwininfo and ImageMagick.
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

echo "1..$n"
[ "$fails" = 0 ]
