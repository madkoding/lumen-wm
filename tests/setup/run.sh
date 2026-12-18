#!/bin/bash
# tests/setup/run.sh PREFIX: what lumen-setup writes, and then Lumen started
# with it on Xvfb, where its shelf has to keep its room. Needs a build installed
# in PREFIX (meson install), Xvfb, xprop.
set -u
PREFIX=${1:?usage: tests/setup/run.sh PREFIX}
HERE=$(cd "$(dirname "$0")" && pwd)
/usr/bin/python3 -B "$HERE/distro_test.py" "$PREFIX" || exit 1
/usr/bin/python3 -B "$HERE/setup_test.py" "$PREFIX" || exit 1

WORK=$(mktemp -d)
xvfb= wm=
trap 'kill $wm $xvfb 2>/dev/null; wait 2>/dev/null; rm -rf -- "${WORK:?}"' EXIT
export HOME=$WORK/home DISPLAY=${DISP:-:97} PATH=$PREFIX/bin:$PATH
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share XDG_CACHE_HOME=$HOME/.cache
export XDG_DATA_DIRS=$PREFIX/share:/usr/local/share:/usr/share
mkdir -p "$HOME"
[ -e "/tmp/.X11-unix/X${DISPLAY#:}" ] && { echo "display $DISPLAY is in use; set DISP"; exit 2; }
"$PREFIX/bin/lumen-setup" >"$WORK/setup.log" 2>&1 || { cat "$WORK/setup.log"; exit 1; }
Xvfb $DISPLAY -screen 0 1280x800x24 -nolisten tcp >"$WORK/xvfb.log" 2>&1 & xvfb=$!
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; read -rt 0.1 <> <(:); done
lumen-wm --sm-disable >"$WORK/wm.log" 2>&1 & wm=$!
# the screen's own height: some Xvfb builds (Arch's) do not take -screen's size
screen=$(xwininfo -root 2>/dev/null | awk '/Height:/{print $2}')
screen=${screen:-800}
height=$screen
# 20 s at most: a first start may build fontconfig's cache
for i in $(seq 200); do
    height=$(xprop -root _NET_WORKAREA 2>/dev/null | awk -F'[=,]' '{print $5 + 0}')
    [ "${height:-$screen}" -gt 0 ] && [ "${height:-$screen}" -lt "$screen" ] && break
    read -rt 0.1 <> <(:)
done
if [ "${height:-$screen}" -gt 0 ] && [ "${height:-$screen}" -lt "$screen" ]; then
    echo "ok - Lumen starts with it and the shelf keeps $((screen - height)) px"
else
    echo "not ok - no room kept for the shelf (work area: $(xprop -root _NET_WORKAREA 2>&1))"
    echo "# the screen: $screen px high"; xwininfo -root 2>&1 | sed 's/^/#   /'
    xrandr --query 2>&1 | sed 's/^/#   /'
    echo "# lumen-wm:"; sed 's/^/#   /' "$WORK/wm.log"
    echo "# Xvfb:"; sed 's/^/#   /' "$WORK/xvfb.log"
    echo "# lumen-setup:"; sed 's/^/#   /' "$WORK/setup.log"
    exit 1
fi
if grep -iE 'error|invalid|unable' "$WORK/wm.log"; then echo "not ok - Lumen complained"; exit 1; fi
echo "ok - and complains of nothing"
