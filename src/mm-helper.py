#!/usr/bin/env python3
"""One small background program for weather, reminders and the photo frame."""
import ctypes, ctypes.util, fcntl, glob, os, random, shutil, subprocess, sys, threading, time, urllib.parse, urllib.request, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib
import cairo
import mm_common as mm
import mm_daily
import mm_care

SOUND = '/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga'

# ---------------- weather ----------------
def get(url, query):
    with urllib.request.urlopen(url + '?' + urllib.parse.urlencode(query), timeout=15) as r:
        return json.load(r)

def fetch_weather(force=False):
    opt, old = mm.extras(), mm.read_json(mm.WEATHER, {})
    city = opt['city'].strip()
    if not opt['weather'] or not city:
        return 'Type your city under Customize.'
    same = old.get('city') == city and old.get('unit') == opt['unit']
    if same and not force and time.time() - old.get('at', 0) < 1800:
        return 'ok'
    if same and 'lat' in old:
        lat, lon = old['lat'], old['lon']
    else:
        found = get('https://geocoding-api.open-meteo.com/v1/search', {'name': city, 'count': 1}).get('results')
        if not found:
            return 'No place called “%s” was found.' % city
        lat, lon = found[0]['latitude'], found[0]['longitude']
    now = get('https://api.open-meteo.com/v1/forecast', {
        'latitude': lat, 'longitude': lon, 'current': 'temperature_2m,weather_code',
        'temperature_unit': opt['unit']})['current']
    mm.write_json(mm.WEATHER, {'city': city, 'unit': opt['unit'], 'lat': lat, 'lon': lon,
                               'temp': now['temperature_2m'], 'code': now['weather_code'], 'at': time.time()})
    return 'ok'

# ---------------- idle time (X11) ----------------
class _Info(ctypes.Structure):
    _fields_ = [('window', ctypes.c_ulong), ('state', ctypes.c_int), ('kind', ctypes.c_int),
                ('since', ctypes.c_ulong), ('idle', ctypes.c_ulong), ('events', ctypes.c_ulong)]

def idle_reader():
    """A function giving seconds since the last key or mouse movement, or None."""
    try:
        x = ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
        s = ctypes.CDLL(ctypes.util.find_library('Xss') or 'libXss.so.1')
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        s.XScreenSaverAllocInfo.restype = ctypes.POINTER(_Info)
        s.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_Info)]
        display = x.XOpenDisplay(None)
        info = s.XScreenSaverAllocInfo()
        if not display or not info:
            return None
        root = x.XDefaultRootWindow(display)
        def idle():
            s.XScreenSaverQueryInfo(display, root, info)
            return info.contents.idle / 1000
        return idle
    except (OSError, AttributeError):
        return None

def frame_monitor():
    d = Gdk.Display.get_default()
    for i in range(d.get_n_monitors()):
        if not d.get_monitor(i).is_primary() and d.get_n_monitors() > 1:
            return d.get_monitor(i).get_geometry()
    return d.get_monitor(0).get_geometry()

def busy(area):
    """Watching or listening: leave the screen alone."""
    if mm.extras()['mode'] in ('movie', 'game') or mm_daily.gaming():
        return True
    if shutil.which('playerctl'):
        out = subprocess.run(['playerctl', '-a', 'status'], capture_output=True, text=True, timeout=3).stdout
        if 'Playing' in out:
            return True
    try:
        gi.require_version('Wnck', '3.0')
        from gi.repository import Wnck
        screen = Wnck.Screen.get_default()
        screen.force_update()
        for w in screen.get_windows():
            x, y, ww, wh = w.get_geometry()
            if w.is_fullscreen() and not w.is_minimized() and area.x <= x + ww / 2 < area.x + area.width:
                return True
    except (ValueError, ImportError):
        pass
    return False

def pictures(folder):
    found = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        found += [os.path.join(root, n) for n in names if n.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))]
        if len(found) > 3000:
            break
    random.shuffle(found)
    return found

class Frame(Gtk.Window):
    def __init__(self, files, area):
        super().__init__(title='MM Photo frame')
        opt = mm.extras()
        self.files, self.n, self.now, self.before, self.mix = files, 0, None, None, 1.0
        self.clock = opt['frameclock']
        self.w, self.h = area.width, area.height
        self.set_decorated(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.stick()
        self.set_size_request(area.width, area.height)
        self.move(area.x, area.y)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect('button-press-event', lambda *_: self.destroy())
        self.connect('draw', self.draw)
        self.next()
        self.show_all()
        self.timers = [GLib.timeout_add_seconds(max(5, opt['seconds']), self.next)]
        self.connect('destroy', lambda *_: [GLib.source_remove(t) for t in self.timers])

    def next(self):
        for _ in range(len(self.files)):
            path = self.files[self.n % len(self.files)]
            self.n += 1
            try:
                picture = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, self.w, self.h, True)
                self.before, self.now = self.now, picture.apply_embedded_orientation()
                self.mix = 0.0
                GLib.timeout_add(50, self.fade)
                break
            except GLib.Error:
                continue
        return True

    def fade(self):
        self.mix = min(1.0, self.mix + 0.08)
        self.queue_draw()
        return self.mix < 1.0

    def draw(self, _, cr):
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
        for picture, alpha in ((self.before, 1 - self.mix), (self.now, self.mix)):
            if picture and alpha > 0:
                Gdk.cairo_set_source_pixbuf(cr, picture, (self.w - picture.get_width()) / 2,
                                            (self.h - picture.get_height()) / 2)
                cr.paint_with_alpha(alpha)
        if self.clock:
            cr.select_font_face('Quicksand', 0, 0)
            line = ' · '.join(x for x in (time.strftime('%A %d %B'), mm.weather_line()) if x)
            for text, size, y in ((time.strftime('%H:%M'), self.h * 0.09, self.h * 0.89),
                                  (line, self.h * 0.026, self.h * 0.945)):
                cr.set_font_size(size)
                for offset, shade in ((3, 0), (0, 1)):
                    cr.set_source_rgba(shade, shade, shade, 0.9)
                    cr.move_to(self.w * 0.04 + offset, y + offset)
                    cr.show_text(text)
        return True

# ---------------- reminders ----------------
class Alert(Gtk.Window):
    def __init__(self, item, area):
        super().__init__(title='MM Reminder', type_hint=Gdk.WindowTypeHint.DIALOG)
        self.set_keep_above(True)
        self.set_decorated(False)
        self.stick()
        self.set_default_size(520, 230)
        self.move(area.x + (area.width - 520) // 2, area.y + (area.height - 230) // 2)
        style = Gtk.CssProvider()
        style.load_from_data(b'window.mm-alert { background: #0d1820; border: 3px solid #ffd27a; }'
                             b'.mm-alert label { color: #ffffff; } .mm-alert .big { font-size: 30px; font-weight: bold; }'
                             b'.mm-alert button { background: #1c303c; border-radius: 14px; padding: 8px 22px; }')
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.get_style_context().add_class('mm-alert')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, border_width=24)
        big = Gtk.Label(label=item['text'], wrap=True, max_width_chars=28)
        big.get_style_context().add_class('big')
        box.pack_start(big, True, True, 0)
        box.add(Gtk.Label(label=mm.when_words(item['at'])))
        row = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        for title, again in (('Snooze 5 min', 300), ('Done', 0)):
            b = Gtk.Button(label=title)
            b.connect('clicked', lambda _, s=again: (s and mm.add_reminder(item['text'], int(time.time()) + s),
                                                     self.destroy()))
            row.add(b)
        box.add(row)
        self.add(box)
        self.show_all()

class Helper:
    def __init__(self):
        self.frame, self.idle, self.fetching = None, idle_reader(), False
        GLib.timeout_add_seconds(2, self.tick_reminders)
        GLib.timeout_add_seconds(3, self.tick_frame)
        GLib.timeout_add_seconds(60, self.tick_weather)
        self.tick_weather()
        self.daily = mm_daily.Daily(self.idle, mm_care.weekly_backup)

    def tick_weather(self):
        def run():
            try:
                fetch_weather()
            except Exception as e:                     # offline: try again next minute
                print('Weather:', e)
            self.fetching = False
        if mm.extras()['weather'] and not self.fetching:
            self.fetching = True
            threading.Thread(target=run, daemon=True).start()
        return True

    def tick_reminders(self):
        if mm.extras()['reminders']:
            for item in mm.reminders():
                if item['at'] <= time.time():
                    mm.remove_reminder(item)
                    if self.frame:
                        self.frame.destroy()
                    Alert(item, frame_monitor())
                    if os.path.exists(SOUND) and shutil.which('paplay'):
                        subprocess.Popen(['paplay', SOUND])
        return True

    def tick_frame(self):
        opt = mm.extras()
        if not self.idle:
            return False
        idle = self.idle()
        if self.frame:
            if not opt['frame'] or idle < 3:
                self.frame.destroy()
        elif opt['frame'] and idle >= opt['idle'] * 60:
            area = frame_monitor()
            if not busy(area):
                files = pictures(opt['folder'])
                if files:
                    self.frame = Frame(files, area)
                    self.frame.connect('destroy', lambda *_: setattr(self, 'frame', None))
        return True

def show_frame():
    """The photo frame on request; any key or mouse movement afterwards closes it."""
    files = pictures(mm.extras()['folder'])
    if not files:
        return
    frame, idle = Frame(files, frame_monitor()), idle_reader()
    frame.connect('destroy', Gtk.main_quit)
    started = time.monotonic()
    def watch():
        if idle and time.monotonic() - started > 2 and idle() < 1:
            frame.destroy()
            return False
        return True
    GLib.timeout_add(500, watch)
    Gtk.main()

def main():
    if '--frame' in sys.argv:
        return show_frame()
    os.makedirs(mm.HOME + '/.cache', exist_ok=True)
    lock = open(mm.HOME + '/.cache/mm-helper.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                        # already running
    Helper()
    Gtk.main()

if __name__ == '__main__':
    main()
