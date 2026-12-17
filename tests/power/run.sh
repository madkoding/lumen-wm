#!/bin/bash
# lumen-power on Xvfb: the screen's and the monitors' times from the settings, kept on while a program asks
# (org.freedesktop.ScreenSaver), the suspension by idleness, and what the power button does.
#
#   tests/power/run.sh PREFIX
set -u
PREFIX=${1:-/usr/local}
if [ -z "${POWER_TEST_BUS:-}" ]; then POWER_TEST_BUS=1 exec dbus-run-session -- "$0" "$@"; fi
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config DISPLAY=${DISP:-:94} NO_AT_BRIDGE=1
export PATH=$WORK/bin:$PREFIX/bin:$PATH LUMEN_POWER_MINUTE=10 LUMEN_POWER_TICK=1 CALLS=$WORK/calls
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/nonexistent      # not the machine's logind
mkdir -p "$HOME/.config/lumen" "$WORK/bin"
printf '#!/bin/sh\necho "systemctl $*" >>"$CALLS"\n' >"$WORK/bin/systemctl"; chmod +x "$WORK/bin/systemctl"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 100); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 800x600x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
SETTINGS=$HOME/.config/lumen/settings.json
settings() {   # settings blank sleep off inactivity button
    printf '{"power": {"/blank-on-ac": %s, "/dpms-on-ac-sleep": %s, "/dpms-on-ac-off": %s, "/inactivity-on-ac": %s,
  "/power-button-action": %s}, "_imported": ["xsettings", "keyboards", "keyboard-layout", "pointers", "power"]}' \
        "$1" "$2" "$3" "$4" "$5" >"$SETTINGS.new"; mv "$SETTINGS.new" "$SETTINGS"
}
q() { xset q | tr -s ' ' | tr '\n' ' '; }
settings 2 3 4 0 3
lumen-power --daemon 2>"$WORK/err" &
until_ eval 'q | grep -q "timeout: 20 "'; ok $? "the screen blanks after the minutes in the settings"
NODPMS=0; q | grep -q 'does not have the DPMS' && NODPMS=1       # Xvfb has none
if [ $NODPMS = 0 ]; then
    q | grep -q 'Standby: 30 Suspend: 30 Off: 40'; ok $? "and the monitors sleep and go off"
    q | grep -q 'DPMS is Enabled'; ok $? "with DPMS on"
else
    ok 0 "and the monitors sleep and go off # SKIP no DPMS"; ok 0 "with DPMS on # SKIP no DPMS"
fi
settings 5 0 0 0 3
until_ eval 'q | grep -q "timeout: 50 "'; ok $? "a change in the settings applies at once"
if [ $NODPMS = 0 ]; then q | grep -q 'DPMS is Disabled'; ok $? "and no monitor time turns DPMS off"
else ok 0 "and no monitor time turns DPMS off # SKIP no DPMS"; fi

# a program that asks and stays, as a video player does, and lets go when it is done
python3 -c '
import os, sys, time
from gi.repository import Gio, GLib
c = Gio.bus_get_sync(Gio.BusType.SESSION)
cookie = c.call_sync("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver",
                     "Inhibit", GLib.Variant("(ss)", ("video", "playing")), None, 0, -1).unpack()[0]
open(sys.argv[1] + ".cookie", "w").write(str(cookie))
while not os.path.exists(sys.argv[1]):
    time.sleep(0.1)
c.call_sync("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver",
            "UnInhibit", GLib.Variant("(u)", (cookie,)), None, 0, -1)' "$WORK/release" &
until_ test -s "$WORK/release.cookie"; ok $? "a program can ask to keep the screen on"
until_ eval '! q | grep -q "timeout: 50 "'; ok $? "and it does not blank"
touch "$WORK/release"
until_ eval 'q | grep -q "timeout: 50 "'; ok $? "until it lets go"
python3 -c '
import gi
from gi.repository import Gio, GLib
c = Gio.bus_get_sync(Gio.BusType.SESSION)
c.call_sync("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "Inhibit",
            GLib.Variant("(ss)", ("a", "b")), None, 0, -1)'
until_ eval 'q | grep -q "timeout: 50 "'; ok $? "or goes away without doing so"

: >"$CALLS"
xdotool mousemove 5 5       # the idleness starts now
settings 0 0 0 1 3          # suspend after 1 "minute": 10 seconds
sleep 5; ! grep -q suspend "$CALLS"; ok $? "it does not suspend before"
for i in $(seq 100); do grep -q 'systemctl suspend' "$CALLS" && break; sleep 0.2; done
grep -q 'systemctl suspend' "$CALLS"; ok $? "the computer suspends when idle for as long as the settings say"
: >"$CALLS"; settings 0 0 0 0 3; lumen-power --button 2>/dev/null &
sleep 1.5; ! grep -q . "$CALLS"; ok $? "the button asks, when it is set to ask"
xdotool search --onlyvisible --name '^Power$|^Energía$' >/dev/null; ok $? "with a window"
kill %2 2>/dev/null
for pair in "4 poweroff" "1 suspend" "2 hibernate"; do
    : >"$CALLS"; settings 0 0 0 0 "${pair% *}"; lumen-power --button
    until_ grep -q "systemctl ${pair#* }" "$CALLS"; ok $? "the button's action ${pair% *} runs ${pair#* }"
done
: >"$CALLS"; settings 0 0 0 0 0; lumen-power --button; sleep 0.5; ! grep -q . "$CALLS"; ok $? "and 0 does nothing"
! grep -E 'Traceback|Error' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
