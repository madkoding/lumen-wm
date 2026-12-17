#!/bin/bash
# The task manager: its data (unit tests) and its window on Xvfb. The window is only looked at: what ends a process is
# tried in the unit tests, on processes of their own.
#
#   tests/tasks/run.sh PREFIX
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PREFIX=${1:-/usr/local}
PYTHONPATH=$PREFIX/share/lumen-wm python3 -B -W ignore::ResourceWarning "$HERE/procs_test.py" || exit 1
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config DISPLAY=${DISP:-:96} NO_AT_BRIDGE=1 PATH=$PREFIX/bin:$PATH
mkdir -p "$HOME"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 60); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
lumen-tasks 2>"$WORK/err" &
until_ xdotool search --onlyvisible --name 'Administrador de tareas|Task Manager' >/dev/null; ok $? "the window opens"
W=$(xdotool search --onlyvisible --name 'Administrador de tareas|Task Manager' | head -1)
sleep 2
import -window "$W" "$WORK/shot.png"
[ "$(convert "$WORK/shot.png" -format %w info:)" -gt 400 ]; ok $? "with its size"
[ "$(convert "$WORK/shot.png" -colors 8 -format %k info:)" -ge 3 ]; ok $? "and a list drawn in it"
! grep -E 'Traceback|Error|CRITICAL' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
