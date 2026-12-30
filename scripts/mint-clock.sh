#!/usr/bin/env bash
# First-screen clock with a right-click menu. Run: bash mint-clock.sh   Undo: bash mint-clock.sh undo
set -e
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
app="$HOME/.config/night-clock.py"
auto="$HOME/.config/autostart"
menu="$HOME/.local/share/applications/night-clock.desktop"
stop() { pkill -f "python3 .*night-clock.py" || true; }

if [ "${1:-}" = undo ]; then
  stop
  rm -f "$app" "$menu" "$auto/night-clock.desktop"
  for f in conky.desktop conky-music.desktop; do
    [ -f "$auto/$f.before-clock" ] && mv "$auto/$f.before-clock" "$auto/$f"
  done
  [ -f "$HOME/.config/conky/conky.conf" ] && setsid -f conky -c "$HOME/.config/conky/conky.conf" >/dev/null 2>&1
  echo "The old clock is back."
  exit 0
fi

sudo apt install -y python3-gi python3-gi-cairo gir1.2-gtk-3.0 fonts-quicksand
mkdir -p "$auto" "$(dirname "$menu")"
cat > "$app" <<'PY'
#!/usr/bin/env python3
"""Desktop clock with CPU, RAM and disk rings. Right-click for options."""
import json, math, os, shutil, sys, time
import cairo, gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

sys.path.insert(0, os.environ.get('MM_LIB', '/usr/lib/mm-desktop'))
try:
    import mm_common as mm                        # weather and reminders
except ImportError:
    mm = None

WHITE, INK, FONT = (0.93, 0.96, 1), (0.04, 0.07, 0.16), 'Quicksand'
THEMES = {'Follow wallpaper': None,
          'Teal and gold': ((0.50, 0.85, 0.82), (1, 0.82, 0.48)),
          'Cyan and pink': ((0.35, 0.90, 1.0), (1, 0.45, 0.75)),
          'Violet and mint': ((0.70, 0.60, 1.0), (0.55, 1.0, 0.80)),
          'Green': ((0.35, 0.95, 0.55), (0.80, 1.0, 0.60)),
          'Sunset orange': ((1, 0.50, 0.40), (1, 0.68, 0.30)),
          'Ice white': ((0.75, 0.86, 1.0), (0.96, 0.98, 1.0))}
CONFIG = os.path.expanduser('~/.config/night-clock.json')
AUTOSTART = os.path.expanduser('~/.config/autostart/night-clock.desktop')
DEFAULTS = {'hours': 12, 'meridian': True, 'theme': 'Follow wallpaper', 'size': 'medium',
            'position': 'middle', 'day': True, 'date': True, 'rings': True}
SIZES = {'small': 0.75, 'medium': 1.0, 'large': 1.3}

def wallpaper_colours():
    """(main, accent) for this time of day, from the file mint-colours.sh writes."""
    try:
        keys = []
        with open(os.path.expanduser('~/.config/mm-colours.txt')) as f:
            for line in f:
                part = line.split()
                if not part or part[0].startswith('#'):
                    continue
                h, m = part[0].split(':')
                keys.append((int(h) * 60 + int(m), [list(bytes.fromhex(x)) for x in part[1:3]]))
        keys.sort()
        t = time.localtime()
        now = t.tm_hour * 60 + t.tm_min
        i = max((n for n, k in enumerate(keys) if k[0] <= now), default=len(keys) - 1)
        (a, first), (b, second) = keys[i], keys[(i + 1) % len(keys)]
        mix = ((now - a) % 1440) / ((b - a) % 1440 or 1440)
        return tuple(tuple((x + (y - x) * mix) / 255 for x, y in zip(c, d)) for c, d in zip(first, second))
    except (OSError, ValueError, IndexError):
        return None

def cpu_times():
    with open('/proc/stat') as f:
        v = [int(x) for x in f.readline().split()[1:9]]
    return sum(v), v[3] + v[4]

def memory():
    with open('/proc/meminfo') as f:
        m = {line.split(':')[0]: int(line.split()[1]) for line in f}
    return 100 * (m['MemTotal'] - m['MemAvailable']) / m['MemTotal']

class Clock(Gtk.Window):
    def __init__(self):
        super().__init__(title='Night clock')
        self.opt = dict(DEFAULTS)
        try:
            with open(CONFIG) as f:
                self.opt.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.cpu, self.before = 0, cpu_times()
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)   # survives Super+D
        self.set_keep_below(True)                     # but stays under your apps
        self.set_accept_focus(False)
        self.stick()
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect('draw', self.draw)
        self.connect('button-press-event', self.click)
        self.connect('destroy', Gtk.main_quit)
        screen.connect('monitors-changed', lambda *_: self.place())
        screen.connect('size-changed', lambda *_: self.place())
        self.place()
        self.show_all()
        GLib.timeout_add(1000, self.tick)

    def place(self):
        d = Gdk.Display.get_default()
        mon = d.get_primary_monitor() or d.get_monitor(0)
        area = mon.get_workarea()
        k = SIZES.get(self.opt['size'], 1.0)
        w, h = int(700 * k), int(285 * k)
        x = {'left': area.x + 20, 'right': area.x + area.width - w - 20}.get(
            self.opt['position'], area.x + (area.width - w) // 2)
        self.set_size_request(w, h)
        self.resize(w, h)
        self.move(x, area.y + 60)

    def tick(self):
        total, idle = cpu_times()
        if total > self.before[0]:
            self.cpu = 100 * (1 - (idle - self.before[1]) / (total - self.before[0]))
        self.before = (total, idle)
        self.queue_draw()
        return True

    def draw(self, _, cr):
        o = self.opt
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        k = SIZES.get(o['size'], 1.0)
        cr.scale(k, k)
        chosen = THEMES.get(o['theme'])
        main, accent = chosen or (wallpaper_colours() if o['theme'] == 'Follow wallpaper' else None) \
            or THEMES['Teal and gold']

        def font(size, bold=False, face=FONT):
            cr.select_font_face(face, cairo.FONT_SLANT_NORMAL,
                                cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(size)

        def width(s):
            return cr.text_extents(s).x_advance

        def text(x, y, s, colour):                # soft shadow, for bright skies
            for dx, rgba in ((2, (*INK, 0.55)), (0, (*colour, 1))):
                cr.set_source_rgba(*rgba)
                cr.move_to(x + dx, y + dx)
                cr.show_text(s)
            cr.new_path()

        def spaced(y, s, gap, colour):
            x = 350 - (sum(width(c) + gap for c in s) - gap) / 2
            for c in s:
                text(x, y, c, colour)
                x += width(c) + gap

        if o['day']:
            font(18, True)
            spaced(24, time.strftime('%A').upper(), 12, accent)

        twelve = o['hours'] == 12
        h, m = time.strftime('%I' if twelve else '%H'), time.strftime('%M')
        font(128, face='Quicksand Light')
        hw, cw, mw = width(h), width(':'), width(m)
        x = 350 - (hw + cw + mw) / 2
        text(x, 142, h, WHITE)
        text(x + hw, 132, ':', main)
        text(x + hw + cw, 142, m, WHITE)
        if twelve and o['meridian']:
            font(24, True)
            text(x + hw + cw + mw + 12, 142, 'AM' if time.localtime().tm_hour < 12 else 'PM', accent)

        if o['date']:
            font(17)
            sky = mm.weather_line() if mm else ''
            line = time.strftime('%d %B %Y' if not sky else '%d %b') + ('  ·  ' + sky if sky else '')
            spaced(178, line.upper(), 4, WHITE)

        if o['rings']:
            disk = shutil.disk_usage('/')
            values = (('CPU', self.cpu, main), ('RAM', memory(), accent),
                      ('DISK', 100 * disk.used / disk.total, main))
            for cx, (name, pct, colour) in zip((270, 350, 430), values):
                cy = 228 if o['date'] else 205
                cr.set_line_width(4)
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                cr.set_source_rgba(*INK, 0.45)
                cr.arc(cx, cy, 24, 0, 2 * math.pi)
                cr.stroke()
                fill = cairo.LinearGradient(cx - 24, cy - 24, cx + 24, cy + 24)
                fill.add_color_stop_rgb(0, *colour)
                fill.add_color_stop_rgb(1, 0.66, 0.6, 1.0)
                cr.set_source(fill)
                cr.arc(cx, cy, 24, -math.pi / 2, -math.pi / 2 + 2 * math.pi * max(pct, 1) / 100)
                cr.stroke()
                font(13, True)
                value = '%d%%' % pct
                text(cx - width(value) / 2, cy + 5, value, WHITE)
                font(11, True)
                text(cx - width(name) / 2, cy + 43, name, colour)

    # ---- options ----
    def put(self, key, value):
        self.opt[key] = value
        with open(CONFIG, 'w') as f:
            json.dump(self.opt, f, indent=2)
        if key in ('size', 'position'):
            self.place()
        self.queue_draw()

    def click(self, _, event):
        if event.button != 3:
            return
        menu = Gtk.Menu()

        def sub(title, key, choices):
            item, inner, group = Gtk.MenuItem(label=title), Gtk.Menu(), None
            for name, value in choices:
                radio = Gtk.RadioMenuItem.new_with_label_from_widget(group, name)
                group = group or radio
                radio.set_active(self.opt[key] == value)
                radio.connect('toggled', lambda r, v=value: r.get_active() and self.put(key, v))
                inner.append(radio)
            item.set_submenu(inner)
            menu.append(item)

        def check(title, active, action):
            item = Gtk.CheckMenuItem(label=title)
            item.set_active(active)
            item.connect('toggled', lambda i: action(i.get_active()))
            menu.append(item)

        sub('Time format', 'hours', [('12 hour', 12), ('24 hour', 24)])
        check('Show AM / PM', self.opt['meridian'], lambda v: self.put('meridian', v))
        sub('Colour theme', 'theme', [(n, n) for n in THEMES])
        sub('Size', 'size', [(n.title(), n) for n in SIZES])
        sub('Position', 'position', [('Top left', 'left'), ('Top middle', 'middle'), ('Top right', 'right')])
        menu.append(Gtk.SeparatorMenuItem())
        for key, title in (('day', 'Day name'), ('date', 'Date'), ('rings', 'CPU, RAM and disk rings')):
            check(title, self.opt[key], lambda v, key=key: self.put(key, v))
        menu.append(Gtk.SeparatorMenuItem())
        check('Start at login', os.path.exists(AUTOSTART), autostart)
        close = Gtk.MenuItem(label='Close clock')
        close.connect('activate', lambda *_: Gtk.main_quit())
        menu.append(close)
        menu.attach_to_widget(self, None)
        menu.show_all()
        menu.popup_at_pointer(event)

def autostart(on):
    if on:
        os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
        with open(AUTOSTART, 'w') as f:
            f.write('[Desktop Entry]\nType=Application\nName=Night clock\n'
                    'Exec=/usr/bin/python3 %s\n' % os.path.expanduser('~/.config/night-clock.py'))
    elif os.path.exists(AUTOSTART):
        os.remove(AUTOSTART)

if __name__ == '__main__':
    Clock()
    Gtk.main()
PY
stop
sleep 1
pkill -x conky || true                       # the old clock
[ -f "$auto/conky.desktop" ] && mv "$auto/conky.desktop" "$auto/conky.desktop.before-clock"
printf '[Desktop Entry]\nType=Application\nName=Night clock\nExec=/usr/bin/python3 %s\n' "$app" > "$auto/night-clock.desktop"
printf '[Desktop Entry]\nType=Application\nName=Night clock\nIcon=preferences-system-time\nCategories=Utility;\nExec=/usr/bin/python3 %s\n' "$app" > "$menu"
setsid -f /usr/bin/python3 "$app" > "$HOME/night-clock.log" 2>&1
echo "Done. Right-click the clock for its options."
