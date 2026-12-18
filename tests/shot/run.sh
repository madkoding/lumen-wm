#!/bin/bash
# lumen-shot on Xvfb: all the screen, a window, a dragged region (and Esc), the clipboard, the bar after a drag
# and a recording (needs ffmpeg) that a second run stops.
#
#   tests/shot/run.sh PREFIX
set -u
PREFIX=${1:-/usr/local}
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config XDG_RUNTIME_DIR=$WORK/run DISPLAY=${DISP:-:95} NO_AT_BRIDGE=1 PATH=$PREFIX/bin:$PATH
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME/lumen"
echo '{"mic": false, "desktop": false}' >"$XDG_CONFIG_HOME/lumen/shot.json"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 60); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 800x600x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
xterm -bg '#336699' -fg white -geometry 40x10+0+0 -e sleep 120 &
sleep 1.5
size() { identify -format '%wx%h' "$1" 2>/dev/null; }

lumen-shot --full --output "$WORK/full.png" >/dev/null 2>"$WORK/err"
[ "$(size "$WORK/full.png")" = 800x600 ]; ok $? "--full takes all the screen"
[ "$(convert "$WORK/full.png" -crop 1x1+200+100 -format '%[hex:p{0,0}]' info: 2>/dev/null)" = 336699 ]; ok $? "with what is on it"
lumen-shot --full >"$WORK/where" 2>>"$WORK/err"
[ "$(cat "$WORK/where")" = "$HOME/Pictures/Screenshots/$(basename "$(cat "$WORK/where")")" ] && [ -s "$(cat "$WORK/where")" ]
ok $? "without a name it goes to Pictures/Screenshots"
lumen-shot --full --no-save >"$WORK/none" 2>>"$WORK/err"; [ "$(cat "$WORK/none")" = "" ]; ok $? "--no-save keeps no file"
xclip -selection clipboard -t image/png -o 2>/dev/null | identify - >/dev/null 2>&1; ok $? "and the picture is on the clipboard"

lumen-shot --region --output "$WORK/region.png" >/dev/null 2>>"$WORK/err" &
sleep 1.5
xdotool mousemove 100 80 mousedown 1 mousemove 260 190 mousemove 300 230 mouseup 1
until_ test -s "$WORK/region.png"; ok $? "a dragged region is taken"
[ "$(size "$WORK/region.png")" = 200x150 ]; ok $? "as big as it was dragged ($(size "$WORK/region.png"))"
lumen-shot --region --output "$WORK/esc.png" >/dev/null 2>>"$WORK/err" &
P=$!; sleep 1.5; xdotool key Escape; wait $P
[ ! -e "$WORK/esc.png" ]; ok $? "Esc takes nothing"
lumen-shot >"$WORK/bar" 2>>"$WORK/err" &
P=$!; sleep 1.5
xdotool mousemove 120 90 mousedown 1 mousemove 200 150 mousemove 220 170 mouseup 1
sleep 0.5; xdotool key Return; wait $P
[ "$(size "$(cat "$WORK/bar")")" = 100x80 ]; ok $? "after a drag, Enter keeps it in Pictures/Screenshots"
lumen-shot >"$WORK/esc2" 2>>"$WORK/err" &
P=$!; sleep 1.5
xdotool mousemove 120 90 mousedown 1 mousemove 200 150 mouseup 1
sleep 0.5; xdotool key Escape; wait $P
[ "$(cat "$WORK/esc2")" = "" ]; ok $? "and Esc on the bar takes nothing"
if command -v ffmpeg >/dev/null; then
  lumen-shot >"$WORK/video" 2>>"$WORK/err" &
  P=$!; sleep 1.5
  xdotool mousemove 100 80 mousedown 1 mousemove 250 180 mousemove 301 231 mouseup 1
  sleep 0.5; xdotool key r; sleep 2.5
  lumen-shot 2>>"$WORK/err"; ok $? "a second run stops the recording"
  until_ test -s "$WORK/video"; wait $P
  V=$(cat "$WORK/video")
  case $V in "$HOME/Videos/Screencasts/"*.mp4) true ;; *) false ;; esac; ok $? "the video goes to Videos/Screencasts"
  [ "$(ffprobe -v error -select_streams v -show_entries stream=width,height -of csv=p=0 "$V" 2>/dev/null)" = 200,150 ]
  ok $? "as big as it was dragged, even"
  [ ! -e "$XDG_RUNTIME_DIR/lumen-shot.pid" ]; ok $? "and nothing is left running"
fi
lumen-shot --bogus 2>/dev/null; [ $? = 2 ]; ok $? "an unknown option is refused"
! grep -E 'Traceback|Error' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
