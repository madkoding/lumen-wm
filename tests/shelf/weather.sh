#!/bin/bash
# Test that the weather sits on the same two lines as the clock: the
# temperature with the time, the sky and the days with the date.
#
#   tests/shelf/weather.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). LUMEN names another
# binary and FONT another font; SHOT keeps the picture. Needs Xvfb and
# ImageMagick.
set -u
PREFIX=${1:-/usr/local}
LUMEN=${LUMEN:-$PREFIX/bin/lumen-wm}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:93}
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
near() { [ -n "$1" ] && [ -n "$2" ] && [ $(($1 - $2)) -ge -1 ] && [ $(($1 - $2)) -le 1 ]; }

# only digits and capitals, which all reach from the baseline to the same height
printf '#!/bin/sh\nprintf "88\\nHHHH\\nHHH|88|%%s\\nHHH|88|%%s\\nHHH|88|%%s\\n" %s\n' \
    "${GLYPHS:-cloud sun rain}" >"$WORK/weather"
chmod +x "$WORK/weather"
sed "0,/<enabled>no</s//<enabled>yes</
     s|<material>theme<|<material>dark<|
     s|<clock>[^<]*<|<clock>88:88<|
     s|<date>[^<]*<|<date>HHHH<|
     s|</shelf>|<lan>no</lan><battery>no</battery><tray>no</tray><weather><command>$WORK/weather</command></weather></shelf>|
     ${FONT:+0,/<font><\/font>/s||<font>$FONT</font>|}" \
    "$ROOT/data/rc.xml" >"$WORK/rc.xml"

Xvfb "$DISPLAY" -screen 0 1000x200x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
"$LUMEN" --sm-disable --config-file "$WORK/rc.xml" >/dev/null 2>&1 &
sleep 3
import -window root "$WORK/shot.png"
[ -n "${SHOT:-}" ] && cp "$WORK/shot.png" "$SHOT"

# the light pixels of the shelf, as columns of ink: "x0 x1 y0 y1" for each run
# of columns no more than 8 px apart
convert "$WORK/shot.png" -crop 1000x52+0+130 +repage -colorspace Gray \
    -threshold 38% txt:- | awk -F'[,: ]+' '
    /white|#FFFFFF|gray\(255\)/ { x = $1; y = $2; c[x] = 1
        if (!(x in t) || y < t[x]) t[x] = y
        if (!(x in b) || y > b[x]) b[x] = y }
    END { last = -99
        for (x = 0; x < 1000; ++x) if (x in c) {
            if (x - last > 8) { if (last >= 0) print s, last, lo, hi
                                s = x; lo = 99; hi = -1 }
            if (t[x] < lo) lo = t[x]
            if (b[x] > hi) hi = b[x]
            last = x }
        if (last >= 0) print s, last, lo, hi }' >"$WORK/runs"
[ -n "${DEBUG:-}" ] && cat "$WORK/runs"
# the launcher, the temperature over the sky, three days, the clock, two glyphs
mapfile -t runs <"$WORK/runs"
[ ${#runs[@]} = 8 ]; ok $? "the weather, its three days and the clock show"
read -r _ _ top bottom <<<"${runs[5]:-}"
read -r _ _ t b <<<"${runs[1]:-}"
near "$t" "$top"; ok $? "the temperature starts where the time does ($t, $top)"
near "$b" "$bottom"; ok $? "the sky ends where the date does ($b, $bottom)"
for i in 2 3 4; do
    read -r _ _ t b <<<"${runs[i]:-}"
    near "$b" "$bottom"; ok $? "day $((i - 1)) ends where the date does ($b, $bottom)"
    [ -n "$t" ] && [ "$t" -ge $((top - 4)) ]
    ok $? "its glyph stays by the time's line ($t, $top)"
done
echo "1..$n"
[ "$fails" = 0 ]
