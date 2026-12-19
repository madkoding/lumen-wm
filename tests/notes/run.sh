#!/bin/bash
# lumen-notes: its Markdown (unit tests), then its window on Xvfb: a file opens to be read and typing does not change
# it, Ctrl+E edits, Ctrl+B and Ctrl+S write Markdown, line ends survive, a task's box ticks from the reader, closing
# with changes asks.
#
#   tests/notes/run.sh PREFIX
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PREFIX=${1:-/usr/local}
python3 -B "$HERE/md_test.py" "$PREFIX/share/lumen-wm" || exit 1
if [ -z "${NOTES_TEST_BUS:-}" ]; then NOTES_TEST_BUS=1 exec dbus-run-session -- "$0" "$@"; fi
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config DISPLAY=${DISP:-:98} NO_AT_BRIDGE=1 PATH=$PREFIX/bin:$PATH \
    LANGUAGE=en LC_ALL=C.UTF-8
mkdir -p "$HOME"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 80); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
wins() { xdotool search --onlyvisible --classname '^lumen-notes$' 2>/dev/null | wc -l; }
named() { xdotool search --onlyvisible --name "^$1\$" 2>/dev/null | head -1; }
printf '# Title\n\nSome words here\n' >"$WORK/a.md"
printf -- '- [ ] first\r\n- [ ] second\r\n' >"$WORK/tasks.md"

lumen-notes "$WORK/a.md" 2>"$WORK/err" &
until_ eval '[ "$(wins)" = 1 ]'; ok $? "a file opens in a window"
sleep 1
W=$(named a.md); [ -n "$W" ]; ok $? "named after the file"
xdotool windowactivate --sync "$W"; xdotool mousemove 500 300 click 1
xdotool type --delay 30 'zz'; xdotool key ctrl+b; sleep 0.5
[ -n "$(named a.md)" ] && [ "$(cat "$WORK/a.md")" = "$(printf '# Title\n\nSome words here')" ]
ok $? "it opens to be read: typing changes nothing"
xdotool key ctrl+e; sleep 0.5
xdotool key ctrl+End; xdotool key shift+ctrl+Left; xdotool key ctrl+b
until_ named '• a.md' >/dev/null; ok $? "Ctrl+E edits, and an edit marks the title"
xdotool key ctrl+s
until_ grep -q '^Some words \*\*here\*\*$' "$WORK/a.md"; ok $? "Ctrl+B and Ctrl+S write Markdown"
until_ named a.md >/dev/null; ok $? "and the mark goes"
xdotool key ctrl+End Up End; xdotool type --delay 30 ' more'; xdotool key ctrl+e; xdotool key ctrl+s
until_ grep -q '^Some words \*\*here\*\* more$' "$WORK/a.md"; ok $? "the reader saves too"
lumen-notes "$WORK/a.md" 2>>"$WORK/err"; sleep 1; [ "$(wins)" = 1 ]; ok $? "the same file is not opened twice"

lumen-notes "$WORK/tasks.md" 2>>"$WORK/err" &
until_ eval '[ "$(wins)" = 2 ]'; ok $? "another file opens in a window of its own"
sleep 1; T=$(named tasks.md); xdotool windowactivate --sync "$T"
eval "$(xdotool getwindowgeometry --shell "$T")"
# the first box: at the left of the text column, under the title bar; a click elsewhere does nothing
margin=$(( (WIDTH - 760) / 2 )); [ $margin -lt 28 ] && margin=28
ticked=1
for y in $(seq 60 6 120); do
    for x in $(seq $margin 6 $((margin + 60))); do
        xdotool mousemove $((X + x)) $((Y + y)) click 1; sleep 0.05
        [ -n "$(named '• tasks.md')" ] && { ticked=0; break 2; }
    done
done
ok $ticked "a click on a task's box in the reader ticks it"
xdotool key ctrl+s
until_ eval '[ "$(od -c "$WORK/tasks.md" | tr -s " " | head -1)" = "0000000 - [ x ] f i r s t \r \n - [" ]'
ok $? "only its character changes, and the line ends survive"
xdotool mousemove $((X + x)) $((Y + y)) click 1; sleep 0.3
[ -n "$(named '• tasks.md')" ]; ok $? "another click unticks it, a change still to save"
xdotool key ctrl+w
until_ eval '[ "$(wins)" = 3 ]'; ok $? "closing with changes asks first"
xdotool key Escape; sleep 0.8
[ "$(wins)" = 2 ]; ok $? "and Esc keeps the window"
! grep -E 'Traceback|Error|CRITICAL' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
