#!/usr/bin/env python3
"""MM Dock: pinned and running apps, with magnify. Right-click for options."""
import glob, json, math, os, socket, subprocess, sys, threading, time

SOCK = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', 'mm-dock-%d.sock' % os.getuid())

if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == '--open':
    try:                                     # Super + number: tell the dock that is running
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(SOCK)
            s.sendall(sys.argv[2].encode())
    except OSError:
        pass
    sys.exit(0)

import cairo, gi
gi.require_version('Gtk', '3.0')
gi.require_version('Wnck', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, Wnck

LIB = os.environ.get('MM_LIB', '/usr/lib/mm-desktop')
sys.path.insert(0, LIB)
try:
    import mm_common as mm
    import mm_phone
except ImportError:
    mm = mm_phone = None

HOME = os.path.expanduser('~')
CONFIG = HOME + '/.config/mm-dock.json'
SIZES = {'small': 40, 'medium': 52, 'large': 68}
HIDE = [('Hide when a window needs the space', 'smart'), ('Hide until the mouse is at the edge', 'auto'),
        ('Always show', 'always')]
ZOOM = 1.55

def desktop_apps():
    return {a.get_id(): a for a in Gio.AppInfo.get_all() if a.get_id()}

def first_pins():
    """Start with what is already on Plank, else the menu favourites."""
    pins = []
    for item in sorted(glob.glob(HOME + '/.config/plank/dock1/launchers/*.dockitem')):
        with open(item) as f:
            for line in f:
                if line.startswith('Launcher=') and line.strip().endswith('.desktop'):
                    pins.append(line.strip().rsplit('/', 1)[-1])
    if not pins:
        schema = Gio.SettingsSchemaSource.get_default().lookup('org.cinnamon', True)
        if schema and schema.has_key('favorite-apps'):
            pins = list(Gio.Settings.new('org.cinnamon').get_strv('favorite-apps'))
    return pins or ['nemo.desktop', 'org.gnome.Terminal.desktop', 'brave-browser.desktop']

def accent():
    try:
        keys = []
        with open(HOME + '/.config/mm-colours.txt') as f:
            for line in f:
                part = line.split()
                if len(part) >= 3 and not part[0].startswith('#'):
                    h, m = part[0].split(':')
                    keys.append((int(h) * 60 + int(m), part[1]))
        keys.sort()
        now = time.localtime().tm_hour * 60 + time.localtime().tm_min
        i = max((n for n, k in enumerate(keys) if k[0] <= now), default=len(keys) - 1)
        return tuple(v / 255 for v in bytes.fromhex(keys[i][1]))
    except (OSError, ValueError, IndexError):
        return (0.50, 0.85, 0.82)

class Item:
    def __init__(self, key, app=None):
        self.key, self.app, self.windows = key, app, []
        self.pixbuf = None

    def name(self):
        if self.key == 'phone':
            level = self.phone['battery']
            return self.phone['name'] + ('  %d%%' % level if level is not None else '')
        if self.app:
            return self.app.get_display_name()
        return self.windows[0].get_class_group_name() or self.windows[0].get_name() if self.windows else self.key

class Dock(Gtk.Window):
    def __init__(self):
        super().__init__(title='MM Dock')
        self.opt = {'size': 'medium', 'magnify': True, 'hide': 'smart', 'pins': None,
                    'position': 'bottom', 'style': 'glass', 'numbers': True}
        try:
            with open(CONFIG) as f:
                self.opt.update(json.load(f))
        except (OSError, ValueError):
            pass
        if self.opt['pins'] is None:
            self.opt['pins'] = first_pins()
            self.save()
        self.apps, self.items, self.mouse, self.hidden, self.menu = desktop_apps(), [], None, False, None
        self.phone, self.looking = None, False
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.stick()
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK
                        | Gdk.EventMask.LEAVE_NOTIFY_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK)
        self.connect('draw', self.draw)
        self.connect('motion-notify-event', self.move_mouse)
        self.connect('enter-notify-event', self.move_mouse)
        self.connect('leave-notify-event', self.leave)
        self.connect('button-press-event', self.click)
        self.connect('destroy', Gtk.main_quit)
        screen.connect('monitors-changed', lambda *_: self.reload())
        self.wnck = Wnck.Screen.get_default()
        self.wnck.force_update()
        for signal in ('window-opened', 'window-closed'):
            self.wnck.connect(signal, lambda *_: GLib.idle_add(self.reload))
        self.wnck.connect('active-window-changed', lambda *_: self.update_hide())
        self.show_all()
        self.reload()
        GLib.timeout_add(700, self.update_hide)
        GLib.timeout_add_seconds(8, self.watch_phone)
        self.watch_phone()
        self.listen()

    def listen(self):
        try:
            if os.path.exists(SOCK):
                os.unlink(SOCK)
            self.server = socket.socket(socket.AF_UNIX)
            self.server.bind(SOCK)
            os.chmod(SOCK, 0o600)
            self.server.listen(4)
            GLib.io_add_watch(self.server.fileno(), GLib.IO_IN, self.knock)
        except OSError:
            return
        try:
            import mm_keys
            mm_keys.dock_numbers(self.opt.get('numbers', True))
        except (ImportError, OSError):
            pass

    def knock(self, *_):
        conn, _ = self.server.accept()
        with conn:
            conn.settimeout(1)
            try:
                number = int(conn.recv(8))
            except (OSError, ValueError):
                return True
        if 0 < number <= len(self.items):
            try:
                from gi.repository import GdkX11
                when = GdkX11.x11_get_server_time(self.get_window())
            except (ImportError, TypeError):
                when = Gdk.CURRENT_TIME
            self.activate(self.items[number - 1], when)
        return True

    def watch_phone(self):
        if not mm:
            return False
        def look():
            found = mm_phone.find() if mm.extras()['phone'] else None
            GLib.idle_add(done, found)
        def done(found):
            self.looking = False
            if found != self.phone:
                self.phone = found
                self.reload()
        if not self.looking:
            self.looking = True
            threading.Thread(target=look, daemon=True).start()
        return True

    def save(self):
        with open(CONFIG, 'w') as f:
            json.dump(self.opt, f, indent=2)

    # ---- what is on the dock ----
    def match(self, window):
        names = {n.lower() for n in (window.get_class_group_name(), window.get_class_instance_name()) if n}
        for key, app in self.apps.items():                # an app that names its window class wins
            wm = app.get_startup_wm_class() if hasattr(app, 'get_startup_wm_class') else None
            if wm and wm.lower() in names and (key in self.opt['pins'] or app.should_show()):
                return key
        for key, app in self.apps.items():
            wm = (app.get_startup_wm_class() or '').lower() if hasattr(app, 'get_startup_wm_class') else ''
            stem = key[:-8].lower()
            exe = os.path.basename(app.get_executable() or '').lower()
            if wm in names or stem in names or stem.split('.')[-1] in names:
                return key
            if exe in names and exe not in ('env', 'sh', 'bash', 'python3', 'flatpak', 'snap'):
                return key
        return None

    def reload(self):
        items = {k: Item(k, self.apps[k]) for k in self.opt['pins'] if k in self.apps}
        for w in self.wnck.get_windows():
            if w.is_skip_tasklist() or w.get_window_type() in (Wnck.WindowType.DOCK, Wnck.WindowType.DESKTOP):
                continue
            key = self.match(w) or 'window:%s' % (w.get_class_group_name() or w.get_xid())
            items.setdefault(key, Item(key, self.apps.get(key))).windows.append(w)
        if self.phone:
            items['phone'] = Item('phone')
            items['phone'].phone = self.phone
        self.items = list(items.values())
        px = int(SIZES[self.opt['size']] * ZOOM)
        theme = Gtk.IconTheme.get_default()
        for item in self.items:
            info = None
            if item.app and item.app.get_icon():
                info = theme.lookup_by_gicon(item.app.get_icon(), px, Gtk.IconLookupFlags.FORCE_SIZE)
            if item.key == 'phone':
                info = theme.lookup_icon('phone', px, Gtk.IconLookupFlags.FORCE_SIZE)
            try:
                item.pixbuf = info.load_icon() if info else item.windows[0].get_icon() if item.windows else \
                    theme.load_icon('application-x-executable', px, Gtk.IconLookupFlags.FORCE_SIZE)
            except GLib.Error:
                item.pixbuf = None
        self.place()
        return False

    # Everything is worked out as if the dock were at the bottom, as (along, down).
    def vertical(self):
        return self.opt['position'] in ('left', 'right')

    def xy(self, along, down):
        if not self.vertical():
            return along, down
        return (self.height - down if self.opt['position'] == 'left' else down), along

    def box(self, along, down, wide, tall):
        (x1, y1), (x2, y2) = self.xy(along, down), self.xy(along + wide, down + tall)
        return min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)

    def window_size(self):
        return (self.height, self.width) if self.vertical() else (self.width, self.height)

    def origin(self, thick=None):
        area, thick = self.monitor(), self.height if thick is None else thick
        if not self.vertical():
            return area.x + (area.width - self.width) // 2, area.y + area.height - thick
        x = area.x if self.opt['position'] == 'left' else area.x + area.width - thick
        return x, area.y + (area.height - self.width) // 2

    def monitor(self):
        d = Gdk.Display.get_default()
        return (d.get_primary_monitor() or d.get_monitor(0)).get_geometry()

    def layout(self):
        """(centre x, size) of each icon, growing near the mouse."""
        size = SIZES[self.opt['size']]
        gap = size * 0.22
        base = len(self.items) * (size + gap) - gap
        start = (self.width - base) / 2
        sizes = []
        for n in range(len(self.items)):
            s = size
            if self.opt['magnify'] and self.mouse is not None:
                d = abs(self.mouse - (start + n * (size + gap) + size / 2)) / (size * 2.2)
                if d < 1:
                    s = size * (1 + (ZOOM - 1) * math.cos(d * math.pi / 2) ** 2)
            sizes.append(s)
        total = sum(sizes) + gap * (len(sizes) - 1)
        x, out = (self.width - total) / 2, []
        for s in sizes:
            out.append((x + s / 2, s))
            x += s + gap
        return out, total

    def place(self):
        area, size = self.monitor(), SIZES[self.opt['size']]
        count = max(1, len(self.items))
        room = area.height if self.vertical() else area.width
        self.width = min(room, int(count * size * 1.22 + size * ZOOM * 3))       # length of the dock
        self.height = int(size * ZOOM + 52) + (230 if self.vertical() else 0)    # its depth, with room for names
        thick = 3 if self.hidden else self.height
        w, h = (thick, self.width) if self.vertical() else (self.width, thick)
        self.set_size_request(w, h)
        self.resize(w, h)
        self.move(*self.origin(thick))
        self.shape()
        self.queue_draw()
        GLib.idle_add(self.tell_windows)

    def shape(self):
        """Only the dock itself takes clicks; the empty space above lets them through."""
        if not self.get_window():
            return
        size = SIZES[self.opt['size']]
        if self.hidden:
            rect = (0, 0, 3, self.width) if self.vertical() else (0, 0, self.width, 3)
        else:
            total = self.layout()[1] + size * 0.6
            tall = int(size * (ZOOM if self.mouse is not None else 1) + 22)
            rect = self.box((self.width - total) / 2, self.height - tall, total, tall)
        self.input_shape_combine_region(cairo.Region(cairo.RectangleInt(*map(int, rect))))

    def tell_windows(self):
        """Lets minimize effects such as magic lamp aim at the right icon."""
        left, top = self.origin()
        size = SIZES[self.opt['size']]
        for item, (cx, s) in zip(self.items, self.layout()[0]):
            x, y, w, h = self.box(cx - size / 2, self.height - size - 12, size, size)
            for win in item.windows:
                win.set_icon_geometry(int(left + x), int(top + y), size, size)
        return False

    # ---- hiding ----
    def wanted_hidden(self):
        if self.mouse is not None or self.menu and self.menu.get_visible() or self.opt['hide'] == 'always':
            return False
        if self.opt['hide'] == 'auto':
            return True
        w = self.wnck.get_active_window()
        if not w or w.is_minimized() or w.get_window_type() == Wnck.WindowType.DESKTOP or w.get_name() == 'MM Dock':
            return False
        x, y, ww, wh = w.get_geometry()
        area, size = self.monitor(), SIZES[self.opt['size']]
        total = self.layout()[1]
        if self.vertical():
            top = area.y + (area.height - total) / 2
            near = x < area.x + size + 20 if self.opt['position'] == 'left' else x + ww > area.x + area.width - size - 20
            return near and y < top + total and y + wh > top
        left = area.x + (area.width - total) / 2
        return y + wh > area.y + area.height - size - 20 and x < left + total and x + ww > left

    def pointer_left(self):
        """A menu can swallow the "mouse left" event, so look where the pointer really is."""
        if self.mouse is None or not self.get_window() or (self.menu and self.menu.get_visible()):
            return
        pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
        _, x, y, _ = self.get_window().get_device_position(pointer)
        if not (0 <= x < self.get_window().get_width() and 0 <= y < self.get_window().get_height()):
            self.mouse = None
            self.shape()
            self.queue_draw()

    def update_hide(self):
        self.pointer_left()
        hide = self.wanted_hidden()
        if hide != self.hidden:
            self.hidden = hide
            self.place()
        return True

    # ---- drawing ----
    def draw(self, _, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.hidden or not self.items:
            return
        size = SIZES[self.opt['size']]
        layout, total = self.layout()
        colour = accent()
        floor = self.height - 8
        w, h = total + size * 0.5, size + 18
        x, y, wide, tall = self.box((self.width - w) / 2, floor - h, w, h)
        r = min(16 * self.curve(), min(wide, tall) / 2)
        cr.new_sub_path()
        for cx, cy, a in ((x + wide - r, y + r, -90), (x + wide - r, y + tall - r, 0),
                          (x + r, y + tall - r, 90), (x + r, y + r, 180)):
            cr.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
        cr.close_path()
        style = self.opt['style']
        glass = cairo.LinearGradient(0, y, 0, y + tall)
        strong = {'glass': (0.72, 0.86), 'solid': (1, 1), 'clear': (0.16, 0.24)}.get(style, (0.72, 0.86))
        glass.add_color_stop_rgba(0, 0.08, 0.09, 0.15, strong[0])
        glass.add_color_stop_rgba(1, 0.08, 0.09, 0.15, strong[1])
        cr.set_source(glass)
        cr.fill_preserve()
        cr.save()                                     # a soft glow from both ends
        cr.clip_preserve()
        ends = ((x, y), (x + wide, y + tall)) if self.vertical() else ((x, y + tall), (x + wide, y + tall))
        for (cx, cy), tint in zip(ends, (colour, (1.0, 0.48, 0.71))):
            glow = cairo.RadialGradient(cx, cy, 0, cx, cy, w * 0.45)
            glow.add_color_stop_rgba(0, *tint, self.theme_value('glow', 0) * (0.34 if style != 'clear' else 0.16))
            glow.add_color_stop_rgba(1, *tint, 0)
            cr.set_source(glow)
            cr.paint()
        cr.restore()
        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.stroke()
        hovered = None
        for item, (cx, s) in zip(self.items, layout):
            ix, iy, _, _ = self.box(cx - s / 2, floor - 11 - s, s, s)
            if item.pixbuf:
                cr.save()
                cr.translate(ix, iy)
                cr.scale(s / item.pixbuf.get_width(), s / item.pixbuf.get_height())
                Gdk.cairo_set_source_pixbuf(cr, item.pixbuf, 0, 0)
                cr.paint()
                cr.restore()
            if item.windows:
                active = any(win.is_active() for win in item.windows)
                cr.set_source_rgb(*colour)
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                cr.set_line_width(4)
                half = 7 if active else 0.1
                cr.move_to(*self.xy(cx - half, floor - 5))
                cr.line_to(*self.xy(cx + half, floor - 5))
                cr.stroke()
            if self.mouse is not None and abs(self.mouse - cx) <= s / 2:
                hovered = (item, cx, s)
        if hovered:
            item, cx, s = hovered
            cr.select_font_face('Ubuntu', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(13)
            name = item.name()[:30]
            tw = cr.text_extents(name).x_advance
            ix, iy, _, _ = self.box(cx - s / 2, floor - 11 - s, s, s)
            if self.vertical():
                tx = ix + s + 20 if self.opt['position'] == 'left' else ix - tw - 20
                ty = iy + s / 2 + 5
            else:
                tx = max(10, min(cx - tw / 2, self.width - tw - 10))
                ty = floor - 11 - s - 10
            cr.set_source_rgba(0.10, 0.11, 0.25, 0.95)
            left, top, long = tx - 11, ty - 16, tw + 22
            cr.new_sub_path()
            cr.arc(left + long - 11.5, top + 11.5, 11.5, -math.pi / 2, math.pi / 2)
            cr.arc(left + 11.5, top + 11.5, 11.5, math.pi / 2, 3 * math.pi / 2)
            cr.close_path()
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(tx, ty)
            cr.show_text(name)

    def theme_value(self, key, usual):
        try:
            with open(HOME + '/.config/mm-theme.json') as f:
                return max(0, json.load(f)[key] / 100)
        except (OSError, ValueError, KeyError, TypeError):
            return usual

    def curve(self):
        return min(3, self.theme_value('curve', 1))

    # ---- mouse ----
    def move_mouse(self, _, event):
        self.mouse = event.y if self.vertical() else event.x
        if self.hidden:
            self.hidden = False
            self.place()
        self.shape()
        self.queue_draw()

    def leave(self, _, event):
        if event.mode == Gdk.CrossingMode.NORMAL:
            self.mouse = None
            self.shape()
            self.queue_draw()

    def at(self, x):
        for item, (cx, s) in zip(self.items, self.layout()[0]):
            if abs(x - cx) <= s / 2 + 4:
                return item
        return None

    def launch(self, item):
        if item.app:
            item.app.launch([], None)

    def send_files(self):
        serial = self.phone['serial']
        d = Gtk.FileChooserDialog(title='Send to phone', action=Gtk.FileChooserAction.OPEN, select_multiple=True)
        d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Send', Gtk.ResponseType.OK)
        paths = d.get_filenames() if d.run() == Gtk.ResponseType.OK else []
        d.destroy()
        if paths:
            threading.Thread(target=mm_phone.send, args=(serial, paths), daemon=True).start()

    def activate(self, item, when):
        if item.key == 'phone':
            return mm_phone.mirror(item.phone['serial'])
        if not item.windows:
            return self.launch(item)
        active = [w for w in item.windows if w.is_active()]
        if active and len(item.windows) == 1:
            return active[0].minimize()
        n = (item.windows.index(active[0]) + 1) % len(item.windows) if active else 0
        item.windows[n].activate(when)

    def click(self, _, event):
        item = self.at(event.y if self.vertical() else event.x)
        if event.button == 3:
            return self.popup(item, event)
        if item and event.button == 2:
            self.launch(item)
        elif item:
            self.activate(item, event.time)

    def pin(self, item, on):
        pins = self.opt['pins']
        if on and item.key not in pins:
            pins.append(item.key)
        elif not on and item.key in pins:
            pins.remove(item.key)
        self.save()
        self.reload()

    def shift(self, item, step):
        pins = self.opt['pins']
        i = pins.index(item.key)
        j = max(0, min(len(pins) - 1, i + step))
        pins[i], pins[j] = pins[j], pins[i]
        self.save()
        self.reload()

    def popup(self, item, event):
        menu = self.menu = Gtk.Menu()

        def add(title, action, into=menu):
            entry = Gtk.MenuItem(label=title)
            entry.connect('activate', lambda *_: action())
            into.append(entry)

        if item and item.key == 'phone':
            add(item.name(), lambda: None)
            add('Mirror screen', lambda: mm_phone.mirror(item.phone['serial']))
            add('Send files…', self.send_files)
            menu.append(Gtk.SeparatorMenuItem())
        elif item:
            for w in item.windows:
                add(w.get_name()[:50], lambda w=w: w.activate(Gtk.get_current_event_time()))
            if item.app:
                add('New window', lambda: self.launch(item))
                if item.key in self.opt['pins']:
                    add('Move left', lambda: self.shift(item, -1))
                    add('Move right', lambda: self.shift(item, 1))
                    add('Unpin from dock', lambda: self.pin(item, False))
                else:
                    add('Pin to dock', lambda: self.pin(item, True))
            if item.windows:
                add('Close', lambda: [w.close(Gtk.get_current_event_time()) for w in item.windows])
            menu.append(Gtk.SeparatorMenuItem())

        def choose(title, key, choices):
            parent, sub, group = Gtk.MenuItem(label=title), Gtk.Menu(), None
            for name, value in choices:
                radio = Gtk.RadioMenuItem.new_with_label_from_widget(group, name)
                group = group or radio
                radio.set_active(self.opt[key] == value)
                radio.connect('toggled', lambda r, v=value: r.get_active() and self.put(key, v))
                sub.append(radio)
            parent.set_submenu(sub)
            menu.append(parent)

        if mm:
            parent, sub = Gtk.MenuItem(label='Mode (now: %s)' % mm.extras()['mode'].title()), Gtk.Menu()
            for m in ('work', 'movie', 'game', 'night', 'normal'):
                add(m.title(), lambda m=m: subprocess.Popen(
                    ['/usr/bin/python3', LIB + '/mm_modes.py', m], start_new_session=True), sub)
            parent.set_submenu(sub)
            menu.append(parent)
        for title, script in (('Task manager', 'mm_tasks.py'), ('Quick settings', 'mm_quick.py')):
            add(title, lambda s=script: subprocess.Popen(['/usr/bin/python3', LIB + '/' + s], start_new_session=True), menu)
        choose('Dock size', 'size', [(n.title(), n) for n in SIZES])
        choose('Position', 'position', [('Bottom', 'bottom'), ('Left', 'left'), ('Right', 'right')])
        choose('Style', 'style', [('Glass', 'glass'), ('Solid', 'solid'), ('Clear', 'clear')])
        choose('Hiding', 'hide', HIDE)
        zoom = Gtk.CheckMenuItem(label='Magnify on hover')
        zoom.set_active(self.opt['magnify'])
        zoom.connect('toggled', lambda i: self.put('magnify', i.get_active()))
        menu.append(zoom)
        menu.attach_to_widget(self, None)
        menu.show_all()
        menu.popup_at_pointer(event)

    def put(self, key, value):
        self.opt[key] = value
        self.save()
        self.reload()

if __name__ == '__main__':
    Dock()
    Gtk.main()
