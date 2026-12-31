#!/usr/bin/env python3
"""Desktop widgets: calendar, to-do, system monitor and weather. Drag a title to move one."""
import os, sys, time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_common as mm
import mm_sys, mm_ui

HOME = os.path.expanduser('~')
CONFIG = HOME + '/.config/mm-widgets.json'
TODO = HOME + '/.config/mm-todo.json'
AUTO = HOME + '/.config/autostart/mm-widgets.desktop'
NAMES = {'calendar': 'Calendar', 'todo': 'To-do', 'system': 'System', 'weather': 'Weather'}

def options():
    opt = mm.read_json(CONFIG, {})
    return {'on': [k for k in opt.get('on', []) if k in NAMES], 'pos': opt.get('pos', {})}

def todos():
    return [t for t in mm.read_json(TODO, []) if isinstance(t, dict) and 'text' in t]

def switch(name, on):
    """Turn one widget on or off and restart the widgets."""
    opt = options()
    opt['on'] = [k for k in opt['on'] if k != name] + ([name] if on else [])
    mm.write_json(CONFIG, opt)
    lib = os.path.dirname(os.path.abspath(__file__))
    import subprocess
    subprocess.run(['pkill', '-f', r'python3 .*mm_widgets\.py$'])
    if not opt['on']:
        if os.path.exists(AUTO):
            os.remove(AUTO)
        return
    os.makedirs(os.path.dirname(AUTO), exist_ok=True)
    with open(AUTO, 'w') as f:
        f.write('[Desktop Entry]\nType=Application\nName=MM Widgets\nExec=/usr/bin/python3 %s/mm_widgets.py\n' % lib)
    subprocess.Popen(['/usr/bin/python3', lib + '/mm_widgets.py'], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

class Widget(Gtk.Window):
    def __init__(self, name, at):
        super().__init__(title='MM Widget ' + name)
        self.name = name
        self.set_decorated(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)   # survives Super+D
        self.set_keep_below(True)
        self.set_skip_taskbar_hint(True)
        self.stick()
        mm_ui.add_class(self, 'mm')
        mm_ui.rounded(self)
        self.connect('button-press-event', self.drag)
        self.moved = 0
        self.connect('configure-event', self.remember)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=18)
        box.add(mm_ui.label('⠿  ' + NAMES[name], 'name'))
        getattr(self, name)(box)
        self.add(box)
        self.move(*at)

    def drag(self, _, event):
        if event.button == 1:
            self.begin_move_drag(1, int(event.x_root), int(event.y_root), event.time)

    def remember(self, *_):
        def save():
            self.moved = 0
            opt = options()
            opt['pos'][self.name] = list(self.get_position())
            mm.write_json(CONFIG, opt)
        if self.moved:
            GLib.source_remove(self.moved)
        self.moved = GLib.timeout_add(600, save)

    def calendar(self, box):
        box.add(Gtk.Calendar())

    def weather(self, box):
        line = mm_ui.label('', 'big')
        place = mm_ui.label('', 'dim')
        box.add(line)
        box.add(place)

        def tick():
            line.set_text(mm.weather_line() or 'No weather yet')
            place.set_text(mm.extras()['city'] or 'Set your city under Weather in MM Settings')
            return True
        tick()
        GLib.timeout_add_seconds(60, tick)

    def system(self, box):
        bars = {}
        for key in ('CPU', 'Memory', 'Disk'):
            row = mm_ui.label(key, 'dim')
            bar = Gtk.ProgressBar()
            bar.set_size_request(230, -1)
            box.add(row)
            box.add(bar)
            bars[key] = (row, bar)
        before = [None]

        def tick():
            with open('/proc/stat') as f:
                part = [int(v) for v in f.readline().split()[1:9]]
            total, idle = sum(part), part[3] + part[4]
            cpu = 0
            if before[0] and total > before[0][0]:
                cpu = 1 - (idle - before[0][1]) / (total - before[0][0])
            before[0] = (total, idle)
            info = {}
            with open('/proc/meminfo') as f:
                for line in f:
                    info[line.split(':')[0]] = int(line.split()[1])
            memory = 1 - info['MemAvailable'] / info['MemTotal']
            disk = os.statvfs(HOME)
            used = 1 - disk.f_bavail / disk.f_blocks
            for key, value in (('CPU', cpu), ('Memory', memory), ('Disk', used)):
                bars[key][0].set_text('%s  %d%%' % (key, round(value * 100)))
                bars[key][1].set_fraction(min(1, max(0, value)))
            return True
        tick()
        GLib.timeout_add_seconds(2, tick)

    def todo(self, box):
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        entry = Gtk.Entry(placeholder_text='Add a task and press Enter')
        entry.set_size_request(250, -1)

        def fill():
            for child in listing.get_children():
                child.destroy()
            for n, task in enumerate(todos()):
                row = Gtk.Box(spacing=6)
                check = Gtk.CheckButton(active=task.get('done', False))
                words = mm_ui.label(task['text'], 'dim' if task.get('done') else None, wrap=True, max_width_chars=28)
                check.add(words)
                check.connect('toggled', lambda c, n=n: change(n, c.get_active()))
                gone = mm_ui.button('✕', lambda n=n: change(n, None))
                row.pack_start(check, True, True, 0)
                row.pack_end(gone, False, False, 0)
                listing.add(row)
            listing.show_all()

        def change(n, done):
            now = todos()
            if done is None:
                del now[n]
            else:
                now[n]['done'] = done
            mm.write_json(TODO, now)
            GLib.idle_add(fill)

        def add(*_):
            text = entry.get_text().strip()
            if text:
                mm.write_json(TODO, todos() + [{'text': text[:200], 'done': False}])
                entry.set_text('')
                fill()
        entry.connect('activate', add)
        box.add(listing)
        box.add(entry)
        fill()

def main():
    lock = mm_ui.only_one('mm-widgets')
    opt = options()
    if not lock or not opt['on']:
        return
    mm_ui.style()
    area = Gdk.Display.get_default().get_monitor(0).get_workarea()
    shown = []
    column, y = 0, area.y + 30
    for name in opt['on']:
        widget = Widget(name, (area.x, area.y))
        widget.show_all()
        height = widget.get_preferred_size()[1].height
        at = opt['pos'].get(name)
        if not at:
            if y > area.y + 30 and y + height > area.y + area.height:
                column, y = column + 1, area.y + 30
            at = [area.x + area.width - 320 * (column + 1), y]
            y += height + 16
        widget.move(*at)
        shown.append(widget)
    Gtk.main()

if __name__ == '__main__':
    main()
