#!/bin/bash
# Take the pictures of the README: a desktop of a made-up user on Xvfb, with a
# wallpaper drawn here, sample music and weather, and the settings of lumen-setup.
# Nothing in them comes from the machine they are shot on.
#
#   tools/readme-shots.sh [PREFIX [OUTDIR]]
#
# PREFIX is where Lumen is installed (default /usr/local); OUTDIR defaults to
# docs/screenshots. ONLY="hero start" shoots just those. Needs Xvfb, picom,
# hsetroot, xdotool, wmctrl, ImageMagick, dbus-run-session, notify-send,
# xfce4-terminal, mousepad and python3-gi.
set -u
if [ -z "${SHOTS_BUS:-}" ]; then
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
    SHOTS_BUS=1 NO_AT_BRIDGE=1 dbus-run-session --config-file "$conf" -- "$0" "$@"
    r=$?
    rm -f "$conf"
    exit $r
fi
PREFIX=${1:-/usr/local}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${2:-$ROOT/docs/screenshots}
ONLY=${ONLY:-hero start previews snap notify menus maximized settings files dust curtain}
WORK=$(mktemp -d)
# the home of the made-up user; its short path is what the file manager shows
DEMO=${SHOTS_HOME:-/tmp/lumen}
[ -e "$DEMO" ] && { echo "$DEMO exists; set SHOTS_HOME to another path"; exit 2; }
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf -- "${WORK:?}" "${DEMO:?}"' EXIT
export DISPLAY=${DISP:-:92} PATH=$PREFIX/bin:$PATH LC_ALL=C.UTF-8 LANGUAGE=en
export HOME=$DEMO GTK_THEME=Adwaita:dark
export XDG_CONFIG_HOME=$HOME/.config XDG_DATA_HOME=$HOME/.local/share \
       XDG_STATE_HOME=$HOME/.local/state XDG_CACHE_HOME=$HOME/.cache \
       XDG_RUNTIME_DIR=$WORK/run XDG_DATA_DIRS=$PREFIX/share:/usr/local/share:/usr/share \
       XDG_CONFIG_DIRS=$PREFIX/etc/xdg
W=1920 H=1080
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" "$OUT"
chmod 700 "$XDG_RUNTIME_DIR"
[ -e "/tmp/.X11-unix/X${DISPLAY#:}" ] && { echo "display $DISPLAY is in use; set DISP"; exit 2; }

want() { [[ " $ONLY " == *" $1 "* ]]; }
wait_for() { local i; for i in $(seq 60); do "$@" && return 0; sleep 0.1; done; return 1; }
shot() {   # NAME [CROP]: a JPEG of the screen, or of CROP (WxH+X+Y)
    import -window root "$WORK/full.png"
    convert "$WORK/full.png" ${2:+-crop "$2" +repage} -strip -quality 90 "$OUT/$1.jpg"
    echo "  $OUT/$1.jpg"
}

# ---- what is on the desk ----------------------------------------------------

convert -size 480x270 xc: -sparse-color Shepards \
    '0,0 #14102e 480,0 #1d3a73 0,270 #2d1a55 480,270 #0f2038 300,90 #7b4fd6 90,210 #2b7a99 420,200 #5a2d8a' \
    -resize ${W}x$H -blur 0x30 -attenuate 0.05 +noise Gaussian "$WORK/wall.png"

mkdir -p "$HOME"/{Documents,Pictures,Music,Videos,Downloads,Projects/lumen}
for f in notes.md budget.ods recipes.txt; do : >"$HOME/Documents/$f"; done
cp "$WORK/wall.png" "$HOME/wallpaper.png"
printf 'Lumen\n' >"$HOME/README.md"
cat >"$HOME/Projects/lumen/rc.xml" <<'EOC'
<?xml version="1.0" encoding="UTF-8"?>
<openbox_config>
  <theme>
    <name>Lumen-Mocha</name>
    <font place="ActiveWindow">
      <name>Sansation</name>
      <size>11</size>
    </font>
  </theme>

  <shelf>
    <enabled>yes</enabled>
    <opacity>65</opacity>
    <launcher>lumen-start</launcher>
    <pins>
      <pin>
        <name>Terminal</name>
        <command>xfce4-terminal</command>
      </pin>
    </pins>
    <weather>
      <command>~/.config/lumen/weather</command>
    </weather>
  </shelf>
</openbox_config>
EOC
cat >"$WORK/media" <<'X'
#!/bin/sh
printf 'Playing\nMidnight City\nM83\n\n'
X
cat >"$WORK/weather" <<'X'
#!/bin/sh
printf '18°\nPartly cloudy\nFri|21°|cloud-sun\nSat|19°|sun\nSun|16°|cloud\n'
X
cat >"$WORK/wifi" <<'X'
#!/bin/sh
printf '*:82:WPA2:Home network\n :64:WPA2:Cafe\n :41::Guest\n :23:WPA2:Neighbour\n'
X
cat >"$WORK/level" <<'X'
#!/bin/sh
echo 65%
X
cat >"$WORK/bashrc" <<'X'
PS1='\[\e[1;35m\]lumen\[\e[0m\]:\[\e[1;34m\]~\[\e[0m\]$ '
printf '\e[1;35m  _                                  \e[0m\n'
printf '\e[1;35m | |   _   _ _ __ ___   ___ _ __      \e[0m\n'
printf '\e[1;35m | |  | | | |  _ ` _ \\ / _ \\  _ \\     \e[0m\n'
printf '\e[1;35m | |__| |_| | | | | | |  __/ | | |    \e[0m\n'
printf '\e[1;35m |_____\\__,_|_| |_| |_|\\___|_| |_|    \e[0m\n\n'
printf '$ lumen-setup\nLumen was set up:\n  ~/.config/lumen/rc.xml\n  ~/.config/lumen/autostart\n  ~/.config/picom/picom.conf\n\n'
X
chmod +x "$WORK"/{media,weather,wifi,level}

# ---- the session ------------------------------------------------------------

Xvfb "$DISPLAY" -screen 0 ${W}x${H}x24 -nolisten tcp >/dev/null 2>&1 &
wait_for xprop -root >/dev/null 2>&1
hsetroot -fill "$WORK/wall.png" >/dev/null
lumen-setup >"$WORK/setup.log" 2>&1 || { cat "$WORK/setup.log"; exit 1; }
python3 - "$XDG_CONFIG_HOME/lumen/rc.xml" "$WORK" <<'PY'
import sys
path, work = sys.argv[1:3]
s = open(path).read()
s = s.replace("</shelf>",
    "<media><command>%(w)s/media</command><previous>true</previous><toggle>true</toggle><next>true</next></media>"
    "<weather><command>%(w)s/weather</command></weather>"
    "<network><list>%(w)s/wifi</list><connect>true</connect><secured>true</secured><password>true</password></network>"
    "<volume><level>%(w)s/level</level><up>true</up><down>true</down><toggle>true</toggle></volume>"
    "<lan>no</lan><tray>no</tray>"
    "<power><item><name>Log out</name><command>true</command></item>"
    "<item><name>Restart</name><command>true</command></item>"
    "<item><name>Shut down</name><command>true</command></item></power></shelf>" % {"w": work}, 1)
open(path, "w").write(s)
PY
lumen-wm --sm-disable --startup "$PREFIX/libexec/openbox-autostart" >"$WORK/wm.log" 2>&1 &
wait_for xdotool search --class lumen-notify >/dev/null 2>&1
sleep 3
# the session paints its own grey first
hsetroot -fill "$WORK/wall.png" >/dev/null; sleep 1

win() { xdotool search --onlyvisible --name "$1" 2>/dev/null | head -1; }
place() {   # NAME-PATTERN X Y W H
    local id; id=$(wait_for win "$1" && win "$1")
    wmctrl -i -r "$id" -b remove,maximized_vert,maximized_horz
    wmctrl -i -r "$id" -e "0,$2,$3,$4,$5"
}
open_apps() {
    setsid -f xfce4-terminal --disable-server --hide-menubar --hide-scrollbar --title Terminal \
        --geometry=84x22 -x bash --rcfile "$WORK/bashrc" -i >/dev/null 2>&1
    setsid -f lumen-files --new-window "$HOME" >/dev/null 2>&1
    setsid -f mousepad "$HOME/Projects/lumen/rc.xml" >/dev/null 2>&1
    wait_for win Terminal; wait_for win '^Home$'; wait_for win rc.xml; sleep 1
    place Terminal 90 90 900 540
    place '^Home$' 1040 130 800 520
    place rc.xml 430 330 800 480
    sleep 0.5
}
focus() { wmctrl -i -a "$(win "$1")"; sleep 0.5; }
# the shelf's window: x y w h, from which the tiles and glyphs are placed
shelf() { xwininfo -root -children | awk '{ for (i = 1; i <= NF; i++) if ($i ~ /^[0-9]+x74\+/) { split($i, a, /[x+]/); print a[3], a[4], a[1], a[2]; exit } }'; }
tile() {   # N: the centre of the Nth tile of the dock (0 is the start button)
    read -r sx sy sw sh <<<"$(shelf)"
    local x=$((sx + 24 + 8 + 20))
    [ "$1" -gt 0 ] && x=$((x + 20 + 17 + 20 + ($1 - 1) * 48))
    echo "$x $((sy + 30))"
}
glyph() {  # N: the Nth glyph counted from the right end of the status island
    read -r sx sy sw sh <<<"$(shelf)"
    echo "$((sx + sw - 24 - 8 - 17 - $1 * 34)) $((sy + 30))"
}

open_apps
focus rc.xml
[ -n "${HOLD:-}" ] && sleep "$HOLD"
mkdir -p "$OUT"

want hero && { echo hero; xdotool mousemove 960 20; sleep 1; shot hero; }

want start && {
    echo start
    xdotool key Super_L; sleep 1.5
    shot start-menu
    xdotool key Escape; sleep 0.5
}

want previews && {
    echo previews
    setsid -f xfce4-terminal --disable-server --hide-menubar --hide-scrollbar --title "Build log" \
        --geometry=70x16 -x bash --rcfile "$WORK/bashrc" -i >/dev/null 2>&1
    wait_for win "Build log"; sleep 1
    place "Build log" 180 520 760 380
    sleep 0.5
    xdotool windowminimize "$(win 'Build log')"; sleep 1
    focus rc.xml
    read -r x y <<<"$(tile 1)"
    xdotool mousemove $((x - 6)) "$y"; sleep 0.4; xdotool mousemove "$x" "$y"; sleep 3.5
    cx=$((x - 450)); [ $cx -lt 0 ] && cx=0
    shot previews "900x460+$cx+$((H - 460))"
    xdotool mousemove 960 20; sleep 0.5
    xdotool search --name "Build log" windowclose 2>/dev/null
}

want snap && {
    echo snap
    # the title bar of the editor, placed at 430,330
    xdotool mousemove 800 341; sleep 0.3
    xdotool mousedown 1
    for y in 300 220 140 80 40 12 2; do xdotool mousemove 900 "$y"; sleep 0.2; done
    xdotool mousemove 905 50; sleep 1.5
    shot snap
    xdotool mouseup 1; sleep 0.8
    place rc.xml 430 330 800 480
    sleep 0.5
}

want menus && {
    echo menus
    parts=()
    n=0
    for g in 2 1 0; do
        read -r x y <<<"$(glyph $g)"
        xdotool mousemove "$x" "$y" click 1; sleep 1
        import -window root "$WORK/menu$n.png"
        convert "$WORK/menu$n.png" -crop 360x260+$((x - 90))+$((y - 210)) +repage "$WORK/menu$n.png"
        parts+=("$WORK/menu$n.png"); n=$((n + 1))
        xdotool key Escape; sleep 0.4
    done
    convert "${parts[@]}" +append -strip -quality 90 "$OUT/menus.jpg"
    echo "  $OUT/menus.jpg"
}

want maximized && {
    echo maximized
    focus rc.xml
    wmctrl -i -r "$(win rc.xml)" -b add,maximized_vert,maximized_horz; sleep 1.2
    shot maximized
    wmctrl -i -r "$(win rc.xml)" -b remove,maximized_vert,maximized_horz; sleep 0.5
    place rc.xml 430 330 800 480
}

want settings && {
    echo settings
    # three monitors, which Xvfb has not: what the page asks of xrandr and xdpyinfo
    mkdir -p "$WORK/stub" "$XDG_DATA_HOME/lumen-wm/wallpapers"
    cat >"$WORK/stub/xrandr" <<'X'
#!/bin/sh
case "$*" in
*--listmonitors*) printf 'Monitors: 3\n 0: +*DP-1 2560/597x1440/336+1920+0  DP-1\n 1: +HDMI-1 1920/509x1080/286+0+180  HDMI-1\n 2: +HDMI-2 1920/509x1080/286+4480+180  HDMI-2\n';;
*--query*) printf 'HDMI-1 connected 1920x1080+0+180 (normal) 1mm x 1mm\n   1920x1080  60.00*+\nDP-1 connected primary 2560x1440+1920+0 (normal) 1mm x 1mm\n   2560x1440  144.00*+  59.95\nHDMI-2 connected 1920x1080+4480+180 (normal) 1mm x 1mm\n   1920x1080  60.00*+\n';;
esac
X
    cat >"$WORK/stub/xdpyinfo" <<'X'
#!/bin/sh
printf 'XINERAMA version 1.1\n  head #0: 2560x1440 @ 1920,0\n  head #1: 1920x1080 @ 0,180\n  head #2: 1920x1080 @ 4480,180\n'
X
    chmod +x "$WORK/stub"/*
    i=0
    for c in '#2b1d5a-#7b4fd6' '#0f3a4a-#3aa6a0' '#4a1d3a-#d6704f'; do
        convert -size 640x360 radial-gradient:"${c#*-}-${c%-*}" "$XDG_DATA_HOME/lumen-wm/wallpapers/wall$i.png"
        i=$((i + 1))
    done
    for page in appearance displays taskbar shortcuts; do
        PATH=$WORK/stub:$PATH setsid -f lumen-settings $page >/dev/null 2>&1
        wait_for win "Lumen Settings"; sleep 2.5
        place "Lumen Settings" 360 110 1200 800; sleep 0.8
        shot "settings-$page"
        wmctrl -i -c "$(win 'Lumen Settings')"; sleep 1
    done
}

want notify && {
    echo notify
    local_i=0
    for c in '#7b4fd6' '#3aa6a0' '#d6704f'; do
        convert -size 96x96 xc:none -fill "$c" -draw 'circle 48,48 48,2' "$WORK/icon$local_i.png"; local_i=$((local_i + 1))
    done
    notify-send -a Messages --hint=string:image-path:"$WORK/icon0.png" "Maria" "Are we still on for lunch tomorrow?"; sleep 0.4
    notify-send -a Backup --hint=string:image-path:"$WORK/icon1.png" "Backup finished" "12.4 GB copied to the external drive"; sleep 0.4
    notify-send -a Weather --hint=string:image-path:"$WORK/icon2.png" "Rain at 6 pm" "Take an umbrella with you"; sleep 1.8
    shot notifications "900x460+$((W - 1110))+$((H - 460))"
}

# the scene's windows out of the way, and back
scene_away() { scene=$(for n in Terminal '^Home$' rc.xml; do win "$n"; done)
               for id in $scene; do xdotool windowminimize "$id"; done; sleep 1; }
scene_back() { for id in $scene; do wmctrl -i -a "$id"; done; sleep 1; focus rc.xml; }
# a file manager window of its own, placed at X Y W H; prints its id
own_files() {
    setsid -f lumen-files --new-window "$HOME" >/dev/null 2>&1
    wait_for win '^Home$' >/dev/null; sleep 2
    local id; id=$(win '^Home$')
    wmctrl -i -r "$id" -e "0,$1,$2,$3,$4"; wmctrl -i -a "$id"
    xdotool mousemove 960 1070; sleep 1.5
    echo "$id"
}

want files && {
    echo files
    scene_away
    id=$(own_files 360 140 1200 700)
    shot files "1300x800+310+90"
    wmctrl -i -c "$id"; sleep 2.5
    scene_back
}

# the file manager, closed: the picture is taken as it blows away
want dust && {
    echo dust
    scene_away
    id=$(own_files 460 170 1000 560)
    wmctrl -i -c "$id"; sleep "${DUST_AT:-0.6}"
    shot dust "1500x800+300+40"
    sleep 2
    scene_back
}

# the editor dragged by its title bar, with the curtain turned on
want curtain && {
    echo curtain
    conf=$XDG_CONFIG_HOME/picom/picom.conf
    # the compositor reads its configuration again when it changes
    sed -i 's/^wobbly-windows = false;/wobbly-windows = true;/' "$conf"; sleep 2
    focus rc.xml
    xdotool mousemove 800 341; sleep 0.3
    xdotool mousedown 1
    for x in 760 700 620 540 460 400; do xdotool mousemove "$x" 361; sleep 0.04; done
    sleep "${CURTAIN_AT:-0.08}"
    shot curtain "1300x760+0+180"
    xdotool mouseup 1; sleep 1.5
    sed -i 's/^wobbly-windows = true;/wobbly-windows = false;/' "$conf"
}

echo done
