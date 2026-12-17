#!/bin/bash
# lumen-edit: how files are read and kept (unit tests), then its window on Xvfb: it opens a file, an edit is saved
# in UTF-8, line ends survive, closing with changes asks, and a file already open is not opened twice.
#
#   tests/edit/run.sh PREFIX
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PREFIX=${1:-/usr/local}
PYTHONPATH=$PREFIX/share/lumen-wm python3 -B -W ignore::ResourceWarning "$HERE/textio_test.py" || exit 1
if [ -z "${EDIT_TEST_BUS:-}" ]; then EDIT_TEST_BUS=1 exec dbus-run-session -- "$0" "$@"; fi
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config DISPLAY=${DISP:-:97} NO_AT_BRIDGE=1 PATH=$PREFIX/bin:$PATH LANGUAGE=es
mkdir -p "$HOME"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 80); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
wins() { xdotool search --onlyvisible --classname '^lumen-edit$' 2>/dev/null | wc -l; }
printf 'uno\ndos\n' >"$WORK/a.txt"
printf 'a\r\nb\r\n' >"$WORK/crlf.txt"

lumen-edit "$WORK/a.txt" 2>"$WORK/err" &
until_ eval '[ "$(wins)" = 1 ]'; ok $? "a file opens in a window"
W=$(xdotool search --onlyvisible --classname '^lumen-edit$' | head -1)
sleep 1
xdotool search --onlyvisible --name '^a.txt$' >/dev/null; ok $? "named after the file"
xdotool windowactivate --sync "$W"; xdotool mousemove 500 300 click 1; xdotool key ctrl+Home
xdotool type --delay 40 'Hola ñandú '
until_ xdotool search --onlyvisible --name '^• a.txt$' >/dev/null; ok $? "an edit marks the title"
xdotool key ctrl+s
until_ eval 'head -c 20 "$WORK/a.txt" | grep -q "^Hola ñandú uno"'; ok $? "Ctrl+S saves it, accents included"
until_ xdotool search --onlyvisible --name '^a.txt$' >/dev/null; ok $? "and the mark goes"
lumen-edit "$WORK/a.txt" 2>>"$WORK/err"; sleep 1; [ "$(wins)" = 1 ]; ok $? "the same file is not opened twice"

lumen-edit "$WORK/crlf.txt" 2>>"$WORK/err" &
until_ eval '[ "$(wins)" = 2 ]'; ok $? "another file opens in a window of its own"
sleep 1; W2=$(xdotool search --onlyvisible --name '^crlf.txt$' | head -1)
xdotool windowactivate --sync "$W2"; xdotool mousemove 500 300 click 1; xdotool key ctrl+End; xdotool type --delay 40 'c'; xdotool key ctrl+s
until_ eval '[ "$(od -c "$WORK/crlf.txt" | tr -s " " | head -1)" = "0000000 a \r \n b \r \n c" ]'; ok $? "its line ends survive a save"
xdotool type --delay 40 'x'; xdotool key ctrl+w
until_ eval '[ "$(wins)" = 3 ]'; ok $? "closing with changes asks first"
xdotool key Escape; sleep 0.8
[ "$(wins)" = 2 ]; ok $? "and Esc keeps the window"
! grep -E 'Traceback|Error|CRITICAL' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
