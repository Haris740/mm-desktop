#!/usr/bin/env python3
"""Quick settings (Super+A): volume, switches and shortcuts in one small panel."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, Pango
import mm_common as mm
import mm_modes, mm_remote, mm_ui
from mm_ui import label, button

LIB = os.path.dirname(os.path.abspath(__file__))
SWITCHES = {'light': ('org.cinnamon.settings-daemon.plugins.color', 'night-light-enabled'),
            'notify': ('org.cinnamon.desktop.notifications', 'display-notifications')}

def start(*args):
    subprocess.Popen(list(args), start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def tool(name, *args):
    start('/usr/bin/python3', LIB + '/' + name, *args)

class Quick(mm_ui.Window):
    def __init__(self):
        super().__init__('Quick settings', 360, 100)
        self.set_decorated(False)
        mm_ui.rounded(self)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.focused, self.filling = False, False
        self.connect('focus-in-event', lambda *_: setattr(self, 'focused', True))
        self.connect('focus-out-event', lambda *_: GLib.timeout_add(250, self.left) and False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=16)
        self.add(box)

        self.song = label('', ellipsize=Pango.EllipsizeMode.END, max_width_chars=34)
        box.add(self.song)
        row = Gtk.Box(spacing=8, homogeneous=True)
        for title, what in (('⏮', 'previous'), ('⏯', 'play-pause'), ('⏭', 'next')):
            row.add(button(title, lambda w=what: (mm_remote.output('playerctl', w),
                                                 GLib.timeout_add(400, self.refresh) and None)))
        box.add(row)

        line = Gtk.Box(spacing=10)
        line.add(label('Volume'))
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.volume.set_value_pos(Gtk.PositionType.RIGHT)
        self.volume.connect('value-changed', lambda s: self.filling or mm_remote.output(
            'pactl', 'set-sink-volume', '@DEFAULT_SINK@', '%d%%' % s.get_value()))
        line.pack_start(self.volume, True, True, 0)
        box.add(line)

        grid = Gtk.Grid(row_spacing=8, column_spacing=8, column_homogeneous=True)
        self.toggles = {}
        for n, (key, title) in enumerate((('light', 'Night light'), ('notify', 'Notifications'),
                                          ('mute', 'Mute'), ('remote', 'Phone remote'),
                                          ('clipboard', 'Clipboard'), ('usage', 'Screen time'))):
            b = Gtk.ToggleButton(label=title)
            b.connect('toggled', lambda w, k=key: self.filling or self.flip(k, w.get_active()))
            grid.attach(b, n % 2, n // 2, 1, 1)
            self.toggles[key] = b
        box.add(grid)

        modes = Gtk.Box(spacing=6, homogeneous=True)
        self.modes = {}
        for key, title in mm_modes.NAMES.items():
            b = button(title, lambda k=key: (mm_modes.apply(k), self.refresh()))
            modes.add(b)
            self.modes[key] = b
        box.add(modes)

        grid = Gtk.Grid(row_spacing=8, column_spacing=8, column_homogeneous=True)
        actions = (('Focus 25', mm.start_focus), ('Sleep in 30', lambda: mm.start_sleep(30)),
                   ('Screenshot', lambda: tool('mm_shot.py')), ('Copy text', lambda: tool('mm_shot.py', '--text')),
                   ('Record', lambda: tool('mm_record.py')), ('Emoji', lambda: tool('mm_emoji.py')),
                   ('Task manager', lambda: tool('mm_tasks.py')), ('Settings', lambda: start('mm-settings')))
        for n, (title, action) in enumerate(actions):
            grid.attach(button(title, lambda a=action: (self.hide(), a(), self.destroy())), n % 2, n // 2, 1, 1)
        box.add(grid)

        self.refresh()
        self.show_all()
        display = Gdk.Display.get_default()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
        _, size = self.get_preferred_size()
        self.move(area.x + area.width - max(360, size.width) - 12, area.y + area.height - size.height - 12)
        self.present_with_time(Gtk.get_current_event_time())

    def left(self):
        if self.focused and self.get_window() and not self.is_active():
            self.destroy()
        return False

    def flip(self, key, on):
        if key in SWITCHES:
            mm_modes.gsettings('set', *SWITCHES[key], 'true' if on else 'false')
        elif key == 'mute':
            mm_remote.output('pactl', 'set-sink-mute', '@DEFAULT_SINK@', '1' if on else '0')
        else:
            mm.set_extras(**{key: on})
            if on:
                mm.ensure_helper()

    def refresh(self):
        self.filling = True
        now = mm_remote.state()
        self.song.set_text(' · '.join(filter(None, (now['title'], now['artist']))) or 'Nothing playing')
        self.volume.set_value(now['volume'] or 0)
        for key, button_ in self.toggles.items():
            if key in SWITCHES:
                on = mm_modes.gsettings('get', *SWITCHES[key]) == 'true'
            elif key == 'mute':
                on = 'yes' in mm_remote.output('pactl', 'get-sink-mute', '@DEFAULT_SINK@')
            else:
                on = mm.extras()[key]
            button_.set_active(on)
        for key, button_ in self.modes.items():
            context = button_.get_style_context()
            (context.add_class if now['mode'] == key else context.remove_class)('on')
        self.filling = False
        return False

def main():
    lock = mm_ui.only_one('mm-quick')
    if not lock:
        return
    Quick()
    Gtk.main()

if __name__ == '__main__':
    main()
