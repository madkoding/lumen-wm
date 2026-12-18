#!/bin/bash
# lumen-thumbd on a session bus of its own: what it supports, a picture's thumbnail (made, stamped for its file and
# found by lumen-files' reader), a file nobody can thumbnail (an Error, not a hang) and a second service refused.
#
#   tests/thumbd/run.sh PREFIX
set -u
PREFIX=${1:-/usr/local}
if [ -z "${THUMBD_BUS:-}" ]; then THUMBD_BUS=1 exec dbus-run-session -- "$0" "$@"; fi
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CACHE_HOME=$WORK/cache PATH=$PREFIX/bin:$PATH PYTHONPATH=$PREFIX/share/lumen-wm
mkdir -p "$HOME"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
convert -size 600x400 xc:'#336699' "$WORK/pic.png"
echo hola >"$WORK/a.xyz"
lumen-thumbd 2>"$WORK/err" &
sleep 1
python3 -I - "$WORK" "$PREFIX" <<'P'
import os, sys, time
sys.path.insert(0, sys.argv[2] + "/share/lumen-wm")
import gi
from gi.repository import Gio, GLib
work = sys.argv[1]
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
N = "org.freedesktop.thumbnails.Thumbnailer1"
P = "/org/freedesktop/thumbnails/Thumbnailer1"
seen = []
bus.signal_subscribe(N, N, None, P, None, 0, lambda c, s, p, i, n, v: seen.append((n, v.unpack())))
def call(m, args, t):
    return bus.call_sync(N, P, N, m, args, GLib.VariantType(t), 0, 5000, None).unpack()
res = []
schemes, mimes = call("GetSupported", None, "(asas)")
res.append(("supports file: and image/png, as a pair", ("file", "image/png") in zip(schemes, mimes)))
res.append(("a scheme for each type", len(schemes) == len(mimes) > 1))
u1 = Gio.File.new_for_path(work + "/pic.png").get_uri()
u2 = Gio.File.new_for_path(work + "/a.xyz").get_uri()
h = call("Queue", GLib.Variant("(asasssu)", ([u1, u2], ["image/png", "application/x-xyz"], "large", "default", 0)), "(u)")[0]
for _ in range(100):
    if any(n == "Finished" for n, _v in seen):
        break
    GLib.MainContext.default().iteration(False); time.sleep(0.05)
names = [n for n, _v in seen]
res.append(("Started, Ready, Error and Finished come, in order", names == ["Started", "Ready", "Error", "Finished"]))
import lumen_files_thumbs as t
png = t._text(t.cache_dir() + "/" + __import__("hashlib").md5(u1.encode()).hexdigest() + ".png")
res.append(("the thumbnail is in the cache, stamped with its URI", bool(png) and png.get("Thumb::URI") == u1))
res.append(("and with the file's time", bool(png) and png.get("Thumb::MTime") == str(int(os.stat(work + "/pic.png").st_mtime))))
for i, (text, good) in enumerate(res):
    print("%s %s" % ("ok" if good else "not ok", text))
sys.exit(0 if all(g for _t, g in res) else 1)
P
rc=$?; ok $rc "the service answers and makes thumbnails"
lumen-thumbd 2>"$WORK/err2"; [ $? = 1 ]; ok $? "a second service is refused"
! grep -E -A12 "Traceback" "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
