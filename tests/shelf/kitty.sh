#!/bin/bash
# Test Kitty's island: it shows while Kitty is on the session bus, changes with
# its state, fades when she goes, and never stalls the shelf.
#
#   tests/shelf/kitty.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). LUMEN names another
# binary; SHOT=dir keeps the pictures. Needs Xvfb, xdotool, ImageMagick and
# dbus-daemon.
set -u
PREFIX=${1:-/usr/local}
LUMEN=${LUMEN:-$PREFIX/bin/lumen-wm}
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

dbus-daemon --session --nofork --print-address >"$WORK/addr" &
sleep 0.5
export DBUS_SESSION_BUS_ADDRESS=$(head -1 "$WORK/addr")

sed "0,/<enabled>no</s//<enabled>yes</
     s|<material>theme<|<material>dark<|
     s|</shelf>|<lan>no</lan><battery>no</battery><tray>no</tray><kitty><enabled>yes</enabled></kitty></shelf>|" \
    "$ROOT/data/rc.xml" >"$WORK/rc.xml"

Xvfb "$DISPLAY" -screen 0 1200x300x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
"$LUMEN" --sm-disable --config-file "$WORK/rc.xml" >/dev/null 2>&1 &
sleep 3

shot() { import -window root "$WORK/$1.png"; [ -n "${SHOT:-}" ] && mkdir -p "$SHOT" && cp "$WORK/$1.png" "$SHOT/kitty-$1.png"; }
# how many pixels differ between two shots in the band of the shelf
differ() { compare -metric AE -fuzz 8% "$WORK/$1.png" "$WORK/$2.png" null: 2>&1 | awk '{print int($1)}'; }

shot without
: >"$WORK/log"
mkfifo "$WORK/in"
python3 "$ROOT/tests/shelf/fake_kitty.py" "$WORK/log" <>"$WORK/in" >"$WORK/out" &
FAKE=$!
sleep 1.5
shot idle
[ "$(differ without idle)" -gt 100 ]; ok $? "the island shows once Kitty is on the bus"

# find the island: a click on it reaches the fake as ToggleBubble with its rectangle
for x in $(seq 200 20 1000); do
    xdotool mousemove "$x" 280 click 1
    sleep 0.15
    grep -q '^toggle' "$WORK/log" && break
done
read -r _ ix iy iw ih < <(grep '^toggle' "$WORK/log" | head -1)
[ -n "${iw:-}" ] && [ "$iw" -gt 40 ] && [ "$ih" -gt 30 ]
ok $? "a click gives Kitty the island's rectangle (${ix:-?},${iy:-?} ${iw:-?}x${ih:-?})"

region="${iw:-100}x${ih:-56}+${ix:-0}+${iy:-0}"
crop() { convert "$WORK/$1.png" -crop "$region" +repage "$WORK/$1-k.png"; }
crop idle
# she sits in the middle of the island: as much room above her as below
sw=44
convert "$WORK/idle.png" -crop "${sw}x${ih:-56}+$(( ${ix:-0} + (${iw:-100} - sw) / 2 ))+${iy:-0}" +repage \
    -bordercolor "$(convert "$WORK/idle.png" -crop "1x1+$(( ${ix:-0} + ${iw:-100} / 2 ))+$(( ${iy:-0} + 1 ))" -format '%[pixel:p{0,0}]' info:)" \
    -border 1 -fuzz 6% -trim -format '%h %Y' info: >"$WORK/trim" 2>/dev/null
read -r th ty <"$WORK/trim"; ty=${ty#+}; top=$(( ${ty:-0} - 1 )); bottom=$(( ${ih:-56} - top - ${th:-0} ))
[ "${th:-0}" -gt 30 ] && [ $(( top - bottom )) -le 1 ] && [ $(( bottom - top )) -le 1 ]
ok $? "she is centred vertically (${top} px above, ${bottom} px below)"
echo "state working" >"$WORK/in"; sleep 1.5; shot working; crop working
[ "$(compare -metric AE -fuzz 8% "$WORK/idle-k.png" "$WORK/working-k.png" null: 2>&1 | awk '{print int($1)}')" -gt 10 ]
ok $? "the island changes when she starts working"

echo "face ( o.o )" >"$WORK/in"; echo "state idle" >"$WORK/in"; sleep 1.5; shot face; crop face
[ "$(compare -metric AE -fuzz 8% "$WORK/idle-k.png" "$WORK/face-k.png" null: 2>&1 | awk '{print int($1)}')" -gt 10 ]
ok $? "the island follows her face"

# the menu runs the bus calls
xdotool mousemove $((ix + iw / 2)) $((iy + ih / 2)) click 3; sleep 0.5; shot menu
[ "$(differ face menu)" -gt 100 ]; ok $? "a right click opens a menu above the island"
xdotool key Escape; sleep 0.3

# a Kitty that hangs: the shelf must keep answering
kill -STOP $FAKE
xdotool mousemove $((ix + iw / 2)) $((iy + ih / 2)) click 1
sleep 0.5
kill -KILL $FAKE; wait $FAKE 2>/dev/null
sleep 1.5; shot gone; crop gone
[ "$(compare -metric AE -fuzz 8% "$WORK/face-k.png" "$WORK/gone-k.png" null: 2>&1 | awk '{print int($1)}')" -gt 10 ]
ok $? "the island fades when Kitty goes, even after she hung"
kill -0 $! 2>/dev/null; pgrep -x lumen-wm >/dev/null; ok $? "the window manager is still running"

echo "1..$n"
[ "$fails" = 0 ]
