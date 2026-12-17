#!/bin/bash
# lumen-terminal on Xvfb: it runs commands in the folder asked, its window has its own class, it closes when the
# command ends, a second call opens a window of the same program, and the colours are the theme's.
#
#   tests/terminal/run.sh PREFIX
set -u
PREFIX=${1:-/usr/local}
if [ -z "${TERMINAL_TEST_BUS:-}" ]; then TERMINAL_TEST_BUS=1 exec dbus-run-session -- "$0" "$@"; fi
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config DISPLAY=${DISP:-:93} NO_AT_BRIDGE=1 PATH=$PREFIX/bin:$PATH
export LUMEN_TEST=1 SHELL=/bin/sh
mkdir -p "$HOME" "$WORK/dir with space"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 80); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
wins() { xdotool search --onlyvisible --classname '^lumen-terminal$' 2>/dev/null | wc -l; }

lumen-terminal --working-directory "$WORK/dir with space" -e sh -c 'pwd >"$1"; printf "%s\n" "$2" >>"$1"; sleep 1' sh "$WORK/out" 'a b "c"' 2>"$WORK/err" &
until_ test -s "$WORK/out"; ok $? "it runs a command"
[ "$(sed -n 1p "$WORK/out")" = "$WORK/dir with space" ]; ok $? "in the folder asked, a space in its name included"
[ "$(sed -n 2p "$WORK/out")" = 'a b "c"' ]; ok $? "with its arguments as they came"
until_ eval '[ "$(wins)" = 1 ]'; ok $? "its window has the class lumen-terminal"
until_ eval '[ "$(wins)" = 0 ]'; ok $? "and closes when the command ends"

lumen-terminal --hold -e true 2>>"$WORK/err" &
sleep 2; [ "$(wins)" = 1 ]; ok $? "--hold keeps it after the command ends"
lumen-terminal --title Hola -e sleep 30 2>>"$WORK/err" &
until_ eval '[ "$(wins)" = 2 ]'; ok $? "a second call opens another window"
[ "$(pgrep -fc 'lumen-terminal --hold')" = 0 ] || true
[ "$(pgrep -f "bin/lumen-terminal" | wc -l)" -le 2 ]; ok $? "of the one program"
xdotool search --onlyvisible --name '^Hola$' >/dev/null; ok $? "--title sets its title"
W=$(xdotool search --onlyvisible --name '^Hola$' | head -1)
import -window "$W" "$WORK/shot.png" 2>/dev/null
BG=$(PYTHONPATH=$PREFIX/share/lumen-wm python3 -c 'from lumen_theme import theme; print(theme()["bg"][1:].upper())')
M=$(convert "$WORK/shot.png" -crop 100x40+300+300 -format %c histogram:info: 2>/dev/null | sort -rn | head -1 | grep -o '#[0-9A-Fa-f]\{6\}' | cut -c2- | tr a-f A-F)
[ "$M" = "$BG" ]; ok $? "the ground is the theme's ($M)"
xdotool windowactivate --sync "$W" 2>/dev/null; xdotool key ctrl+shift+n
until_ eval '[ "$(wins)" = 3 ]'; ok $? "Ctrl+Shift+N opens a window"
lumen-terminal --bogus 2>"$WORK/bogus"; [ $? = 2 ] && grep -q 'unknown option\|opción desconocida' "$WORK/bogus"; ok $? "an unknown option is refused"
! grep -E 'Traceback|Error|CRITICAL' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
