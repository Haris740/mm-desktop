#!/usr/bin/env bash
# Panel Look for Cinnamon. Run: bash mint-panel.sh   Undo: bash mint-panel.sh undo
set -e
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
app="$HOME/.config/mm-panel.py"
menu="$HOME/.local/share/applications/mm-panel.desktop"
stop() { pkill -f "python3 .*mm-panel.py" || true; }

if [ "${1:-}" = undo ]; then
  stop
  [ -f "$app" ] && /usr/bin/python3 "$app" --restore
  rm -f "$app" "$menu"
  echo "Panel restored."
  exit 0
fi

mkdir -p "$HOME/.cache" "$(dirname "$menu")" "$HOME/.config"
stop
cat > "$app" <<'PY'
#!/usr/bin/env python3
"""Panel Look: style, colours, icons and clock format for the Cinnamon panel.
   --follow keeps the colours in step with the time of day."""
import json, glob, os, shutil, subprocess, sys, time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib

HOME = os.path.expanduser('~')
CONFIG = HOME + '/.config/mm-panel.json'
THEME = HOME + '/.themes/MM-Panel'
ICONS = HOME + '/.local/share/icons/MM-Icons'
AUTOSTART = HOME + '/.config/autostart/mm-panel.desktop'
STYLES = ['Floating pill', 'Glass', 'Solid']
COLOURS = {'Follow wallpaper': None, 'Teal and gold': ('7fd8d0', 'ffd27a'), 'Cyan and pink': ('59e6ff', 'ff73bf'),
           'Violet and mint': ('b399ff', '8cffcc'), 'Green': ('59f28c', 'ccff99'),
           'Sunset orange': ('ff8066', 'ffad4d'), 'Ice white': ('bfdbff', 'f5faff')}
ICON_CHOICES = ['Rounded MM icons', 'Keep current icons']
CLOCKS = {'12 hour (06:35 PM)': '%I:%M %p', '24 hour (18:35)': '%H:%M', 'Leave as it is': None}

def get(schema, key):
    return subprocess.run(['gsettings', 'get', schema, key], capture_output=True, text=True).stdout.strip().strip("'")

def put(schema, key, value):
    subprocess.run(['gsettings', 'set', schema, key, value])

def load():
    opt = {'style': 'Floating pill', 'colour': 'Follow wallpaper', 'icons': ICON_CHOICES[0],
           'clock': '12 hour (06:35 PM)'}
    try:
        with open(CONFIG) as f:
            opt.update(json.load(f))
    except (OSError, ValueError):
        pass
    return opt

def save(opt):
    with open(CONFIG, 'w') as f:
        json.dump(opt, f, indent=2)

def colours(name):
    if COLOURS.get(name):
        return COLOURS[name]
    try:                                   # the table written by mint-colours.sh
        keys = []
        with open(HOME + '/.config/mm-colours.txt') as f:
            for line in f:
                part = line.split()
                if part and not part[0].startswith('#'):
                    h, m = part[0].split(':')
                    keys.append((int(h) * 60 + int(m), [list(bytes.fromhex(x)) for x in part[1:3]]))
        keys.sort()
        now = time.localtime().tm_hour * 60 + time.localtime().tm_min
        i = max((n for n, k in enumerate(keys) if k[0] <= now), default=len(keys) - 1)
        (a, one), (b, two) = keys[i], keys[(i + 1) % len(keys)]
        mix = ((now - a) % 1440) / ((b - a) % 1440 or 1440)
        return tuple(bytes(round(x + (y - x) * mix) for x, y in zip(c, d)).hex() for c, d in zip(one, two))
    except (OSError, ValueError, IndexError):
        return COLOURS['Teal and gold']

def css(style, main, accent):
    rgb = lambda h, a: 'rgba(%d,%d,%d,%s)' % (*bytes.fromhex(h), a)
    ink = 'rgba(19,22,48,%s)'
    panel = {'Floating pill': 'background-color: transparent; background-gradient-direction: none; border: none; box-shadow: none; border-image: none;',
             'Glass': 'background-color: %s; background-gradient-direction: none; border: none; border-image: none;' % (ink % 0.45),
             'Solid': 'background-color: %s; background-gradient-direction: none; border: none; border-image: none;' % (ink % 0.96)}[style]
    pill = ''
    if style == 'Floating pill':
        pill = ('#panelRight, .panelRight { background-color: %s; border: 1px solid %s;'
                ' border-radius: 18px; margin: 3px 8px; padding: 0 8px; }\n'
                '#panelLeft, .panelLeft { background-color: transparent; border: none; margin: 0 8px; }\n'
                % (ink % 0.72, rgb(main, 0.6)))
    return '''
/* --- added by Panel Look --- */
.panel-top, .panel-bottom, .panel-left, .panel-right { %(panel)s }
%(pill)s.applet-box { border: none; border-image: none; border-radius: 14px; padding: 0 5px; }
.applet-box:hover, .applet-box:checked { background-color: %(hover)s; background-gradient-direction: none; border-image: none; }
#panel .system-status-icon, #panel .applet-icon { color: #%(main)s; }
#panel .applet-label { color: #%(accent)s; font-weight: bold; }
/* menus and pop-ups: one rounded frame, with rounded parts inside */
.menu, .popup-combo-menu { border-image: none; background-gradient-direction: vertical; background-gradient-start: rgba(39,40,86,0.97); background-gradient-end: rgba(15,17,38,0.97); border: 1px solid %(edge)s; border-radius: 22px; padding: 8px; box-shadow: none; }
.menu .appmenu-main-box { spacing: 8px; }
.menu .appmenu-sidebar { background-color: rgba(255,255,255,0.05); background-gradient-direction: none; border: none; border-image: none; box-shadow: none; border-radius: 14px; padding: 10px 8px; margin: 0; }
.menu .appmenu-category-button, .menu .appmenu-category-button-selected, .menu .appmenu-application-button, .menu .appmenu-application-button-selected, .menu .appmenu-sidebar-button, .menu .appmenu-system-button { border: 1px solid transparent; border-image: none; box-shadow: none; border-radius: 12px; }
.menu .appmenu-category-button-selected, .menu .appmenu-application-button-selected, .menu .appmenu-sidebar-button:hover, .menu .appmenu-system-button:hover { background-gradient-direction: horizontal; background-gradient-start: %(hover)s; background-gradient-end: rgba(139,124,255,0.34); }
.menu StEntry, .menu StEntry:focus, .menu StEntry:hover { border-image: none; box-shadow: none; border-radius: 16px; background-color: rgba(0,0,0,0.25); border: 1px solid %(edge)s; }
.popup-menu-item:active { border-image: none; background-color: %(hover)s; border-radius: 10px; }
/* breathing room, set here so it does not depend on the base theme */
.menu .appmenu-category-button, .menu .appmenu-category-button-selected { padding: 6px 14px; }
.menu .appmenu-application-button, .menu .appmenu-application-button-selected { padding: 6px 12px; }
.menu .appmenu-sidebar-button { padding: 6px 10px; }
.menu .appmenu-categories-box { padding: 4px 8px; }
.menu .appmenu-applications-box { padding: 4px 6px; }
.menu .appmenu-category-button-label, .menu .appmenu-application-button-label { padding-left: 6px; }
.menu StEntry, .menu StEntry:focus, .menu StEntry:hover { padding: 9px 14px; }
.menu .appmenu-search-box { padding: 8px 6px 2px 6px; }
/* lock, log out and power: round buttons */
.menu .appmenu-system-box { spacing: 10px; padding: 10px 0 2px 0; }
.menu .appmenu-system-button { padding: 9px; border-radius: 30px; background-color: rgba(255,255,255,0.09); }
.menu .appmenu-system-button:hover { background-color: %(hover)s; border: 1px solid %(edge)s; }
.menu .appmenu-category-button-selected .appmenu-category-button-label { color: #%(accent)s; }
/* divider lines: hidden */
#panel .applet-separator-line { width: 0px; background-color: transparent; background-gradient-direction: none; border: none; border-image: none; box-shadow: none; }
#panel .applet-separator { padding: 0 3px; }
/* show-desktop corner: a small round button */
#panel .applet-cornerbar-box { padding: 0 2px 0 4px; background-color: transparent; border: none; border-image: none; box-shadow: none; }
#panel .applet-cornerbar { width: 12px; height: 12px; margin: 7px 0; border-radius: 12px; border: none; border-image: none; box-shadow: none; background-gradient-direction: none; background-color: #%(accent)s; }
#panel .applet-cornerbar-box:hover .applet-cornerbar { background-color: #%(main)s; }
/* menu button and open windows: rounded, never boxed */
#panel .applet-box, #panel .applet-box:hover, #panel .applet-box:checked, #panel .applet-box:highlight { border: none; border-image: none; box-shadow: none; border-radius: 14px; }
#panel .grouped-window-list-item-box { border-image: none; border-radius: 12px; }
''' % {'panel': panel, 'pill': pill, 'hover': rgb(main, 0.22), 'edge': rgb(main, 0.55),
       'main': main, 'accent': accent}

def base_dir(name):
    for root in (HOME + '/.themes', HOME + '/.local/share/themes', '/usr/share/themes'):
        if os.path.exists('%s/%s/cinnamon/cinnamon.css' % (root, name)):
            return '%s/%s/cinnamon' % (root, name)
    return '/usr/share/cinnamon/theme'

def reload_theme():
    put('org.cinnamon.theme', 'name', 'cinnamon')
    time.sleep(0.6)
    put('org.cinnamon.theme', 'name', 'MM-Panel')

def write_theme(opt):
    base = base_dir(opt['base_theme'])
    main, accent = colours(opt['colour'])
    shutil.rmtree(THEME, ignore_errors=True)
    shutil.copytree(base, THEME + '/cinnamon', symlinks=False, ignore_dangling_symlinks=True)
    with open(THEME + '/cinnamon/cinnamon.css', 'a') as f:
        f.write(css(opt['style'], main, accent))
    opt['painted'] = [main, accent]
    reload_theme()

# ---- icons: filled shapes only, so the panel can recolour them ----
def speaker(waves, muted=False):
    d = 'M1 6h3l4-3.5v11L4 10H1z'
    if waves > 0: d += 'M9.5 6q2 2 0 4l-.8-.8q1.200-1.2 0-2.4z'
    if waves > 1: d += 'M11 4.5q3.5 3.5 0 7l-.8-.8q2.700-2.7 0-5.4z'
    if waves > 2: d += 'M12.500 3q5 5 0 10l-.8-.8q4.200-4.2 0-8.4z'
    if muted: d += 'M10 6.8l.8-.8 1.2 1.2 1.2-1.2.8.8L12.800 8l1.2 1.2-.8.8L12 8.800 10.800 10l-.8-.8L11.200 8z'
    return d

def wifi(bars):
    d = 'M8 11.500a1.5 1.5 0 1 1-.01 0z'
    if bars > 0: d += 'M5 9.800q3-3 6 0l-1 1q-2-2-4 0z'
    if bars > 1: d += 'M2.800 7.6q5.2-5 10.4 0l-1 1q-4.200-4-8.400 0z'
    if bars > 2: d += 'M.6 5.4q7.4-7 14.8 0l-1 1q-6.4-6-12.800 0z'
    return d

WIRED = 'M6 1h4v4H8.700v2H14v4h1v4h-4v-4h1.600V8.400H3.400V11H5v4H1v-4h1V7h5.300V5H6z'
DRIVE = 'M5 1h6v4H5zM4 6h8v7q0 2-2 2H6q-2 0-2-2z'

def icon_shapes():
    icons = {'audio-volume-muted': speaker(0, True), 'audio-volume-low': speaker(1),
             'audio-volume-medium': speaker(2), 'audio-volume-high': speaker(3),
             'audio-volume-overamplified': speaker(3),
             'network-wired': WIRED, 'network-wired-connected': WIRED, 'network-transmit-receive': WIRED,
             'drive-removable-media': DRIVE, 'media-removable': DRIVE, 'drive-harddisk-usb': DRIVE}
    for name, bars in (('none', 0), ('weak', 0), ('ok', 1), ('good', 2), ('excellent', 3)):
        icons['network-wireless-signal-' + name] = wifi(bars)
    return icons

def write_icons(parent):
    shutil.rmtree(ICONS, ignore_errors=True)
    os.makedirs(ICONS + '/scalable/status')
    with open(ICONS + '/index.theme', 'w') as f:
        f.write('[Icon Theme]\nName=MM-Icons\nComment=Panel icons over %s\nInherits=%s,hicolor\n'
                'Directories=scalable/status\n\n[scalable/status]\nSize=16\nMinSize=8\nMaxSize=512\n'
                'Type=Scalable\nContext=Status\n' % (parent, parent))
    for name, path in icon_shapes().items():
        for prefix in ('', 'xsi-'):
            with open('%s/scalable/status/%s%s-symbolic.svg' % (ICONS, prefix, name), 'w') as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
                        '<path fill="#bebebe" d="%s"/></svg>\n' % path)

def clock_files():
    return glob.glob(HOME + '/.config/cinnamon/spices/calendar@cinnamon.org/*.json') + \
           glob.glob(HOME + '/.cinnamon/configs/calendar@cinnamon.org/*.json')

def set_clock(fmt, opt):
    """fmt None puts back what was there before."""
    done = False
    before = opt.setdefault('clock_before', {})
    for path in clock_files():
        try:
            with open(path) as f:
                data = json.load(f)
            use, custom = data['use-custom-format'], data['custom-format']
        except (OSError, ValueError, KeyError):
            continue
        before.setdefault(path, [use['value'], custom['value']])
        use['value'], custom['value'] = (True, fmt) if fmt else before[path]
        with open(path, 'w') as f:
            json.dump(data, f, indent=4)
        done = True
    return done

def apply(opt):
    current = get('org.cinnamon.theme', 'name')
    if current != 'MM-Panel' or 'base_theme' not in opt:
        opt['base_theme'] = current
    icons = get('org.cinnamon.desktop.interface', 'icon-theme')
    if icons != 'MM-Icons' or 'base_icons' not in opt:
        opt['base_icons'] = icons
    if opt['icons'] == ICON_CHOICES[0]:
        write_icons(opt['base_icons'])
        put('org.cinnamon.desktop.interface', 'icon-theme', opt['base_icons'])
        put('org.cinnamon.desktop.interface', 'icon-theme', 'MM-Icons')
    elif icons == 'MM-Icons':
        put('org.cinnamon.desktop.interface', 'icon-theme', opt['base_icons'])
    clock_ok = set_clock(CLOCKS[opt['clock']], opt)
    write_theme(opt)
    save(opt)
    if opt['colour'] == 'Follow wallpaper':
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, 'w') as f:
            f.write('[Desktop Entry]\nType=Application\nName=Panel colours\n'
                    'Exec=/usr/bin/python3 %s --follow\n' % os.path.abspath(__file__))
        subprocess.Popen(['/usr/bin/python3', os.path.abspath(__file__), '--follow'], start_new_session=True)
    elif os.path.exists(AUTOSTART):
        os.remove(AUTOSTART)
    return clock_ok

def restore():
    opt = load()
    if 'base_theme' in opt:
        put('org.cinnamon.theme', 'name', opt['base_theme'])
        put('org.cinnamon.desktop.interface', 'icon-theme', opt['base_icons'])
        set_clock(None, opt)
    for path in (AUTOSTART, CONFIG):
        if os.path.exists(path):
            os.remove(path)
    shutil.rmtree(THEME, ignore_errors=True)
    shutil.rmtree(ICONS, ignore_errors=True)

def follow():
    import fcntl
    lock = open(HOME + '/.cache/mm-panel.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                        # already running
    while True:
        time.sleep(300)
        opt = load()
        if opt['colour'] != 'Follow wallpaper' or not os.path.exists(CONFIG):
            return
        if get('org.cinnamon.theme', 'name') != 'MM-Panel':
            continue                                  # you picked another theme: leave it
        now = colours(opt['colour'])
        old = opt.get('painted', now)
        change = sum(abs(a - b) for x, y in zip(now, old) for a, b in zip(bytes.fromhex(x), bytes.fromhex(y)))
        if change >= 60:                              # reload only when it is visible
            write_theme(opt)
            save(opt)

def window():
    opt = load()
    win = Gtk.Window(title='Panel Look', resizable=False, border_width=18)
    grid = Gtk.Grid(row_spacing=10, column_spacing=14)
    win.add(grid)
    boxes = {}
    for row, (key, title, choices) in enumerate((('style', 'Panel style', STYLES), ('colour', 'Colours', list(COLOURS)),
                                                 ('icons', 'Icons', ICON_CHOICES), ('clock', 'Panel clock', list(CLOCKS)))):
        grid.attach(Gtk.Label(label=title, xalign=0), 0, row, 1, 1)
        box = Gtk.ComboBoxText()
        for c in choices:
            box.append(c, c)
        box.set_active_id(opt[key])
        grid.attach(box, 1, row, 1, 1)
        boxes[key] = box
    note = Gtk.Label(xalign=0, wrap=True, max_width_chars=36)
    grid.attach(note, 0, 5, 2, 1)

    def on_apply(_):
        new = load()
        new.update({k: b.get_active_id() for k, b in boxes.items()})
        try:
            ok = apply(new)
            note.set_text('Applied.' if ok or not CLOCKS[new['clock']] else
                          'Applied, but set the clock by hand: right-click it, Configure, custom format ' + CLOCKS[new['clock']])
        except OSError as e:
            note.set_text('Could not apply: %s' % e)

    def on_restore(_):
        restore()
        note.set_text('Your panel is back to how it was.')

    buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
    for title, action in (('Restore original', on_restore), ('Apply', on_apply)):
        b = Gtk.Button(label=title)
        b.connect('clicked', action)
        buttons.add(b)
    grid.attach(buttons, 0, 4, 2, 1)
    win.connect('destroy', Gtk.main_quit)
    win.show_all()
    Gtk.main()

if __name__ == '__main__':
    if '--follow' in sys.argv:
        follow()
    elif '--restore' in sys.argv:
        restore()
    else:
        window()
PY
printf '[Desktop Entry]\nType=Application\nName=Panel Look\nIcon=preferences-desktop-theme\nCategories=Settings;\nExec=/usr/bin/python3 %s\n' "$app" > "$menu"
setsid -f /usr/bin/python3 "$app" > "$HOME/mm-panel.log" 2>&1
echo "The Panel Look window is open: pick your choices and press Apply."
