"""The Studio, Desktop and Extras pages of MM Settings."""
import os, shutil, subprocess, tarfile
import gi
from gi.repository import Gtk, Gdk, GLib

import mm_common as mm
import mm_live, mm_snapshot, mm_store, mm_style, mm_theme, mm_ui, mm_widgets

LIB = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')

def run(script, *args):
    subprocess.Popen(['/usr/bin/python3', LIB + '/' + script, *args], start_new_session=True)

def section(w, outer, title, note=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.add(w.text(title, 'name'))
    if note:
        box.add(w.text(note, 'dim', 72))
    outer.add(w.card(box))
    return box

def combo(choices, current, changed):
    made = Gtk.ComboBoxText()
    for value, words in choices:
        made.append(value, words)
    made.set_active_id(current)
    made.connect('changed', lambda c: changed(c.get_active_id()))
    return made

def row(words, widget):
    line = Gtk.Box(spacing=12)
    label = Gtk.Label(label=words, xalign=0)
    label.set_size_request(190, -1)
    line.add(label)
    line.pack_start(widget, True, True, 0)
    return line

def flow(children, per_line=4):
    made = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=per_line,
                       column_spacing=8, row_spacing=8, homogeneous=True)
    for child in children:
        made.add(child)
    return made

def undoable(w, label):
    """A snapshot before a big change. Failing to save one stops the change."""
    mm_snapshot.take('Before ' + label)
    if getattr(w, 'fill_snapshots', None):
        w.fill_snapshots()

def changed_look(w):
    w.paint_style()
    mm_theme.refresh_running()

# ---- Studio: theme, presets, style ----
def studio(w):
    outer = w.column()
    theme = mm_theme.load()

    box = section(w, outer, 'Ready-made themes', 'Colours, curves, dock and wallpaper change together. '
                  'A snapshot is saved first, so you can undo it.')
    paper = Gtk.CheckButton(label='Change the wallpaper too', active=True)
    buttons, sliders = [], {}

    def use(name):
        try:
            undoable(w, name)
            mm_theme.apply(name, paper.get_active())
        except (OSError, subprocess.SubprocessError) as e:
            return w.status.set_text(str(e))
        for key, scale in sliders.items():
            scale.set_value(mm_theme.load()[key])
        for picker, value in zip(pickers, mm_ui.accent_now()):
            rgba = Gdk.RGBA()
            rgba.parse('#' + value)
            picker.set_rgba(rgba)
        changed_look(w)
        w.status.set_text('“%s” is on. Undo it under Extras › Snapshots.' % name)
    for n, name in enumerate(mm_theme.PRESETS):
        button = w.button(name, lambda name=name: use(name))
        mm_ui.add_class(button, 'tint%d' % (n % len(mm_ui.TINTS)))
        buttons.append(button)
    box.add(flow(buttons, 5))
    box.add(paper)
    box.add(w.text('If Dynamic wallpaper is on, it will replace the wallpaper at its next change.', 'dim', 72))

    box = section(w, outer, 'Theme studio', 'Drag and watch this window change.')
    waiting = [0]

    def apply_sliders():
        waiting[0] = 0
        mm_theme.save(**{k: int(s.get_value()) for k, s in sliders.items()})
        changed_look(w)
        return False

    def moved(*_):
        if waiting[0]:
            GLib.source_remove(waiting[0])
        waiting[0] = GLib.timeout_add(250, apply_sliders)
    for key, words, top in (('curve', 'Curve', 300), ('glass', 'Glass cards', 200), ('glow', 'Corner colour glow', 200)):
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, top, 5)
        scale.set_value(theme[key])
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.connect('value-changed', moved)
        sliders[key] = scale
        box.add(row(words, scale))

    now = mm_ui.accent_now()
    pickers = []
    line = Gtk.Box(spacing=8)
    for value in (theme['main'] or now[0], theme['accent'] or now[1]):
        rgba = Gdk.RGBA()
        rgba.parse('#' + value)
        pickers.append(Gtk.ColorButton.new_with_rgba(rgba))
        line.add(pickers[-1])

    def colours(*_):
        hexes = ['%02x%02x%02x' % (round(c.red * 255), round(c.green * 255), round(c.blue * 255))
                 for c in (p.get_rgba() for p in pickers)]
        undoable(w, 'new colours')
        mm_theme.set_colours(*hexes)
        changed_look(w)
    line.add(w.button('Use these colours', colours))
    line.add(w.button('Follow the time of day', lambda: (mm_theme.set_colours('', ''), changed_look(w))))
    box.add(row('Accent colours', line))
    box.add(w.button('Back to the standard look', lambda: [s.set_value(0 if k == 'glow' else 100) for k, s in sliders.items()]))

    box = section(w, outer, 'Style picker', 'Themes installed on this PC. Add more from Cinnamon’s Themes settings.')
    preview = Gtk.Box(spacing=10)

    def show_icons(name):
        for child in preview.get_children():
            child.destroy()
        icons = Gtk.IconTheme()
        icons.set_custom_theme(name)
        for icon in ('folder', 'user-home', 'utilities-terminal', 'text-x-generic', 'preferences-system', 'user-trash'):
            try:
                preview.add(Gtk.Image.new_from_pixbuf(icons.load_icon(icon, 36, Gtk.IconLookupFlags.FORCE_SIZE)))
            except (GLib.Error, TypeError, AttributeError):
                pass
        preview.show_all()

    for kind, (words, schema, key) in mm_style.KINDS.items():
        current = str(mm_style.get(schema, key))

        def pick(value, kind=kind):
            if not value:
                return
            undoable(w, 'style change')
            mm_style.apply(kind, value)
            if kind == 'icons':
                show_icons(value)
        if kind == 'font':
            chooser = Gtk.FontButton()
            if current:
                chooser.set_font_name(current)
            chooser.connect('font-set', lambda c, pick=pick: pick(c.get_font_name()))
        else:
            found = mm_style.choices(kind)
            chooser = combo([(v, v) for v in found], current, pick)
        box.add(row(words, chooser))
        if kind == 'icons':
            box.add(preview)
            show_icons(current or 'Adwaita')
    return outer

# ---- Desktop: dock, snap, widgets, corners, live wallpaper ----
DOCK = HOME + '/.config/mm-dock.json'

def desktop(w):
    outer = w.column()

    box = section(w, outer, 'Dock options', 'Switch MM Dock on under Features. Super + 1…9 opens its icons in order.')
    dock = {'size': 'medium', 'position': 'bottom', 'style': 'glass', 'hide': 'smart', 'numbers': True,
            **mm.read_json(DOCK, {})}

    def put(key, value):
        mm.write_json(DOCK, {**mm.read_json(DOCK, {}), key: value})
        if key == 'numbers':
            import mm_keys
            mm_keys.dock_numbers(value)
        mm_theme.refresh_running()
    for key, words, choices in (
            ('position', 'Where', [('bottom', 'Bottom'), ('left', 'Left'), ('right', 'Right')]),
            ('size', 'Size', [('small', 'Small'), ('medium', 'Medium'), ('large', 'Large')]),
            ('style', 'Style', [('glass', 'Glass'), ('solid', 'Solid'), ('clear', 'Clear')]),
            ('hide', 'Hiding', [('smart', 'When a window needs the space'), ('auto', 'Until the mouse is there'),
                                ('always', 'Always show')])):
        box.add(row(words, combo(choices, dock[key], lambda v, key=key: put(key, v))))
    numbers = Gtk.CheckButton(label='Super + number opens dock items', active=dock['numbers'])
    numbers.connect('toggled', lambda c: put('numbers', c.get_active()))
    box.add(numbers)

    box = section(w, outer, 'Snap layouts', 'Press Super + Z, then pick where the window goes. '
                  'Halves, quarters, thirds and more.')
    box.add(w.button('Try it', lambda: run('mm_snap.py', '--pick')))

    box = section(w, outer, 'Widgets', 'Drag a widget by its title to move it.')
    for name, words in mm_widgets.NAMES.items():
        line = Gtk.Box(spacing=10)
        line.pack_start(Gtk.Label(label=words, xalign=0), True, True, 0)
        switch = Gtk.Switch(active=name in mm_widgets.options()['on'], valign=Gtk.Align.CENTER)
        switch.connect('notify::active', lambda s, _, name=name: mm_widgets.switch(name, s.get_active()))
        line.pack_end(switch, False, False, 0)
        box.add(line)

    box = section(w, outer, 'Hot corners', 'Push the mouse into a corner to run something.')
    now, offered = mm_style.corners(), mm_style.actions()
    for n, words in enumerate(mm_style.CORNERS):
        choices = offered + ([(now[n], 'Your own: ' + now[n][:30])] if now[n] not in dict(offered) else [])

        def corner(value, n=n):
            undoable(w, 'hot corners')
            mm_style.set_corner(n, value)
        box.add(row(words, combo(choices, now[n], corner)))

    box = section(w, outer, 'Live wallpaper', 'A looping video behind your windows. It pauses under full screen or '
                  'maximized windows. It uses more power than a picture, and it covers desktop icons.')
    line = Gtk.Box(spacing=8)

    def choose():
        missing = mm_live.ready()
        if missing:
            return w.status.set_text(missing)
        d = Gtk.FileChooserDialog(title='Choose a video', transient_for=w, action=Gtk.FileChooserAction.OPEN)
        d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Use', Gtk.ResponseType.OK)
        videos = Gtk.FileFilter()
        videos.set_name('Videos')
        for end in mm_live.VIDEOS:
            videos.add_pattern('*' + end)
        d.add_filter(videos)
        path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        if path:
            mm_live.on(path)
            w.status.set_text('Live wallpaper is on.')
    line.add(w.button('Choose a video…', choose))
    line.add(w.button('Switch off', lambda: (mm_live.off(), w.status.set_text('Live wallpaper is off.'))))
    box.add(line)
    return outer

# ---- Extras: handy kit, apps, snapshots ----
def extras(w):
    outer = w.column()

    box = section(w, outer, 'Handy kit', 'To resize or convert pictures, right-click them in the file manager.')
    line = Gtk.Box(spacing=8)
    for words, job in (('Pick a colour', 'colour'), ('Screen ruler', 'ruler')):
        def start(job=job):
            w.iconify()
            GLib.timeout_add(600, lambda: run('mm_handy.py', job) or False)
        line.add(w.button(words, start))
    box.add(line)

    box = section(w, outer, 'Safety snapshots', 'Saves your Cinnamon settings and MM choices. '
                  'One is taken before themes, styles and corners change.')
    listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

    def fill():
        for child in listing.get_children():
            child.destroy()
        for words, path in mm_snapshot.listing()[:6]:
            line = Gtk.Box(spacing=8)
            line.pack_start(Gtk.Label(label=words, xalign=0), True, True, 0)
            line.add(w.button('Go back to this', lambda path=path: back(path)))
            listing.add(line)
        listing.show_all()

    def back(path):
        if not mm_ui.confirm(w, 'Go back to this snapshot?', 'Your desktop settings return to how they were then. '
                             'The current ones are saved first.', 'Go back'):
            return
        try:
            mm_snapshot.take('Before going back')
            mm_snapshot.restore(path)
        except (OSError, subprocess.SubprocessError, tarfile.TarError) as e:
            return w.status.set_text(str(e))
        changed_look(w)
        fill()
        w.status.set_text('Done. Press Ctrl+Alt+Esc once to reload the desktop.')

    def take():
        try:
            mm_snapshot.take('Saved by you')
        except (OSError, subprocess.SubprocessError) as e:
            return w.status.set_text(str(e))
        fill()
    w.fill_snapshots = fill
    box.add(w.button('Save one now', take))
    box.add(listing)
    fill()

    box = section(w, outer, 'App store', 'Popular apps from your system’s software sources. '
                  'Installing asks for your password.')
    ticks, shelf = {}, flow([], 3)
    empty = w.text('Looking for apps…', 'dim', 60)
    box.add(shelf)
    box.add(empty)

    def stock():                        # asking the package system takes a moment, so do it after opening
        try:
            have, can = mm_store.installed(), mm_store.available()
        except OSError:
            have, can = set(), set()
        for package, name, what in mm_store.CATALOG:
            if package not in have and package not in can:
                continue
            tick = Gtk.CheckButton(label=name + ('  ✓' if package in have else ''), tooltip_text=what)
            tick.set_sensitive(package not in have)
            ticks[package] = tick
            shelf.add(tick)
        shelf.show_all()
        empty.set_text('No package list yet. Open Update Manager once and refresh.')
        empty.set_visible(not ticks)
        empty.set_no_show_all(bool(ticks))
        return False
    GLib.idle_add(stock)

    def install():
        wanted = [p for p, t in ticks.items() if t.get_active()]

        def job():
            result = mm_store.install(wanted)
            if result[0]:
                GLib.idle_add(lambda: [(ticks[p].set_active(False), ticks[p].set_sensitive(False),
                                        ticks[p].set_label(ticks[p].get_label() + '  ✓')) for p in wanted] and False)
            return result
        w.work('Installing… this can take a few minutes.', job)
    line = Gtk.Box(spacing=8)
    line.add(mm_ui.add_class(w.button('Install ticked apps', install), 'go'))
    if shutil.which('mintinstall'):
        line.add(w.button('Software Manager', lambda: subprocess.Popen(['mintinstall'], start_new_session=True)))
    box.add(line)
    return outer

