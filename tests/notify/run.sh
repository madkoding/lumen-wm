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
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export DISPLAY=${DISP:-:93} LC_ALL=C.UTF-8 LANGUAGE=en
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home PATH=$PREFIX/bin:$PATH
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share \
       XDG_STATE_HOME=$HOME/.local/state XDG_CACHE_HOME=$HOME/.cache
mkdir -p "$XDG_CONFIG_HOME/lumen" "$XDG_STATE_HOME"
# the pages of the links are served here, on this machine: let them be read
export LUMEN_LINK_ALLOW=127.0.0.1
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
[ $(($(geo One Y) - $(geo Two Y) - $(geo Two HEIGHT) + 32)) = 10 ]; ok $? "newer cards stack upwards, 10 px apart"
# no shelf here: centred, above where a taskbar would be
[ $(($(geo One X) + 202)) = 640 ] && [ $(($(geo One Y) + $(geo One HEIGHT) - 10)) = 818 ]
ok $? "without a shelf they are at the bottom centre"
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

invoked() { grep -q "ActionInvoked (uint32 $1, '$2')" "$WORK/signals"; }
shut() { call CloseNotification "$1" >/dev/null; until_ gone "$2"; }

v=$(send Act "" 0 "['open', 'Open']")
until_ shown Act; sleep 0.5
xdotool mousemove $(($(geo Act X) + 202)) $(($(geo Act Y) + $(geo Act HEIGHT) - 38)) click 1
until_ invoked "$v" open && until_ closed "$v" 2; ok $? "a button signals its action and closes"

w=$(send Default "a body" 0 "['default', 'Show']")
until_ shown Default; sleep 0.5
xdotool mousemove $(($(geo Default X) + 150)) $(($(geo Default Y) + 75)) click 1
until_ invoked "$w" default; ok $? "clicking the card signals default"
until_ gone Default

away
x=$(send Old "" 0)
until_ shown Old; id=$(win Old)
y=$(send New "" 0 "" "" "$x")
until_ shown New; [ "$y" = "$x" ] && [ "$(win New)" = "$id" ]; ok $? "replaces_id updates the same window"
shut "$x" New
z=$(send Unknown "" 0 "" "" 900)
until_ shown Unknown; [ "$z" = 900 ]; ok $? "an unknown replaces_id makes a card with that id"
shut 900 Unknown

sync="{'x-canonical-private-synchronous': <'volume'>}"
x=$(send Quiet "" 0 "" "$sync"); until_ shown Quiet; id=$(win Quiet); low=$(geo Quiet HEIGHT)
y=$(send Loud "" 0 "" "$sync"); until_ shown Loud
[ "$y" = "$x" ] && [ "$(win Loud)" = "$id" ]; ok $? "the same synchronous hint reuses the card"
shut "$x" Loud

x=$(send Level "" 0 "" "{'value': <150>}"); until_ shown Level; sleep 0.3
[ "$(geo Level HEIGHT)" -gt "$low" ] && kill -0 $DAEMON; ok $? "a value draws a level bar, even out of range"
shut "$x" Level

away
x=$(send Plain "" 60000); until_ shown Plain; sleep 0.3; plain=$(geo Plain HEIGHT); shut "$x" Plain
x=$(send Vol "" 60000 "" "{'value': <40>}"); until_ shown Vol; sleep 0.3
[ "$(geo Vol HEIGHT)" = "$plain" ]; ok $? "a level card has only one bar"
shut "$x" Vol

x=$(send NoIcon "" 0 "" "" 0 /no/such/icon.png); until_ shown NoIcon; ok $? "a missing icon is no error"
shut "$x" NoIcon
x=$(send Pixels "" 0 "" "{'image-data': <(2, 2, 6, false, 8, 3, [byte 255,0,0,0,255,0,0,0,255,9,9,9])>}")
until_ shown Pixels && kill -0 $DAEMON; ok $? "an image sent as pixels is shown"
shut "$x" Pixels
x=$(send Short "" 0 "" "{'image-data': <(64, 64, 192, false, 8, 3, [byte 1])>}")
until_ shown Short && kill -0 $DAEMON; ok $? "and truncated pixels are no error"
shut "$x" Short

away
lumen-notify --dnd on >/dev/null 2>>"$WORK/log"
x=$(send Hushed)
[ -n "$x" ] && until_ closed "$x" 1 && gone Hushed; ok $? "do not disturb hides a normal one"
x=$(send Alarm "" 0 "" "{'urgency': <byte 2>}")
until_ shown Alarm; ok $? "a critical one still shows"
shut "$x" Alarm
kill $DAEMON; wait $DAEMON 2>/dev/null
daemon
x=$(send Still)
until_ closed "$x" 1 && gone Still; ok $? "it survives a restart"
[ "$(lumen-notify --dnd toggle 2>>"$WORK/log")" = off ]
r=$?
x=$(send Back "" 0); until_ shown Back && [ $r = 0 ]; ok $? "and can be switched off"
shut "$x" Back

away
x=$(send Lines "$(printf 'line %s\n' $(seq 30))" 0); until_ shown Lines; sleep 0.4
[ "$(geo Lines HEIGHT)" -lt 260 ]; ok $? "many lines are cut like one long one"
shut "$x" Lines
x=$(send Edge "" 0 "['default', 'Show']"); until_ shown Edge; sleep 0.5
xdotool mousemove $(($(geo Edge X) + 6)) $(($(geo Edge Y) + 6)) click 1; sleep 0.5
! invoked "$x" default && shown Edge; ok $? "the shadow around a card takes no clicks"
shut "$x" Edge

# ---- the icon on the taskbar and the list of what is pending
item() { gdbus call --session -d org.freedesktop.Notifications -o /StatusNotifierItem -m "$@" 2>>"$WORK/err"; }
count() { item org.freedesktop.DBus.Properties.Get org.kde.StatusNotifierItem ToolTip | grep -q "'$1'"; }
click_icon() { item org.kde.StatusNotifierItem.Activate 0 0 >/dev/null; }
panel() { xdotool search --onlyvisible --name '^lumen-notify-center$' 2>/dev/null | head -1; }
open_() { [ -n "$(panel)" ]; }
shut_() { [ -z "$(panel)" ]; }
pgeo() { xdotool getwindowgeometry --shell "$(panel)" | sed -n "s/^$1=//p"; }
fresh() { away; kill $DAEMON; wait $DAEMON 2>/dev/null; daemon; }

fresh
count "No notifications"; ok $? "the icon starts with nothing to tell"
a=$(send Kept1 "" 300); b=$(send Kept2 "" 300); until_ closed "$b" 1
count "2 notifications"; ok $? "what expired stays counted"
send Osd "" 300 "" "{'value': <10>}" >/dev/null
send Passing "" 300 "" "{'transient': <true>}" >/dev/null
count "2 notifications"; ok $? "volume and passing ones are not kept"
call CloseNotification "$a" >/dev/null
count "1 notification"; ok $? "what its application closes is forgotten"
c=$(send Shown "" 0); until_ shown Shown
xdotool mousemove $(($(geo Shown X) + $(geo Shown WIDTH) - 42)) $(($(geo Shown Y) + 40)) click 1
until_ gone Shown && count "1 notification"; ok $? "and so is what is dismissed on its card"
away
x=$(send OnScreen "" 0); until_ shown OnScreen
click_icon
until_ open_ && until_ gone OnScreen; ok $? "the icon opens the list, in place of the cards"
sleep 0.5
[ "$(pgeo HEIGHT)" -gt 180 ]; ok $? "the list is as tall as its rows"
[ $(($(pgeo Y) + $(pgeo HEIGHT) - 10)) = 818 ]; ok $? "and sits where the cards do"
# the first row's x: the newest
xdotool mousemove $(($(pgeo X) + $(pgeo WIDTH) - 58)) $(($(pgeo Y) + 80)) click 1
until_ count "1 notification"; ok $? "a row can be dismissed"
# "clear all", at the top right
sleep 0.3
xdotool mousemove $(($(pgeo X) + $(pgeo WIDTH) - 80)) $(($(pgeo Y) + 45)) click 1
until_ count "No notifications"; ok $? "and all of them at once"
xdotool key Escape; until_ shut_; ok $? "Escape closes the list"
click_icon; until_ open_; sleep 0.5
xdotool mousemove 5 5 click 1; until_ shut_; ok $? "so does a click outside"
click_icon; until_ open_; click_icon; until_ shut_; ok $? "and the icon again"
lumen-notify --dnd on >/dev/null
send Silent >/dev/null
until_ count "1 notification"; ok $? "do not disturb still counts them"
lumen-notify --dnd off >/dev/null
fresh

# ---- clicking a notification goes to its program
active() { [ "$(xdotool getactivewindow getwindowname 2>/dev/null)" = "$1" ]; }
listed() { click_icon; until_ open_; sleep 0.5; }
# the newest row, away from its x
click_row() { xdotool mousemove $(($(pgeo X) + 150)) $(($(pgeo Y) + 80)) click 1; }
open_app() {       # open_app [--own]: a program that sends a notification of its own
    python3 "$ROOT/tests/notify/app.py" notify Chat "a message" "$@" >"$WORK/app" 2>>"$WORK/err" &
    APP=$!
    until_ grep -q '^id ' "$WORK/app"
    nid=$(sed -n 's/^id //p' "$WORK/app")
}
elsewhere() {      # another program's window, in front
    python3 "$ROOT/tests/notify/app.py" window Elsewhere elsewhere 2>>"$WORK/err" &
    FRONT=$!
    until_ active Elsewhere
}
quit_() { kill "$@" 2>/dev/null; wait "$@" 2>/dev/null; }

fresh
open_app; elsewhere; sleep 0.8
! grep -q '^closed' "$WORK/app" && count "1 notification"
ok $? "one with a click action is not reported closed while it is pending"
listed; click_row
until_ grep -qx "invoked $nid default" "$WORK/app"; ok $? "a click on its row tells its program"
until_ active Chat; ok $? "and brings up the program's window"
until_ shut_ && until_ count "No notifications" && until_ grep -qx "closed $nid 2" "$WORK/app"
ok $? "the list shuts, and it is pending no more"
quit_ "$APP" "$FRONT"

fresh
open_app --own; elsewhere; sleep 0.8
listed; click_row; until_ active Inbox; sleep 1
active Inbox; ok $? "a program that brings up its own window is left to it"
quit_ "$APP" "$FRONT"

fresh
open_app; sleep 0.5
call CloseNotification "$nid" >/dev/null
until_ grep -qx "closed $nid 3" "$WORK/app"; ok $? "its program can still close a pending one"
quit_ "$APP"

fresh
python3 "$ROOT/tests/notify/app.py" window Messages org.probe.Messenger 2>>"$WORK/err" &
MSG=$!
until_ active Messages; elsewhere
x=$(send "Ana" "hi" 200 "" "{'desktop-entry': <'org.probe.Messenger'>}"); until_ closed "$x" 1
listed; click_row; until_ active Messages; ok $? "without a click action, the window of its application comes up"
quit_ "$FRONT"; elsewhere
x=$(send "Bea" "hi" 0 "" "{'desktop-entry': <'org.probe.Messenger'>}"); until_ shown Bea; sleep 0.5
xdotool mousemove $(($(geo Bea X) + 150)) $(($(geo Bea Y) + 75)) click 1
until_ active Messages && until_ gone Bea; ok $? "so does a click on its card"
quit_ "$MSG" "$FRONT"

fresh
send "Nowhere" "hi" 200 >/dev/null; sleep 0.6
listed; click_row; sleep 0.5
open_ && count "1 notification"; ok $? "with nowhere to go, the row stays"
click_icon; until_ shut_
fresh

# nothing composites here: solid cards, nothing behind them
backs() { xwininfo -root -tree | grep -c '("lumen-notify" "lumen-backdrop")'; }
x=$(send Solid "" 0); until_ shown Solid; [ "$(backs)" = 0 ]; ok $? "without a compositor there is nothing to blur"
shut "$x" Solid

# with the shelf: over the clock, its last island (the backdrops say where)
if command -v picom >/dev/null; then
    hsetroot -solid '#ff0000' >/dev/null
    picom --config /dev/null --backend xrender >/dev/null 2>&1 &
    sleep 1
    sed "0,/<enabled>no</s//<enabled>yes</
         s|<name>Clearlooks</name>|<name>Lumen-Mocha</name>|
         s|<opacity>100<|<opacity>65<|" "$ROOT/data/rc.xml" >"$XDG_CONFIG_HOME/lumen/rc.xml"
    "$PREFIX/bin/lumen-wm" --reconfigure
    item_get() {
        gdbus call --session -d org.kde.StatusNotifierWatcher -o /StatusNotifierWatcher \
            -m org.freedesktop.DBus.Properties.Get org.kde.StatusNotifierWatcher "$1" 2>/dev/null
    }
    island() {
        xwininfo -root -tree | sed -n 's/.*"lumen-backdrop")  \([0-9]*\)x[0-9]*+[0-9-]*+[0-9-]*  +\([0-9-]*\)+\([0-9-]*\)$/\1 \2 \3/p' |
            awk '{ if ($2 + $1 > r) { r = $2 + $1; y = $3 } } END { if (r) print r, y }'
    }
    until_ sh -c 'xwininfo -root -tree | grep -q lumen-backdrop'; sleep 2
    set -- $(island)
    x=$(send Clock "" 0); until_ shown Clock; sleep 0.6
    [ $(($(geo Clock X) + 404 - 22)) = "${1:-0}" ] && [ $(($(geo Clock Y) + $(geo Clock HEIGHT))) = "${2:-0}" ]
    ok $? "with the shelf they sit over the clock"
    y=$(send Above "" 0); until_ shown Above; sleep 0.6
    [ $(($(geo Above X) + 404 - 22)) = "${1:-0}" ] && [ $(($(geo Clock Y) - $(geo Above Y) - $(geo Above HEIGHT) + 32)) = 10 ]
    ok $? "what is behind a card is not taken for the clock"
    shut "$y" Above
    [ "$(backs)" = 1 ]; ok $? "a card has one window behind it, for the blur"
    want="360x$(($(geo Clock HEIGHT) - 32))+$(($(geo Clock X) + 22))+$(($(geo Clock Y) + 22))"
    xwininfo -root -tree | grep '("lumen-notify" "lumen-backdrop")' | grep -qF "${want%%+*}+" &&
        xwininfo -root -tree | grep '("lumen-notify" "lumen-backdrop")' | grep -qF "+${want#*+}"
    ok $? "exactly under the card"
    sleep 0.5
    import -window root "$WORK/shot.png"
    r=$(convert "$WORK/shot.png" -format "%[fx:int(255*p{$(($(geo Clock X) + 28)),$(($(geo Clock Y) + 60))}.r+.5)]" info:)
    [ "$r" -gt 70 ]; ok $? "the wallpaper shows through (red $r, solid would be 30)"
    for i in $(seq 1 20); do
        v=$(item_get RegisteredStatusNotifierItems); case $v in *":1."*) break ;; esac; sleep 0.2
    done
    case $v in *"/StatusNotifierItem"*) true ;; *) false ;; esac; ok $? "the icon registers with the taskbar"
    shut "$x" Clock
    [ "$(backs)" = 0 ]; ok $? "and the window behind goes with its card"
else
    echo "# no picom: the position over the shelf is not tested"
fi

timeout 10 lumen-notify >"$WORK/second" 2>&1
[ $? = 1 ] && [ -s "$WORK/second" ]; ok $? "a second daemon exits 1 and says why"

# HTML in a notification
python3 "$ROOT/tests/notify/markup_test.py" "$PREFIX/share/lumen-wm" >"$WORK/markup" 2>&1
r=$?; [ $r = 0 ] || cat "$WORK/markup"; ok $r "HTML is read, not shown as tags"
convert -size 600x300 gradient:red-blue "$WORK/pic.png"
away
x=$(send NoPic "text" 0); until_ shown NoPic; sleep 0.3; low=$(geo NoPic HEIGHT); shut "$x" NoPic
x=$(send Pic "text <img src=\"file://$WORK/pic.png\">" 0); until_ shown Pic; sleep 0.3
[ "$(geo Pic HEIGHT)" -ge $((low + 100)) ] && [ "$(geo Pic HEIGHT)" -le $((low + 180)) ] && [ "$(geo Pic WIDTH)" = 404 ]
ok $? "a picture in the body shows as a thumbnail"
shut "$x" Pic

call GetCapabilities | grep -q "'body-images'"
ok $? "it asks senders for their pictures"
data="data:image/png;base64,$(base64 -w0 "$WORK/pic.png")"
x=$(send Inline "text <img src=\"$data\">" 0); until_ shown Inline; sleep 0.3
[ "$(geo Inline HEIGHT)" -ge $((low + 100)) ]; ok $? "a picture inside the text shows"
shut "$x" Inline
# the list keeps the picture, though its sender removes the file
fresh
send Words "text" 200 >/dev/null; sleep 0.6
click_icon; until_ open_; sleep 0.5; plain=$(pgeo HEIGHT); click_icon; until_ shut_
fresh
cp "$WORK/pic.png" "$WORK/gone.png"
send Photo "text <img src=\"file://$WORK/gone.png\">" 200 >/dev/null; sleep 0.6; rm "$WORK/gone.png"
click_icon; until_ open_; sleep 0.5
[ "$(pgeo HEIGHT)" -ge $((plain + 80)) ]; ok $? "the list shows it too"
click_icon; until_ shut_

# a link shows what it leads to
python3 "$ROOT/tests/notify/link_test.py" "$PREFIX/share/lumen-wm" >"$WORK/links" 2>&1
r=$?; [ $r = 0 ] || cat "$WORK/links"; ok $r "links are found and their pages read"
mkdir "$WORK/site"
cp "$WORK/pic.png" "$WORK/site/pic.png"
cat >"$WORK/site/page.html" <<'EOC'
<html><head><title>Plain</title>
<meta property="og:site_name" content="Probe News"><meta property="og:title" content="A story">
<meta property="og:description" content="What it says of itself."><meta property="og:image" content="/pic.png">
</head><body>text</body></html>
EOC
python3 -c 'import http.server, functools, sys
h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=sys.argv[1])
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
print(s.server_port, flush=True)
s.serve_forever()' "$WORK/site" >"$WORK/port" 2>/dev/null &
until_ test -s "$WORK/port"
site=http://127.0.0.1:$(head -1 "$WORK/port")
fresh
x=$(send Plainlink "look" 0); until_ shown Plainlink; sleep 0.3; low=$(geo Plainlink HEIGHT); shut "$x" Plainlink
x=$(send Deadlink "look $site/none.html" 0); until_ shown Deadlink; sleep 1.5
[ "$(geo Deadlink HEIGHT)" -le $((low + 30)) ]; ok $? "a link that leads nowhere stays a link"
shut "$x" Deadlink
x=$(send Link "look $site/page.html" 0); until_ shown Link
until_ test "$(geo Link HEIGHT)" -ge $((low + 150)); echo "# heights: $low without the link, $(geo Link HEIGHT) with it"
ok $? "a link shows its page's picture, title and description"
[ "$(geo Link WIDTH)" = 404 ]; ok $? "in the card's width"
shut "$x" Link
fresh
send Words "look" 200 >/dev/null; sleep 0.6
click_icon; until_ open_; sleep 0.5; plain=$(pgeo HEIGHT); click_icon; until_ shut_
fresh
send Shared "look $site/page.html" 200 >/dev/null; sleep 1.5
click_icon; until_ open_; sleep 0.5
[ "$(pgeo HEIGHT)" -ge $((plain + 150)) ]; ok $? "the list shows it too"
click_icon; until_ shut_

! grep -E 'Traceback|Error|Warning|theme:' "$WORK/log"; ok $? "with nothing to complain about"

echo "1..$n"
[ "$fails" = 0 ]
