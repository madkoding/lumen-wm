#!/bin/bash
# Test the shelf's <opacity>: starts Lumen on Xvfb with a compositor and looks
# at the islands and at the backdrops behind them.
#
#   tests/shelf/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb, picom,
# hsetroot, xdotool, xwininfo and ImageMagick.
set -u
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:94}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
mkdir -p "$WORK/home"
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config

n=0
fails=0
ok() {
    n=$((n + 1))
    if [ "$1" = 0 ]; then echo "ok $n - $2"
    else echo "not ok $n - $2"; fails=$((fails + 1)); fi
}
backs() { xdotool search --onlyvisible --class '^lumen-backdrop$' 2>/dev/null; }
count() { backs | wc -l; }
# wait up to 5 s for that many of them
wait_backs() {
    local i
    for i in $(seq 50); do [ "$(count)" = "$1" ] && return 0; sleep 0.1; done
    return 1
}
config() {
    sed "0,/<enabled>no</s//<enabled>yes</
         s|<material>theme<|<material>dark<|
         s|<opacity>100<|<opacity>$1<|
         s|</shelf>|<lan>no</lan><battery>no</battery><tray>no</tray></shelf>|" \
        "$ROOT/data/rc.xml" >"$WORK/rc.xml"
}
# the red of the first island's lower left, clear of what is drawn on it
red() {
    import -window root "$WORK/shot.png"
    convert "$WORK/shot.png" -format "%[fx:int(255*p{$1,$2}.r+.5)]" info:
}

Xvfb "$DISPLAY" -screen 0 1000x420x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
hsetroot -solid '#ff0000' >/dev/null
picom --config /dev/null --backend xrender >/dev/null 2>&1 &
sleep 1

config 50
"$PREFIX/bin/lumen-wm" --config-file "$WORK/rc.xml" 2>/dev/null &
wait_backs 2; ok $? "a backdrop behind each island"
set -- $(backs | while read -r w; do
             xwininfo -id "$w" | awk '/Absolute upper-left X/{x=$4}
                 /Absolute upper-left Y/{y=$4} /Height/{print x, y, $2}'
         done | sort -n | head -1)
[ "${3:-0}" = 56 ]; ok $? "as tall as the island"
x=$((${1:-0} + 30)) y=$((${2:-0} + 3))
sleep 1
see=$(red $x $y)
[ "$see" -gt 110 ] && [ "$see" -lt 200 ]; ok $? "the wallpaper shows through (red $see)"

config 100
"$PREFIX/bin/lumen-wm" --reconfigure
wait_backs 0; ok $? "none when opaque"
sleep 1
see=$(red $x $y)
[ "$see" -lt 100 ]; ok $? "the island covers the wallpaper (red $see)"

config 50
"$PREFIX/bin/lumen-wm" --reconfigure
wait_backs 2; ok $? "back again after reconfiguring"

echo "1..$n"
[ "$fails" = 0 ]
