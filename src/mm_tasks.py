#!/usr/bin/env python3
"""MM Task Manager (Ctrl+Shift+Esc).
   mm_tasks.py [processes|performance|startup|apps|storage|screentime]"""
import datetime, os, subprocess, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Pango
import mm_common as mm
import mm_sys, mm_ui
from mm_ui import label, button

TABS = ('processes', 'performance', 'startup', 'apps', 'storage', 'screentime')

def in_background(job, done):
    threading.Thread(target=lambda: GLib.idle_add(lambda r=job(): done(r) and False), daemon=True).start()

def page():
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=12)

def scrolled(child):
    s = Gtk.ScrolledWindow()
    s.add(child)
    return s

def column(view, title, index, text=None, expand=False):
    cell = Gtk.CellRendererText(xalign=0 if expand else 1, ellipsize=Pango.EllipsizeMode.END)
    col = Gtk.TreeViewColumn(title, cell)
    if text:
        col.set_cell_data_func(cell, lambda _, c, m, i, __: c.set_property('text', text(m[i][index])))
    else:
        col.add_attribute(cell, 'text', index)
    col.set_expand(expand)
    col.set_resizable(True)
    col.set_sort_column_id(index)
    view.append_column(col)

class Graph(Gtk.DrawingArea):
    def __init__(self, title, fixed=None):
        super().__init__(hexpand=True, vexpand=True)
        self.title, self.fixed, self.values, self.now = title, fixed, [0.0] * 60, ''
        self.set_size_request(280, 130)
        self.connect('draw', self.paint)

    def add(self, value, words):
        self.values = self.values[1:] + [value]
        self.now = words
        self.queue_draw()

    def paint(self, _, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cr.set_source_rgb(0.08, 0.137, 0.176)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        top, peak = 40, self.fixed or max(max(self.values), 100 * 1024)
        step = w / (len(self.values) - 1)
        cr.move_to(0, h)
        for n, v in enumerate(self.values):
            cr.line_to(n * step, h - min(1, v / peak) * (h - top))
        cr.line_to(w, h)
        cr.close_path()
        cr.set_source_rgba(0.5, 0.85, 0.82, 0.25)
        cr.fill_preserve()
        cr.set_source_rgb(0.5, 0.85, 0.82)
        cr.set_line_width(1.5)
        cr.stroke()
        cr.select_font_face('Sans')
        cr.set_source_rgb(0.93, 0.96, 0.97)
        cr.set_font_size(13)
        cr.move_to(10, 18)
        cr.show_text(self.title)
        cr.set_font_size(12)
        cr.set_source_rgb(0.57, 0.67, 0.71)
        cr.move_to(10, 34)
        cr.show_text(self.now)

class Tasks(mm_ui.Window):
    def __init__(self, tab='processes'):
        super().__init__('MM Task Manager', 860, 620)
        self.set_icon_name('utilities-system-monitor')
        self.before, self.last, self.groups, self.rows = {}, None, {}, {}
        self.book = Gtk.Notebook()
        for title, make in (('Processes', self.processes_page), ('Performance', self.performance_page),
                            ('Startup', self.startup_page), ('Apps', self.apps_page),
                            ('Storage', self.storage_page), ('Screen time', self.screentime_page)):
            self.book.append_page(make(), Gtk.Label(label=title))
        self.add(self.book)
        self.book.connect('switch-page', lambda _, __, n: self.opened(TABS[n]))
        self.show_all()
        wanted = TABS.index(tab) if tab in TABS else 0
        self.book.set_current_page(wanted)
        self.opened(TABS[wanted])
        self.tick()
        GLib.timeout_add(500, lambda: self.tick() and False)          # first real numbers quickly
        GLib.timeout_add_seconds(2, self.tick)

    def opened(self, name):
        if name == 'startup':
            self.fill_startup()
        elif name == 'apps' and not len(self.app_store):
            self.fill_apps()
        elif name == 'storage' and not self.folder:
            self.scan(mm.HOME)
        elif name == 'screentime':
            self.fill_usage()

    # ---- processes ----
    def processes_page(self):
        box = page()
        top = Gtk.Box(spacing=10)
        self.find = Gtk.SearchEntry(placeholder_text='Find a process')
        self.find.connect('search-changed', lambda *_: self.filtered.refilter())
        top.pack_start(self.find, True, True, 0)
        self.everyone = Gtk.CheckButton(label='Show system processes')
        self.everyone.connect('toggled', lambda *_: self.tick())
        top.add(self.everyone)
        box.add(top)
        # key, name, cpu, memory, disk
        self.store = Gtk.ListStore(str, str, float, float, float)
        self.filtered = self.store.filter_new()
        self.filtered.set_visible_func(lambda m, i, _: self.find.get_text().lower() in (m[i][1] or '').lower())
        self.sorted = Gtk.TreeModelSort(model=self.filtered)
        self.sorted.set_sort_column_id(3, Gtk.SortType.DESCENDING)
        self.view = Gtk.TreeView(model=self.sorted)
        column(self.view, 'Name', 1, expand=True)
        column(self.view, 'CPU', 2, lambda v: '%.1f %%' % v)
        column(self.view, 'Memory', 3, mm_sys.size)
        column(self.view, 'Disk', 4, lambda v: mm_sys.size(v) + '/s' if v >= 1000 else '—')
        self.view.connect('key-press-event', lambda _, e: e.keyval == Gdk.KEY_Delete and (self.end_task() or True))
        box.pack_start(scrolled(self.view), True, True, 0)
        foot = Gtk.Box(spacing=10)
        self.summary = label('', 'dim')
        foot.pack_start(self.summary, True, True, 0)
        foot.add(button('End task', self.end_task))
        box.add(foot)
        return box

    def chosen(self):
        model, at = self.view.get_selection().get_selected()
        return self.groups.get(model[at][0]) if at else None

    def end_task(self):
        g = self.chosen()
        if not g:
            return
        if not g['mine']:
            self.summary.set_text('%s belongs to the system and can’t be ended from here.' % g['name'])
            return
        count = len(g['pids'])
        note = 'Anything unsaved in it is lost.' + (' It has %d processes.' % count if count > 1 else '')
        if mm_sys.VITAL.match(g['name']):
            note = 'This is part of your desktop. Ending it can log you out and lose unsaved work.'
        if not mm_ui.confirm(self, 'End “%s”?' % g['name'], note, 'End task'):
            return
        mm_sys.end(g['pids'])

        def still_there():
            alive = [p for p in g['pids'] if os.path.exists('/proc/%d' % p[0])]
            if alive and mm_sys.end(alive) and mm_ui.confirm(
                    self, '“%s” did not close' % g['name'], 'Force it to stop?', 'Force stop'):
                mm_sys.end(alive, force=True)
            return False
        GLib.timeout_add_seconds(3, still_there)

    def tick(self):
        now, totals = mm_sys.processes(), mm_sys.load()
        seconds = totals['at'] - self.last['at'] if self.last else 0
        self.groups = {'%s/%d' % (n, u): g for (n, u), g in mm_sys.grouped(
            now, self.before, seconds, self.everyone.get_active()).items()}
        for key, at in list(self.rows.items()):              # update rows in place; the selection stays
            if key not in self.groups:
                self.store.remove(at)
                del self.rows[key]
        for key, g in self.groups.items():
            name = g['name'] + (' (%d)' % len(g['pids']) if len(g['pids']) > 1 else '')
            values = [key, name, round(g['cpu'], 1), float(g['memory']), float(g['disk'])]
            if key in self.rows:
                self.store[self.rows[key]] = values
            else:
                self.rows[key] = self.store.append(values)
        if self.last and seconds > 0:
            self.draw_load(totals, seconds)
        self.before, self.last = now, totals
        return True

    def draw_load(self, t, seconds):
        last = self.last
        cpu = 100 * (t['busy'] - last['busy']) / max(1, t['total'] - last['total'])
        memory = 100 * t['memory'] / t['memory_total']
        rate = {k: max(0, t[k] - last[k]) / seconds for k in ('read', 'write', 'got', 'sent')}
        heat = mm_sys.temperature()
        self.graphs['cpu'].add(cpu, '%.0f %%%s' % (cpu, '   %.0f °C' % heat if heat else ''))
        self.graphs['memory'].add(memory, '%s of %s (%.0f %%)' % (mm_sys.size(t['memory']),
                                                                 mm_sys.size(t['memory_total']), memory))
        self.graphs['disk'].add(rate['read'] + rate['write'], 'read %s/s   write %s/s' % (
            mm_sys.size(rate['read']), mm_sys.size(rate['write'])))
        self.graphs['net'].add(rate['got'] + rate['sent'], 'down %s/s   up %s/s' % (
            mm_sys.size(rate['got']), mm_sys.size(rate['sent'])))
        self.summary.set_text('CPU %.0f %%    Memory %.0f %%    %d apps and processes' % (cpu, memory, len(self.groups)))

    # ---- performance ----
    def performance_page(self):
        box = page()
        grid = Gtk.Grid(row_spacing=10, column_spacing=10, row_homogeneous=True, column_homogeneous=True)
        self.graphs = {'cpu': Graph('CPU', 100), 'memory': Graph('Memory', 100),
                       'disk': Graph('Disk'), 'net': Graph('Network')}
        for n, graph in enumerate(self.graphs.values()):
            grid.attach(graph, n % 2, n // 2, 1, 1)
        box.pack_start(grid, True, True, 0)
        model = next((l.split(':', 1)[1].strip() for l in mm_sys.read('/proc/cpuinfo').decode().splitlines()
                      if l.startswith('model name')), 'Processor')
        up = float((mm_sys.read('/proc/uptime').split() or [b'0'])[0])
        box.add(label('%s · %d threads · up %d h %d min when opened' % (
            model, os.cpu_count() or 1, up // 3600, up % 3600 // 60), 'dim', wrap=True))
        return box

    # ---- startup ----
    def startup_page(self):
        box = page()
        box.add(label('What opens when you log in. Switching one off leaves the app installed.', 'dim', wrap=True))
        self.startup_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        box.pack_start(scrolled(self.startup_list), True, True, 0)
        return box

    def fill_startup(self):
        for child in self.startup_list.get_children():
            child.destroy()
        for entry in mm_sys.startup():
            row = Gtk.Box(spacing=12, border_width=6)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            words.add(label(entry['name']))
            words.add(label(entry['note'], 'dim', ellipsize=Pango.EllipsizeMode.END, max_width_chars=60))
            row.pack_start(words, True, True, 0)
            switch = Gtk.Switch(active=entry['on'], valign=Gtk.Align.CENTER)
            switch.connect('notify::active', lambda w, _, e=entry: mm_sys.set_startup(e, w.get_active()))
            row.add(switch)
            self.startup_list.add(row)
        self.startup_list.show_all()

    # ---- apps ----
    def apps_page(self):
        box = page()
        self.app_find = Gtk.SearchEntry(placeholder_text='Find an app')
        box.add(self.app_find)
        self.app_store = Gtk.ListStore(str, str, float, str)          # name, where from, bytes, id
        filtered = self.app_store.filter_new()
        filtered.set_visible_func(lambda m, i, _: self.app_find.get_text().lower() in (m[i][0] or '').lower())
        self.app_find.connect('search-changed', lambda *_: filtered.refilter())
        sorted_ = Gtk.TreeModelSort(model=filtered)
        sorted_.set_sort_column_id(2, Gtk.SortType.DESCENDING)
        self.app_view = Gtk.TreeView(model=sorted_)
        column(self.app_view, 'App', 0, expand=True)
        column(self.app_view, 'Type', 1)
        column(self.app_view, 'Size', 2, lambda v: mm_sys.size(v) if v else '—')
        box.pack_start(scrolled(self.app_view), True, True, 0)
        foot = Gtk.Box(spacing=10)
        self.app_status = label('', 'dim', wrap=True, max_width_chars=60)
        foot.pack_start(self.app_status, True, True, 0)
        self.uninstall_button = button('Uninstall…', self.uninstall)
        foot.add(self.uninstall_button)
        box.add(foot)
        self.apps = {}
        return box

    def fill_apps(self):
        self.app_status.set_text('Looking…')

        def show(found):
            self.app_store.clear()
            self.apps = {a['id']: a for a in found}
            for a in found:
                self.app_store.append([a['name'], 'Flatpak' if a['kind'] == 'flatpak' else 'Package',
                                       float(a['bytes']), a['id']])
            self.app_status.set_text('%d apps. Sizes are for the app itself, not its files.' % len(found))
        in_background(mm_sys.apps, show)

    def uninstall(self):
        model, at = self.app_view.get_selection().get_selected()
        if not at:
            return
        app = self.apps[model[at][3]]
        self.uninstall_button.set_sensitive(False)
        self.app_status.set_text('Checking what would be removed…')

        def ask(result):
            gone, why = result
            if not gone:
                self.app_status.set_text(why)
                self.uninstall_button.set_sensitive(True)
                return
            note = 'This removes: %s%s' % (', '.join(gone[:12]), ' and %d more' % (len(gone) - 12) if len(gone) > 12 else '')
            if not mm_ui.confirm(self, 'Uninstall “%s”?' % app['name'], note, 'Uninstall'):
                self.app_status.set_text('Nothing was removed.')
                self.uninstall_button.set_sensitive(True)
                return
            self.app_status.set_text('Removing %s…' % app['name'])

            def finished(done):
                ok, message = done
                self.uninstall_button.set_sensitive(True)
                if ok:
                    self.fill_apps()
                else:
                    self.app_status.set_text('It was not removed. ' + message[-200:])
            in_background(lambda: mm_sys.remove(app), finished)
        in_background(lambda: mm_sys.removal(app), ask)

    # ---- storage ----
    def storage_page(self):
        box = page()
        self.folder, self.asked = None, 0
        self.space = Gtk.ProgressBar()
        self.space_words = label('', 'dim')
        box.add(self.space_words)
        box.add(self.space)
        row = Gtk.Box(spacing=8)
        row.add(button('Up', self.up))
        self.where = label('', ellipsize=Pango.EllipsizeMode.START)
        row.pack_start(self.where, True, True, 0)
        box.add(row)
        self.files = Gtk.ListStore(str, float, str, bool)             # name, bytes, path, folder
        self.file_view = Gtk.TreeView(model=self.files)
        column(self.file_view, 'Name', 0, expand=True)
        column(self.file_view, 'Size', 1, mm_sys.size)
        self.file_view.connect('row-activated', lambda v, p, c: self.files[p][3] and self.scan(self.files[p][2]))
        box.pack_start(scrolled(self.file_view), True, True, 0)
        foot = Gtk.Box(spacing=8)
        self.file_status = label('Double-click a folder to look inside.', 'dim')
        foot.pack_start(self.file_status, True, True, 0)
        foot.add(button('Open', self.open_item))
        foot.add(button('Move to Trash', self.trash_item))
        box.add(foot)
        return box

    def up(self):
        if self.folder and self.folder != '/':
            self.scan(os.path.dirname(self.folder))

    def scan(self, path):
        self.folder, self.asked = path, self.asked + 1
        asked = self.asked
        self.where.set_text(path)
        self.files.clear()
        self.file_status.set_text('Measuring…')
        disk = os.statvfs(path)
        total, free = disk.f_blocks * disk.f_frsize, disk.f_bavail * disk.f_frsize
        self.space.set_fraction(1 - free / total if total else 0)
        self.space_words.set_text('%s free of %s' % (mm_sys.size(free), mm_sys.size(total)))

        def measure():
            try:
                return mm_sys.contents(path, lambda: asked != self.asked)
            except OSError:
                return []

        def show(found):
            if asked != self.asked:
                return
            for total, name, full, folder in found[:300]:
                self.files.append([('📁 ' if folder else '') + name, float(total), full, folder])
            self.file_status.set_text('Double-click a folder to look inside.' if found else 'Empty, or not readable.')
        in_background(measure, show)

    def picked(self):
        model, at = self.file_view.get_selection().get_selected()
        return model[at][2] if at else None

    def open_item(self):
        path = self.picked()
        if path:
            subprocess.Popen(['xdg-open', path], start_new_session=True)

    def trash_item(self):
        path = self.picked()
        if not path:
            return
        if os.path.dirname(path) == os.path.dirname(mm.HOME) or path == mm.HOME or not path.startswith(mm.HOME + '/') \
                or os.path.basename(path).startswith('.'):
            self.file_status.set_text('Only your own, visible files and folders can be trashed here.')
            return
        if mm_ui.confirm(self, 'Move to Trash?', path + '\nYou can restore it from the Trash.', 'Move to Trash'):
            try:
                Gio.File.new_for_path(path).trash(None)
                self.scan(self.folder)
            except GLib.Error as e:
                self.file_status.set_text(e.message)

    # ---- screen time ----
    def screentime_page(self):
        box = page()
        row = Gtk.Box(spacing=10)
        words = label('Count which app is in front. Kept only on this PC, for 14 days.', 'dim', wrap=True)
        row.pack_start(words, True, True, 0)
        self.counting = Gtk.Switch(active=mm.extras()['usage'], valign=Gtk.Align.CENTER)

        def flip(w, _):
            mm.set_extras(usage=w.get_active())
            if w.get_active():
                mm.ensure_helper()
        self.counting.connect('notify::active', flip)
        row.add(self.counting)
        box.add(row)
        pick = Gtk.Box(spacing=8)
        self.days = Gtk.ComboBoxText()
        for text in ('Today', 'Last 7 days'):
            self.days.append_text(text)
        self.days.set_active(0)
        self.days.connect('changed', lambda *_: self.fill_usage())
        pick.add(self.days)
        self.total = label('', 'big')
        pick.pack_start(self.total, True, True, 0)

        def clear():
            if mm_ui.confirm(self, 'Clear screen time?', 'The counted history is deleted for good.', 'Clear'):
                if os.path.exists(mm_sys.USAGE):
                    os.remove(mm_sys.USAGE)
                self.fill_usage()
        pick.add(button('Clear', clear))
        box.add(pick)
        self.bars = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        box.pack_start(scrolled(self.bars), True, True, 0)
        return box

    def fill_usage(self):
        data = mm.read_json(mm_sys.USAGE, {})
        first = datetime.date.today() - datetime.timedelta(days=6 if self.days.get_active() else 0)
        sums = {}
        for day, apps in data.items():
            if day >= first.isoformat():
                for app, seconds in apps.items():
                    sums[app] = sums.get(app, 0) + seconds
        for child in self.bars.get_children():
            child.destroy()
        spoken = lambda s: '%d h %02d min' % (s // 3600, s % 3600 // 60) if s >= 3600 else '%d min' % (s // 60)
        self.total.set_text(spoken(sum(sums.values())))
        longest = max(sums.values(), default=1)
        for app, seconds in sorted(sums.items(), key=lambda kv: -kv[1])[:30]:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, border_width=6)
            line = Gtk.Box()
            line.pack_start(label(app), True, True, 0)
            line.add(label(spoken(seconds), 'dim'))
            row.add(line)
            row.add(Gtk.ProgressBar(fraction=seconds / longest))
            self.bars.add(row)
        self.bars.show_all()

def main():
    tab = sys.argv[1] if len(sys.argv) > 1 else 'processes'
    lock = mm_ui.only_one('mm-tasks')
    if not lock:
        try:
            gi.require_version('Wnck', '3.0')                # bring the open one forward
            from gi.repository import Wnck
            screen = Wnck.Screen.get_default()
            screen.force_update()
            for w in screen.get_windows():
                if w.get_name() == 'MM Task Manager':
                    w.activate(Gtk.get_current_event_time())
        except (ValueError, ImportError):
            pass
        return
    Tasks(tab)
    Gtk.main()

if __name__ == '__main__':
    main()
