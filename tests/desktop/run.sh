#!/bin/bash
# Test the programs in desktop/: the start menu, the wallpaper and what the
# shelf's player shows. Runs Lumen on Xvfb and a session bus of its own, with
# stand-ins for nitrogen and playerctl.
#
#   tests/desktop/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb,
# dbus-run-session, xdotool, xrandr and GTK 3 for Python (python3-gi).
set -u
if [ -z "${DESKTOP_TEST_BUS:-}" ]; then
    # a bus that starts nothing by itself: no portals, no notifications
    conf=$(mktemp)
    cat >"$conf" <<'END'
<busconfig>
  <type>session</type>
  <listen>unix:tmpdir=/tmp</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
END
    DESKTOP_TEST_BUS=1 NO_AT_BRIDGE=1 \
        dbus-run-session --config-file "$conf" -- "$0" "$@"
    r=$?
    rm -f "$conf"
    exit $r
fi
PREFIX=${1:-/usr/local}
export DISPLAY=${DISP:-:92} LC_ALL=C.UTF-8 LANGUAGE=es
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home PATH=$WORK/bin:$PREFIX/bin:$PATH
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share \
       XDG_STATE_HOME=$HOME/.local/state XDG_CACHE_HOME=$HOME/.cache
mkdir -p "$WORK/bin" "$XDG_CONFIG_HOME/lumen" "$XDG_DATA_HOME/applications"

n=0
fails=0
ok() {
    n=$((n + 1))
    if [ "$1" = 0 ]; then echo "ok $n - $2"
    else echo "not ok $n - $2"; fails=$((fails + 1)); fi
}
until_() {
    local i
    for i in $(seq 100); do "$@" && return 0; sleep 0.1; done
    return 1
}
menu() { xdotool search --onlyvisible --name '^Menú de inicio$' >/dev/null 2>&1; }
no_menu() { ! menu; }

cat >"$XDG_DATA_HOME/applications/zz-probe.desktop" <<END
[Desktop Entry]
Type=Application
Name=Zzprobe
Exec=touch $WORK/launched
END
cat >"$WORK/bin/nitrogen" <<END
#!/bin/sh
echo "\$*" >>$WORK/nitrogen
END
cat >"$WORK/bin/playerctl" <<'END'
#!/bin/sh
case "$*" in
"-a status"*) echo "Playing probe" ;;
*"-p probe status") echo Playing ;;
*title*) echo "A song" ;;
*artist*) echo "Somebody" ;;
esac
END
chmod +x "$WORK"/bin/*
cat >"$XDG_CONFIG_HOME/lumen/rc.xml" <<'END'
<?xml version="1.0"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <theme><name>Lumen-Mocha</name></theme>
</openbox_config>
END

Xvfb "$DISPLAY" -screen 0 1280x900x24 >/dev/null 2>&1 &
until_ xdotool getdisplaygeometry >/dev/null 2>&1 ||
    { echo "Bail out! no X server"; exit 2; }
"$PREFIX/bin/lumen-wm" --sm-disable >/dev/null 2>&1 &
until_ xdotool search --class lumen >/dev/null 2>&1
sleep 1

lumen-start --daemon >"$WORK/log" 2>&1 &
sleep 2
no_menu; ok $? "the start menu waits to be called"
lumen-start 2>>"$WORK/log"
until_ menu; ok $? "a call opens it, in the user's language"
sleep 0.5
xdotool type --delay 60 zzprobe
sleep 0.5
xdotool key Return
until_ test -e "$WORK/launched"; ok $? "typing a name and Enter starts it"
until_ no_menu; ok $? "and closes the menu"
lumen-start 2>>"$WORK/log"; until_ menu
lumen-start 2>>"$WORK/log"
until_ no_menu; ok $? "another call closes it"
! grep -E 'Traceback|Error|theme:' "$WORK/log"; ok $? "with nothing to complain about"

touch "$WORK/a photo.jpg"
lumen-wallpaper "$WORK/a photo.jpg" &&
    grep -qx -- "--set-zoom-fill --save --head=0 $WORK/a photo.jpg" "$WORK/nitrogen"
ok $? "the wallpaper goes to the monitor"
lumen-wallpaper --here "$WORK/a photo.jpg" && [ "$(wc -l <"$WORK/nitrogen")" = 2 ]
ok $? "and to the one with the pointer"
! lumen-wallpaper "$WORK/none.jpg" 2>"$WORK/err" && grep -q 'No existe la imagen' "$WORK/err"
ok $? "a picture that isn't there is an error"

[ "$(lumen-media)" = "$(printf 'Playing\nA song\nSomebody')" ]
ok $? "the player's status, title and artist"

echo "1..$n"
[ "$fails" = 0 ]
