#!/bin/bash
# Test the shelf's status icons (openbox/tray.c): starts Lumen on Xvfb and a
# session bus of its own, with applications (item.c) that register an icon, and
# clicks on them.
#
#   tests/tray/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). ITEM is the
# tray-item binary (default: build/tray-item, from `meson setup build`).
# Needs Xvfb, dbus-run-session, xdotool and ImageMagick.
set -u
if [ -z "${TRAY_TEST_BUS:-}" ]; then
    exec env TRAY_TEST_BUS=1 dbus-run-session -- "$0" "$@"
fi
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ITEM=${ITEM:-$ROOT/build/tray-item}
export DISPLAY=${DISP:-:95}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
[ -x "$ITEM" ] || { echo "Bail out! no $ITEM"; exit 2; }

Xvfb "$DISPLAY" -screen 0 1000x420x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
mkdir -p "$WORK/home"
# only the shelf's own columns that are the same on every machine
sed '0,/<enabled>no</s//<enabled>yes</
     s|</shelf>|<lan>no</lan><battery>no</battery><network></network></shelf>|' \
    "$ROOT/data/rc.xml" >"$WORK/rc.xml"
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config
touch "$WORK/calls"

n=0
fails=0
ok() {
    n=$((n + 1))
    if [ "$1" = 0 ]; then echo "ok $n - $2"
    else echo "not ok $n - $2"; fails=$((fails + 1)); fi
}
# until COMMAND: wait up to 5 s for it to succeed
until_() {
    local i
    for i in $(seq 50); do "$@" && return 0; sleep 0.1; done
    return 1
}
shot() { import -window root "$WORK/shot.png"; }
# the magenta columns of the shelf: their left edges, one icon a line
icons() {
    shot
    convert "$WORK/shot.png" -crop 1000x1+0+376 +repage txt:- |
        awk -F'[,:]' '/#FF00FF/ { if ($1 != last + 1) print $1; last = $1 }'
}
shows() { [ "$(icons | wc -l)" = "$1" ]; }
said() { grep -qx "$1" "$WORK/calls"; }
icon_x() { echo $(($(icons | sed -n "$1p") + 10)); }
click() { xdotool mousemove "$1" 376 click "$2"; sleep 0.8; }

# registered before there is a watcher
"$ITEM" first >>"$WORK/calls" 2>&1 &
first=$!
"$PREFIX/bin/lumen-wm" --sm-disable --config-file "$WORK/rc.xml" \
    2>"$WORK/wm.log" &
wm=$!
until_ shows 1; ok $? "an icon from before Lumen started shows"
"$ITEM" second indicator >>"$WORK/calls" 2>&1 &
second=$!
until_ shows 2; ok $? "a path registers too, next to it"

click "$(icon_x 1)" 1
until_ said "first Activate"; ok $? "a left click activates"
click "$(icon_x 1)" 2
until_ said "first SecondaryActivate"; ok $? "a middle click does its own"
click "$(icon_x 1)" 4
until_ said "first Scroll"; ok $? "the wheel scrolls"

# the menu: title, Open, rule, More, Off, Hide_me; keys walk what is enabled
click "$(icon_x 1)" 3
xdotool key Down Return
until_ said "first clicked 2"; ok $? "a right click opens the menu"
click "$(icon_x 1)" 3
xdotool key Down Down Right; sleep 0.5; xdotool key Return
until_ said "first clicked 7"; ok $? "its submenu works"
click "$(icon_x 2)" 1
xdotool key Down Return
until_ said "second clicked 2"; ok $? "without Activate a click opens the menu"

"$ITEM" third hung >>"$WORK/calls" 2>&1 &
third=$!
sleep 1
click "$(icon_x 1)" 1
shows 2; ok $? "an application that hangs doesn't show nor get in the way"
kill $third

"$ITEM" fourth huge >>"$WORK/calls" 2>&1 &
fourth=$!
until_ shows 3; ok $? "an icon of 786 pixels shows"
kill $fourth
until_ shows 2

"$PREFIX/bin/lumen-wm" --reconfigure; sleep 2
until_ shows 2; ok $? "they stay when Lumen is reconfigured"
"$PREFIX/bin/lumen-wm" --restart; sleep 2
until_ shows 2; ok $? "they come back when Lumen restarts"

# they register again in any order, so either may be the one clicked
click "$(icon_x 1)" 3
xdotool key Up Return
until_ grep -q " clicked 9$" "$WORK/calls" && until_ shows 1
ok $? "a passive icon hides"
if said "first clicked 9"; then kill $second; else kill $first; fi
until_ shows 0; ok $? "an application that ends takes its icon away"
kill -0 $wm 2>/dev/null; ok $? "Lumen is still running"

echo "1..$n"
if [ $fails != 0 ]; then
    sed 's/^/# wm: /' "$WORK/wm.log"
    sed 's/^/# /' "$WORK/calls"
    [ -n "${SHOT:-}" ] && cp "$WORK/shot.png" "$SHOT"
    exit 1
fi
