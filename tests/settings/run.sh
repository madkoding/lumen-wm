#!/bin/bash
# Test Lumen Settings (desktop/lumen-settings and its modules): the two layers
# without a window, then every page on Xvfb with Lumen running, with stand-ins
# for the sound, Bluetooth and XFCE tools.
#
#   tests/settings/run.sh [PREFIX]
#
# SHOTS=dir keeps a picture of each page (needs import).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PREFIX=${1:-/usr/local}
PY="/usr/bin/python3 -B -W ignore::ResourceWarning"
if [ -z "${SETTINGS_TEST_BUS:-}" ]; then
    $PY "$HERE/config_test.py" || exit 1
    $PY "$HERE/system_test.py" || exit 1
    $PY "$HERE/work_test.py" || exit 1
    $PY "$HERE/kitty_test.py" || exit 1
    SETTINGS_TEST_BUS=1 NO_AT_BRIDGE=1 exec dbus-run-session -- "$0" "$@"
fi
export DISPLAY=${DISP:-:91} LC_ALL=C.UTF-8 LANGUAGE=es
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export LANGUAGE=es     # the cases read the words as translated
export HOME=$WORK/home PATH=$WORK/bin:$PREFIX/bin:$PATH CALLS=$WORK/calls SLOW=$WORK/slow
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share XDG_STATE_HOME=$HOME/.local/state \
       XDG_CACHE_HOME=$HOME/.cache
mkdir -p "$WORK/bin" "$XDG_CONFIG_HOME/lumen" "$XDG_DATA_HOME"
cp "$HERE/../../data/rc.xml" "$XDG_CONFIG_HOME/lumen/rc.xml"
sed -i 's|<name>Clearlooks</name>|<name>Lumen-Mocha</name>|' "$XDG_CONFIG_HOME/lumen/rc.xml"

stub() { printf '#!/bin/sh\necho "%s $*" >>"$CALLS"\n%s\n' "$1" "$2" >"$WORK/bin/$1"; chmod +x "$WORK/bin/$1"; }
stub wpctl 'if [ "$1" = status ]; then printf "Audio\n ├─ Sinks:\n │  *   38. Altavoces [vol: 0.35]\n ├─ Sources:\n │  *   46. Micro [vol: 1.00]\n"; fi'
stub bluetoothctl '[ -e "$SLOW" ] && sleep 2
case "$1" in devices) echo "Device AA:BB:CC:DD:EE:FF Cascos";; show) printf "Controller x\n\tPowered: yes\n";; info) printf "Device x\n\tPaired: yes\n\tConnected: no\n";; esac'
stub xfconf-query 'exit 0'
stub lumen-notify 'exit 0'
stub nitrogen 'exit 0'
stub xrandr 'case "$*" in
*--listmonitors*) printf "Monitors: 2\n 0: +DP-0 900/249x1600/443+0+102  DP-0\n 1: +*DP-2 3440/797x1440/333+900+0  DP-2\n";;
*--query*) printf "DP-0 connected 900x1600+0+102 left (normal) 1mm x 1mm\n   1600x900  60.00*+\nDP-2 connected primary 3440x1440+900+0 (normal) 1mm x 1mm\n   3440x1440  74.98*+  59.97\n";;
esac'
mkdir -p "$HOME/Pictures" "$XDG_DATA_HOME/lumen-wm/wallpapers"
convert -size 320x180 gradient:navy-orange "$XDG_DATA_HOME/lumen-wm/wallpapers/uno.png"
convert -size 320x180 gradient:green-black "$HOME/Pictures/dos.png"
convert -size 320x180 gradient:red-white "$HOME/Pictures/tres.png"
stub notify-send 'exit 0'
# the work environment: its command and its timers
cp "$HERE/../../data/menu.xml" "$XDG_CONFIG_HOME/lumen/menu.xml"
stub work 'exit 0'
stub kitty 'exit 0'
stub gdbus 'exit 1'
stub systemctl 'case "$*" in *is-enabled*) echo enabled ;; esac'
stub flatpak 'exit 0'
stub xdpyinfo 'printf "XINERAMA version 1.1\n  head #0: 3440x1440 @ 900,0\n  head #1: 900x1600 @ 0,102\n"'

Xvfb "$DISPLAY" -screen 0 1280x860x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; read -rt 0.1 <> <(:); done
lumen-wm --sm-disable >"$WORK/wm.log" 2>&1 &
for i in $(seq 50); do xprop -root _NET_SUPPORTING_WM_CHECK | grep -q window && break; read -rt 0.1 <> <(:); done
timeout 120 $PY "$HERE/ui_test.py" "$PREFIX"
