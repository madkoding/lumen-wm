# Configuring Lumen

Everything lives in `~/.config/lumen/rc.xml` (Lumen falls back to `~/.config/openbox/rc.xml`). If you don't
have one, copy `/etc/xdg/openbox/rc.xml`. The shelf options go inside `<shelf>`; after a change, run
`lumen-wm --reconfigure`. The same file works on X11 and on Wayland.

How the shelf is built (sizes, islands, drawing without a compositor) is in [`doc/shelf.md`](../doc/shelf.md).

## Make it yours

### Pick a look

The shelf takes the colours of your window theme. Change the theme (for example with `obconf`) and the shelf
changes with it. These are the themes that come with Lumen:

![The shelf under each bundled theme](screenshots/shelf-themes.png)

If you prefer fixed colours, choose a material:

```xml
<material>dark</material>    <!-- theme (default) | dark | light -->
```

Or use your own colours. Fill in any of them and leave the rest empty:

```xml
<colors>
  <body>#21252b</body>      <!-- the background of the islands -->
  <text>#e7e9e8</text>      <!-- the text and icons -->
  <hover>#3a3f47</hover>    <!-- the tile under the mouse -->
  <accent>#7aa2f7</accent>  <!-- the mark under the focused app -->
</colors>
```

To see the desktop through the islands, lower their opacity (in percent; it needs a compositor):

```xml
<opacity>70</opacity>
```

picom can blur what shows through. Behind each island there is an empty window of class `lumen-backdrop` to aim it
at, so that nothing else is blurred, not even the islands' shadows. In `picom.conf`, with the `glx` backend:

```
blur-method = "dual_kawase";
blur-strength = 6;
blur-background-exclude = [ "class_g != 'lumen-backdrop'" ];
corner-radius-rules = [ "16:class_g = 'lumen-backdrop'" ];
```

If a theme's colour would be hard to read, the shelf picks black or white instead.

The outline Alt-Tab draws around the next window also comes from the theme. Set these in its `themerc`
(they default to white on black):

```
focus.cycle.border.color: #7aa2f7
focus.cycle.bg.color: #21252b
```

### Pin your apps

Right click any open app in the dock and choose **Pin to dock**. Choose **Unpin from dock** to remove it.
A web app installed from the browser has a tile of its own, and can be pinned like any other.
Drag a pinned app onto another to change the order.

To keep your pins after a restart, tell the shelf where to save them:

```xml
<pinsFile>~/.config/lumen/pins</pinsFile>
```

You can also list them by hand:

```xml
<pins>
  <pin>
    <name>Files</name>
    <icon>system-file-manager</icon>  <!-- an icon name, or the path to an image -->
    <command>pcmanfm</command>        <!-- what runs when you click it -->
  </pin>
</pins>
```

Clicking a pin opens the app. If it is already open, the click brings it to the front, and a second click
minimises it.

### Fonts and icons

```xml
<font>Sansation</font>        <!-- any font installed on your system; empty = the default -->
<iconTheme>Papirus</iconTheme> <!-- the icon theme to look up pin icons in -->
```

### Menus

When the shelf is on, every menu gets rounded corners and more space. With a compositor running (picom,
xcompmgr…), the corners are smooth and there is a soft shadow. Without one, the corners still round but less
smoothly.

![The shelf menus under each bundled theme](screenshots/shelf-themes-menus.png)

```xml
<menuRadius>12</menuRadius>    <!-- how round the corners are; 0 = square -->
<menuPadding>8</menuPadding>   <!-- space around and inside the menus -->
```

## Optional extras

Each extra is a small section inside `<shelf>`. They use common tools (`nmcli`, `wpctl`, `playerctl`), so
install those first.

**Wifi, volume and battery work out of the box.** With the shelf on, Lumen shows the wifi signal (`nmcli`), the
volume (`wpctl`, PipeWire; `pactl` when there is no `wpctl`) and the battery charge as percentages under their icons, without any of the sections
below. Add a section only to use other commands; `<battery>no</battery>` hides the battery. A machine with no
wireless card shows no wifi icon, unless `<network>` gives a `<list>`.

**A wired network shows its speed.** While a cable is connected there is a network icon with the download and upload
rates beside it; click it for the interface, the link speed and the address. `<lan>no</lan>` hides it.

**Applications put their status icons there too** (Discord, Steam, Unity Hub, Bluetooth…), beside the clock. Left click
opens the application, right click its menu. Lumen shows the ones that use the StatusNotifierItem protocol, what
KDE, Qt, Electron and libappindicator speak; old applications that only know the XEmbed tray need a separate one, such as
`stalonetray`. `<tray>no</tray>` turns it off, for instance to use another panel's.

### Wifi

Click the wifi icon to see nearby networks and connect to one. The default is the `<list>` and `<connect>`
below; add `<secured>` and `<password>` to join networks with a password.

```xml
<network>
  <list>nmcli -t -f IN-USE,SIGNAL,SECURITY,SSID dev wifi</list>
  <connect>nmcli dev wifi connect %s</connect>
  <secured>nmcli dev wifi connect %s password %p</secured>
  <password>zenity --entry --hide-text --text=Password</password>
</network>
```

For networks with a password, it asks you for it in a small window. The password is passed to `nmcli` on its
command line, so other users of the machine could see it while it connects.

### Volume

Click for a menu, scroll to change the volume, middle click to mute. The default reads the level with
`wpctl get-volume`; this example uses `pamixer` instead.

```xml
<volume>
  <level>pamixer --get-volume-human</level>
  <up>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+</up>
  <down>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-</down>
  <toggle>wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle</toggle>
</volume>
```

### Power and battery

```xml
<power>
  <item><name>Log out</name><command>lumen-wm --exit</command></item>
  <item><name>Restart</name><command>systemctl reboot</command></item>
  <item><name>Shut down</name><command>systemctl poweroff</command></item>
</power>
<battery>yes</battery>   <!-- the default; only appears on machines with a battery -->
```

### Music player

The player shows what your music app is playing, whichever it is (it has to support MPRIS; most do, browsers too).
Save this script as `~/.local/bin/shelf-media` and make it executable (`chmod +x`). It needs `playerctl`, `curl` and
ImageMagick:

```sh
#!/bin/bash
# What the shelf's player shows, and its buttons:
#   shelf-media                        prints status, title, artist, cover
#   shelf-media previous|play-pause|next
# It is about the player that is playing or, when none is, the last one that was.
cache=${XDG_CACHE_HOME:-$HOME/.cache}/shelf-media
mkdir -p "$cache"

player=$(playerctl -a status -f '{{status}} {{playerInstance}}' 2>/dev/null |
         awk '$1 == "Playing" { print $2; exit }')
if [ -n "$player" ]; then
    [ "$player" = "$(cat "$cache/last" 2>/dev/null)" ] || echo "$player" >"$cache/last"
else
    player=$(cat "$cache/last" 2>/dev/null)
fi
[ -n "$player" ] || exit 0
[ $# -gt 0 ] && exec playerctl -p "$player" "$1"

meta() { playerctl -p "$player" metadata -f "{{$1}}" 2>/dev/null | head -1; }
status=$(playerctl -p "$player" status 2>/dev/null) || exit 0
printf '%s\n%s\n%s\n' "$status" "$(meta title)" "$(meta artist)"

# the cover, small, kept in a file; a new one shows the next time
url=$(meta mpris:artUrl)
[ -n "$url" ] || exit 0
file=$cache/$(printf %s "$url" | md5sum | cut -d' ' -f1).png
if [ -s "$file" ]; then
    echo "$file"
elif mkdir "$file.part" 2>/dev/null; then
    (
        case $url in
        https://*) curl -fsSL --proto =https --max-time 10 --max-filesize 10M -o "$file.part/a" -- "$url" ;;
        file://*) path=${url#file://}
            printf -v path '%b' "${path//%/\\x}"
            head -c 10M -- "$path" >"$file.part/a" ;;
        esac && convert "$file.part/a[0]" -resize 96x96^ -gravity center -extent 96x96 "png:$file.part/b" &&
            mv "$file.part/b" "$file"
        rm -rf "$file.part"
        # the last hundred are enough
        ls -t "$cache"/*.png 2>/dev/null | tail -n +101 | xargs -r -d '\n' rm -f
    ) >/dev/null 2>&1 &
fi
```

Then add:

```xml
<media>
  <command>~/.local/bin/shelf-media</command>
  <previous>~/.local/bin/shelf-media previous</previous>
  <toggle>~/.local/bin/shelf-media play-pause</toggle>
  <next>~/.local/bin/shelf-media next</next>
  <interval>2</interval>
</media>
```

### Attention

When a window asks for attention, or its application sends a notification, its tile in the dock hops for a moment and
keeps an orange mark until you use it. A window on another desktop shows in the dock to do so, and clicking it takes you
there. The notifications of a music player that only tell the new track don't count.

```xml
<attention>yes</attention>          <!-- no: no marks at all -->
<notifications>yes</notifications>  <!-- no: only windows that ask for it, not notifications -->
```

An application is recognised by its name or that of its desktop file, which has to match its windows' class or its
pin. Lumen only looks at who sent a notification and its title, and keeps neither.

### Weather

The weather area shows whatever a script of yours prints: the temperature, the sky, then up to three
`day|temperature|icon` lines. The icon is one of `sun`, `cloud`, `cloud-sun`, `rain`, `snow`, `storm` or
`fog`.

```
59°
Light rain
Fri|74°|cloud-sun
Sat|69°|sun
Sun|67°|cloud
```

```xml
<weather>
  <command>~/.local/bin/shelf-weather</command>
  <interval>900</interval>   <!-- refresh every 15 minutes -->
</weather>
```

## Troubleshooting

- **The shelf doesn't show up.** Check that `<enabled>yes</enabled>` is inside `<shelf>` and run
  `lumen-wm --reconfigure`. It also hides itself while a window is fullscreen.
- **The menus have rough corners and no shadow.** On X11, start a compositor, such as `picom`. On Wayland Lumen
  is the compositor and draws them round already.
- **A pin shows a letter instead of an icon.** That icon name doesn't exist in your `<iconTheme>`. Try another
  name, or give the path to an image.
- **The player or weather is missing.** Run its command in a terminal. If it prints nothing, the shelf hides
  that area.
- **The colours are hard to read with my theme.** Use `<material>dark</material>` or set your own `<colors>`.

## Full configuration

<details>
<summary>Every shelf option in one place</summary>

```xml
<shelf>
  <enabled>yes</enabled>              <!-- off by default -->
  <material>theme</material>          <!-- theme | dark | light -->
  <opacity>100</opacity>              <!-- of the islands, in percent -->
  <attention>yes</attention>          <!-- mark the tiles of windows that ask for attention... -->
  <notifications>yes</notifications>  <!-- ...and of applications that send notifications -->
  <colors>                            <!-- optional #rrggbb; empty keeps the material's -->
    <body></body><text></text><hover></hover><accent></accent>
  </colors>
  <font></font>                       <!-- empty = the system's sans font -->
  <clock>%H:%M</clock>                <!-- strftime formats: %H:%M:%S shows seconds, -->
  <date>%a %-d %b</date>              <!-- %a %-d %b %Y the year -->
  <launcher></launcher>               <!-- the first tile's command; empty = the root menu, which the right
                                           button always opens. $LUMEN_SHELF_X and $LUMEN_SHELF_Y tell it
                                           where: its bottom left corner -->
  <iconTheme></iconTheme>             <!-- where bare icon names are looked up -->

  <pins>
    <pin>
      <name>Files</name>
      <icon>system-file-manager</icon>
      <command>pcmanfm</command>
      <class>Pcmanfm</class>          <!-- the window's class; default: the command's first word -->
    </pin>
  </pins>
  <pinsFile>~/.config/lumen/pins</pinsFile>  <!-- pins saved from the dock; replaces <pins> once it exists -->

  <network>
    <list>nmcli -t -f IN-USE,SIGNAL,SECURITY,SSID dev wifi</list>
    <connect>nmcli dev wifi connect %s</connect>          <!-- %s: the network's name -->
    <secured>nmcli dev wifi connect %s password %p</secured> <!-- %p: what <password> prints -->
    <password>zenity --entry --hide-text --text=Password</password>
  </network>
  <volume>
    <level>pamixer --get-volume-human</level>
    <up>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+</up>
    <down>wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-</down>
    <toggle>wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle</toggle>
  </volume>
  <power>
    <item><name>Log out</name><command>lumen-wm --exit</command></item>
  </power>
  <battery>yes</battery>              <!-- default yes with the shelf on -->
  <lan>yes</lan>                      <!-- default yes with the shelf on -->
  <tray>yes</tray>                    <!-- status icons; default yes with the shelf on -->
  <lanDir></lanDir>                   <!-- default: found in /sys/class/net -->
  <batteryDir></batteryDir>           <!-- default: found in /sys/class/power_supply -->

  <menuRadius>12</menuRadius>         <!-- 12 with the shelf on, 0 with it off -->
  <menuPadding>8</menuPadding>        <!-- 8 with the shelf on, 0 with it off -->

  <media>
    <command>~/.local/bin/shelf-media</command>
    <previous>~/.local/bin/shelf-media previous</previous>
    <toggle>~/.local/bin/shelf-media play-pause</toggle>
    <next>~/.local/bin/shelf-media next</next>
    <interval>3</interval>            <!-- seconds -->
  </media>
  <weather>
    <command>~/.local/bin/shelf-weather</command>
    <interval>900</interval>          <!-- seconds -->
  </weather>
</shelf>
```

Commands run in the background, so a slow one never freezes the desktop.

</details>
