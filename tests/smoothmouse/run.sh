#!/bin/bash
# tests/smoothmouse/run.sh PREFIX: lumen-smoothmouse on test mice made through
# uinput. Needs root (uinput, and taking the mice). It only moves the pointer,
# a little to the right, and never clicks.
set -u
PREFIX=${1:?usage: tests/smoothmouse/run.sh PREFIX}
[ "$(id -u)" = 0 ] || { echo "tests/smoothmouse: needs root (uinput)"; exit 77; }
exec /usr/bin/python3 -B "$(cd "$(dirname "$0")" && pwd)/smoothmouse_test.py" "$PREFIX"
