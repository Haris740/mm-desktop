#!/usr/bin/env bash
# TV clock and visualizer. Install: bash mint-tv.sh    Remove: bash mint-tv.sh undo
set -e
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
app="$HOME/.config/tv-stage.py"
menu="$HOME/.local/share/applications/tv-stage.desktop"
stop() { pkill -f "python3 .*tv-stage.py" || true; }

if [ "${1:-}" = "undo" ]; then
  stop
  rm -f "$app" "$menu" "$HOME/.config/tv-stage.json" "$HOME/.config/autostart/tv-stage.desktop"
  echo "Removed."
  exit 0
fi

sudo apt install -y python3-gi python3-gi-cairo python3-cairo python3-numpy gir1.2-gtk-3.0 gir1.2-pango-1.0 pulseaudio-utils playerctl fonts-quicksand
mkdir -p "$(dirname "$app")" "$(dirname "$menu")"
cat > "$app" <<'PY'
#!/usr/bin/env python3
"""TV clock and music visualizer. Right-click the screen for options."""
import functools, importlib.util, json, math, os, random, subprocess, sys, threading, time
import numpy as np
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Pango, PangoCairo
import cairo

sys.path.insert(0, os.environ.get('MM_LIB', '/usr/lib/mm-desktop'))
try:
    import mm_common as mm                        # weather and reminders
except ImportError:
    mm = None

# ---- make it yours: colours (red, green, blue from 0 to 1) and font ----
WHITE, TEAL, GOLD, INK = (0.93, 0.96, 1), (0.50, 0.85, 0.82), (1, 0.82, 0.48), (0.04, 0.07, 0.16)
FONT = 'Quicksand'
BARS = 72
# colour themes: (main colour, accent colour). Add your own here.
THEMES = {'Teal and gold': (TEAL, GOLD),
          'Cyan and pink': ((0.35, 0.90, 1.0), (1, 0.45, 0.75)),
          'Violet and mint': ((0.70, 0.60, 1.0), (0.55, 1.0, 0.80)),
          'Green': ((0.35, 0.95, 0.55), (0.80, 1.0, 0.60)),
          'Sunset orange': ((1, 0.50, 0.40), (1, 0.68, 0.30)),
          'Ice white': ((0.75, 0.86, 1.0), (0.96, 0.98, 1.0))}

CONFIG = os.path.expanduser('~/.config/tv-stage.json')
CARD = os.path.expanduser('~/.cache/night-lyrics.json')
AUTOSTART = os.path.expanduser('~/.config/autostart/tv-stage.desktop')
DEFAULTS = {'style': 'ring', 'background': 'desktop', 'size': 'medium', 'strength': 'normal',
            'pulse': True, 'glow': True, 'particles': True,
            'theme': 'Teal and gold', 'hours': 24, 'meridian': True,
            'date': True, 'song': True, 'lyrics': True, 'source': 'card', 'awake': False,
            'ontop': False, 'monitor': -1}

# ---------------- sound ----------------
class Audio:
    """Listens to what the PC is playing (not the microphone)."""
    RATE, N = 44100, 2048

    def __init__(self):
        self.buf = np.zeros(self.N, np.float32)
        self.bars = np.zeros(BARS)
        self.beat, self.avg, self.peak = 0.0, 1e-6, 1e-3
        edges = np.geomspace(40, 12000, BARS + 1) * self.N / self.RATE
        self.bins = [(int(a), max(int(a) + 1, int(b))) for a, b in zip(edges, edges[1:])]
        threading.Thread(target=self.listen, daemon=True).start()

    @staticmethod
    def sink():
        try:
            return subprocess.run(['pactl', 'get-default-sink'], capture_output=True,
                                  text=True, timeout=1).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ''

    def listen(self):
        while True:
            sink = self.sink()   # follow the output, e.g. when you switch to the TV speakers
            cmd = ['parec', '--device=' + (sink + '.monitor' if sink else '@DEFAULT_MONITOR@'),
                   '--format=s16le', '--rate=%d' % self.RATE, '--channels=1', '--latency-msec=30']
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                time.sleep(3)
                continue
            checked = time.monotonic()
            while True:
                data = proc.stdout.read(1024)
                if not data:
                    break
                x = np.frombuffer(data[:len(data) // 2 * 2], np.int16).astype(np.float32) / 32768
                self.buf = np.concatenate((self.buf, x))[-self.N:]
                if time.monotonic() - checked > 3:
                    checked = time.monotonic()
                    if self.sink() != sink:
                        break
            proc.kill()
            proc.wait()
            self.buf = np.zeros(self.N, np.float32)
            time.sleep(1)

    def update(self, strength):
        spec = np.abs(np.fft.rfft(self.buf * np.hanning(self.N))) / self.N
        raw = np.array([spec[a:b].max() for a, b in self.bins])
        raw *= np.linspace(1, 3.5, BARS)          # lift the quieter high notes
        self.peak = max(raw.max(), self.peak * 0.995, 0.004)
        level = np.clip(raw / self.peak, 0, 1) ** 0.8
        self.bars = np.maximum(level, self.bars * 0.82)

        bass = float(spec[2:8].mean())            # about 40 to 160 Hz
        hit = max(0.0, bass / (self.avg + 1e-6) - 1.25) if bass > 0.002 else 0.0
        self.avg = self.avg * 0.93 + bass * 0.07
        self.beat = max(min(1.0, hit * strength), self.beat * 0.84)

# ---------------- song and lyrics (reuses the desktop player) ----------------
class Song:
    def __init__(self):
        self.title = self.artist = ''
        self.lines, self.position, self.stamp, self.playing = [], 0.0, 0.0, False
        self.lib = None
        self.card_time, self.card_data = 0, {}
        path = os.path.expanduser('~/.config/night-player.py')
        try:
            spec = importlib.util.spec_from_file_location('night_player', path)
            self.lib = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.lib)
        except Exception as e:
            self.lib = None
            print('Song info off, desktop player not found:', e)
        if self.lib:
            threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        track = None
        while True:
            try:
                found = self.lib.players()
                live = [p for p in found if p['status'] == 'Playing'] or found
                if not live:
                    track, self.title, self.artist, self.lines, self.playing = None, '', '', [], False
                else:
                    p = live[0]
                    self.position, self.stamp = self.lib.number(p['position']), time.monotonic()
                    self.playing = p['status'] == 'Playing'
                    now = (p['title'], p['artist'])
                    if now != track:
                        track, self.lines = now, []
                        self.title, self.artist = now
                        length = self.lib.number(p['mpris:length'])
                        threading.Thread(target=self.fetch, args=(now, length), daemon=True).start()
            except Exception as e:
                print('Song info:', e)
            time.sleep(0.7)

    def fetch(self, track, length):
        try:
            got = self.lib.find_lyrics(track[0], track[1], length)
        except Exception:
            return
        if got and isinstance(got[0], list):      # several versions: take the first
            got = got[0]
        if (self.title, self.artist) == track:
            self.lines = got

    def lyric(self, follow):
        now = self.position + (time.monotonic() - self.stamp if self.playing else 0)
        lines = self.lines
        shared = self.card() if follow else None
        if shared:
            lines, now = shared['lines'], now + shared.get('offset', 0)
        i = -1
        for n, (at, _) in enumerate(lines):
            if at <= now:
                i = n
        pick = lambda n: lines[n][1] if 0 <= n < len(lines) else ''
        return (pick(i), pick(i + 1)) if lines else ('', '')

    def card(self):
        """What the desktop card is showing, including its version and timing fix."""
        try:
            stat = os.stat(CARD)
            if stat.st_mtime_ns != self.card_time:
                with open(CARD) as f:
                    self.card_data = json.load(f)
                self.card_time = stat.st_mtime_ns
        except (OSError, ValueError):
            return None
        d = self.card_data
        same = (d.get('title'), d.get('artist')) == (self.title, self.artist)
        return d if same and d.get('lines') else None

# ---------------- drawing helpers ----------------
@functools.lru_cache(maxsize=64)
def label(text, px, colour, bold=False, maxw=0, light=False):
    """Text drawn once into its own picture, with a soft shadow."""
    probe = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1)
    def layout(cr):
        lay = PangoCairo.create_layout(cr)
        desc = Pango.FontDescription(FONT)
        desc.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.LIGHT if light else Pango.Weight.NORMAL)
        desc.set_absolute_size(px * Pango.SCALE)
        lay.set_font_description(desc)
        lay.set_text(text, -1)
        if maxw:
            lay.set_width(maxw * Pango.SCALE)
            lay.set_ellipsize(Pango.EllipsizeMode.END)
            lay.set_alignment(Pango.Alignment.CENTER)
        return lay
    w, h = layout(cairo.Context(probe)).get_pixel_size()
    w, off = (maxw or w), max(2, int(px * 0.02))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w + off * 2, h + off * 2)
    cr = cairo.Context(surf)
    lay = layout(cr)
    for dx, col, a in ((off, INK, 0.65), (0, colour, 1)):
        cr.set_source_rgba(*col, a)
        cr.move_to(dx, dx)
        PangoCairo.show_layout(cr, lay)
    return surf

def stamp(cr, surf, cx, cy, scale=1.0):
    cr.save()
    cr.translate(cx, cy)
    cr.scale(scale, scale)
    cr.set_source_surface(surf, -surf.get_width() / 2, -surf.get_height() / 2)
    cr.get_source().set_filter(cairo.FILTER_BILINEAR)
    cr.paint()
    cr.restore()

def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))

# ---------------- the screen ----------------
class Stage(Gtk.Window):
    def __init__(self):
        super().__init__(title='TV stage')
        self.opt = dict(DEFAULTS)
        try:
            self.opt.update(json.load(open(CONFIG)))
        except (OSError, ValueError):
            pass
        self.audio, self.song = Audio(), Song()
        self.sparks, self.phase, self.cool, self.cookie = [], 0.0, 0, None
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.stick()
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect('button-press-event', self.click)
        self.connect('draw', self.draw)
        self.connect('destroy', Gtk.main_quit)
        self.place()
        screen.connect('monitors-changed', lambda *_: self.place())
        self.show_all()
        self.stacking()
        self.make_glow()
        GLib.timeout_add(33, self.tick)           # 30 frames a second
        GLib.timeout_add(2000, self.stay_awake)

    def colours(self):
        return THEMES.get(self.opt['theme'], THEMES['Teal and gold'])

    def make_glow(self):
        self.glow = cairo.ImageSurface(cairo.FORMAT_ARGB32, 192, 108)
        g = cairo.Context(self.glow)
        fade = cairo.RadialGradient(96, 54, 10, 96, 54, 110)
        fade.add_color_stop_rgba(0, *self.colours()[0], 0)
        fade.add_color_stop_rgba(1, *self.colours()[0], 0.85)
        g.set_source(fade)
        g.paint()

    def place(self):
        d = Gdk.Display.get_default()
        n = d.get_n_monitors()
        i = self.opt['monitor']
        if not 0 <= i < n:                        # pick the screen that is not the main one
            i = next((k for k in range(n) if not d.get_monitor(k).is_primary()), 0)
        r = d.get_monitor(i).get_geometry()
        self.set_size_request(r.width, r.height)
        self.resize(r.width, r.height)
        self.move(r.x, r.y)

    def stacking(self):
        self.set_keep_above(self.opt['ontop'])
        self.set_keep_below(not self.opt['ontop'])

    def tick(self):
        self.audio.update({'gentle': 0.6, 'normal': 1.0, 'strong': 1.8}[self.opt['strength']])
        self.phase += 0.05 + self.audio.beat * 0.12
        self.queue_draw()
        return True

    def draw(self, _, cr):
        o, beat, bars = self.opt, self.audio.beat, self.audio.bars
        W, H = self.get_allocated_width(), self.get_allocated_height()
        main, accent = self.colours()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(*INK, {'desktop': 0, 'dim': 0.55, 'black': 1}[o['background']])
        if o['background'] == 'black':
            cr.set_source_rgba(0, 0, 0, 1)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        if o['glow'] and beat > 0.05:
            cr.save()
            cr.scale(W / 192, H / 108)
            cr.set_source_surface(self.glow, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_FAST)
            cr.paint_with_alpha(min(0.7, beat * 0.7))
            cr.restore()

        ring = o['style'] == 'ring'
        cx, cy = W / 2, H * (0.42 if ring else 0.33)
        size = {'small': 0.8, 'medium': 1.0, 'large': 1.2}[o['size']]
        twelve = o['hours'] == 12
        now = time.strftime('%I:%M') if twelve else time.strftime('%H:%M')
        clock = label(now, int(H * (0.19 if ring else 0.32) * size), WHITE, light=True)
        scale = 1 + (beat * 0.14 if o['pulse'] else 0)

        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        if ring:
            R = H * 0.27 * (1 + (beat * 0.04 if o['pulse'] else 0))
            glass = cairo.RadialGradient(cx, cy - R * 0.55, R * 0.1, cx, cy, R)   # a lit glass disc
            glass.add_color_stop_rgba(0, *main, 0.30)
            glass.add_color_stop_rgba(0.55, *INK, 0.55)
            glass.add_color_stop_rgba(1, 0.55, 0.49, 1.0, 0.36)
            cr.set_source(glass)
            cr.arc(cx, cy, R - H * 0.012, 0, 2 * math.pi)
            cr.fill()
            cr.set_line_width(2 * math.pi * R / (BARS * 2) * 0.55)
            both = np.concatenate((bars[::1], bars[::-1]))   # mirrored left and right
            for k, v in enumerate(both[::1]):
                a = math.pi / 2 + (k + 0.5) * 2 * math.pi / len(both)
                c, s = math.cos(a), math.sin(a)
                cr.set_source_rgba(*mix(main, accent, float(v)), 0.95)
                cr.move_to(cx + c * R, cy + s * R)
                cr.line_to(cx + c * (R + 4 + v * H * 0.11), cy + s * (R + 4 + v * H * 0.11))
                cr.stroke()
        elif o['style'] == 'bars':
            step = W * 0.9 / BARS
            cr.set_line_width(step * 0.6)
            for k, v in enumerate(bars):
                x = W * 0.05 + (k + 0.5) * step
                cr.set_source_rgba(*mix(main, accent, float(v)), 0.95)
                cr.move_to(x, H * 0.96)
                cr.line_to(x, H * 0.96 - v * H * 0.21)
                cr.stroke()
        else:                                     # waves
            bands = (bars[:12].mean(), bars[12:40].mean(), bars[40:].mean())
            for n, (v, col) in enumerate(zip(bands, (mix(main, INK, 0.45), main, accent))):
                base = H * (0.83 + n * 0.045)
                amp = H * (0.012 + v * 0.085)
                cr.move_to(0, H)
                for x in range(0, W + 24, 24):
                    y = base + amp * math.sin(x / W * (6 + n * 3) * math.pi + self.phase * (1 + n * 0.6))
                    cr.line_to(x, y)
                cr.line_to(W, H)
                cr.close_path()
                cr.set_source_rgba(*col, 0.55)
                cr.fill()

        if o['particles']:
            self.cool = max(0, self.cool - 1)
            if beat > 0.45 and not self.cool:
                self.cool = 6
                for _ in range(36):
                    a, v = random.random() * 2 * math.pi, H * random.uniform(0.008, 0.022)
                    start = H * 0.27 if ring else H * 0.12
                    self.sparks.append([cx + math.cos(a) * start, cy + math.sin(a) * start,
                                        math.cos(a) * v, math.sin(a) * v, 1.0,
                                        random.choice((main, accent, WHITE))])
            for p in self.sparks:
                p[0] += p[2]; p[1] += p[3]; p[2] *= 0.95; p[3] *= 0.95; p[4] -= 0.035
                if p[4] > 0:
                    cr.set_source_rgba(*p[5], p[4])
                    cr.arc(p[0], p[1], 2 + p[4] * H * 0.004, 0, 2 * math.pi)
                    cr.fill()
            self.sparks = [p for p in self.sparks if p[4] > 0]

        stamp(cr, clock, cx, cy - (H * 0.02 if ring else 0), scale)
        if twelve and o['meridian']:
            half = 'AM' if time.localtime().tm_hour < 12 else 'PM'
            tag = label(half, int(H * (0.035 if ring else 0.06)), accent, bold=True)
            if ring:      # above the time, inside the circle
                stamp(cr, tag, cx, cy - H * 0.15)
            else:         # beside the time
                stamp(cr, tag, cx + clock.get_width() * scale / 2 + tag.get_width() / 2 + H * 0.015,
                      cy + H * 0.07 * size)
        if o['date']:
            text = time.strftime('%A, %d %B')
            sky = mm.weather_line() if mm else ''
            if sky and not ring:
                text += '  ·  ' + sky
            stamp(cr, label(text, int(H * (0.033 if ring else 0.045)), accent), cx,
                  cy + H * (0.11 if ring else 0.20 * size))
            if sky and ring:                  # its own line, so it stays inside the circle
                stamp(cr, label(sky, int(H * 0.027), mix(WHITE, main, 0.4)), cx, cy + H * 0.16)

        top = H * (0.85 if ring else 0.645)
        line, coming = self.song.lyric(o['source'] == 'card') if o['lyrics'] else ('', '')
        has_song = o['song'] and self.song.title
        if has_song or line or coming:            # soft panel so words stay readable
            x, y, w, h, r = W * 0.16, top - H * 0.033, W * 0.68, H * (0.105 + (0.05 if has_song else 0)), H * 0.03
            if not (line or coming):
                h = H * 0.066
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
            cr.close_path()
            glass = cairo.LinearGradient(x, y, x + w, y + h)
            glass.add_color_stop_rgba(0, *main, 0.26)
            glass.add_color_stop_rgba(0.5, *INK, 0.52)
            glass.add_color_stop_rgba(1, 1.0, 0.48, 0.71, 0.24)
            cr.set_source(glass)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.20)
            cr.set_line_width(1.5)
            cr.stroke()
        wide = int(W * 0.64)
        if o['song'] and self.song.title:
            name = self.song.title + ('  ·  ' + self.song.artist if self.song.artist else '')
            stamp(cr, label(name, int(H * 0.028), accent, bold=True, maxw=wide), cx, top)
            top += H * 0.05
        if o['lyrics']:
            if line:
                stamp(cr, label(line, int(H * 0.04), WHITE, bold=True, maxw=wide), cx, top)
            if coming:
                stamp(cr, label(coming, int(H * 0.026), mix(WHITE, main, 0.5), maxw=wide), cx, top + H * 0.05)
        return True

    # ---- options ----
    def save(self):
        with open(CONFIG, 'w') as f:
            json.dump(self.opt, f, indent=2)

    def put(self, key, value):
        self.opt[key] = value
        self.save()
        label.cache_clear()
        if key == 'theme':
            self.make_glow()
        if key == 'ontop':
            self.stacking()
        if key == 'monitor':
            self.place()

    def click(self, _, event):
        if event.button != 3:
            return
        menu = Gtk.Menu()
        def sub(title, key, choices):
            head, inner, first = Gtk.MenuItem(label=title), Gtk.Menu(), None
            for text, value in choices:
                item = Gtk.RadioMenuItem.new_with_label_from_widget(first, text)
                first = first or item
                item.set_active(self.opt[key] == value)
                item.connect('toggled', lambda i, v=value: i.get_active() and self.put(key, v))
                inner.append(item)
            head.set_submenu(inner)
            menu.append(head)
        def tick(title, key, into=menu):
            item = Gtk.CheckMenuItem(label=title)
            item.set_active(self.opt[key])
            item.connect('toggled', lambda i: self.put(key, i.get_active()))
            into.append(item)
        sub('Visualizer', 'style', [('Ring around the clock', 'ring'), ('Bars along the bottom', 'bars'), ('Ocean waves', 'waves')])
        sub('Colour theme', 'theme', [(name, name) for name in THEMES])
        sub('Time format', 'hours', [('24 hour', 24), ('12 hour', 12)])
        sub('Lyrics from', 'source', [('Same as desktop card', 'card'), ('TV searches on its own', 'own')])
        sub('Background', 'background', [('My wallpaper', 'desktop'), ('Dimmed wallpaper', 'dim'), ('Black', 'black')])
        sub('Clock size', 'size', [('Small', 'small'), ('Medium', 'medium'), ('Large', 'large')])
        sub('Bass strength', 'strength', [('Gentle', 'gentle'), ('Normal', 'normal'), ('Strong', 'strong')])
        screens = [('Second screen (automatic)', -1)]
        screens += [('Screen %d' % (i + 1), i) for i in range(Gdk.Display.get_default().get_n_monitors())]
        sub('Show on', 'monitor', screens)
        menu.append(Gtk.SeparatorMenuItem())
        for title, key in (('Bass: clock pulses', 'pulse'), ('Bass: glow flashes', 'glow'),
                           ('Bass: particles burst', 'particles')):
            tick(title, key)
        menu.append(Gtk.SeparatorMenuItem())
        for title, key in (('AM / PM (12 hour only)', 'meridian'), ('Date and day', 'date'), ('Song and artist', 'song'), ('Lyrics', 'lyrics'),
                           ('Stay above other windows', 'ontop'), ('Keep screen awake', 'awake')):
            tick(title, key)
        boot = Gtk.CheckMenuItem(label='Start at login')
        boot.set_active(os.path.exists(AUTOSTART))
        boot.connect('toggled', self.autostart)
        menu.append(boot)
        close = Gtk.MenuItem(label='Close TV stage')
        close.connect('activate', Gtk.main_quit)
        menu.append(close)
        menu.show_all()
        self.menu = menu
        menu.popup_at_pointer(event)

    def autostart(self, item):
        if item.get_active():
            os.makedirs(os.path.dirname(AUTOSTART), exist_ok=True)
            with open(AUTOSTART, 'w') as f:
                f.write('[Desktop Entry]\nType=Application\nName=TV stage\nExec=/usr/bin/python3 %s\n'
                        % os.path.abspath(__file__))
        elif os.path.exists(AUTOSTART):
            os.remove(AUTOSTART)

    def stay_awake(self):
        want = self.opt['awake']
        if want != (self.cookie is not None):
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SESSION)
                method, args, kind = (('Inhibit', GLib.Variant('(susu)', ('tv-stage', 0, 'TV clock', 8)), GLib.VariantType('(u)'))
                                      if want else ('Uninhibit', GLib.Variant('(u)', (self.cookie,)), None))
                out = bus.call_sync('org.gnome.SessionManager', '/org/gnome/SessionManager',
                                    'org.gnome.SessionManager', method, args, kind, 0, 1000, None)
                self.cookie = out.unpack()[0] if want else None
            except GLib.Error as e:
                print('Could not change screen blanking:', e.message)
                self.opt['awake'] = self.cookie is not None
        return True

if __name__ == '__main__':
    Stage()
    Gtk.main()
PY
printf '[Desktop Entry]\nType=Application\nName=TV Stage\nComment=Clock and visualizer for the TV\nIcon=audio-x-generic\nCategories=AudioVideo;\nExec=/usr/bin/python3 %s\n' "$app" > "$menu"
stop
setsid -f /usr/bin/python3 "$app" > "$HOME/tv-stage.log" 2>&1
echo "Done. Right-click the clock for options."
