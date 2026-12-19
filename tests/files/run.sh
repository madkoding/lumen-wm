#!/bin/bash
# Test lumen-files: first the unit tests, then the window, on Xvfb and a
# session bus of its own.
#
#   tests/files/run.sh [PREFIX]
#
# PREFIX is where Lumen is installed (default /usr/local). Needs Xvfb,
# dbus-run-session, dbus-daemon, gdbus, gio, xdotool, xwininfo, xclip, picom, hsetroot, ImageMagick, 7z,
# gettext, desktop-file-validate and GTK 3 for Python (python3-gi); thumbnails are checked with lumen-thumbd (or tumbler).
# mpv is a stand-in: nothing plays.
set -u
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
if [ -z "${FILES_TEST_BUS:-}" ]; then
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
    FILES_TEST_BUS=1 NO_AT_BRIDGE=1 GIO_USE_VFS=local \
        dbus-run-session --config-file "$conf" -- "$0" "$@"
    r=$?
    rm -f "$conf"
    exit $r
fi
# the unit tests too, away from the user's display and bus
DISPLAY= PYTHONPATH=$PREFIX/share/lumen-wm PYTHONDONTWRITEBYTECODE=1 LANGUAGE=en \
    python3 -m unittest discover -s "$(dirname "$0")" -p '*_test.py' || exit 1
export DISPLAY=${DISP:-:93} LC_ALL=C.UTF-8 LANGUAGE=es
WORK=$(mktemp -d)
# stand-in mpvs that outlive the window too
stop_mpvs() {
    local f
    for f in "$WORK"/mpv/*; do
        [ -e "$f" ] && grep -q sleep "/proc/${f##*/}/cmdline" 2>/dev/null && kill "${f##*/}"
    done
}
BUS2_PID= PID2=
trap '[ -n "$KEEP_LOG" ] && cp "$WORK/log" "$KEEP_LOG"; stop_mpvs; kill $(jobs -p) $PID2 $BUS2_PID 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
# a stand-in mpv first in PATH: it writes its pid and arguments, one a line,
# to $WORK/mpv/<pid>, and waits to be killed; once $WORK/real-mpv exists it
# writes them to $WORK/real/<pid> and runs the real mpv, silent and drawing
# nothing
mkdir -p "$WORK/bin" "$WORK/mpv" "$WORK/real"
cat >"$WORK/bin/mpv" <<END
#!/bin/sh
if [ -e "$WORK/real-mpv" ]; then
    printf '%s\n' "\$\$" "\$@" >"$WORK/real/\$\$"
    exec /usr/bin/mpv --ao=null --vo=null "\$@"
fi
printf '%s\n' "\$\$" "\$@" >"$WORK/mpv/\$\$"
exec sleep 600
END
chmod +x "$WORK/bin/mpv"
# stand-ins for a terminal and lumen-wallpaper, and an application for text,
# each writing where it was run and with what
cat >"$WORK/bin/x-terminal-emulator" <<END
#!/bin/sh
pwd >"$WORK/terminal"
END
cat >"$WORK/bin/lumen-wallpaper" <<END
#!/bin/sh
printf '%s\n' "\$@" >"$WORK/wallpaper"
END
cat >"$WORK/bin/lumen-test-open" <<END
#!/bin/sh
printf '%s\n' "\$@" >"$WORK/opened"
END
chmod +x "$WORK/bin/x-terminal-emulator" "$WORK/bin/lumen-wallpaper" "$WORK/bin/lumen-test-open"
# lumen-files as installed, but one folder, $LUMEN_TEST_SLOW, takes 2 s to
# read, as a slow drive would
cat >"$WORK/bin/lumen-files" <<END
#!/usr/bin/python3 -I
import os, runpy, sys, time
slow, scandir = os.fsencode(os.environ.get("LUMEN_TEST_SLOW", "/nonexistent")), os.scandir


def slow_scandir(path=".", scandir=scandir):
    if isinstance(path, (str, bytes)) and os.fsencode(path) == slow:
        time.sleep(2)
    return scandir(path)


os.scandir = slow_scandir
sys.argv[0] = "$PREFIX/bin/lumen-files"
runpy.run_path(sys.argv[0], run_name="__main__")
END
chmod +x "$WORK/bin/lumen-files"
export HOME=$WORK/home PATH=$WORK/bin:$PREFIX/bin:$PATH
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share \
       XDG_STATE_HOME=$HOME/.local/state XDG_CACHE_HOME=$HOME/.cache
mkdir -p "$XDG_CONFIG_HOME/lumen"
mkdir -p "$XDG_DATA_HOME/applications"
cat >"$XDG_DATA_HOME/applications/lumen-test-open.desktop" <<END
[Desktop Entry]
Type=Application
Name=Lumen test opener
Exec=$WORK/bin/lumen-test-open %F
MimeType=text/plain;
END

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
# the state of one of the first window's actions, as GVariant text
# the windows' numbers, the newest last
numbers() {
    gdbus introspect --session --dest org.lumen.Files --object-path /org/lumen/Files/window 2>/dev/null |
        sed -n 's/^ *node \([0-9][0-9]*\).*/\1/p' | sort -n
}
# N windows besides the first
wins() { [ "$(numbers | wc -l)" = $(($1 + 1)) ]; }
# $1 ... of the newest window, not of the first
new() { ON=$(numbers | tail -1) "$@"; }
state() {
    gdbus call --session --dest org.lumen.Files --object-path "/org/lumen/Files/window/${ON:-1}" \
        --method org.gtk.Actions.Describe "$1" 2>/dev/null | sed -n "s/.*\[<\(.*\)>\].*/\1/p"
}
at() { [ "$(state location)" = "'file://$1'" ]; }
key() { xdotool key --clearmodifiers "$@"; sleep 0.3; }
# select a file of the folder shown by searching for it: Escape, its name,
# Down to the first found, Escape back to the folder with it selected
pick() { key Escape; xdotool type --delay 50 "$1"; sleep 1; key Down; key Escape; }
# the sidebar's places, one a line: uri, tooltip, label, x, y, width, height
# (in the window) and 1 for the one being looked at
places() {
    gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
        --method org.gtk.Actions.Describe places 2>/dev/null | python3 -c 'import ast, re, sys
m = re.search(r"\[<(?:@\S+ )?(.*)>\]", sys.stdin.read(), re.S)
for p in ast.literal_eval(m.group(1)) if m else ():
    print("\t".join(map(str, p)))'
}
place() { places | awk -F'\t' -v u="$1" '$1 == u'; }
# click a place: 1 left, 2 middle, 3 right
click_place() {
    local g
    g=$(place "$1" | cut -f4-7)
    [ -n "$g" ] || return 1
    set -- $g "$2"
    xdotool mousemove --window "$W" $(($1 + $3 / 2)) $(($2 + $4 / 2)) click "$5"
    sleep 0.3
}
shot() { import -window root "$WORK/shot.png"; }
px() { convert "$WORK/shot.png" -format "%[hex:p{$1,$2}]" info: | cut -c1-6; }

cat >"$XDG_CONFIG_HOME/lumen/rc.xml" <<'END'
<?xml version="1.0"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <theme><name>Lumen-Mocha</name></theme>
</openbox_config>
END
D=$HOME/files
# a folder that takes the search 2 s to read, as a slow drive would
export LUMEN_TEST_SLOW=$D/search/slow
mkdir -p "$HOME/Docs"
echo 'XDG_DOCUMENTS_DIR="$HOME/Docs"' >"$XDG_CONFIG_HOME/user-dirs.dirs"
BOOKMARKS=$XDG_CONFIG_HOME/gtk-3.0/bookmarks
mkdir -p "$XDG_CONFIG_HOME/gtk-3.0"
# a bookmark whose URI has a byte that is not UTF-8 (written by hand or by an
# older program): not shown, but kept
printf 'file:///raw\351 Raw\n' >"$BOOKMARKS"
cp "$BOOKMARKS" "$WORK/raw-line"
mkdir -p "$D/sub/deep" "$D/.secret" "$D/gone/child" "$D/many"
touch "$D/a.txt" "$D/b.png" "$D/sub/inside.txt"
# names that are not UTF-8: a file and a folder (Latin-1 é and ñ)
python3 -c 'import os, sys
d = os.fsencode(sys.argv[1])
open(d + b"/latin\xe9.txt", "w").close()
os.makedirs(d + b"/carpeta\xf1/in")' "$D"
python3 -c 'import os, sys
for i in range(20000):
    open(os.path.join(sys.argv[1], "f%05d.txt" % i), "w").close()' "$D/many"

Xvfb "$DISPLAY" -screen 0 1280x900x24 >/dev/null 2>&1 &
until_ xdotool getdisplaygeometry >/dev/null 2>&1 ||
    { echo "Bail out! no X server"; exit 2; }
"$PREFIX/bin/lumen-wm" --sm-disable >/dev/null 2>&1 &
until_ xdotool search --class lumen >/dev/null 2>&1
sleep 1
# a background of red and blue stripes, 8 pixels each, to see through the
# sidebar; after Lumen, which clears it
convert -size 16x16 xc:'#ff0000' -fill '#0000ff' -draw 'rectangle 8,0 15,15' "$WORK/stripes.png"
hsetroot -tile "$WORK/stripes.png" >/dev/null

# the thumbnailer, on this bus, which starts nothing by itself: Lumen's own, else tumbler
TUMBLERD=$(command -v lumen-thumbd || sed -n 's/^Exec=//p' /usr/share/dbus-1/services/org.xfce.Tumbler.Thumbnailer1.service 2>/dev/null)
if [ -x "${TUMBLERD:-}" ]; then
    "$TUMBLERD" >/dev/null 2>&1 &
    until_ eval 'gdbus introspect --session --dest org.freedesktop.thumbnails.Thumbnailer1 \
        --object-path /org/freedesktop/thumbnails/Thumbnailer1 >/dev/null 2>&1'
else
    TUMBLERD=
fi

lumen-files "$D" >"$WORK/log" 2>&1 &
LF=$!
until_ xdotool search --onlyvisible --classname '^lumen-files$' >/dev/null 2>&1
ok $? "a window opens, with the class lumen-files"
until_ at "$D"; ok $? "on the folder it is given"
until_ xdotool search --onlyvisible --name '^files$' >/dev/null 2>&1
ok $? "named after it"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --classname '^lumen-files$' | head -1)"
sleep 0.5

key ctrl+l
xdotool type --delay 20 "$D/sub"; key Return
until_ at "$D/sub"; ok $? "Ctrl+L, a path and Enter go there"
key alt+Left
until_ at "$D"; ok $? "Alt+Left goes back"
key alt+Right
until_ at "$D/sub"; ok $? "Alt+Right forward again"
key alt+Up
until_ at "$D"; ok $? "Alt+Up to the folder above"

# typing searches; Enter opens what it finds first, and a hidden folder is
# found only when hidden files are shown
key Escape
xdotool type --delay 50 .secr; key Return
sleep 1; at "$D"; ok $? "a hidden folder is not found"
key Escape
key ctrl+h
[ "$(state show-hidden)" = true ]; ok $? "Ctrl+H shows hidden files"
sleep 0.5
xdotool type --delay 50 .secr; key Return
until_ at "$D/.secret"; ok $? "so one can be searched for and opened"
key alt+Left; until_ at "$D"

xdotool type --delay 50 sub; key Return
until_ at "$D/sub"; ok $? "typing a name and Enter open a folder"
key alt+Up; until_ at "$D"

xdotool type --delay 50 carpeta; key Return
until_ at "$D/carpeta%F1"; ok $? "a folder whose name is not UTF-8 is shown and opens"
key ctrl+l; key End; xdotool type --delay 20 /in; key Return
until_ at "$D/carpeta%F1/in"; ok $? "and Ctrl+L shows its path, to type more after it"
key alt+Up; until_ at "$D/carpeta%F1"
key alt+Up; until_ at "$D"

key ctrl+n
until_ wins 1; ok $? "Ctrl+N opens another window"
until_ new at "$HOME"; ok $? "on the home folder"
key ctrl+w
until_ wins 0; ok $? "Ctrl+W closes it"

lumen-files "$D/gone/child" 2>>"$WORK/log"
until_ new at "$D/gone/child"; ok $? "another call opens in a window of its own"
wins 1 && at "$D"; ok $? "leaving the first as it was"
rm -rf "$D/gone"
until_ new at "$D"; ok $? "a folder that disappears gives way to the nearest one above"
new state message | grep -q "«child» ya no existe"; ok $? "saying so"
key ctrl+w; until_ wins 0

# "show in folder", as browsers ask for it: org.freedesktop.FileManager1
W1=$(xdotool search --onlyvisible --classname '^lumen-files$' | head -1)
fm1() {
    gdbus call --session --dest org.freedesktop.FileManager1 --object-path /org/freedesktop/FileManager1 \
        --method "org.freedesktop.FileManager1.$1" "$2" "${3:-}" >/dev/null
}
copied() { key ctrl+c; [ "$(clip x-special/gnome-copied-files)" = "$(printf 'copy\n%s' "$1")" ]; }
clip() { xclip -o -selection clipboard -t "$1" 2>/dev/null; }
dialog() { xdotool search --onlyvisible --name "$1" >/dev/null 2>&1; }
owner() { gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
    --method org.freedesktop.DBus.NameHasOwner org.freedesktop.FileManager1 2>/dev/null | grep -q true; }
! owner; ok $? "not the default, it leaves FileManager1 to others"

# the default file manager of this user, and back
MIMEAPPS=$XDG_CONFIG_HOME/mimeapps.list
SVC=$XDG_DATA_HOME/dbus-1/services/org.freedesktop.FileManager1.service
printf '[Default Applications]\ninode/directory=thunar.desktop\ntext/plain=lumen-test-open.desktop\n' >"$MIMEAPPS"
cp "$MIMEAPPS" "$WORK/mimeapps-before"
lumen-files --set-default; ok $? "--set-default"
grep -q -x 'inode/directory=lumen-files.desktop' "$MIMEAPPS" &&
    grep -q -x 'text/plain=lumen-test-open.desktop' "$MIMEAPPS"
ok $? "makes it the user's application for folders, leaving the rest"
grep -q -x "Exec=$PREFIX/bin/lumen-files --service" "$SVC" && grep -q -x 'Name=org.freedesktop.FileManager1' "$SVC"
ok $? "and the one that shows files for others, where it is installed"
[ "$(XDG_DATA_DIRS=$PREFIX/share:/usr/share gio mime inode/directory 2>/dev/null | head -1 |
    sed 's/.*: //')" = lumen-files.desktop ]
ok $? "as GIO reads it"
desktop-file-validate "$PREFIX/share/applications/lumen-files.desktop"; ok $? "with a valid desktop file"

# D-Bus starts it for the name: the running one takes it
lumen-files --service; ok $? "--service"
until_ owner; ok $? "and the running one answers for FileManager1"
fm1 ShowItems "['file://$D/sub/inside.txt']" lumen_TIME0
ok $? "the running window answers ShowItems"
until_ new at "$D/sub"; ok $? "with the file's folder"
until_ wins 1; ok $? "in a window of its own"
until_ copied "file://$D/sub/inside.txt"; ok $? "and the file selected"
key ctrl+w; until_ wins 0
fm1 ShowFolders "['file://$D/sub']"
until_ new at "$D/sub"; ok $? "ShowFolders opens the folder"
key ctrl+w; until_ wins 0
fm1 ShowItems "['http://example.com/x', 'file:///nonexistent/x', 'trash:///x', '/etc/passwd', '-x']"
ok $? "what is not a local file that exists is ignored"
sleep 1; wins 0 && at "$D"; ok $? "and opens nothing"
# too long for a command line: from Python
python3 -c 'import sys
from gi.repository import Gio, GLib
uris = ["file://%s/many/f%05d.txt" % (sys.argv[1], i) for i in range(20000)]
Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
    "org.freedesktop.FileManager1", "ShowItems", GLib.Variant("(ass)", (uris, "")), None, 0, 20000)' "$D"
ok $? "20 000 items at once are taken"
until_ new at "$D/many"; ok $? "and shown in their folder"
until_ eval 'gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/$(numbers | tail -1) \
    --method org.gtk.Actions.List >/dev/null'; ok $? "with the window still answering"
key ctrl+w; until_ wins 0
fm1 ShowItemProperties "['file://$D/a.txt']"
until_ dialog Propiedades; ok $? "ShowItemProperties shows its properties"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name Propiedades | head -1)"; key Escape
until_ eval '! dialog Propiedades'
until_ wins 1 && new at "$D"; ok $? "in a window with its folder"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --classname '^lumen-files$' | tail -1)"; key ctrl+w; until_ wins 0
xdotool windowactivate --sync "$W1"

# a bus as a session's, that starts what its service files say, with Thunar's
# there too: FileManager1 starts lumen-files, which shows the file
mkdir -p "$WORK/run" "$WORK/sysdata/dbus-1/services" && chmod 700 "$WORK/run"
cat >"$WORK/sysdata/dbus-1/services/org.xfce.Thunar.FileManager1.service" <<END
[D-BUS Service]
Name=org.freedesktop.FileManager1
Exec=$WORK/bin/lumen-test-open thunar
END
cat >"$WORK/session.conf" <<'END'
<busconfig>
  <type>session</type>
  <listen>unix:tmpdir=/tmp</listen>
  <standard_session_servicedirs/>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
END
BUS2=$(XDG_RUNTIME_DIR=$WORK/run XDG_DATA_DIRS=$WORK/sysdata:/usr/share GSETTINGS_BACKEND=memory \
    dbus-daemon --config-file "$WORK/session.conf" --print-address=1 --print-pid=1 --fork)
BUS2_PID=$(echo "$BUS2" | sed -n 2p); BUS2=$(echo "$BUS2" | head -1)
rm -f "$WORK/opened"
on2() { DBUS_SESSION_BUS_ADDRESS=$BUS2 "$@"; }
on2 gdbus call --session --dest org.freedesktop.FileManager1 --object-path /org/freedesktop/FileManager1 \
    --method org.freedesktop.FileManager1.ShowItems "['file://$D/b.png']" "" >/dev/null
ok $? "a call starts it when it is not running"
at2() {
    [ "$(on2 gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
        --method org.gtk.Actions.Describe location 2>/dev/null | sed -n "s/.*\[<\(.*\)>\].*/\1/p")" = "'file://$1'" ]
}
until_ at2 "$D"; ok $? "and it shows the file's folder"
[ ! -e "$WORK/opened" ]; ok $? "rather than Thunar"
PID2=$(on2 gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
    --method org.freedesktop.DBus.GetConnectionUnixProcessID org.lumen.Files 2>/dev/null | tr -dc 0-9)
on2 gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files \
    --method org.gtk.Actions.Activate quit '[]' {} >/dev/null 2>&1
until_ eval '[ -z "$PID2" ] || ! kill -0 "$PID2" 2>/dev/null'; ok $? "and quits when asked"
[ -n "$PID2" ] && kill "$PID2" 2>/dev/null
kill "$BUS2_PID" 2>/dev/null
xdotool windowactivate --sync "$W1"

lumen-files --unset-default; ok $? "--unset-default"
cmp -s "$MIMEAPPS" "$WORK/mimeapps-before"; ok $? "puts back the folders' application there was"
[ ! -e "$SVC" ]; ok $? "and no service where there was none"
lumen-files --set-default && lumen-files --set-default && lumen-files --unset-default &&
    cmp -s "$MIMEAPPS" "$WORK/mimeapps-before"; ok $? "even after two --set-default"
rm -f "$MIMEAPPS"
lumen-files --set-default && lumen-files --unset-default && [ ! -e "$MIMEAPPS" ] && [ ! -e "$SVC" ]
ok $? "and nothing where there was nothing"
# refused or not, the two never load GTK, which would make folders in the HOME it refuses
no_gtk() {
    python3 -c 'import runpy, sys
class NoGtk:
    def find_spec(self, name, *a):
        if name in ("gi.repository.Gtk", "gi.repository.Gdk"):
            raise ImportError("GTK loaded")
sys.meta_path.insert(0, NoGtk())
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")' "$PREFIX/bin/lumen-files" "$@"
}
no_gtk --set-default >/dev/null && no_gtk --unset-default >/dev/null && [ ! -e "$MIMEAPPS" ] && [ ! -e "$SVC" ]
ok $? "--set-default and --unset-default do without GTK"
if [ "$(id -u)" = 0 ]; then
    SUDO_USER=nobody XDG_CACHE_HOME=$WORK/refused-cache no_gtk --set-default 2>"$WORK/refused"
else
    HOME=/ XDG_CACHE_HOME=$WORK/refused-cache no_gtk --set-default 2>"$WORK/refused"
fi
[ $? = 1 ] && grep -q "^lumen-files: no se pudo" "$WORK/refused" && [ ! -e "$WORK/refused-cache" ]
ok $? "refused, they make nothing"

lumen-files "$D/many" 2>>"$WORK/log"
until_ new at "$D/many"
start=$(date +%s%N)
xdotool key --clearmodifiers ctrl+n
until_ wins 2
took=$(( ($(date +%s%N) - start) / 1000000 ))
wins 2 && [ "$took" -lt 1000 ]
ok $? "while 20 000 files load, Ctrl+N answers ($took ms)"
key ctrl+w; sleep 0.5; key ctrl+w; until_ wins 0
xdotool windowactivate --sync "$W1"

W=$(xdotool search --onlyvisible --classname '^lumen-files$' | head -1)
BG=$(PYTHONPATH=$PREFIX/share/lumen-wm python3 -c 'from lumen_theme import theme; print(theme()["bg"][1:].upper())')
# the colour most of a rectangle has: width, height, x, y on the screen
most() {
    convert "$WORK/shot.png" -crop "$1x$2+$3+$4" -format %c histogram:info: | sort -rn | head -1 |
        grep -o '#[0-9A-Fa-f]\{6\}' | cut -c2- | tr a-f A-F
}
places >"$WORK/places"
[ -s "$WORK/places" ] && ! awk -F'\t' '$2 == "" || $3 != ""' "$WORK/places" | grep -q .
ok $? "each place in the sidebar is a button with a tooltip and no label"
line() { grep -n -m1 -F -x "$1" "$WORK/uris" | cut -d: -f1; }
cut -f1 "$WORK/places" >"$WORK/uris"
h=$(line "file://$HOME") r=$(line recent:///) d=$(line "file://$HOME/Docs") t=$(line trash:///) \
    c=$(line file:///)
[ "$h" = 1 ] && [ "$r" = 2 ] && [ "${d:-0}" -gt 2 ] && [ "${t:-0}" -gt "${d:-0}" ] && [ "${c:-0}" -gt "${t:-0}" ]
ok $? "Home, Recent, the user's folders, Trash, then the drives"
[ "$(place "file://$HOME" | cut -f2)" = "Carpeta personal" ]; ok $? "the name shows as a tooltip"
click_place "file://$HOME/Docs" 1
until_ at "$HOME/Docs"; ok $? "a click on a place opens it"
[ "$(place "file://$HOME/Docs" | cut -f8)" = 1 ]; ok $? "and marks it as the one shown"
click_place "file://$HOME" 2
until_ wins 1; ok $? "a middle click opens it in another window"
if wins 1; then until_ new at "$HOME"; key ctrl+w; until_ wins 0; fi
xdotool windowactivate --sync "$W1"

printf 'file://%s Sub\nfile://%s\n' "$D/sub" "$HOME/Docs" >>"$BOOKMARKS"
until_ eval '[ "$(place "file://$D/sub" | cut -f2)" = Sub ]'
ok $? "a line in the bookmarks file appears in the sidebar"
[ "$(place "file://$D/sub" | cut -f3)" = "" ]; ok $? "as an icon"
[ "$(places | cut -f1 | grep -c -x "file://$HOME/Docs")" = 1 ]
ok $? "a bookmark of a user folder already there is not shown twice"
click_place "file://$D/sub" 3
sleep 0.5
eval "$(xdotool getmouselocation --shell)"
shot
m=$(most 100 30 $((X + 6)) $((Y + 6)))
[ "$m" = "$BG" ]; ok $? "a right click opens a menu with the theme's background ($m)"
key Up; key Return
until_ eval '! grep -q "$D/sub" "$BOOKMARKS"'; ok $? "a right click removes it from the file"
until_ eval '[ -z "$(place "file://$D/sub")" ]'; ok $? "and from the sidebar"
key ctrl+l; xdotool type --delay 20 "$D"; key Return; until_ at "$D"
key ctrl+d
until_ grep -q -x "file://$D" "$BOOKMARKS"; ok $? "Ctrl+D bookmarks the folder shown"
until_ eval '[ "$(place "file://$D" | cut -f2)" = files ]'; ok $? "named after it"
grep -q -x "file://$HOME/Docs" "$BOOKMARKS"; ok $? "the hidden duplicate stays in the file"
head -1 "$BOOKMARKS" | cmp -s - "$WORK/raw-line"; ok $? "and so does a URI that is not UTF-8"
if [ "$(id -u)" != 0 ]; then     # root reads it all the same
    cp "$BOOKMARKS" "$WORK/bookmarks.before"
    chmod 000 "$BOOKMARKS"
    key ctrl+l; xdotool type --delay 20 "$D/sub"; key Return; until_ at "$D/sub"
    key ctrl+d; sleep 1
    chmod 600 "$BOOKMARKS"
    cmp -s "$BOOKMARKS" "$WORK/bookmarks.before"; ok $? "a bookmarks file that cannot be read is left alone"
    state message | grep -q "leer los marcadores"; ok $? "saying so"
    key alt+Left; until_ at "$D"
else
    ok 0 "a bookmarks file that cannot be read is left alone # SKIP as root"
    ok 0 "saying so # SKIP as root"
fi

# what shows through: a pixel low in the sidebar, below its places, and two
# 8 pixels apart there, on different stripes; one in the empty file area
X=0 Y=0 WIDTH=0 HEIGHT=0
eval "$(xwininfo -id "$W" | sed -n 's/^ *Absolute upper-left \([XY]\): *\(-\?[0-9]*\)/\1=\2/p
                                       s/^ *Width: *\([0-9]*\)/WIDTH=\1/p; s/^ *Height: *\([0-9]*\)/HEIGHT=\1/p')"
xdotool mousemove --window "$W" $((WIDTH / 2)) $((HEIGHT - 10)); sleep 1
sx=$((X + 6)) sy=$((Y + HEIGHT - 6)) fx=$((X + WIDTH - 60)) fy=$((Y + HEIGHT - 40))
shot
[ "$(px $sx $sy)" = "$BG" ] && [ "$(px $((sx + 8)) $sy)" = "$BG" ]
ok $? "without a compositor the sidebar is opaque ($(px $sx $sy), $(px $((sx + 8)) $sy), theme $BG)"
[ "$(px $fx $fy)" = "$BG" ]; ok $? "and so is the file area ($(px $fx $fy))"
picom --config /dev/null --backend xrender >/dev/null 2>&1 &
PICOM=$!
sleep 2
shot
a=$(px $fx $fy) b=$(px $((fx + 8)) $fy)
[ "$a" != "$b" ] && [ "$a" != "$BG" ] && [ "$a" != FF0000 ] && [ "$b" != 0000FF ]
ok $? "with picom the stripes show through the file area, dimmed ($a, $b)"
[ "$(px $sx $sy)" = "$BG" ]; ok $? "but not through the sidebar ($(px $sx $sy))"
[ -n "${FILES_SHOT:-}" ] && cp "$WORK/shot.png" "$FILES_SHOT"
kill $PICOM; wait $PICOM 2>/dev/null
sleep 2
shot
[ "$(px $sx $sy)" = "$BG" ] && [ "$(px $((sx + 8)) $sy)" = "$BG" ]
ok $? "opaque again when picom stops ($(px $sx $sy), $(px $((sx + 8)) $sy))"

# with the example picom.conf (glx), the stripes behind the sidebar are blurred:
# neighbouring pixels nearly alike; above the rounded corner
picom --config "$ROOT/desktop/examples/picom.conf" >/dev/null 2>&1 &
PICOM=$!
sleep 3
shot
by=$((Y + HEIGHT - 40))
a=$(px $fx $by) b=$(px $((fx + 4)) $by) c=$(px $((fx + 8)) $by)
python3 -c 'import sys
p = [bytes.fromhex(h) for h in sys.argv[1:]]
sys.exit(not all(abs(x[i] - y[i]) <= 12 for x in p for y in p for i in range(3)))' \
    "$a" "$b" "$c" && [ "$a" != "$BG" ]
ok $? "with the example picom.conf the file area blurs what is behind it ($a, $b, $c)"
[ "$(px $sx $by)" = "$BG" ]; ok $? "and the sidebar stays opaque ($(px $sx $by))"
[ -n "${FILES_SHOT_BLUR:-}" ] && cp "$WORK/shot.png" "$FILES_SHOT_BLUR"
kill $PICOM; wait $PICOM 2>/dev/null

# thumbnails and the space-bar preview
M=$D/media
mkdir -p "$M" "$D/pngs"
convert -size 400x300 xc:'#00ff00' "$M/photo.png"
# not real videos, only an MP4's first bytes: the stand-in mpv plays nothing
printf '\0\0\0\030ftypmp42\0\0\0\0mp42isom' >"$M/clip.mp4"
cp "$M/clip.mp4" "$M/-x.mp4"
seq 1 5000 >"$M/notes.txt"
for i in $(seq -w 0 299); do cp "$M/photo.png" "$D/pngs/p$i.png"; done
# the stand-in mpvs still running
running() {
    local f
    for f in "$WORK"/mpv/*; do
        [ -e "$f" ] && grep -q sleep "/proc/${f##*/}/cmdline" 2>/dev/null && echo "${f##*/}"
    done
}
gone() { ! grep -q sleep "/proc/$1/cmdline" 2>/dev/null; }
previewing() { [ "$(state preview)" = "('${1:+file://}$1', '$2')" ]; }
thumb() { echo "$XDG_CACHE_HOME/thumbnails/large/$(printf %s "file://$1" | md5sum | cut -c1-32).png"; }

key ctrl+l; xdotool type --delay 20 "$M"; key Return; until_ at "$M"
pick clip
key space
until_ previewing "$M/clip.mp4" video; ok $? "Space previews the file under the cursor"
until_ xdotool search --onlyvisible --name '^clip\.mp4$' >/dev/null 2>&1; ok $? "in a window of its own"
until_ eval '[ -n "$(running)" ]'
P1=$(running)
a=$WORK/mpv/${P1:-none}
[ "$(tail -2 "$a" 2>/dev/null | head -1)" = -- ] && [ "$(tail -1 "$a")" = "$M/clip.mp4" ]
ok $? "a video plays in mpv, its path after --"
grep -q -x -- '--wid=[0-9]*' "$a" && grep -q -x -- --keep-open=yes "$a" &&
    grep -q -x -- '--input-ipc-client=fd://3' "$a" && readlink "/proc/$P1/fd/3" | grep -q '^socket:'
ok $? "inside the preview, kept open at its end, told what to do over a socket it has"
key Left
until_ previewing "$M/-x.mp4" video; ok $? "Left shows the file before"
[ -n "$P1" ] && until_ gone "$P1"; ok $? "moving on kills mpv"
until_ eval '[ -n "$(running)" ]'
a=$WORK/mpv/$(running)
[ "$(tail -2 "$a" 2>/dev/null | head -1)" = -- ] && [ "$(tail -1 "$a")" = "$M/-x.mp4" ]
ok $? "a name that starts with - is still a path to mpv"
key Right; key Right
until_ previewing "$M/notes.txt" text; ok $? "Right shows the next file, a text"
until_ eval '[ -z "$(running)" ]'; ok $? "and no mpv is left"
key Right
until_ previewing "$M/photo.png" image; ok $? "an image"
key space
until_ previewing "" ""; ok $? "Space closes the preview"
until_ eval '! xdotool search --onlyvisible --name "^photo\.png$" >/dev/null 2>&1'; ok $? "and its window"
pick clip
key space
until_ eval '[ -n "$(running)" ]'
P1=$(running)
key Escape
[ -n "$P1" ] && until_ previewing "" "" && until_ gone "$P1"; ok $? "Escape closes it too, and kills mpv"
! ls -d "${XDG_RUNTIME_DIR:-$XDG_CACHE_HOME}"/lumen-files-* "$XDG_CACHE_HOME"/lumen-files-* >/dev/null 2>&1
ok $? "no socket is left in the file system"

if [ -n "$TUMBLERD" ]; then
    until_ test -s "$(thumb "$M/photo.png")"; ok $? "a PNG gets a large thumbnail from the thumbnailer"
    sleep 1
    shot
    green=$(convert "$WORK/shot.png" -fill black +opaque '#00ff00' -fill white -opaque '#00ff00' \
        -format '%[fx:int(mean*w*h)]' info:)
    [ "$green" -gt 2000 ]; ok $? "and shows it in place of its icon ($green green pixels)"
    key ctrl+l; xdotool type --delay 20 "$D/pngs"; key Return; until_ at "$D/pngs"
    until_ test -s "$(thumb "$D/pngs/p000.png")"
    sleep 3
    made=$(ls "$XDG_CACHE_HOME/thumbnails/large" | wc -l)
    [ "$made" -lt 100 ]; ok $? "only the files in sight are thumbnailed ($made for 300)"
    key End
    until_ test -s "$(thumb "$D/pngs/p299.png")"; ok $? "and then those scrolled to"
else
    for t in "a PNG gets a large thumbnail" "shown as its icon" "only the files in sight" "those scrolled to"; do
        ok 0 "$t # SKIP no tumbler"
    done
fi

# operations: the clipboard, names, new folders, the Trash, undo, drag and drop
O=$D/ops
TRASH=$XDG_DATA_HOME/Trash
mkdir -p "$O/src" "$O/dst" "$O/batch" "$O/big"
echo one >"$O/src/one.txt"; echo two >"$O/src/two.txt"
touch "$O/batch/b1.txt" "$O/batch/b2.txt" "$O/batch/b3.txt"
act() {
    gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
        --method org.gtk.Actions.Activate "$1" [] {} >/dev/null
    sleep 0.3
}
idle() { [ "$(state operations)" = 0 ]; }
act_s() {
    gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
        --method org.gtk.Actions.Activate "$1" "[<'$2'>]" {} >/dev/null
    sleep 0.3
}
enabled() {
    gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
        --method org.gtk.Actions.Describe "$1" 2>/dev/null | grep -q '^((true,'
}
go() { key ctrl+l; xdotool type --delay 20 "$1"; key Return; until_ at "$1"; sleep 0.5; }
names() { ls -A "$1" | tr '\n' ' '; }
empty() { [ -z "$(ls -A "$1" 2>/dev/null)" ]; }

go "$O/src"; pick one.txt; key ctrl+c
[ "$(clip x-special/gnome-copied-files)" = "$(printf 'copy\nfile://%s' "$O/src/one.txt")" ]
ok $? "Ctrl+C puts the file on the clipboard as GNOME and Thunar read it"
clip text/uri-list | tr -d '\r' | grep -q -x "file://$O/src/one.txt"; ok $? "and as a list of URIs"
go "$O/dst"; key ctrl+v
until_ cmp -s "$O/src/one.txt" "$O/dst/one.txt"; ok $? "Ctrl+V copies it"
until_ idle
echo changed >"$O/dst/one.txt"
key ctrl+v
until_ dialog Conflicto; ok $? "pasting over a file asks what to do"
sleep 0.5
[ -n "${FILES_SHOT_CONFLICT:-}" ] && import -window root "$FILES_SHOT_CONFLICT"
key Return
until_ eval '! dialog Conflicto'; until_ idle
[ "$(cat "$O/dst/one.txt")" = changed ] && [ "$(names "$O/dst")" = "one.txt " ] && empty "$TRASH/files"
ok $? "and Enter skips it: nothing changes"
go "$O/src"; key ctrl+v
until_ cmp -s "$O/src/one.txt" "$O/src/one (2).txt"; ok $? "pasting where it came from makes a copy beside it"
until_ idle
[ "$(names "$O/src")" = "one (2).txt one.txt two.txt " ]; ok $? "and nothing else"
pick two; key ctrl+x
[ "$(clip x-special/gnome-copied-files | head -1)" = cut ]; ok $? "Ctrl+X marks it to be moved"
go "$O/dst"; key ctrl+v
until_ eval '[ -e "$O/dst/two.txt" ] && [ ! -e "$O/src/two.txt" ]'; ok $? "Ctrl+V after Ctrl+X moves it"
until_ idle
key ctrl+z
until_ eval '[ -e "$O/src/two.txt" ] && [ ! -e "$O/dst/two.txt" ]'; ok $? "Ctrl+Z puts it back"
until_ idle
key ctrl+shift+z
until_ eval '[ -e "$O/dst/two.txt" ] && [ ! -e "$O/src/two.txt" ]'; ok $? "Ctrl+Shift+Z moves it again"
until_ idle
printf 'copy\nfile://%s' "$O/src/one (2).txt" | xclip -i -selection clipboard -t x-special/gnome-copied-files
sleep 0.3
key ctrl+v
until_ test -e "$O/dst/one (2).txt"; ok $? "what another program puts on the clipboard pastes too"
until_ idle

pick two; key F2
until_ dialog 'Cambiar nombre'; ok $? "F2 asks for a new name"
key ctrl+a; xdotool type --delay 20 deux.txt; key Return
until_ eval '[ -e "$O/dst/deux.txt" ] && [ ! -e "$O/dst/two.txt" ]'; ok $? "and renames it"
until_ idle
go "$O/batch"; key ctrl+a; key F2
until_ dialog 'Cambiar nombre'
xdotool type --delay 20 c1; key Tab; xdotool type --delay 20 c2; key Return; sleep 1
dialog 'Cambiar nombre' && [ "$(names "$O/batch")" = "b1.txt b2.txt b3.txt " ]
ok $? "renaming several, two cannot take the same name"
key Escape
until_ eval '! dialog "Cambiar nombre"'
key ctrl+a; key F2
until_ dialog 'Cambiar nombre'
xdotool type --delay 20 b; key Tab; xdotool type --delay 20 c; key Return
until_ eval '[ "$(names "$O/batch")" = "c1.txt c2.txt c3.txt " ]'; ok $? "F2 on several finds and replaces in their names"
until_ idle
key ctrl+z
until_ eval '[ "$(names "$O/batch")" = "b1.txt b2.txt b3.txt " ]'; ok $? "Ctrl+Z gives them their names back"
until_ idle

go "$O/dst"; key ctrl+shift+n
until_ dialog 'Carpeta nueva'; ok $? "Ctrl+Shift+N asks for a name"
key ctrl+a; xdotool type --delay 20 made; key Return
until_ test -d "$O/dst/made"; ok $? "and makes the folder"
until_ idle

pick deux; key Delete
until_ eval '[ ! -e "$O/dst/deux.txt" ] && [ -e "$TRASH/files/deux.txt" ]'; ok $? "Delete sends it to the Trash"
until_ idle
key ctrl+z
until_ eval '[ -e "$O/dst/deux.txt" ] && [ ! -e "$TRASH/files/deux.txt" ]'; ok $? "and Ctrl+Z brings it back"
until_ idle
pick deux; key shift+Delete
until_ dialog definitivamente; ok $? "Shift+Delete asks first"
[ "$(xdotool search --onlyvisible --name definitivamente | wc -l)" = 1 ]; ok $? "once"
key Return
until_ eval '! dialog definitivamente'; until_ idle
[ -e "$O/dst/deux.txt" ]; ok $? "and Enter keeps the file"
pick deux; key shift+Delete
until_ dialog definitivamente; key alt+e
until_ eval '[ ! -e "$O/dst/deux.txt" ]'; ok $? "agreeing deletes it for good"
empty "$TRASH/files"; ok $? "not to the Trash"
until_ idle

pick one.txt; key Delete
until_ test -e "$TRASH/files/one.txt"; until_ idle
click_place trash:/// 1
until_ at "$TRASH/files"; ok $? "the Trash opens from the sidebar"
pick one.txt; act restore
until_ eval '[ "$(cat "$O/dst/one.txt" 2>/dev/null)" = changed ] && [ ! -e "$TRASH/files/one.txt" ]'
ok $? "Restore puts what is selected back where it was"
until_ idle
go "$O/src"; pick one.txt; key Delete
until_ eval '! empty "$TRASH/files"'; until_ idle
click_place trash:/// 1; until_ at "$TRASH/files"
act empty-trash
until_ dialog definitivamente; ok $? "emptying the Trash asks first"
key Return
until_ eval '! dialog definitivamente'; until_ idle
! empty "$TRASH/files"; ok $? "and Enter keeps what is in it"
act empty-trash
until_ dialog definitivamente
key alt+v
until_ eval 'empty "$TRASH/files" && empty "$TRASH/info"'; ok $? "and deletes all in it"
until_ idle

# the file area's items, one a line: uri, x, y, width, height in the window
items() {
    gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
        --method org.gtk.Actions.Describe items 2>/dev/null | python3 -c 'import ast, re, sys
m = re.search(r"\[<(?:@\S+ )?(.*)>\]", sys.stdin.read(), re.S)
for p in ast.literal_eval(m.group(1)) if m else ():
    print("\t".join(map(str, p)))'
}
# drag from the middle of one item to x y in the window
drag() {
    local g
    g=$(items | awk -F'\t' -v u="$1" '$1 == u' | cut -f2-5)
    [ -n "$g" ] || return 1
    set -- $g "$2" "$3"
    xdotool mousemove --window "$W" $(($1 + $3 / 2)) $(($2 + $4 / 2)) mousedown 1
    sleep 0.2
    for i in 1 2 3 4 5 6; do
        xdotool mousemove --window "$W" $(($1 + $3 / 2 + i * 4)) $(($2 + $4 / 2 + i * 4)); sleep 0.05
    done
    xdotool mousemove --window "$W" "$5" "$6"; sleep 0.3
    xdotool mousemove --window "$W" $(($5 + 2)) $(($6 + 2)); sleep 0.3
    xdotool mouseup 1
    sleep 0.5
}
centre() { items | awk -F'\t' -v u="$1" '$1 == u { print $2 + int($4 / 2), $3 + int($5 / 2) }'; }
go "$O/dst"
until_ eval '[ -n "$(centre "file://$O/dst/made")" ]'
drag "file://$O/dst/one.txt" $(centre "file://$O/dst/made")
until_ eval '[ -e "$O/dst/made/one.txt" ] && [ ! -e "$O/dst/one.txt" ]'; ok $? "dragging a file onto a folder moves it there"
until_ idle
key ctrl+z
until_ eval '[ -e "$O/dst/one.txt" ] && [ ! -e "$O/dst/made/one.txt" ]'; ok $? "and Ctrl+Z moves it back"
until_ idle
eval "$(xwininfo -id "$W" | sed -n 's/^ *Width: *\([0-9]*\)/WIDTH=\1/p; s/^ *Height: *\([0-9]*\)/HEIGHT=\1/p')"
# the middle of a place of the sidebar
side() { place "$1" | awk -F'\t' '{ print $4 + int($6 / 2), $5 + int($7 / 2) }'; }
echo side >"$O/dst/side.txt"
until_ eval '[ -n "$(centre "file://$O/dst/side.txt")" ]'
drag "file://$O/dst/side.txt" $(side "file://$HOME")
until_ eval '[ -e "$HOME/side.txt" ] && [ ! -e "$O/dst/side.txt" ]'
ok $? "dragging a file onto a place of the sidebar moves it there"
until_ idle
key ctrl+z
until_ test -e "$O/dst/side.txt"; until_ idle
# held over a folder, the folder opens, and the drop goes into it
until_ eval '[ -n "$(centre "file://$O/dst/side.txt")" ]'
set -- $(items | awk -F'\t' -v u="file://$O/dst/side.txt" '$1 == u { print $2 + int($4 / 2), $3 + int($5 / 2) }') \
       $(centre "file://$O/dst/made")
xdotool mousemove --window "$W" "$1" "$2" mousedown 1; sleep 0.2
for i in 1 2 3 4 5 6; do xdotool mousemove --window "$W" $(($1 + i * 4)) $(($2 + i * 4)); sleep 0.05; done
xdotool mousemove --window "$W" "$3" "$4"; sleep 0.3
xdotool mousemove --window "$W" $(($3 + 2)) $(($4 + 2)); sleep 1
at "$O/dst"; ok $? "a folder held over does not open at once"
until_ at "$O/dst/made"; ok $? "but does after 3 seconds"
sleep 0.5
xdotool mousemove --window "$W" $((WIDTH - 80)) $((HEIGHT - 80)); sleep 0.3
xdotool mousemove --window "$W" $((WIDTH - 82)) $((HEIGHT - 82)); sleep 0.3
xdotool mouseup 1
until_ eval '[ -e "$O/dst/made/side.txt" ] && [ ! -e "$O/dst/side.txt" ]'
ok $? "and what was dragged can be dropped inside it"
until_ idle
key ctrl+z
until_ test -e "$O/dst/side.txt"; until_ idle
rm "$O/dst/side.txt"
go "$O/dst"
until_ eval '[ -n "$(centre "file://$O/dst/made")" ]'
drag "file://$O/dst/made" 20 $((HEIGHT - 30))
until_ grep -q -x "file://$O/dst/made" "$BOOKMARKS"; ok $? "dragging a folder to the sidebar bookmarks it"
[ -d "$O/dst/made" ]; ok $? "and leaves it where it is"

# what is selected in a folded group is not acted on
F=$O/fold
mkdir -p "$F"; echo a >"$F/a.txt"; echo b >"$F/b.txt"
go "$F"
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
    --method org.gtk.Actions.SetState group "<'type'>" {} >/dev/null
sleep 0.5
pick a
head_=$(items | awk -F'\t' '$1 ~ /^group:/ { print $2 + 30, $3 + int($5 / 2); exit }')
[ -n "$head_" ] && xdotool mousemove --window "$W" $head_ click 1
sleep 0.5
key Delete; key shift+Delete; sleep 1
[ -e "$F/a.txt" ] && empty "$TRASH/files" && ! dialog definitivamente
ok $? "Delete and Shift+Delete leave alone what is selected in a folded group"
key Escape
[ -n "$head_" ] && xdotool mousemove --window "$W" $head_ click 1
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
    --method org.gtk.Actions.SetState group "<'none'>" {} >/dev/null
sleep 0.5

# keys in a text entry are for its text
pick b; key Delete
until_ test -e "$TRASH/files/b.txt"; until_ idle
key ctrl+l; key ctrl+z; sleep 1; key Delete; sleep 0.5; key Escape
until_ idle
[ ! -e "$F/b.txt" ] && [ -e "$TRASH/files/b.txt" ]; ok $? "Ctrl+Z in the location bar undoes nothing"
key ctrl+z
until_ test -e "$F/b.txt"; ok $? "but does in the file area"
until_ idle

# nothing goes below the Trash, and what comes out of it is a copy
T=$O/t
mkdir -p "$T/tf" "$O/out"; echo x >"$T/x.txt"
go "$T"; key ctrl+a; key Delete
until_ eval '[ -e "$TRASH/files/x.txt" ] && [ -d "$TRASH/files/tf" ]'; until_ idle
click_place trash:/// 1; until_ at "$TRASH/files"
until_ eval '[ -n "$(centre "file://$TRASH/files/tf")" ]'
drag "file://$TRASH/files/x.txt" $(centre "file://$TRASH/files/tf")
sleep 1; until_ idle
[ -e "$TRASH/files/x.txt" ] && [ -e "$TRASH/info/x.txt.trashinfo" ] && empty "$TRASH/files/tf"
ok $? "a file dropped on a folder in the Trash stays where it was"
lumen-files --new-window "$O/out" 2>>"$WORK/log"
# by its title: the clipboard's own invisible window has the class too
until_ xdotool search --onlyvisible --name '^out$' >/dev/null 2>&1
W2=$(xdotool search --onlyvisible --name '^out$' | head -1)
xdotool windowsize "$W" 620 700 windowmove "$W" 0 0 windowsize "$W2" 620 700 windowmove "$W2" 650 0
sleep 1
xdotool windowactivate --sync "$W"; sleep 0.5
g=$(items | awk -F'\t' -v u="file://$TRASH/files/x.txt" '$1 == u' | cut -f2-5)
if [ -n "$g" ]; then
    set -- $g
    xdotool mousemove --window "$W" $(($1 + $3 / 2)) $(($2 + $4 / 2)) mousedown 1; sleep 0.2
    for i in 1 2 3 4 5 6; do
        xdotool mousemove --window "$W" $(($1 + $3 / 2 + i * 4)) $(($2 + $4 / 2 + i * 4)); sleep 0.05
    done
    xdotool mousemove --window "$W2" 400 500; sleep 0.3
    xdotool mousemove --window "$W2" 402 502; sleep 0.3
    xdotool mouseup 1; sleep 1
fi
until_ test -e "$O/out/x.txt"; ok $? "a file dragged out of the Trash to another window arrives"
until_ idle
[ -e "$TRASH/files/x.txt" ] && [ -e "$TRASH/info/x.txt.trashinfo" ]
ok $? "as a copy: it stays in the Trash with its information"
xdotool windowactivate --sync "$W2"; key ctrl+w
until_ eval '! xdotool search --onlyvisible --name "^out$" >/dev/null 2>&1'
xdotool windowsize "$W" 980 640 windowmove "$W" 150 120
xdotool windowactivate --sync "$W"; sleep 0.5

# searching: what is typed in the file area is looked for in the folder and
# in every folder below it
uri() { python3 -c 'import os, sys; from gi.repository import Gio
print(Gio.File.new_for_path(os.fsencode(sys.argv[1])).get_uri())' "$1"; }
has() { items | cut -f1 | grep -q -x -F "$(uri "$1")"; }
S=$D/search
mkdir -p "$S/sub/deep" "$S/.hid" "$S/cafés" "$S/slow/zzlate"
touch "$S/Café.txt" "$S/sub/deep/CAFE notes.txt" "$S/other.txt" "$S/.hid/cafe.txt" "$S/x.txt" "$S/sub/x.txt" \
    "$S/a b c.txt"
seq 1 50 >"$S/a b c.txt"
RAW="$S/caf"$'\xe9'" raw.txt"
touch "$RAW"
[ "$(state show-hidden)" = true ] && key ctrl+h
go "$S"
key Escape; xdotool type --delay 50 cafe
until_ eval '[ "$(state search)" = "'"'cafe'"'" ]'; ok $? "typing in the file area searches"
until_ eval 'has "$S/Café.txt" && has "$S/sub/deep/CAFE notes.txt" && has "$RAW" && has "$S/cafés"'
ok $? "finding names below the folder too, whatever their case, accents or bytes"
! has "$S/.hid/cafe.txt" && ! has "$S/other.txt"; ok $? "but not hidden ones, nor what does not match"
key ctrl+h
until_ has "$S/.hid/cafe.txt"; ok $? "hidden ones too once hidden files are shown"
key ctrl+h
until_ eval '! has "$S/.hid/cafe.txt"'
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
    --method org.gtk.Actions.SetState group "<'type'>" {} >/dev/null
until_ eval '[ "$(items | grep -c "^group:")" = 2 ]'; ok $? "what is found is grouped as the folder is"
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files/window/1 \
    --method org.gtk.Actions.SetState group "<'none'>" {} >/dev/null
key Escape
until_ eval '[ "$(state search)" = "'"''"'" ] && has "$S/other.txt" && ! has "$S/sub/deep/CAFE notes.txt"'
ok $? "Escape leaves the search, back to the folder"
xdotool type --delay 50 "a b"
until_ eval 'has "$S/a b c.txt" && ! has "$S/x.txt"'; ok $? "a space typed is part of what is searched for"
key Down; key space
until_ eval '[ "$(state preview)" = "('"'$(uri "$S/a b c.txt")'"', '"'text'"')" ]'
ok $? "Down goes to what was found, and Space previews it"
key Escape; until_ previewing "" ""
key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'
key ctrl+f; xdotool type --delay 50 x.txt
until_ eval 'has "$S/x.txt" && has "$S/sub/x.txt"'; ok $? "Ctrl+F searches too; files of the same name are both found"
xy=$(centre "$(uri "$S/sub/x.txt")")
[ -n "$xy" ] && xdotool mousemove --window "$W" $xy click 1; sleep 0.3
key Delete
until_ eval '[ ! -e "$S/sub/x.txt" ] && grep -q -x -F "Path=$S/sub/x.txt" "$TRASH"/info/*.trashinfo'
[ -e "$S/x.txt" ]; ok $? "Delete on one found sends that very file to the Trash, not another of its name"
until_ idle
for i in 1 2 3 4 5 6 7 8; do ! has "$S/sub/x.txt" && break; sleep 0.1; done
! has "$S/sub/x.txt" && has "$S/x.txt"; ok $? "and it is no longer among what was found, at once"
key ctrl+z
until_ test -e "$S/sub/x.txt"; until_ idle
until_ has "$S/sub/x.txt"; ok $? "Ctrl+Z puts it back, and it is found again"
key Escape; key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'
xdotool type --delay 20 zzlate; key Return
until_ has "$S/slow/zzlate"; sleep 0.5
at "$S"; ok $? "Enter before anything is found opens nothing seconds later"
key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'
mkdir "$S/x.tbox"
xdotool type --delay 50 x.t
until_ eval 'has "$S/x.tbox" && has "$S/sub/x.txt"'
drag "$(uri "$S/sub/x.txt")" $(centre "$(uri "$S/x.tbox")")
until_ eval '[ -e "$S/x.tbox/x.txt" ] && [ ! -e "$S/sub/x.txt" ]'
[ -e "$S/x.txt" ]; ok $? "dragging one found onto a folder found moves that very file"
until_ idle
key ctrl+z; until_ test -e "$S/sub/x.txt"; until_ idle
key Escape; key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'
go "$D"
key Escape; xdotool type --delay 20 f1
until_ eval '[ "$(state search)" = "'"'f1'"'" ]'
start=$(date +%s%N)
xdotool key --clearmodifiers ctrl+n
until_ wins 1
took=$(( ($(date +%s%N) - start) / 1000000 ))
wins 1 && [ "$took" -lt 1000 ]
ok $? "while a search finds 11 000 files, Ctrl+N answers ($took ms)"
key ctrl+w; until_ wins 0
xdotool windowactivate --sync "$W1"
until_ eval 'state message | grep -q "primeros 5000 encontrados"'; ok $? "it stops at the first 5000, saying so"
key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'
# what went wrong in an operation is still said when the search, made
# again, stops at 5000 again
CP=$D/cap
mkdir -p "$CP/many"
python3 -c 'import os, sys, zipfile
for i in range(5100):
    open(os.path.join(sys.argv[1], "many", "c%04d.txt" % i), "w").close()
with zipfile.ZipFile(os.path.join(sys.argv[1], "ac-evil.zip"), "w") as z:
    z.writestr("../evil.txt", "x")' "$CP"
go "$CP"
key Escape; xdotool type --delay 50 c
until_ eval 'state message | grep -q "primeros 5000"'
key Down; act extract
until_ eval 'state message | grep -q "Se rechaza"'; until_ idle; sleep 2
state message | grep -q "Se rechaza" && [ ! -e "$D/evil.txt" ]
ok $? "an operation's error stays in sight, though the search stops at 5000 again"
key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'
key Escape; until_ eval '[ "$(state search)" = "'"''"'" ]'

# Recent: the files used lately, by their own names; Delete there takes one
# out of the list, never the file
RC=$D/recent
mkdir -p "$RC/dir"; echo r >"$RC/used.txt"; echo k >"$RC/kept.txt"
python3 - "$RC" "$XDG_DATA_HOME/recently-used.xbel" <<'PY'
import os, sys
from gi.repository import Gio
rc, out = sys.argv[1:]
mark = ('  <bookmark href="%s" added="2026-12-16T10:00:00Z" modified="2026-12-16T10:00:00Z" '
        'visited="2026-12-16T10:00:00Z"><info><metadata owner="http://freedesktop.org">'
        '<mime:mime-type type="%s"/><bookmark:applications><bookmark:application name="t" exec="&apos;t %%u&apos;" '
        'modified="2026-12-16T10:00:00Z" count="1"/></bookmark:applications></metadata></info></bookmark>\n')
items = [(os.path.join(rc, "used.txt"), "text/plain"), (os.path.join(rc, "kept.txt"), "text/plain"),
         (os.path.join(rc, "dir"), "inode/directory"), (os.path.join(rc, "missing.txt"), "text/plain")]
with open(out + ".new", "w") as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<xbel version="1.0" '
            'xmlns:bookmark="http://www.freedesktop.org/standards/desktop-bookmarks" '
            'xmlns:mime="http://www.freedesktop.org/standards/shared-mime-info">\n')
    for path, kind in items:
        f.write(mark % (Gio.File.new_for_path(path).get_uri(), kind))
    f.write('</xbel>\n')
os.replace(out + ".new", out)
PY
click_place recent:/// 1
until_ eval '[ "$(state location)" = "'"'recent:///'"'" ]'; ok $? "Recent opens from the sidebar"
until_ eval 'has "$RC/used.txt" && has "$RC/kept.txt" && has "$RC/dir"'
! has "$RC/missing.txt"; ok $? "with the files used lately that are still there, by their own URIs"
xy=$(centre "$(uri "$RC/used.txt")")
[ -n "$xy" ] && xdotool mousemove --window "$W" $xy click 1; sleep 0.3
key space
until_ previewing "$RC/used.txt" text; ok $? "one previews there"
key Escape; until_ previewing "" ""
key Delete
until_ eval '! has "$RC/used.txt"'; ok $? "Delete takes it out of the list"
until_ eval '! grep -q used.txt "$XDG_DATA_HOME/recently-used.xbel"'
[ -e "$RC/used.txt" ] && [ ! -e "$TRASH/files/used.txt" ]
ok $? "and the file stays where it was"
xy=$(centre "$(uri "$RC/kept.txt")")
[ -n "$xy" ] && xdotool mousemove --window "$W" $xy click 1; sleep 0.3
! enabled delete; ok $? "nothing there is deleted for good"
xdotool type --delay 50 dir
until_ eval 'has "$RC/dir" && ! has "$RC/kept.txt"'; ok $? "typing there searches what is listed"
key Return
until_ at "$RC/dir"; ok $? "and a folder opens where it is"
go "$D"

# a long copy: 20 000 files, one of which is there already, so that it waits
# for an answer whatever the speed of the disk
mkdir -p "$O/big/many"; echo keep >"$O/big/many/f12345.txt"
go "$D"; pick many; key ctrl+c
go "$O/big"; key ctrl+v
until_ eval '[ "$(state operations)" = 1 ]'; ok $? "a long copy shows as running"
for i in 1 2 3 4 5; do
    xdotool windowactivate --sync "$W" 2>/dev/null && xdotool key --clearmodifiers ctrl+w
    sleep 0.5
    xdotool search --onlyvisible --classname '^lumen-files$' 2>/dev/null | grep -q -x "$W" || break
done
! xdotool search --onlyvisible --classname '^lumen-files$' 2>/dev/null | grep -q -x "$W"
ok $? "the window closes while it copies"
kill -0 "$LF" 2>/dev/null; ok $? "but the program stays"
for i in $(seq 600); do dialog Conflicto && break; sleep 0.1; done
dialog Conflicto; ok $? "and still asks about the file that is there"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name Conflicto | head -1)"; key Return
for i in $(seq 1800); do [ "$(ls "$O/big/many" | wc -l)" = 20000 ] && break; sleep 0.1; done
sleep 2
kill -0 "$LF" 2>/dev/null; ok $? "once the copy is done it stays, with files it copied on the clipboard"
[ "$(clip x-special/gnome-copied-files)" = "$(printf 'copy\nfile://%s' "$D/many")" ]; ok $? "offering them still"
printf x | xclip -i -selection clipboard -l 1 &
XC=$!
for i in $(seq 100); do kill -0 "$LF" 2>/dev/null || break; sleep 0.1; done
! kill -0 "$LF" 2>/dev/null; ok $? "and ends when another program takes the clipboard"
kill "$XC" 2>/dev/null; wait "$XC" 2>/dev/null
[ "$(ls "$O/big/many" | wc -l)" = 20000 ] && [ "$(cat "$O/big/many/f12345.txt")" = keep ] &&
    ! ls -A "$O/big" "$O/big/many" | grep -q lumen-files
ok $? "with every file copied but the one skipped ($(ls "$O/big/many" 2>/dev/null | wc -l))"
rm -rf "$O/big"
lumen-files "$D" >>"$WORK/log" 2>&1 &
LF=$!
until_ xdotool search --onlyvisible --classname '^lumen-files$' >/dev/null 2>&1
W=$(xdotool search --onlyvisible --classname '^lumen-files$' | head -1)
xdotool windowactivate --sync "$W"; until_ at "$D"; sleep 0.5

# the menus: archives, new files, links, the terminal, the wallpaper, open
# with, properties
MN=$D/menus
mkdir -p "$MN/in" "$MN/out"; printf one >"$MN/in/-one.txt"; printf two >"$MN/in/@two"
go "$MN/in"; key ctrl+a; act compress
until_ dialog Comprimir; ok $? "Compress asks for the archive's name"
key ctrl+a; xdotool type --delay 20 pack; key Return
until_ test -s "$MN/in/pack.zip"; until_ idle
[ "$(python3 -c 'import sys, zipfile; print(" ".join(sorted(zipfile.ZipFile(sys.argv[1]).namelist())))' \
    "$MN/in/pack.zip" 2>/dev/null)" = "-one.txt @two" ]
ok $? "and makes it, names that look like options included"
! ls -A "$MN/in" | grep -q lumen-files; ok $? "leaving no temporary file"
pick pack; act extract
until_ eval '[ "$(cat "$MN/in/pack/-one.txt" 2>/dev/null)" = one ] && [ "$(cat "$MN/in/pack/@two" 2>/dev/null)" = two ]'
ok $? "Extract Here puts what is in it in a new folder"
until_ idle
act new-file
until_ dialog 'Archivo nuevo'; ok $? "New File asks for a name"
key ctrl+a; xdotool type --delay 20 made.txt; key Return
until_ test -f "$MN/in/made.txt"; ok $? "and makes an empty file"
until_ idle
pick made; act link
until_ test -L "$MN/in/made (2).txt"
[ "$(readlink "$MN/in/made (2).txt")" = "$MN/in/made.txt" ]; ok $? "Create Link makes a link to it"
until_ idle
pick @two; act_s open-with lumen-test-open.desktop
until_ grep -q -x "$MN/in/@two" "$WORK/opened"; ok $? "Open With opens it with the application chosen"
convert -size 8x8 xc:red "$MN/in/pic.png"
sleep 1; pick pic; act wallpaper
until_ grep -q -x "$MN/in/pic.png" "$WORK/wallpaper"; ok $? "Set as Wallpaper runs lumen-wallpaper with its path"
act open-terminal
until_ grep -q -x "$MN/in" "$WORK/terminal"; ok $? "Open Terminal Here opens one in the folder"
pick @two; key ctrl+i
until_ dialog Propiedades; ok $? "Ctrl+I shows its properties"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name Propiedades | head -1)"; key Escape
until_ eval '! dialog Propiedades'; ok $? "and Escape closes them"
xdotool windowactivate --sync "$W"; sleep 0.3
# a cut of something in the Trash, from another program, pastes as a copy
echo g >"$MN/in/gone.txt"; sleep 1; pick gone; key Delete
until_ test -e "$TRASH/files/gone.txt"; until_ idle
printf 'cut\nfile://%s' "$TRASH/files/gone.txt" | xclip -i -selection clipboard -t x-special/gnome-copied-files
sleep 0.3
go "$MN/out"; key ctrl+v
until_ test -e "$MN/out/gone.txt"; until_ idle
[ -e "$TRASH/files/gone.txt" ] && [ -e "$TRASH/info/gone.txt.trashinfo" ]
ok $? "pasting a cut from the Trash copies it: it stays there with its information"
go "$TRASH/files/tf"
enabled empty-trash; ok $? "a folder inside the Trash is still the Trash"

# the real mpv, silent and drawing nothing: a "video" that is a playlist naming
# a URL fetches nothing; and Ctrl+Q with a video playing leaves no mpv behind
if [ -x /usr/bin/mpv ]; then
    R=$D/real
    mkdir -p "$R"
    python3 -c 'import os, socket, sys, time
s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen(5)
s.settimeout(0.2)
open(sys.argv[1], "w").write(str(s.getsockname()[1]))
hits, end = 0, time.time() + 30
while time.time() < end and not os.path.exists(sys.argv[3]):
    try:
        s.accept()[0].close()
        hits += 1
    except socket.timeout:
        pass
open(sys.argv[2], "w").write(str(hits))' "$WORK/port" "$WORK/hits" "$WORK/stop" &
    until_ test -s "$WORK/port"
    printf '#EXTM3U\nhttp://127.0.0.1:%s/leak.mp4\n' "$(cat "$WORK/port")" >"$R/evil.mp4"
    touch "$WORK/real-mpv"
    key ctrl+l; xdotool type --delay 20 "$R"; key Return; until_ at "$R"
    pick evil; key space
    until_ previewing "$R/evil.mp4" open; ok $? "a video mpv cannot play is offered to be opened"
    sleep 2; touch "$WORK/stop"; until_ test -s "$WORK/hits"
    [ "$(cat "$WORK/hits")" = 0 ] && grep -q -x -- "$R/evil.mp4" "$WORK"/real/*
    ok $? "and a URL in it is not fetched ($(cat "$WORK/hits") connections)"
    key Escape; until_ previewing "" ""
    if command -v ffmpeg >/dev/null; then
        ffmpeg -loglevel error -f lavfi -i testsrc=duration=30:size=160x120:rate=10 -pix_fmt yuv420p \
            "$R/real.mp4"
        pick real; key space
        until_ previewing "$R/real.mp4" video
        mpvpid() { grep -l -x -- "$R/real.mp4" "$WORK"/real/* 2>/dev/null | head -1 | xargs -r basename; }
        until_ eval '[ -n "$(mpvpid)" ]'
        RP=$(mpvpid)
        sleep 1
        grep -q mpv "/proc/${RP:-0}/cmdline" 2>/dev/null && previewing "$R/real.mp4" video
        ok $? "a video the real mpv can play plays"
        key ctrl+q
        until_ eval '! xdotool search --classname "^lumen-files$" >/dev/null 2>&1'
        [ -n "$RP" ] && until_ eval '! grep -q mpv /proc/$RP/cmdline 2>/dev/null'
        ok $? "Ctrl+Q with it playing leaves no mpv"
        ! ls -d "${XDG_RUNTIME_DIR:-$XDG_CACHE_HOME}"/lumen-files-* "$XDG_CACHE_HOME"/lumen-files-* >/dev/null 2>&1
        ok $? "and no socket"
    else
        for t in "a video the real mpv can play plays" "Ctrl+Q leaves no mpv" "and no socket"; do
            ok 0 "$t # SKIP no ffmpeg"
        done
    fi
else
    for t in "a video mpv cannot play" "a URL in it is not fetched" "a real video plays" "Ctrl+Q" "no socket"; do
        ok 0 "$t # SKIP no mpv"
    done
fi

# windows open where, and as big as, the last one was left
quit_app() {
    gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files \
        --method org.gtk.Actions.Activate quit '[]' {} >/dev/null 2>&1
    until_ eval '! xdotool search --onlyvisible --classname "^lumen-files$" >/dev/null'
}
newest_window() { xdotool search --onlyvisible --classname '^lumen-files$' | tail -1; }
geometry() { xwininfo -id "$(newest_window)" | grep -E 'Absolute|Width|Height' | tr -dc '0-9\n' | tr '\n' ' '; }
quit_app
lumen-files --new-window "$D" 2>>"$WORK/log" &
until_ newest_window >/dev/null; sleep 1
xdotool windowsize "$(newest_window)" 720 480 windowmove "$(newest_window)" 90 70; sleep 1
left=$(geometry)
quit_app
lumen-files --new-window "$D" 2>>"$WORK/log" &
until_ newest_window >/dev/null; sleep 1
[ "$(geometry)" = "$left" ]; ok $? "a window comes back where and as big as it was ($left, $(geometry))"

# a .deb or an AppImage dropped on the Applications folder is installed there
quit_app
mkdir -p "$HOME/Applications" "$D/inst"
# an AppImage's start: an ELF runtime ending at 128 ("AI" 2), then a SquashFS superblock that says it is whole
python3 -c '
import struct, sys
h = bytearray(128); h[:6] = b"\x7fELF\x02\x01"; h[8:11] = b"AI\x02"
struct.pack_into("<Q", h, 0x28, 64); struct.pack_into("<HH", h, 0x3A, 64, 1)
fs = bytearray(96); fs[:4] = b"hsqs"; struct.pack_into("<Q", fs, 40, 96)
open(sys.argv[1], "wb").write(h + fs)' "$D/inst/Probe-1.2.3-x86_64.AppImage"
: >"$D/inst/Empty.AppImage"         # a download that did not finish
lumen-files --new-window "$D/inst" 2>>"$WORK/log" &
until_ newest_window >/dev/null; sleep 1
W=$(newest_window)
go() { gdbus call --session --dest org.lumen.Files \
    --object-path "/org/lumen/Files/window/$(numbers | tail -1)" \
    --method org.gtk.Actions.Activate location "[<'file://$1'>]" {} >/dev/null; sleep 1; }
drag_() { ON=$(numbers | tail -1) drag "$@"; }
ON=$(numbers | tail -1)
until_ eval '[ -n "$(centre "file://$D/inst/Probe-1.2.3-x86_64.AppImage")" ]'
click_place "file://$HOME/Applications" 1 2>/dev/null || true
go "$D/inst"
gdbus call --session --dest org.lumen.Files --object-path "/org/lumen/Files/window/$ON" \
    --method org.gtk.Actions.Activate bookmark '[]' {} >/dev/null 2>&1 || true
printf 'file://%s\n' "$HOME/Applications" >>"$BOOKMARKS"
until_ eval '[ -n "$(place "file://$HOME/Applications")" ]'
dialog() { xdotool search --onlyvisible --name "$1" >/dev/null 2>&1; }
until_ eval '[ -n "$(centre "file://$D/inst/Empty.AppImage")" ]'
drag "file://$D/inst/Empty.AppImage" $(place "file://$HOME/Applications" |
    awk -F'\t' '{ print $4 + int($6 / 2), $5 + int($7 / 2) }')
until_ dialog '^Instalar$'
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Instalar$' | head -1)"; key alt+i
sleep 1
[ -e "$D/inst/Empty.AppImage" ] && [ ! -e "$HOME/Applications/Empty.AppImage" ]
ok $? "an empty AppImage, a download that did not finish, can't be installed"
key Escape
until_ eval '! dialog "^Instalar$"'
drag "file://$D/inst/Probe-1.2.3-x86_64.AppImage" $(place "file://$HOME/Applications" |
    awk -F'\t' '{ print $4 + int($6 / 2), $5 + int($7 / 2) }')
until_ dialog '^Instalar$'; ok $? "an AppImage dropped on Applications asks before installing"
[ -e "$D/inst/Probe-1.2.3-x86_64.AppImage" ]; ok $? "and does nothing until then"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Instalar$' | head -1)"; key alt+i
until_ test -x "$HOME/Applications/Probe-1.2.3-x86_64.AppImage"; ok $? "installing moves it there, to run"
until_ at "$HOME/Applications"; ok $? "and shows the Applications folder"
# deleting an application there is uninstalling it
APP=$(ls /usr/share/applications/*.desktop | head -1)
ln -s "$APP" "$HOME/Applications/$(basename "$APP")"
sleep 1; xdotool windowactivate --sync "$(newest_window)"; key ctrl+a; key Delete
until_ dialog '^Desinstalar$'; ok $? "Delete on an installed application asks to uninstall it"
[ -L "$HOME/Applications/$(basename "$APP")" ]; ok $? "and does nothing until then"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Desinstalar$' | head -1)"; key Escape
until_ eval '! dialog "^Desinstalar$"'
ON=
quit_app
# its right-click menu says Uninstall, and has no Trash or Delete
cat >"$WORK/menu-probe.py" <<'PY'
import runpy, sys
sys.path.insert(0, sys.argv[1] + "/share/lumen-wm")
ns = runpy.run_path(sys.argv[1] + "/bin/lumen-files", run_name="probe")
from gi.repository import Gtk, GLib
app = ns["Files"](); app.register(None)
w = app.window(); w.open("file://" + sys.argv[2])
def popup(menu, event):
    print("MENU:", "|".join(c.get_label() or "" for c in menu.get_children()
                            if not isinstance(c, Gtk.SeparatorMenuItem)))
    Gtk.main_quit()
Gtk.Menu.popup_at_pointer = popup
def go():
    w.tab.view.select(["file://" + sys.argv[3]])
    w.context_menu(w.tab, None)
GLib.timeout_add(2000, go)
GLib.timeout_add(8000, Gtk.main_quit)
Gtk.main()
PY
MENU=$(timeout 30 python3 "$WORK/menu-probe.py" "$PREFIX" "$HOME/Applications" "$HOME/Applications/$(basename "$APP")" 2>>"$WORK/log" |
    sed -n 's/^MENU: //p')
case "|$MENU|" in *"|Desinstalar|"*) ok 0 "the menu of an installed application says Uninstall";;
    *) ok 1 "the menu of an installed application says Uninstall ($MENU)";; esac
case "|$MENU|" in *"|Mover a la papelera|"*|*"|Eliminar definitivamente…|"*|*"Eliminar"*) ok 1 "and not Trash or Delete ($MENU)";;
    *) ok 0 "and not Trash or Delete";; esac

# archives are folders (lumen_files_archive)
if command -v 7z >/dev/null; then
quit_app
A="$WORK/arc"; mkdir -p "$A/src/a"
echo inner >"$A/src/a/b.txt"; echo top >"$A/src/top.txt"
(cd "$A/src" && 7z a -bd -y ../t.zip a top.txt >/dev/null && 7z a -bd -y -pS -mhe=on ../e.7z top.txt >/dev/null)
# the URI of what is inside an archive: lumen-archive://<the archive's URI, encoded>/<inside>
inside() { python3 -c 'import sys; from urllib.parse import quote
print("lumen-archive://" + quote(sys.argv[1], safe="") + "/" + quote(sys.argv[2], safe="/"))' "$1" "$2"; }
TZ_TOP=$(inside "file://$A/t.zip" "")
# actions of the window $ON
do_() { gdbus call --session --dest org.lumen.Files --object-path "/org/lumen/Files/window/$ON" \
    --method org.gtk.Actions.Activate "$1" "${2:-[]}" {} >/dev/null; sleep 0.3; }
lumen-files --new-window "$A" 2>>"$WORK/log" &
until_ newest_window >/dev/null; sleep 1
W=$(newest_window); ON=$(numbers | tail -1)
dclick() { xdotool mousemove --window "$W" $1 $2 click --repeat 2 --delay 80 1; sleep 0.5; }
until_ eval '[ -n "$(centre "file://$A/t.zip")" ]'
dclick $(centre "file://$A/t.zip")
until_ eval '[ "$(state location)" = "'"'$TZ_TOP'"'" ]'; ok $? "a double click on an archive goes into it"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a)")" ]'; ok $? "and shows what is in it"
dclick $(centre "$(inside "file://$A/t.zip" a)")
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a/b.txt)")" ]'; ok $? "its folders open as any folder"
do_ up; do_ up
until_ at "$A"; ok $? "and Up leaves the archive for its folder"
quit_app
lumen-files --new-window "$A/t.zip" 2>>"$WORK/log" &
until_ newest_window >/dev/null; sleep 1
W=$(newest_window); ON=$(numbers | tail -1)
until_ eval '[ "$(state location)" = "'"'$TZ_TOP'"'" ]'; ok $? "lumen-files FILE.zip opens inside the archive"
# the archive changed on disk: the tab follows
(cd "$A/src" && echo more >more.txt && 7z a -bd -y ../t.zip more.txt >/dev/null)
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" more.txt)")" ]'; ok $? "an archive changed on disk is read again"
# a password, a wrong one, then the right one
do_ location "[<'$(inside "file://$A/e.7z" "")'>]"
until_ dialog '^Contraseña$'; ok $? "an archive with hidden names asks for its password"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Contraseña$' | head -1)"
xdotool type --delay 40 no; key Return
until_ dialog '^Contraseña incorrecta$'; ok $? "a wrong one asks again, saying so"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Contraseña incorrecta$' | head -1)"
xdotool type --delay 40 S; key Return
until_ eval '[ -n "$(centre "$(inside "file://$A/e.7z" top.txt)")" ]'; ok $? "and the right one shows what is in it"
# taking out: copy and paste, the clipboard for other programs, Extract Here and to a folder, a drag
mkdir -p "$A/dst" "$A/to"
do_ location "[<'$TZ_TOP'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" top.txt)")" ]'
xdotool mousemove --window "$W" $(centre "$(inside "file://$A/t.zip" top.txt)") click 1; sleep 0.5
! enabled cut; ok $? "Cut is not offered inside an archive"
key ctrl+c
until_ eval 'clip text/uri-list | grep -q "^file://$XDG_CACHE_HOME/lumen-files/archives/.*/top.txt"'
ok $? "other programs get a real file from the clipboard"
do_ location "[<'file://$A/dst'>]"; until_ at "$A/dst"
key ctrl+v
until_ eval '[ "$(cat "$A/dst/top.txt" 2>/dev/null)" = top ]'; ok $? "pasting a file copied from an archive takes it out"
do_ location "[<'$TZ_TOP'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a)")" ]'
xdotool mousemove --window "$W" $(centre "$(inside "file://$A/t.zip" a)") click 1; sleep 0.5
do_ extract
until_ eval '[ "$(cat "$A/a/b.txt" 2>/dev/null)" = inner ]'; ok $? "Extract Here on a folder inside takes it out beside the archive"
do_ extract-to "[<'file://$A/to'>]"
until_ eval '[ "$(cat "$A/to/a/b.txt" 2>/dev/null)" = inner ]'; ok $? "and Extract to puts it in the folder chosen"
rm -rf "$A/a"
drag "$(inside "file://$A/t.zip" a)" $(side "file://$HOME")
until_ eval '[ "$(cat "$HOME/a/b.txt" 2>/dev/null)" = inner ]'; ok $? "a folder dragged out of an archive is taken out with what is in it"
[ -n "$(7z l -ba "$A/t.zip" a/b.txt)" ]; ok $? "and stays in the archive"
rm -rf "$HOME/a"
# changing an archive: paste into it, Delete, F2, New Folder, a drop on its icon; a .gz can only be read
echo added >"$A/dst/added.txt"; echo onicon >"$A/dst/onicon.txt"; echo cut >"$A/dst/cut.txt"
printf one | gzip >"$A/one.txt.gz"
in_zip() { [ -n "$(7z l -ba "$A/t.zip" "$1" 2>/dev/null)" ]; }
do_ location "[<'file://$A/dst'>]"; until_ at "$A/dst"
until_ eval '[ -n "$(centre "file://$A/dst/added.txt")" ]'
xdotool mousemove --window "$W" $(centre "file://$A/dst/added.txt") click 1; sleep 0.3; key ctrl+c
do_ location "[<'$(inside "file://$A/t.zip" a)'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a/b.txt)")" ]'
key ctrl+v
until_ in_zip a/added.txt; ok $? "pasting into an archive's folder adds there"
[ -e "$A/dst/added.txt" ]; ok $? "and a copy leaves the file where it was"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a/added.txt)")" ]'; ok $? "and the tab shows it"
xdotool mousemove --window "$W" $(centre "$(inside "file://$A/t.zip" a/added.txt)") click 1; sleep 0.3
key F2; sleep 0.5; key ctrl+a; xdotool type --delay 40 renamed.txt; key Return
until_ in_zip a/renamed.txt; ok $? "F2 renames inside an archive"
! in_zip a/added.txt; ok $? "and the old name is gone"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a/renamed.txt)")" ]'
xdotool mousemove --window "$W" $(centre "$(inside "file://$A/t.zip" a/renamed.txt)") click 1; sleep 0.3
key Delete
until_ dialog '^Eliminar$'; ok $? "Delete inside an archive asks first"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Eliminar$' | head -1)"; key Return
until_ eval '! in_zip a/renamed.txt'; ok $? "and then deletes it from the archive"
do_ new-folder; sleep 0.5; key ctrl+a; xdotool type --delay 40 hecha; key Return
until_ in_zip a/hecha; ok $? "New Folder makes one inside an archive"
# a file cut outside and pasted inside moves in
do_ location "[<'file://$A/dst'>]"; until_ at "$A/dst"
until_ eval '[ -n "$(centre "file://$A/dst/cut.txt")" ]'
xdotool mousemove --window "$W" $(centre "file://$A/dst/cut.txt") click 1; sleep 0.3; key ctrl+x
do_ location "[<'$TZ_TOP'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a)")" ]'
key ctrl+v
until_ in_zip cut.txt; ok $? "a file cut outside and pasted into an archive goes in"
until_ eval '[ ! -e "$A/dst/cut.txt" ]'; ok $? "and leaves where it was"
# dropped on an archive's icon: added to its top
do_ location "[<'file://$A'>]"; until_ at "$A"
cp "$A/dst/onicon.txt" "$A/onicon.txt"
until_ eval '[ -n "$(centre "file://$A/onicon.txt")" ] && [ -n "$(centre "file://$A/t.zip")" ]'
drag "file://$A/onicon.txt" $(centre "file://$A/t.zip")
until_ in_zip onicon.txt; ok $? "a file dropped on an archive's icon is added to it"
[ -e "$A/onicon.txt" ]; ok $? "and stays where it was"
# what can only be read
SUM=$(md5sum <"$A/one.txt.gz")
do_ location "[<'$(inside "file://$A/one.txt.gz" "")'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/one.txt.gz" one.txt)")" ]'
! enabled paste && ! enabled new-folder; ok $? "an archive that can only be read offers no changes"
do_ location "[<'file://$A'>]"; until_ at "$A"
until_ eval '[ -n "$(centre "file://$A/onicon.txt")" ] && [ -n "$(centre "file://$A/one.txt.gz")" ]'
drag "file://$A/onicon.txt" $(centre "file://$A/one.txt.gz")
sleep 1
[ "$(md5sum <"$A/one.txt.gz")" = "$SUM" ]; ok $? "and a drop on it changes nothing"
# a drag between folders of one archive moves there
do_ location "[<'$TZ_TOP'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" more.txt)")" ] && [ -n "$(centre "$(inside "file://$A/t.zip" a)")" ]'
drag "$(inside "file://$A/t.zip" more.txt)" $(centre "$(inside "file://$A/t.zip" a)")
until_ eval 'in_zip a/more.txt && ! in_zip more.txt'; ok $? "a drag between folders of one archive moves there"
[ -z "$(ls "$XDG_CACHE_HOME/lumen-files/archives/"*/more.txt 2>/dev/null)" ]; ok $? "without taking it out"
# an archive cut and pasted into itself is refused, and stays
(cd "$A/src" && 7z a -bd -y ../self.zip top.txt >/dev/null)
do_ location "[<'file://$A'>]"; until_ at "$A"
until_ eval '[ -n "$(centre "file://$A/self.zip")" ]'
xdotool mousemove --window "$W" $(centre "file://$A/self.zip") click 1; sleep 0.3; key ctrl+x
do_ location "[<'$(inside "file://$A/self.zip" "")'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/self.zip" top.txt)")" ]'
key ctrl+v; sleep 1
until_ eval '[ -n "$(state message | tr -d "\047")" ]'; ok $? "an archive pasted into itself is refused, saying so"
[ -n "$(7z l -ba "$A/self.zip" top.txt 2>/dev/null)" ]; ok $? "and is still there, whole"
# opening what is in an archive, and the changes made to it put back
grep -q -x 'text/plain=lumen-test-open.desktop' "$MIMEAPPS" ||
    printf '[Default Applications]\ntext/plain=lumen-test-open.desktop\n' >>"$MIMEAPPS"
mkdir -p "$A/src2/a" && echo first >"$A/src2/a/n.txt" && (cd "$A/src2" && 7z a -bd -y ../inner.zip a/n.txt >/dev/null)
(cd "$A/src2" && 7z a -bd -y ../t.zip a/n.txt >/dev/null && cp ../inner.zip . && 7z a -bd -y ../t.zip inner.zip >/dev/null)
member() { 7z x -so "$A/t.zip" "$1" 2>/dev/null; }
rm -f "$WORK/opened"
do_ location "[<'$(inside "file://$A/t.zip" a)'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" a/n.txt)")" ]'
dclick $(centre "$(inside "file://$A/t.zip" a/n.txt)")
until_ eval 'grep -q "^$XDG_CACHE_HOME/lumen-files/archives/.*/a/n.txt$" "$WORK/opened"'
ok $? "a file in an archive opens with its application, as a file taken out"
COPY=$(cat "$WORK/opened" 2>/dev/null)
sleep 0.5; echo second >"$COPY"
until_ eval '[ -n "$(state archive-changed | tr -d "\047")" ]'; ok $? "changing it offers to put it back"
do_ update-archive
until_ eval '[ "$(member a/n.txt)" = second ]'; ok $? "and Update puts it in the archive"
until_ eval '[ -z "$(state archive-changed | tr -d "\047")" ]'; ok $? "and the offer goes"
# Open With hands a file taken out
rm -f "$WORK/opened"
xdotool mousemove --window "$W" $(centre "$(inside "file://$A/t.zip" a/n.txt)") click 1; sleep 0.3
do_ open-with "[<'lumen-test-open.desktop'>]"
until_ eval 'grep -q "^$XDG_CACHE_HOME/lumen-files/archives/.*/a/n.txt$" "$WORK/opened"'
ok $? "Open With on a file in an archive hands it a file taken out"
# a change that can't be put back is said, and still offered
(cd "$A/src2" && 7z a -bd -y ../u.zip a/n.txt >/dev/null)
rm -f "$WORK/opened"
do_ location "[<'$(inside "file://$A/u.zip" a)'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/u.zip" a/n.txt)")" ]'
dclick $(centre "$(inside "file://$A/u.zip" a/n.txt)")
until_ eval '[ -s "$WORK/opened" ]'
UCOPY=$(cat "$WORK/opened")
do_ location "[<'file://$A'>]"; until_ at "$A"
sleep 0.5; echo changed >"$UCOPY"
until_ eval '[ -n "$(state archive-changed | tr -d "\047")" ]'
mv "$A/u.zip" "$A/u.moved"
do_ update-archive; sleep 1
until_ eval '[ -n "$(state message | tr -d "\047")" ]'; ok $? "Update that fails says why"
[ -n "$(state archive-changed | tr -d "\047")" ]; ok $? "and keeps offering it"
do_ ignore-change
until_ eval '[ -z "$(state archive-changed | tr -d "\047")" ]'
# a member that is an archive is gone into
do_ location "[<'$TZ_TOP'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/t.zip" inner.zip)")" ]'
dclick $(centre "$(inside "file://$A/t.zip" inner.zip)")
until_ eval '[ "$(state location)" = "'"'$(inside "$(inside "file://$A/t.zip" inner.zip)" "")'"'" ]'
ok $? "an archive in an archive is gone into, not opened"
# quitting with a change not put back asks first
sleep 0.5; echo third >"$COPY"
until_ eval '[ -n "$(state archive-changed | tr -d "\047")" ]'
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files \
    --method org.gtk.Actions.Activate quit '[]' {} >/dev/null 2>&1
until_ dialog '^Cambios sin guardar$'; ok $? "quitting with a change not put back asks"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Cambios sin guardar$' | head -1)"; key Return
until_ eval '[ "$(member a/n.txt)" = third ]'; ok $? "and Update puts it back before it ends"
quit_app
# quitting, when Update fails: it says so, and does not end
mv "$A/u.moved" "$A/u.zip"
rm -f "$WORK/opened"
lumen-files --new-window "$A/u.zip" 2>>"$WORK/log" &
until_ newest_window >/dev/null; sleep 1
W=$(newest_window); ON=$(numbers | tail -1)
do_ location "[<'$(inside "file://$A/u.zip" a)'>]"
until_ eval '[ -n "$(centre "$(inside "file://$A/u.zip" a/n.txt)")" ]'
dclick $(centre "$(inside "file://$A/u.zip" a/n.txt)")
until_ eval '[ -s "$WORK/opened" ]'
UCOPY=$(cat "$WORK/opened"); sleep 0.5; echo again >"$UCOPY"
until_ eval '[ -n "$(state archive-changed | tr -d "\047")" ]'
mv "$A/u.zip" "$A/u.moved"
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files \
    --method org.gtk.Actions.Activate quit '[]' {} >/dev/null 2>&1
until_ dialog '^Cambios sin guardar$'
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Cambios sin guardar$' | head -1)"; key Return
until_ dialog '^No se actualizó$'; ok $? "quitting when Update fails says so"
xdotool search --onlyvisible --classname '^lumen-files$' >/dev/null; ok $? "and does not end"
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^No se actualizó$' | head -1)"; key Return
gdbus call --session --dest org.lumen.Files --object-path /org/lumen/Files \
    --method org.gtk.Actions.Activate quit '[]' {} >/dev/null 2>&1
until_ dialog '^Cambios sin guardar$'
xdotool windowactivate --sync "$(xdotool search --onlyvisible --name '^Cambios sin guardar$' | head -1)"; key alt+d
until_ eval '! xdotool search --onlyvisible --classname "^lumen-files$" >/dev/null'; ok $? "Discard then ends it"
ON=
fi

# but for GVfs' volume monitors, which this bus doesn't start
! grep -v 'failed for remote volume monitor' "$WORK/log" | grep -E 'Traceback|Error|Warning|CRITICAL'; ok $? "with nothing to complain about"

echo "1..$n"
[ "$fails" = 0 ]
