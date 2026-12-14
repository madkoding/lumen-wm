#!/bin/bash
# Test lumen-notify, the notifications in desktop/. Runs Lumen on Xvfb and a
# session bus of its own.
#
#   tests/notify/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb,
# dbus-run-session, gdbus, xdotool, xwininfo and GTK 3 for Python (python3-gi).
set -u
if [ -z "${NOTIFY_TEST_BUS:-}" ]; then
    # a bus that starts nothing by itself: no other notification daemon
    conf=$(mktemp)
    cat >"$conf" <<'EOC'
<busconfig>
  <type>session</type>
  <listen>unix:tmpdir=/tmp</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
EOC
    NOTIFY_TEST_BUS=1 NO_AT_BRIDGE=1 \
        dbus-run-session --config-file "$conf" -- "$0" "$@"
    r=$?
    rm -f "$conf"
    exit $r
fi
PREFIX=${1:-/usr/local}
export DISPLAY=${DISP:-:93} LC_ALL=C.UTF-8 LANGUAGE=en
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home PATH=$PREFIX/bin:$PATH
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share \
       XDG_STATE_HOME=$HOME/.local/state XDG_CACHE_HOME=$HOME/.cache
mkdir -p "$XDG_CONFIG_HOME/lumen" "$XDG_STATE_HOME"
cat >"$XDG_CONFIG_HOME/lumen/rc.xml" <<'EOC'
<?xml version="1.0"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <theme><name>Lumen-Mocha</name></theme>
</openbox_config>
EOC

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
call() {
    local m=$1; shift
    gdbus call --session -d org.freedesktop.Notifications -o /org/freedesktop/Notifications \
        -m "org.freedesktop.Notifications.$m" -- "$@" 2>>"$WORK/err"
}
# send SUMMARY [BODY [TIMEOUT [ACTIONS [HINTS [REPLACES [ICON]]]]]] : prints the id
send() {
    call Notify probe "${6:-0}" "${7:-}" "$1" "${2:-}" "${4:-@as []}" "${5:-@a{sv\} {\}}" "${3:-0}" |
        sed -n 's/^(uint32 \([0-9]*\),)$/\1/p'
}
win() { xdotool search --onlyvisible --name "^lumen-notify: $1\$" 2>/dev/null | head -1; }
shown() { [ -n "$(win "$1")" ]; }
gone() { [ -z "$(win "$1")" ]; }
# geo SUMMARY X|Y|WIDTH|HEIGHT
geo() { xdotool getwindowgeometry --shell "$(win "$1")" | sed -n "s/^$2=//p"; }
closed() { grep -q "NotificationClosed (uint32 $1, uint32 $2)" "$WORK/signals"; }
close_all() { local i; for i in $(seq 1 ${last:-0}); do call CloseNotification "$i" >/dev/null; done; sleep 0.3; }
daemon() {
    lumen-notify >>"$WORK/log" 2>&1 &
    DAEMON=$!
    until_ sh -c 'gdbus call --session -d org.freedesktop.DBus -o /org/freedesktop/DBus \
        -m org.freedesktop.DBus.NameHasOwner org.freedesktop.Notifications | grep -q true'
}

Xvfb "$DISPLAY" -screen 0 1280x900x24 >/dev/null 2>&1 &
until_ xdotool getdisplaygeometry >/dev/null 2>&1 ||
    { echo "Bail out! no X server"; exit 2; }
"$PREFIX/bin/lumen-wm" --sm-disable >/dev/null 2>&1 &
until_ xdotool search --class lumen >/dev/null 2>&1
sleep 1
gdbus monitor --session --dest org.freedesktop.Notifications >"$WORK/signals" 2>&1 &
daemon

[ "$(call GetServerInformation | cut -d, -f1,2)" = "('lumen-notify', 'Lumen'" ]
ok $? "it says who it is"
xterm_focus=$(xdotool getwindowfocus)
a=$(send Alpha "a body")
[ -n "$a" ] && until_ shown Alpha; ok $? "a notification shows a card"
[ "$(xdotool getwindowfocus)" = "$xterm_focus" ]; ok $? "focus stays where it was"
b=$(send Beta)
[ -n "$b" ] && [ "$b" != "$a" ]; ok $? "a second one gets another id"
call CloseNotification "$a" >/dev/null
until_ gone Alpha && until_ closed "$a" 3; ok $? "CloseNotification removes it and signals reason 3"
call CloseNotification "$b" >/dev/null; until_ gone Beta

c=$(send Gamma "" 700)
until_ shown Gamma && until_ closed "$c" 1 && until_ gone Gamma; ok $? "it expires with reason 1"

d=$(send Delta)
until_ shown Delta; sleep 0.5
# the close button is at the top right, inside the 22 px of shadow
xdotool mousemove $(($(geo Delta X) + $(geo Delta WIDTH) - 42)) $(($(geo Delta Y) + 40)) click 1
until_ closed "$d" 2 && until_ gone Delta; ok $? "the x button gives reason 2"

e=$(send Markup "a < b & c")
until_ shown Markup && kill -0 $DAEMON; ok $? "broken markup is shown"
call CloseNotification "$e" >/dev/null; until_ gone Markup

long=$(printf 'x%.0s' $(seq 600))
f=$(send Long "$long $long")
until_ shown Long; sleep 0.5
[ "$(geo Long WIDTH)" = 404 ] && [ "$(geo Long HEIGHT)" -lt 260 ]; ok $? "long text keeps the card small"
call CloseNotification "$f" >/dev/null

away() { xdotool mousemove 5 500; }
over() { xdotool mousemove $(($(geo "$1" X) + 200)) $(($(geo "$1" Y) + $(geo "$1" HEIGHT) / 2)); }

away
p=$(send One "" 0); q=$(send Two "a body" 0)
until_ shown Two; sleep 0.5
[ $(($(geo Two Y) - $(geo One Y) - $(geo One HEIGHT) + 44)) = 10 ]; ok $? "cards stack 10 px apart without overlapping"
r=$(send Three "" 0); s=$(send Four "" 0); t=$(send Five "" 1500)
until_ shown Four; sleep 0.5
gone Five; ok $? "a fifth waits"
sleep 2
call CloseNotification "$p" >/dev/null
until_ shown Five; ok $? "and then shows"
sleep 0.7
shown Five; ok $? "a queued card gets its full timeout"
until_ gone Five
for i in $q $r $s; do call CloseNotification "$i" >/dev/null; done
until_ gone Four

h=$(send Hover "" 1500)
until_ shown Hover; sleep 0.4
over Hover; sleep 2.5
shown Hover; ok $? "hovering keeps it"
away
until_ gone Hover && until_ closed "$h" 1; ok $? "and it expires once the pointer leaves"

u=$(send Urgent "" 700 "" "{'urgency': <byte 2>}")
until_ shown Urgent; sleep 1.5
shown Urgent; ok $? "a critical one does not expire"
call CloseNotification "$u" >/dev/null; until_ gone Urgent

timeout 10 lumen-notify >"$WORK/second" 2>&1
[ $? = 1 ] && [ -s "$WORK/second" ]; ok $? "a second daemon exits 1 and says why"

! grep -E 'Traceback|Error|theme:' "$WORK/log"; ok $? "with nothing to complain about"

echo "1..$n"
[ "$fails" = 0 ]
