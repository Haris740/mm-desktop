"""The everyday extras that run inside mm-helper."""
import os, shutil, subprocess, threading, time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, Pango
import mm_common as mm
import mm_modes
import mm_remote
import mm_sys

STYLE = (b'.mm-card { background: #0d1820; border: 2px solid #7fd8d0; } .mm-card label { color: #eef6f8; }'
         b'.mm-card .big { font-size: 24px; font-weight: bold; } .mm-card .dim { color: #9fb6c0; }'
         b'.mm-card button, .mm-note button { background: #1c303c; color: #eef6f8; border-radius: 12px; }'
         b'.mm-note { background: #ffe9a8; border: 1px solid #d9bd6a; } .mm-note textview, .mm-note text'
         b' { background: #ffe9a8; color: #3a3015; } .mm-note button { background: transparent; color: #6b5a22;'
         b' border: none; padding: 0 6px; min-height: 0; min-width: 0; }')

def style():
    p = Gtk.CssProvider()
    p.load_from_data(STYLE)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

def areas():
    d = Gdk.Display.get_default()
    all_ = [d.get_monitor(i) for i in range(d.get_n_monitors())]
    main = next((m for m in all_ if m.is_primary()), all_[0])
    other = next((m for m in all_ if m is not main and not m.is_primary()), main)
    return main.get_workarea(), other.get_geometry()

class Card(Gtk.Window):
    """A small pop-up that never takes the keyboard."""
    def __init__(self, area, lines, where='corner', seconds=0, buttons=()):
        super().__init__(title='MM Card')
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION if not buttons else Gdk.WindowTypeHint.UTILITY)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.stick()
        self.get_style_context().add_class('mm-card')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=18)
        self.labels = []
        for text, kind in lines:
            label = Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=38)
            label.get_style_context().add_class(kind)
            box.add(label)
            self.labels.append(label)
        row = Gtk.Box(spacing=8)
        for title, action in buttons:
            b = Gtk.Button(label=title)
            b.connect('clicked', lambda _, a=action: (a(), self.destroy()))
            row.add(b)
        if buttons:
            box.add(row)
        self.add(box)
        box.show_all()
        _, size = self.get_preferred_size()
        w, h = max(300, size.width), size.height
        self.set_default_size(w, h)
        x = area.x + area.width - w - 24 if where == 'corner' else area.x + (area.width - w) // 2
        y = area.y + area.height - h - 24 if where == 'corner' else area.y + (area.height - h) // 2
        if where == 'top':
            x, y = area.x + area.width - w - 24, area.y + 40
        self.move(x, y)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect('button-press-event', lambda *_: self.destroy())
        self.show_all()
        if seconds:
            gone = []
            self.connect('destroy', lambda *_: gone.append(True))
            GLib.timeout_add_seconds(seconds, lambda: (gone or self.destroy()) and False)

class Note(Gtk.Window):
    def __init__(self, item, n):
        super().__init__(title='MM Note')
        self.number = item['id']
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_decorated(False)
        self.set_keep_below(True)
        self.set_skip_taskbar_hint(True)
        self.stick()
        self.set_default_size(220, 150)
        main, _ = areas()
        self.move(item.get('x', main.x + 40 + (n % 5) * 36), item.get('y', main.y + 80 + (n % 5) * 36))
        self.get_style_context().add_class('mm-note')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        top = Gtk.EventBox()
        bar = Gtk.Box()
        bar.pack_start(Gtk.Label(label='  ⋮⋮', xalign=0), True, True, 0)
        close = Gtk.Button(label='✕')
        close.connect('clicked', lambda *_: self.remove_note())
        bar.pack_end(close, False, False, 0)
        top.add(bar)
        top.connect('button-press-event', lambda _, e: self.begin_move_drag(e.button, int(e.x_root), int(e.y_root), e.time))
        box.pack_start(top, False, False, 0)
        self.view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=10, right_margin=10)
        self.view.get_buffer().set_text(item['text'])
        self.view.get_buffer().connect('changed', lambda *_: self.save_later())
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.view)
        box.pack_start(scroll, True, True, 0)
        self.add(box)
        self.pending = None
        self.connect('configure-event', lambda *_: self.save_later())
        self.show_all()

    def save_later(self):
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(800, self.save)
        return False

    def save(self):
        self.pending = None
        buf, (x, y) = self.view.get_buffer(), self.get_position()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        items = mm.notes()
        for item in items:
            if item['id'] == self.number:
                item.update(text=text, x=x, y=y)
        mm.write_json(mm.NOTES, items)
        return False

    def remove_note(self):
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = None
        mm.write_json(mm.NOTES, [n for n in mm.notes() if n['id'] != self.number])
        self.destroy()

def output(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''

def minutes(text):
    try:
        h, m = text.split(':')
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None

def gaming():
    """Steam starts every game through a helper that says SteamLaunch."""
    for pid in os.listdir('/proc'):
        if pid.isdigit():
            try:
                with open('/proc/%s/cmdline' % pid, 'rb') as f:
                    words = f.read().split(b'\0')
            except OSError:
                continue
            if b'SteamLaunch' in words and any(w.startswith(b'AppId=') for w in words):
                return True
    return False

def watching():
    """Something is playing and a window fills a screen."""
    if 'Playing' not in output('playerctl', '-a', 'status'):
        return False
    try:
        gi.require_version('Wnck', '3.0')
        from gi.repository import Wnck
        screen = Wnck.Screen.get_default()
        screen.force_update()
        return any(w.is_fullscreen() and not w.is_minimized() for w in screen.get_windows())
    except (ValueError, ImportError):
        return False

def front_app():
    """The name of the app you are looking at, or None for the desktop."""
    try:
        gi.require_version('Wnck', '3.0')
        from gi.repository import Wnck
        screen = Wnck.Screen.get_default()
        screen.force_update()
        window = screen.get_active_window()
        if not window or window.get_window_type() in (Wnck.WindowType.DESKTOP, Wnck.WindowType.DOCK):
            return None
        return (window.get_application().get_name() or window.get_class_group_name() or '')[:60] or None
    except (ValueError, ImportError, AttributeError):
        return None

def count_usage(app, seconds, today=None):
    today = today or time.strftime('%Y-%m-%d')
    data = mm.read_json(mm_sys.USAGE, {})
    day = data.setdefault(today, {})
    day[app] = day.get(app, 0) + seconds
    mm.write_json(mm_sys.USAGE, {d: data[d] for d in sorted(data)[-14:]})

class Daily:
    def __init__(self, idle, backup):
        style()
        self.idle, self.backup = idle, backup
        self.open_notes, self.song, self.used, self.warned = {}, None, 0, 0
        self.focus_card, self.seen, self.gone, self.did = None, 0, 0, {}
        self.away, self.server = 0, None
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.connect('owner-change', self.copied)
        self.sync_notes()
        self.remote()
        for every, job in ((1, self.focus), (3, self.sync_notes), (4, self.now_playing), (5, self.auto_movie),
                           (10, self.sleep_timer), (5, self.screen_time),
                           (5, self.auto_game), (3, self.remote), (30, self.clocked), (600, self.weekly)):
            GLib.timeout_add_seconds(every, job)

    # ---- clipboard ----
    def copied(self, clip, _):
        if not mm.extras()['clipboard']:
            return

        def targets(c, atoms, *_):
            names = [a.name() for a in atoms or []]
            if 'x-kde-passwordManagerHint' not in names:        # password managers ask not to be kept
                c.request_text(lambda _, text: mm.add_clip(text))
        clip.request_targets(targets)

    # ---- notes ----
    def sync_notes(self):
        items = mm.notes()
        wanted = {n['id'] for n in items}
        for number in [k for k in self.open_notes if k not in wanted]:
            self.open_notes.pop(number).destroy()
        for n, item in enumerate(items):
            if item['id'] not in self.open_notes:
                self.open_notes[item['id']] = Note(item, n)
        return True

    # ---- now playing ----
    def now_playing(self):
        if not mm.extras()['nowplaying'] or mm.extras()['mode'] == 'game':
            self.song = None
            return True
        if 'Playing' in output('playerctl', 'status'):
            song = output('playerctl', 'metadata', '--format', '{{title}}\n{{artist}}')
            if song and song != self.song:
                title, _, artist = song.partition('\n')
                Card(areas()[0], [(title, 'big'), (artist, 'dim')], 'corner', 5)
            self.song = song or self.song
        return True

    # ---- focus ----
    def focus(self):
        f = mm.extras()['focus']
        if not f:
            if self.focus_card:
                self.focus_card.destroy()
                self.focus_card = None
            return True
        left = f.get('end', 0) - time.time()
        if left <= 0:
            resting = f.get('phase') == 'work'
            f.update(phase='rest' if resting else 'work',
                     round=f.get('round', 1) + (0 if resting else 1),
                     end=time.time() + f.get('rest' if resting else 'work', 5) * 60)
            mm.set_extras(focus=f)
            Card(areas()[0], [('Time for a break' if resting else 'Back to work', 'big')], 'middle', 15)
            left = f['end'] - time.time()
        words = '%02d:%02d' % divmod(int(left), 60)
        title = 'Focus · round %d' % f.get('round', 1) if f.get('phase') == 'work' else 'Break'
        if not self.focus_card:
            self.focus_card = Card(areas()[1], [(title, 'dim'), (words, 'big')], 'top',
                                   buttons=[('Stop', lambda: mm.set_extras(focus={}))])
            self.focus_card.connect('destroy', lambda *_: setattr(self, 'focus_card', None))
        else:
            self.focus_card.labels[0].set_text(title)
            self.focus_card.labels[1].set_text(words)
        return True

    # ---- sleep timer ----
    def sleep_timer(self):
        at = mm.extras()['sleepat']
        if not at:
            return True
        left = at - time.time()
        if left <= 0:
            mm.set_extras(sleepat=0)
            if left > -600:                                # not after the PC was off all night
                subprocess.run(['playerctl', '-a', 'pause'], check=False)
                GLib.timeout_add_seconds(2, lambda: subprocess.run(['xset', 'dpms', 'force', 'off']) and False)
        elif left <= 60 and self.warned != at:
            self.warned = at
            Card(areas()[0], [('Sleeping in a minute', 'big')], 'corner', 40,
                 [('Cancel', lambda: mm.set_extras(sleepat=0)), ('15 more minutes', lambda: mm.start_sleep(15))])
        return True

    def screen_time(self):
        if mm.extras()['usage']:
            idle = self.idle()
            if (idle or 0) < 120 or watching():          # away from the desk does not count
                app = front_app()
                if app:
                    count_usage(app, 5)
        return True

    # ---- game mode while a Steam game runs ----
    def auto_game(self):
        e = mm.extras()
        if not e['autogame'] and not e['gamefrom']:
            return True
        if e['autogame'] and gaming():
            self.away = 0
            if not e['gamefrom'] and e['mode'] != 'game':
                mm.set_extras(gamefrom=e['mode'])          # remembered even if the helper restarts
                mm_modes.apply('game')
        elif e['gamefrom']:
            self.away += 1
            if self.away >= 3:                             # a launcher may close before the game opens
                mm.set_extras(gamefrom='')
                if e['mode'] == 'game':
                    mm_modes.apply(e['gamefrom'])
        return True

    def remote(self):
        wanted = mm.extras()['remote']
        if wanted and not self.server:
            self.server = mm_remote.serve()
        elif not wanted and self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        return True

    # ---- movie when full screen ----
    def auto_movie(self):
        e = mm.extras()
        ours = self.did.get('movie')
        if not e['automovie'] and not ours:
            return True
        if e['automovie'] and watching():
            self.seen, self.gone = self.seen + 1, 0
            if self.seen >= 2 and e['mode'] == 'normal':
                mm_modes.apply('movie')
                self.did['movie'] = True
        else:
            self.seen, self.gone = 0, self.gone + 1
            if ours and self.gone >= 4:
                self.did['movie'] = False
                if e['mode'] == 'movie':
                    mm_modes.apply('normal')
        return True

    # ---- things that go by the clock, and breaks ----
    def clocked(self):
        e, now = mm.extras(), time.localtime()
        today, at = time.strftime('%Y-%m-%d'), now.tm_hour * 60 + now.tm_min
        idle = self.idle() if self.idle else 0
        if e['autonight']:
            for key, when, mode, from_mode in (('night', e['nightat'], 'night', 'normal'),
                                               ('morning', e['morningat'], 'normal', 'night')):
                t = minutes(when)
                if t is not None and t <= at < t + 10 and self.did.get(key) != today:
                    self.did[key] = today
                    if e['mode'] == from_mode:
                        mm_modes.apply(mode)
        if e['breaks']:
            self.used = 0 if idle >= 300 else self.used + (30 if idle < 120 else 0)
            if self.used >= e['breakmins'] * 60 and e['mode'] != 'game':
                self.used = 0
                Card(areas()[0], [('Time for a short break', 'big'),
                                  ('Look far away, stretch and drink some water.', 'dim')], 'corner', 30)
        t = minutes(e['todayat'])
        if e['today'] and t is not None and t <= at < t + 300 and idle < 60:
            path = mm.HOME + '/.cache/mm-today'
            seen = open(path).read() if os.path.exists(path) else ''
            if seen != today:
                with open(path, 'w') as f:
                    f.write(today)
                self.today_card()
        return True

    def today_card(self):
        end = time.mktime(time.localtime()[:3] + (23, 59, 59, 0, 0, -1))
        lines = [(time.strftime('%A, %d %B'), 'big')]
        if mm.weather_line():
            lines.append((mm.weather_line(), 'dim'))
        due = [r for r in mm.reminders() if r['at'] <= end]
        lines += [('%s  ·  %s' % (mm.when_words(r['at']), r['text']), 'name') for r in due[:6]]
        if not due:
            lines.append(('No reminders today.', 'dim'))
        Card(areas()[1], lines, 'middle', 90)

    # ---- weekly backup ----
    def weekly(self):
        if mm.extras()['weekly']:
            threading.Thread(target=self.backup, daemon=True).start()
        return True
