#!/bin/bash
# Test the marks of the shelf's tiles that want attention: windows that ask
# for it and applications that send a notification; and the menu of a tile,
# which is found by its mark, and how it starts. Runs Lumen on Xvfb and a
# session bus of its own.
#
#   tests/shelf/attention.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). ITEM is the
# tray-item binary (default: build/tray-item), here the notification server.
# Needs Xvfb,
# dbus-run-session, gdbus, xterm, xdotool and ImageMagick.
set -u
if [ -z "${SHELF_TEST_BUS:-}" ]; then
    exec env SHELF_TEST_BUS=1 dbus-run-session -- "$0" "$@"
fi
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ITEM=${ITEM:-$ROOT/build/tray-item}
export DISPLAY=${DISP:-:93}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
[ -x "$ITEM" ] || { echo "Bail out! no $ITEM"; exit 2; }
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
    for i in $(seq 25); do "$@" && return 0; sleep 0.1; done
    return 1
}
# the mark's colour on the shelf: the middle of each run of it, one a line
marks() {
    import -window root -crop 1000x3+0+401 +repage "$WORK/shot.png"
    convert "$WORK/shot.png" -crop 1000x1+0+1 +repage -fuzz 12% \
        -fill '#ff00ff' -opaque '#ffb040' txt:- | awk -F'[,:]' '
        /#FF00FF/ { if ($1 != last + 1) { if (first != "") print first
                                          first = $1 + 13 }
                    last = $1 }
        END { if (first != "") print first }'
}
# the first of them, waiting for it to light up
mark() {
    local i at
    for i in $(seq 25); do
        at=$(marks | head -1)
        [ -n "$at" ] && { echo "$at"; return; }
        sleep 0.1
    done
}
marked() { [ "$(marks | wc -l)" = "$1" ]; }
# it comes and goes: none in two seconds and a half
unmarked() {
    local i
    for i in $(seq 25); do marked 0 || return 1; sleep 0.1; done
}
notify() {  # app desktop-entry title
    gdbus call --session -d org.freedesktop.Notifications \
        -o /org/freedesktop/Notifications \
        -m org.freedesktop.Notifications.Notify \
        "'$1'" "uint32 0" "''" "'$3'" "''" "@as []" \
        "{'desktop-entry': <'$2'>}" "int32 1000" \
        >/dev/null 2>&1
}
win() { xdotool search --classname "^$1\$" 2>/dev/null | tail -1; }

cat >"$WORK/media" <<'X'
#!/bin/sh
printf 'Playing\nMidnight City\nM83\n\n'
X
chmod +x "$WORK/media"
sed "0,/<enabled>no</s//<enabled>yes</
     s|<material>theme<|<material>dark<|
     s|</shelf>|<lan>no</lan><battery>no</battery><tray>no</tray><network></network><media><command>$WORK/media</command></media></shelf>|" \
    "$ROOT/data/rc.xml" |
    python3 -c '
import re, sys
print(re.sub(r"(<shelf>.*?)<pins>.*?</pins>",
             r"\1<pins><pin><name>Chat</name><command>echo &gt;&gt;'"$WORK"'/chat</command>"
             r"<class>my-chat</class></pin>"
             r"<pin><name>Slow</name><command>sleep 2; exec xterm -class Slow</command>"
             r"<class>Slow</class></pin><pin><name>Bad</name>"
             r"<command>sleep 1; false</command><class>Bad</class></pin></pins>",
             sys.stdin.read(), count=1, flags=re.S))' >"$WORK/rc.xml"

Xvfb "$DISPLAY" -screen 0 1000x420x24 -nolisten tcp >/dev/null 2>&1 &
"$ITEM" server &
sleep 1
"$PREFIX/bin/lumen-wm" --sm-disable --config-file "$WORK/rc.xml" \
    2>"$WORK/wm.log" &
wm=$!
sleep 1
xterm -name one -class One -geometry 20x4+50+50 &
sleep 1
xterm -name two -class Two -geometry 20x4+400+50 &
sleep 2
unmarked; ok $? "nothing is marked to begin with"

xdotool set_window --urgency 1 "$(win one)"
until_ marked 1; ok $? "a window that asks for attention is marked"
sleep 2.5
until_ marked 1; ok $? "and stays so"
xdotool mousemove "$(mark)" 380 click 1; sleep 1
[ "$(xdotool getactivewindow)" = "$(win one)" ]
ok $? "a click goes to it"
unmarked; ok $? "and the mark goes away"

notify "Two" "org.example.Two" "Hello"
until_ marked 1; ok $? "a notification marks its application"
xdotool windowactivate "$(win two)"; sleep 0.5
unmarked; ok $? "until it is used"
notify "Two" "" "Hello"
unmarked; ok $? "one from the application in use marks nothing"
notify "My chat" "my-chat" "Hello"
until_ marked 1; ok $? "a pin that isn't running is marked too"
xdotool mousemove "$(mark)" 380 click 1; sleep 0.5
unmarked; ok $? "until it is clicked"
notify "Nobody" "nobody" "Hello"
notify "One" "one" "Midnight City"
unmarked; ok $? "strangers and a player's new track mark nothing"

# from another desktop
xdotool set_desktop_for_window "$(win one)" 1; sleep 0.5
xdotool set_window --urgency 0 "$(win one)"; sleep 0.5
xdotool set_window --urgency 1 "$(win one)"
until_ marked 1; ok $? "a window on another desktop shows to ask for it"
xdotool mousemove "$(mark)" 380 click 1; sleep 1
[ "$(xdotool get_desktop)" = 1 ]; ok $? "a click goes there"

# a web application: the browser's class, and a name with a desktop file
xdotool set_desktop 0; sleep 0.5
mkdir -p "$HOME/.local/share/applications"
printf '[Desktop Entry]\nType=Application\nName=Web chat\nExec=true --app %%u\nStartupWMClass=%s\n' \
    chrome-abc-Default >"$HOME/.local/share/applications/chrome-abc-Default.desktop"
xterm -name chrome-abc-Default -class my-chat -geometry 20x4+50+200 & web=$!
sleep 1.5
xdotool windowactivate "$(win two)"; sleep 0.5
notify "My chat" "my-chat" "Hello"
until_ marked 1; ok $? "a web application isn't taken for its browser"
at=$(mark)
xdotool set_window --urgency 1 "$(win chrome-abc-Default)"
until_ marked 2; ok $? "it has a tile of its own"
xdotool mousemove "$(marks | grep -vx "$at" | head -1)" 380 click 1; sleep 1
[ "$(xdotool getactivewindow)" = "$(win chrome-abc-Default)" ]
ok $? "which goes to its window"
kill $web
xdotool windowactivate "$(win two)"
xdotool mousemove "$at" 380 click 1; sleep 0.5

xterm -name three -class Three -geometry 20x4+50+50 & three=$!
sleep 1.5
xdotool windowactivate "$(win two)"; sleep 0.5
xdotool set_window --urgency 1 "$(win three)"; sleep 0.3
kill $three; sleep 1
kill -0 $wm 2>/dev/null; ok $? "one that closes while it hops does no harm"
"$PREFIX/bin/lumen-wm" --reconfigure; sleep 1.5
notify "One" "one" "Hello"
until_ marked 1; ok $? "notifications still count after reconfiguring"


# a tile's menu: its first entry starts the application once more
again() {  # the tile of a window that asks for attention, the only marked one
    xdotool mousemove "$(mark)" 380 click 3; sleep 0.5
    xdotool key Down; sleep 0.2; xdotool key Return
}
lines() { [ "$(cat "$1" 2>/dev/null | wc -l)" = "$2" ]; }
windows() { [ "$(xdotool search --classname "^$1\$" | wc -l)" = "$2" ]; }
xdotool windowactivate "$(win one)"; sleep 0.5
unmarked
was=$(cat "$WORK/chat" 2>/dev/null | wc -l)
notify "My chat" "my-chat" "Hello"; until_ marked 1
again; until_ lines "$WORK/chat" $((was + 1))
ok $? "a pin's menu opens it"
xdotool mousemove "$(mark)" 380 click 1; sleep 0.5

printf '[Desktop Entry]\nType=Application\nName=Two\nExec=sh -c "echo >>%s" %%U\n' \
    "$WORK/two" >"$HOME/.local/share/applications/org.example.Two.desktop"
notify "Two" "two" "Hello"; until_ marked 1
again; until_ lines "$WORK/two" 1
ok $? "a window's menu starts its application's desktop file"
rm "$HOME/.local/share/applications/org.example.Two.desktop"
again; until_ windows two 2
ok $? "or its command when it has none"

# a pin that isn't running hops until it has a window, or its command fails
hops() {  # x of the tile's middle: it moves within a second
    local i first now
    for i in $(seq 8); do
        now=$(import -window root -crop "44x55+$(($1 - 22))+350" +repage rgb:- | md5sum)
        [ "${first:=$now}" = "$now" ] || return 0
        sleep 0.1
    done
    return 1
}
rests() { ! hops "$1"; }
xdotool windowactivate "$(win two)"; sleep 0.5
unmarked
notify "My chat" "my-chat" "Hello"; until_ marked 1
at=$(mark)
xdotool mousemove "$at" 380 click 1; sleep 0.5
slow=$((at + 48)); bad=$((at + 96))
xdotool mousemove $slow 380; sleep 0.8
rests $slow; ok $? "a pin that isn't running rests"
xdotool click 1; sleep 0.2
hops $slow; ok $? "and hops once clicked"
sleep 2.5; until_ rests $slow; ok $? "until it has a window"
xdotool mousemove $bad 380; sleep 0.8
xdotool click 1; sleep 0.2
hops $bad && sleep 1 && until_ rests $bad
ok $? "or its command fails"

echo "1..$n"
if [ $fails != 0 ]; then
    sed 's/^/# wm: /' "$WORK/wm.log"
    exit 1
fi
