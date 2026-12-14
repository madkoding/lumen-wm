#!/bin/bash
# Test the windows a tile shows while the pointer is on it. Runs Lumen on Xvfb
# with a compositor, which is what keeps the windows that are covered.
#
#   tests/shelf/preview.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb, picom,
# xterm, xdotool and ImageMagick.
set -u
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:95}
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
until_() {
    local i
    for i in $(seq 30); do "$@" && return 0; sleep 0.1; done
    return 1
}
win() { xdotool search --classname "^$1\$" 2>/dev/null | tail -1; }
shown() { xdotool search --onlyvisible --classname "^$1\$" >/dev/null 2>&1; }
hidden() { ! shown "$1"; }
# the middle of what the panel shows in a colour, "x y", above the shelf and
# away from the windows themselves
spot() {
    import -window root -crop 1000x250+0+380 +repage "$WORK/shot.png"
    convert "$WORK/shot.png" -fuzz 8% -fill '#010203' +opaque "$1" \
        -fill white -opaque "$1" -fill black -opaque '#010203' \
        -format '%@ %[fx:mean*w*h]' info: 2>/dev/null |
        awk -F'[x+ ]' '$5 > 400 { printf "%d %d\n", $3 + $1 / 2,
                                  $4 + $2 / 2 + 380 }'
}
see() { [ -n "$(spot "$1")" ]; }
gone() { [ -z "$(spot "$1")" ]; }
config() {
    sed "0,/<enabled>no</s//<enabled>yes</
         s|<material>theme<|<material>dark<|
         s|<previews>yes<|<previews>$1<|
         s|</shelf>|<lan>no</lan><battery>no</battery><tray>no</tray><attention>no</attention></shelf>|" \
        "$ROOT/data/rc.xml" |
        python3 -c '
import re, sys
print(re.sub(r"(<shelf>.*?)<pins>.*?</pins>",
             r"\1<pins><pin><name>Term</name><command>true</command>"
             r"<class>Term</class></pin></pins>",
             sys.stdin.read(), count=1, flags=re.S))' >"$WORK/rc.xml"
}

Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
picom --config /dev/null --backend xrender >/dev/null 2>&1 &
sleep 1
config yes
"$PREFIX/bin/lumen-wm" --sm-disable --config-file "$WORK/rc.xml" \
    2>"$WORK/wm.log" &
wm=$!
sleep 2
xterm -name red -class Term -bg '#c01010' -fg '#c01010' -cr '#c01010' \
    -geometry 60x15+20+20 -e sleep 999 &
red=$!
sleep 1
xterm -name green -class Term -bg '#10a010' -fg '#10a010' -cr '#10a010' \
    -geometry 60x15+20+20 -e sleep 999 &
sleep 2
# the pin comes after the launcher and a rule, from the left end of the first
# island: 8 + 40 + 17, and half its 40
import -window root -crop 1000x1+0+656 +repage "$WORK/bar.png"
left=$(convert "$WORK/bar.png" -fuzz 8% -trim -format '%X' info: | tr -d +)
tile=$((left + 85))
point() { xdotool mousemove "$1" 656; }
away() { xdotool mousemove 5 5; }

point $tile
until_ see '#c01010' && until_ see '#10a010'
ok $? "the pointer on a tile shows its windows, also the covered one"
away
until_ gone '#c01010'; ok $? "and they go when it leaves"

point $tile; until_ see '#c01010'
set -- $(spot '#c01010')
xdotool mousemove "$1" "$2"; sleep 1
see '#c01010'; ok $? "they stay while the pointer is on them"
xdotool click 1; sleep 0.5
[ "$(xdotool getactivewindow)" = "$(win red)" ]
ok $? "a click goes to that window"
until_ gone '#10a010'; ok $? "and puts the others away"

xdotool windowminimize "$(win red)"; until_ hidden red; sleep 1
away; sleep 0.3; point $tile
until_ see '#c01010'; ok $? "a minimised window shows as it was"
set -- $(spot '#c01010')
xdotool mousemove "$1" "$2" click 1
until_ shown red && sleep 0.3 &&
    [ "$(xdotool getactivewindow)" = "$(win red)" ]
ok $? "a click brings it back"

away; sleep 0.3; point $tile; until_ see '#c01010'
kill $red
until_ gone '#c01010' && see '#10a010'
ok $? "one that closes meanwhile is taken out"
away; until_ gone '#10a010'

point $tile; sleep 0.1; xdotool click 1; sleep 0.8
gone '#10a010'; ok $? "a click on the tile is enough: no windows then"
away; sleep 0.3
xdotool windowactivate --sync "$(win green)"
config no
"$PREFIX/bin/lumen-wm" --reconfigure; sleep 1.5
point $tile; sleep 1
gone '#10a010'; ok $? "nor with <previews> off"
kill -0 $wm 2>/dev/null; ok $? "and it is still running"

echo "1..$n"
if [ $fails != 0 ]; then
    sed 's/^/# wm: /' "$WORK/wm.log"
    exit 1
fi
