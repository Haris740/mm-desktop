#!/usr/bin/env bash
# Music card with controls and lyrics. Run: bash mint-player.sh   Undo: bash mint-player.sh undo
set -e
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
app="$HOME/.config/night-player.py"
auto="$HOME/.config/autostart"
old="$HOME/.config/conky/music.conf"
stop() { pkill -f "python3 .*night-player.py" || true; pkill -f "conky .*music.conf" || true; }

if [ "${1:-}" = "undo" ]; then
  stop
  rm -f "$app" "$auto/night-player.desktop"
  if [ -f "$old" ]; then
    printf '[Desktop Entry]\nType=Application\nName=Conky music\nExec=conky -p 6 -c %s\n' "$old" > "$auto/conky-music.desktop"
    setsid -f conky -c "$old" >/dev/null 2>&1
  fi
  echo "Restored."
  exit 0
fi

sudo apt install -y playerctl python3-gi gir1.2-gtk-3.0 pulseaudio-utils fonts-quicksand
mkdir -p "$auto"
cat > "$app" <<'PY'
#!/usr/bin/env python3
"""Desktop music card: controls, seek, volume and synced lyrics (from lrclib.net)."""
import html, json, os, re, subprocess, threading, urllib.parse, urllib.request
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Pango

SEP = '\x1f'
FIELDS = ['playerInstance', 'status', 'title', 'artist', 'position', 'mpris:length', 'mpris:artUrl']
AGENT = 'night-player/1.0 (personal desktop widget)'
STATE = os.path.expanduser('~/.config/night-player.json')
SHARED = os.path.expanduser('~/.cache/night-lyrics.json')   # read by the TV screen
CSS = b"""
window { background: transparent; }
#card { background-color: rgba(20,23,50,0.86); border: 1px solid rgba(255,255,255,0.18);
        background-image: linear-gradient(140deg, rgba(127,216,208,0.26), rgba(139,124,255,0.18) 50%, rgba(255,122,182,0.24));
        border-radius: 24px; padding: 16px; }
label { color: #edf5ff; font-family: Quicksand, sans-serif; }
image { color: #edf5ff; }
#title { font-size: 17px; font-weight: bold; }
#artist { color: #7fd8d0; }
#time { font-size: 11px; color: #b9c4dc; }
#lyrics { font-size: 14px; }
button { background: none; border: none; box-shadow: none; color: #edf5ff; border-radius: 30px;
         min-width: 36px; min-height: 36px; padding: 0; }
button:hover { background: rgba(127,216,208,0.22); }
#play image { color: #0a1229; }
#play { background-image: linear-gradient(135deg, #7fd8d0, #a99bff); color: #0a1229; min-width: 46px; min-height: 46px; }
scale { padding: 4px 0; }
scale trough { min-height: 4px; background: rgba(255,255,255,0.18); border: none; }
scale highlight { background-image: linear-gradient(90deg, #7fd8d0, #8b7cff); border: none; }
scale slider { min-width: 12px; min-height: 12px; margin: -5px; background: #fff; border: none; box-shadow: none; }
"""

def run(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=1).stdout.strip('\n')
    except (OSError, subprocess.SubprocessError):
        return ''

def players():
    out = run('playerctl', '-a', 'metadata', '--format', SEP.join('{{%s}}' % f for f in FIELDS))
    rows = [line.split(SEP) for line in out.split('\n')]
    return [dict(zip(FIELDS, r)) for r in rows if len(r) == len(FIELDS) and r[2]]

def number(text):
    try:
        return float(text) / 1e6
    except ValueError:
        return 0.0

def fetch(url, limit=5_000_000):
    req = urllib.request.Request(url, headers={'User-Agent': AGENT})
    with urllib.request.urlopen(req, timeout=8) as res:
        return res.read(limit)

def parse_lrc(text):
    lines = []
    for raw in text.splitlines():
        stamps = re.findall(r'\[(\d+):(\d+(?:\.\d+)?)\]', raw)
        words = re.sub(r'\[[^\]]*\]', '', raw).strip()
        lines += [(int(m) * 60 + float(s), words or '♪') for m, s in stamps]
    return sorted(lines)

LOCAL = os.path.expanduser('~/Music/lyrics')

def clean(title, artist):
    title = re.sub(r'\s*[\(\[][^\)\]]*(official|video|audio|lyric|remaster|from |feat|ft\.)[^\)\]]*[\)\]]', '', title, flags=re.I)
    title = re.split(r'\s+\|\s+|\s+(?:feat|ft)\.\s+', title)[0].strip()
    artist = re.sub(r'\s*-\s*Topic$', '', artist)
    return title, re.split(r'\s*(?:,|&| feat\.| ft\.)\s*', artist)[0]

def find_lyrics(title, artist, length):
    """Return every usable set of synced lyrics, best first."""
    found = []
    try:   # your own file wins over the online ones
        name = ('%s - %s.lrc' % (artist, title)).replace('/', '_')
        found.append(parse_lrc(open(os.path.join(LOCAL, name), encoding='utf-8-sig').read()))
    except (OSError, UnicodeError):
        pass
    short, first = clean(title, artist)
    queries = [{'track_name': title, 'artist_name': artist},
               {'track_name': short, 'artist_name': first},
               {'q': short + ' ' + first},
               {'track_name': short}]
    hits = {}
    for rank, query in enumerate(queries):
        if rank == 3 and (hits or not length):   # title alone: only as a last resort
            break
        try:
            got = json.loads(fetch('https://lrclib.net/api/search?' + urllib.parse.urlencode(query)))
        except Exception:
            if found or hits:
                break
            raise
        for h in got:
            off = abs((h.get('duration') or 0) - length) if length else 0
            if h.get('syncedLyrics') and off <= (2 if rank == 3 else 7):
                hits.setdefault(h['syncedLyrics'], (off > 3, rank, off))
    found += [parse_lrc(text) for text in sorted(hits, key=hits.get)]
    return [f for f in found if f][:8]

def clock(s):
    return '%d:%02d' % divmod(int(s), 60)

class Card(Gtk.Window):
    def __init__(self):
        super().__init__(title='Night player')
        self.player = self.track = None
        self.lyrics, self.note, self.offset, self.length, self.syncing = [], '', 0.0, 0.0, False
        self.versions, self.choice = [], 0
        try:
            self.state = json.load(open(STATE))
        except (OSError, ValueError):
            self.state = {}
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        style = Gtk.CssProvider()
        style.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(screen, style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.set_decorated(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)   # survives Super+D
        self.set_keep_below(True)                     # but stays under your apps
        self.stick()
        self.set_accept_focus(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, name='card')
        box.set_size_request(340, -1)
        handle = Gtk.EventBox(visible_window=False)
        handle.connect('button-press-event', self.drag_start)
        top = Gtk.Box(spacing=12)
        self.art = Gtk.Image()
        self.art.set_size_request(72, 72)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.title_l, self.artist_l = self.label('title'), self.label('artist')
        names.pack_start(self.title_l, False, False, 0)
        names.pack_start(self.artist_l, False, False, 0)
        top.pack_start(self.art, False, False, 0)
        top.pack_start(names, True, True, 0)
        handle.add(top)
        box.add(handle)

        self.seek = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 1)
        self.seek.set_draw_value(False)
        self.seek.connect('change-value', self.seek_to)
        box.add(self.seek)
        times = Gtk.Box()
        self.pos_l, self.len_l = Gtk.Label(name='time'), Gtk.Label(name='time')
        times.pack_start(self.pos_l, False, False, 0)
        times.pack_end(self.len_l, False, False, 0)
        box.add(times)

        keys = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        self.button(keys, 'media-seek-backward-symbolic', lambda: self.ctl('position', '10-'), 'Back 10 s')
        self.button(keys, 'media-skip-backward-symbolic', lambda: self.ctl('previous'), 'Previous')
        self.play = self.button(keys, 'media-playback-start-symbolic', lambda: self.ctl('play-pause'), 'Play or pause')
        self.play.set_name('play')
        self.button(keys, 'media-skip-forward-symbolic', lambda: self.ctl('next'), 'Next')
        self.button(keys, 'media-seek-forward-symbolic', lambda: self.ctl('position', '10+'), 'Forward 10 s')
        self.button(keys, 'format-justify-center-symbolic', self.toggle_lyrics, 'Show or hide lyrics')
        self.other = self.button(keys, 'view-refresh-symbolic', self.next_version, 'Wrong lines? Try another version')
        box.add(keys)

        vol = Gtk.Box(spacing=8)
        vol.pack_start(Gtk.Image.new_from_icon_name('audio-volume-high-symbolic', Gtk.IconSize.MENU), False, False, 0)
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.volume.set_draw_value(False)
        self.volume.connect('value-changed', self.set_volume)
        vol.pack_start(self.volume, True, True, 0)
        box.add(vol)

        self.words = Gtk.EventBox(visible_window=False, no_show_all=True)
        self.words.add_events(Gdk.EventMask.SCROLL_MASK)
        self.words.connect('scroll-event', self.nudge)
        self.words.set_tooltip_text('Scroll to fix lyric timing')
        self.lyrics_l = Gtk.Label(name='lyrics', justify=Gtk.Justification.CENTER, wrap=True,
                                  max_width_chars=36, width_chars=36)
        self.lyrics_l.set_size_request(-1, 130)
        self.lyrics_l.show()
        self.words.add(self.lyrics_l)
        self.words.set_visible(self.state.get('lyrics', True))
        box.add(self.words)
        self.add(box)
        self.connect('size-allocate', self.place)
        GLib.timeout_add(400, self.tick)
        GLib.timeout_add(2000, self.read_volume)
        self.read_volume()

    def label(self, name):
        return Gtk.Label(name=name, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=24)

    def button(self, row, icon, action, tip):
        b = Gtk.Button(tooltip_text=tip, valign=Gtk.Align.CENTER)
        b.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        b.connect('clicked', lambda *_: action())
        row.add(b)
        return b

    def save(self):
        try:
            json.dump(self.state, open(STATE, 'w'))
        except OSError:
            pass

    def place(self, *_):
        area = Gdk.Display.get_default().get_monitor(0).get_geometry()
        h = self.get_allocated_height()
        x, y = self.state.get('pos', [32, area.height - h - 32])
        self.move(x, max(40, min(y, area.height - h)))

    def drag_start(self, _, event):
        if event.button != 1:
            return
        x, y = self.get_position()
        start = (event.x_root - x, event.y_root - y)
        def motion(_, e):
            self.state['pos'] = [int(e.x_root - start[0]), int(e.y_root - start[1])]
            self.move(*self.state['pos'])
        def done(*_):
            for h in ids:
                self.disconnect(h)
            self.save()
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        ids = [self.connect('motion-notify-event', motion), self.connect('button-release-event', done)]

    def ctl(self, *args):
        if self.player:
            run('playerctl', '-p', self.player, *args)

    def seek_to(self, scale, _, value):
        self.ctl('position', str(max(0, min(value, self.length))))
        return False

    def set_volume(self, scale):
        if not self.syncing:
            run('pactl', 'set-sink-volume', '@DEFAULT_SINK@', '%d%%' % scale.get_value())

    def read_volume(self):
        found = re.search(r'(\d+)%', run('pactl', 'get-sink-volume', '@DEFAULT_SINK@'))
        if found:
            self.syncing = True
            self.volume.set_value(int(found.group(1)))
            self.syncing = False
        return True

    def toggle_lyrics(self):
        self.state['lyrics'] = not self.words.get_visible()
        self.words.set_visible(self.state['lyrics'])
        self.resize(1, 1)
        self.save()

    def nudge(self, _, event):
        if event.direction == Gdk.ScrollDirection.UP:
            self.offset += 0.5
        elif event.direction == Gdk.ScrollDirection.DOWN:
            self.offset -= 0.5

    def load(self, track, info):
        def work():
            data = None
            try:
                url = info['mpris:artUrl']
                if url.startswith('file://'):
                    data = open(urllib.parse.unquote(url[7:]), 'rb').read(5_000_000)
                elif url.startswith('https://'):
                    data = fetch(url)
            except (OSError, ValueError):
                pass
            GLib.idle_add(self.show_art, track, data)
            try:
                versions = find_lyrics(info['title'], info['artist'], number(info['mpris:length']))
                note = '' if versions else 'No synced lyrics for this song'
            except Exception:
                versions, note = [], 'Could not reach the lyrics service'
            GLib.idle_add(self.got_lyrics, track, versions, note)
        threading.Thread(target=work, daemon=True).start()

    def show_art(self, track, data):
        if track == self.track:
            try:
                loader = GdkPixbuf.PixbufLoader()
                loader.write(data)
                loader.close()
                pic = loader.get_pixbuf()
                side = min(pic.get_width(), pic.get_height())
                pic = pic.new_subpixbuf((pic.get_width() - side) // 2, (pic.get_height() - side) // 2, side, side)
                self.art.set_from_pixbuf(pic.scale_simple(72, 72, GdkPixbuf.InterpType.BILINEAR))
            except Exception:
                self.art.set_from_icon_name('audio-x-generic-symbolic', Gtk.IconSize.DIALOG)

    def got_lyrics(self, track, versions, note):
        if track == self.track:
            self.versions, self.choice, self.note = versions, 0, note
            self.lyrics = versions[0] if versions else []

    def next_version(self):
        if len(self.versions) > 1:
            self.choice = (self.choice + 1) % len(self.versions)
            self.lyrics, self.offset = self.versions[self.choice], 0.0
            self.other.set_tooltip_text('Wrong lines? Version %d of %d' % (self.choice + 1, len(self.versions)))

    def lyric_markup(self, now):
        if not self.lyrics:
            return html.escape(self.note)
        i = -1
        for n, (at, _) in enumerate(self.lyrics):
            if at <= now:
                i = n
        out = []
        for n in range(i - 2, i + 3):
            text = html.escape(self.lyrics[n][1]) if 0 <= n < len(self.lyrics) else ' '
            if n == i:
                out.append('<span foreground="#ffd27a" weight="bold" size="large">%s</span>' % text)
            else:
                out.append('<span alpha="%d%%">%s</span>' % (60 if abs(n - i) == 1 else 30, text))
        return '\n'.join(out)

    def share(self):
        now = (self.track, self.choice, self.offset, len(self.lyrics))
        if now == getattr(self, 'shared', None):
            return
        self.shared = now
        try:
            with open(SHARED + '.part', 'w') as f:
                json.dump({'title': self.track[0], 'artist': self.track[1],
                           'offset': self.offset, 'lines': self.lyrics}, f)
            os.replace(SHARED + '.part', SHARED)
        except OSError:
            pass

    def tick(self):
        found = players()
        live = [p for p in found if p['status'] == 'Playing'] or \
               [p for p in found if p['playerInstance'] == self.player] or found
        if not live:
            self.player = self.track = None
            self.hide()
            return True
        p = live[0]
        self.player = p['playerInstance']
        self.length, pos = number(p['mpris:length']), number(p['position'])
        track = (p['title'], p['artist'], round(self.length))
        if track != self.track:
            self.track, self.lyrics, self.offset, self.note = track, [], 0.0, 'Looking for lyrics…'
            self.versions = []
            self.art.set_from_icon_name('audio-x-generic-symbolic', Gtk.IconSize.DIALOG)
            self.title_l.set_text(p['title'])
            self.artist_l.set_text(p['artist'])
            self.load(track, p)
        self.seek.set_range(0, max(self.length, 1))
        self.seek.set_value(pos)
        self.pos_l.set_text(clock(pos))
        self.len_l.set_text(clock(self.length))
        icon = 'pause' if p['status'] == 'Playing' else 'start'
        self.play.get_child().set_from_icon_name('media-playback-%s-symbolic' % icon, Gtk.IconSize.BUTTON)
        self.lyrics_l.set_markup(self.lyric_markup(pos + self.offset))
        self.share()
        if not self.get_visible():
            self.show_all()
        return True

if __name__ == '__main__':
    Card()
    Gtk.main()
PY
stop
rm -f "$auto/conky-music.desktop"
printf '[Desktop Entry]\nType=Application\nName=Night player\nExec=/usr/bin/python3 %s\n' "$app" > "$auto/night-player.desktop"
setsid -f /usr/bin/python3 "$app" > "$HOME/night-player.log" 2>&1
echo "Done. Play something in YouTube Music."
