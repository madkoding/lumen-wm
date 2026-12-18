#!/bin/bash
# The compositor with use-damage repaints only what changed: a window dragged with the
# curtain wobble, then let go, leaves no trail where it went, and one closed into dust
# leaves no specks behind. Mesa's GLX on Xvfb has no buffer age, so the compositor is
# told the age (LUMEN_TEST_BUFFER_AGE) or it would repaint everything every frame.
#
#   tests/compositor/damage.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local), with lumen-compositor.
# Needs Xvfb (with GLX: Mesa), hsetroot, xterm, xdotool and ImageMagick.
# KEEP=dir keeps the screenshots.
set -u
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:92}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; [ -n "${KEEP:-}" ] && cp "$WORK"/*.png "$KEEP"/ 2>/dev/null; rm -rf "$WORK"' EXIT
mkdir -p "$WORK/home"
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config NO_AT_BRIDGE=1

n=0
fails=0
ok() {
    n=$((n + 1))
    if [ "$1" = 0 ]; then echo "ok $n - $2"
    else echo "not ok $n - $2"; fails=$((fails + 1)); fi
}
BG=336633
# Pixels of the screen that are neither the root's colour nor inside the box
# x0 y0 x1 y1 (where the window is now, with room for its shadow)
stray() {
    import -window root "$WORK/$1.png"
    convert "$WORK/$1.png" -fuzz 0.5% -fill black -opaque "#$BG" -fill white +opaque black \
        -fill black -draw "rectangle $2,$3 $4,$5" -alpha off -colorspace gray \
        -format '%[fx:int(mean*w*h+.5)]' info:
}

cat >"$WORK/compositor.conf" <<'EOF'
backend = "glx";
vsync = false;
use-damage = true;
shadow = true;
shadow-radius = 12;
corner-radius = 10;
fading = false;
wobbly-windows = true;
wobbly-style = "curtain";
wobbly-strength = 1.5;
smooth-move = true;
rules = ({ match = "window_type = 'normal'";
           animations = ({ triggers = [ "close" ]; suppressions = [ "geometry" ];
                           dust = { duration = 1.2; start = 0; end = 1; };
                           opacity = 1; shadow-opacity = 1; blur-opacity = 0; }); });
EOF

Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xdpyinfo >/dev/null 2>&1 && break; sleep 0.1; done
hsetroot -solid "#$BG" >/dev/null
LUMEN_TEST_BUFFER_AGE=1 "$PREFIX/bin/lumen-compositor" --config "$WORK/compositor.conf" >"$WORK/compositor.log" 2>&1 &
sleep 1
"$PREFIX/bin/lumen-wm" --config-file "$ROOT/data/rc.xml" >/dev/null 2>&1 &
sleep 1
xterm -bg '#ddddff' -fg black -geometry 60x16+120+120 -e sleep 120 &
XTERM=$!
for i in $(seq 50); do W=$(xdotool search --onlyvisible --class xterm 2>/dev/null | head -1); [ -n "$W" ] && break; sleep 0.1; done
sleep 1
kill -0 "$(pgrep -n -f "$PREFIX/bin/lumen-compositor")" 2>/dev/null; ok $? "the compositor runs"

# X Y WIDTH HEIGHT of the client (xdotool's position is off by the frame's)
where() {
    eval "$(xwininfo -id "$W" | awk '/Absolute upper-left X/{print "X="$NF} /Absolute upper-left Y/{print "Y="$NF}
                                   /^  Width/{print "WIDTH="$NF} /^  Height/{print "HEIGHT="$NF}')"
}
frame() { # x0 y0 x1 y1 of the window with its frame, and room around it for the shadow
    where
    echo $((X - 40)) $((Y - 60)) $((X + WIDTH + 40)) $((Y + HEIGHT + 40))
}
where
# The title bar, a little right of the left edge
xdotool mousemove $((X + 40)) $((Y - 12)) mousedown 1
for s in $(seq 1 40); do xdotool mousemove $((X + 40 + s * 9)) $((Y - 12 + s * 6)); sleep 0.02; done
for s in $(seq 1 20); do xdotool mousemove $((X + 400 - s * 8)) $((Y + 228 - s * 3)); sleep 0.02; done
xdotool mouseup 1
sleep 3        # the curtain glides back flat in a second
read -r a b c d <<<"$(frame)"
s=$(stray moved "$a" "$b" "$c" "$d")
[ "$s" = 0 ]; ok $? "a dragged window leaves no trail ($s stray pixels)"

# And the same after a wobble that ends where it began, the window still
where
xdotool mousemove $((X + 40)) $((Y - 12)) mousedown 1
for s in $(seq 1 15); do xdotool mousemove $((X + 40 + s * 12)) $((Y - 12)); sleep 0.015; done
for s in $(seq 1 15); do xdotool mousemove $((X + 220 - s * 12)) $((Y - 12)); sleep 0.015; done
xdotool mouseup 1
sleep 3
read -r a b c d <<<"$(frame)"
s=$(stray swung "$a" "$b" "$c" "$d")
[ "$s" = 0 ]; ok $? "nor does one swung back to where it was ($s stray pixels)"
# Closed, it turns to dust that blows up and to the right, far out of its rectangle
kill "$XTERM"
sleep 2.5
s=$(stray dust 0 0 0 0)
[ "$s" = 0 ]; ok $? "a window closed into dust leaves no specks behind ($s stray pixels)"
! grep -iE 'error|assert' "$WORK/compositor.log"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
