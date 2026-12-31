"""The shared look of MM's small windows."""
import fcntl, json, os, re, time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

CFG = os.path.expanduser('~/.config/')
TINTS = (('#ff7ab6', '#ff9d6c'), ('#8b7cff', '#5aa8ff'), ('#2fd3c4', '#5ae08f'),
         ('#ffb648', '#ff7a7a'), ('#c56bff', '#ff6fb5'), ('#4cc3ff', '#6d7bff'))

def theme():
    try:
        with open(CFG + 'mm-theme.json') as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return {'curve': 100, 'glass': 100, 'glow': 0, 'main': '', 'accent': '', **data}

def shaped(text, chosen):
    """Apply the Studio sliders: how round, how glassy, how much glow."""
    curve, glass, glow = (max(0, min(200, chosen[k])) / 100 for k in ('curve', 'glass', 'glow'))
    if curve < 0.6:                                            # nearly square: no pill shapes
        text = text.replace('border-radius: 999px', 'border-radius: %dpx' % round(curve * 24))
    text = re.sub(r'border-radius: (\d+)px',
                  lambda m: m[0] if m[1] == '999' else 'border-radius: %dpx' % round(int(m[1]) * curve), text)
    text = text.replace('alpha(white, 0.062)', 'alpha(white, %.3f)' % (0.062 * glass))
    return re.sub(r'radial-gradient\(([^,]+), alpha\(([^,]+), ([0-9.]+)\)',
                  lambda m: 'radial-gradient(%s, alpha(%s, %.3f)' % (m[1], m[2], min(0.9, float(m[3]) * glow)), text)

def accent_now():
    """(main, accent) as hex, matching the desktop's colour for this time of day."""
    chosen = theme()
    if chosen['main']:
        return chosen['main'], chosen['accent']
    try:
        keys = []
        with open(CFG + 'mm-colours.txt') as f:
            for line in f:
                part = line.split()
                if len(part) >= 3 and not part[0].startswith('#'):
                    h, m = part[0].split(':')
                    keys.append((int(h) * 60 + int(m), part[1:3]))
        keys.sort()
        now = time.localtime().tm_hour * 60 + time.localtime().tm_min
        i = max((n for n, k in enumerate(keys) if k[0] <= now), default=len(keys) - 1)
        (a, one), (b, two) = keys[i], keys[(i + 1) % len(keys)]
        mix = ((now - a) % 1440) / ((b - a) % 1440 or 1440)
        return tuple(bytes(round(x + (y - x) * mix) for x, y in zip(bytes.fromhex(c), bytes.fromhex(d))).hex()
                     for c, d in zip(one, two))
    except (OSError, ValueError, IndexError):
        return '7fd8d0', 'ffd27a'

# A flat, quiet look. Coloured corner glow is off unless Studio turns it up.
GLASS = """
window.mm.round, window.mm-glass, window.mm-alert { border-radius: 14px; }
window.mm, dialog, window.mm-glass {
  background-color: #10142a; color: #f3f4ff;
  background-image: radial-gradient(circle at top left, alpha(@main, 0.34), transparent 55%),
                    radial-gradient(circle at top right, alpha(#8b7cff, 0.34), transparent 55%),
                    radial-gradient(circle at bottom right, alpha(#ff7ab6, 0.24), transparent 55%),
                    linear-gradient(#141826, #141826); }
viewport, stack, scrolledwindow, list, iconview, flowbox, flowboxchild, treeview.view, textview, textview text,
notebook, notebook stack, box { background-color: transparent; }
label, checkbutton, radiobutton, treeview.view { color: #f3f4ff; }
.dim { color: #a9afd0; font-size: 12px; }
.big { font-size: 20px; font-weight: bold; }
.name { font-size: 14px; font-weight: bold; }
.credit { color: #6f76a0; font-size: 10px; }
headerbar { background: rgba(10, 12, 30, 0.92); border: none; border-bottom: 1px solid alpha(white, 0.08);
            box-shadow: none; min-height: 46px; }
headerbar .title { color: #ffffff; font-weight: bold; }
.card, .side { border: 1px solid alpha(white, 0.11); }
.card { background-color: alpha(white, 0.062); border-top-color: alpha(white, 0.24); border-radius: 12px;
        padding: 16px; box-shadow: 0 6px 16px alpha(black, 0.28); }
.card:hover { background-color: alpha(white, 0.10); border-color: alpha(@main, 0.55); }
.card.lit { border-color: alpha(@main, 0.60);
            background-image: linear-gradient(alpha(@main, 0.12), alpha(@main, 0.12)); }
.hero { background-image: linear-gradient(alpha(@main, 0.16), alpha(@main, 0.16));
        border: 1px solid alpha(white, 0.14); border-radius: 12px; padding: 20px 24px;
        box-shadow: none; }
.hero .big { font-size: 26px; color: #ffffff; }
.hero .dim { color: #f1efff; font-size: 13px; }
button { background-image: none; background-color: alpha(white, 0.09); color: #f3f4ff;
         border: 1px solid alpha(white, 0.14); border-radius: 8px; padding: 6px 16px;
         box-shadow: none; text-shadow: none; -gtk-icon-shadow: none; }
button:hover { background-color: alpha(white, 0.17); border-color: alpha(@main, 0.8); }
button.go, button:checked, button.on, button.suggested-action {
  background-image: linear-gradient(@main, @main); border-color: transparent; color: #12132b;
  font-weight: bold; }
button.go label, button:checked label, button.on label, button.suggested-action label { color: #12132b; }
button:disabled label { color: #6b7196; }
switch { border-radius: 999px; background-image: none; background-color: alpha(white, 0.14);
         border: 1px solid alpha(white, 0.16); box-shadow: none; color: transparent; }
switch:checked { background-image: linear-gradient(@main, @main); border-color: transparent; }
switch slider { border-radius: 999px; background-image: none; background-color: #ffffff; border: none;
                box-shadow: 0 1px 4px alpha(black, 0.4); }
entry { background-image: none; background-color: alpha(black, 0.28); color: #ffffff;
        border: 1px solid alpha(white, 0.14); border-radius: 8px; box-shadow: none; }
entry:focus { border-color: @main; box-shadow: 0 0 0 2px alpha(@main, 0.25); }
combobox button { padding: 5px 12px; }
menu, .menu, .context-menu { background-color: #1b2042; color: #f3f4ff; border: 1px solid alpha(white, 0.14);
                             border-radius: 10px; padding: 5px; }
menuitem { border-radius: 8px; padding: 5px 10px; }
menuitem:hover { background-color: alpha(@main, 0.28); }
checkbutton check { border-radius: 5px; background-image: none; background-color: alpha(black, 0.3);
                    border: 1px solid alpha(white, 0.3); }
checkbutton check:checked { background-color: @main; border-color: @main; color: #12132b; }
row { border-radius: 8px; }
row:selected, treeview.view:selected, iconview:selected {
  background-color: alpha(@main, 0.30); color: #ffffff; border-radius: 8px; }
treeview.view header button { background-color: alpha(white, 0.08); border: none; border-radius: 0; }
calendar { background-color: transparent; color: #f3f4ff; border: none; }
calendar.header, calendar.button, calendar.highlight { background-color: transparent; color: #f3f4ff; border: none; }
calendar:selected { background-color: alpha(#8b7cff, 0.7); color: #ffffff; border-radius: 5px; }
calendar:indeterminate { color: alpha(white, 0.28); }
notebook { border: none; }
notebook header { background: alpha(black, 0.26); border: none; padding: 6px 8px; }
notebook tab { padding: 6px 16px; border: none; border-radius: 8px; margin: 0 3px; box-shadow: none; }
notebook tab label { color: #c3c8e8; }
notebook tab:checked { background-image: linear-gradient(@main, @main); }
notebook tab:checked label { color: #12132b; font-weight: bold; }
progressbar trough { background-color: alpha(white, 0.10); border: none; border-radius: 999px; min-height: 9px; }
progressbar progress { background-image: linear-gradient(@main, @main); border: none;
                       border-radius: 8px; min-height: 9px; }
scale trough { background-color: alpha(white, 0.12); border: none; border-radius: 999px; min-height: 6px; }
scale highlight { background-image: linear-gradient(@main, @main); border: none; border-radius: 999px; }
scale slider { background-image: none; background-color: #ffffff; border: none; box-shadow: 0 1px 4px alpha(black, 0.4); }
scrollbar, scrollbar trough { background-color: transparent; border: none; }
scrollbar slider { background-color: alpha(white, 0.22); border-radius: 999px; }
.side { background-color: rgba(8, 10, 26, 0.55); border-width: 0 1px 0 0; padding: 12px 10px; }
.side row { padding: 8px 10px; margin: 2px 0; color: #b9bfe0; }
.side row:hover { background-color: alpha(white, 0.08); }
.side row:selected { background-image: linear-gradient(alpha(@main, 0.24), alpha(@main, 0.24)); }
.badge { border-radius: 8px; padding: 11px; }
.badge.small { border-radius: 8px; padding: 4px; }
.badge image { color: #ffffff; }
.emoji { font-size: 24px; background: transparent; border: none; padding: 2px; }
"""

def css(main=None, accent=None):
    now = accent_now()
    colours = '@define-color main #%s;\n@define-color accent #%s;\n' % (main or now[0], accent or now[1])
    tints = ''.join('.tint%d { background-image: linear-gradient(135deg, %s, %s); }\n' % (n, a, b)
                    for n, (a, b) in enumerate(TINTS))
    return (colours + shaped(GLASS, theme()) + tints).encode()

_provider = None

def style():
    global _provider
    if _provider:
        _provider.load_from_data(css())
    else:
        _provider = Gtk.CssProvider()
        _provider.load_from_data(css())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), _provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

def rounded(window):
    """Give a window without a title bar curved, see-through corners."""
    screen = window.get_screen()
    if screen.get_rgba_visual():
        window.set_visual(screen.get_rgba_visual())
        add_class(window, 'round')

def add_class(widget, *names):
    for name in names:
        widget.get_style_context().add_class(name)
    return widget

class Window(Gtk.Window):
    """A glassy window that quits the program when closed."""
    def __init__(self, title, width, height, escape=True):
        super().__init__(title=title)
        style()
        self.get_style_context().add_class('mm')
        self.set_default_size(width, height)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect('destroy', lambda *_: Gtk.main_quit())
        if escape:
            self.connect('key-press-event',
                         lambda _, e: self.destroy() or True if e.keyval == Gdk.KEY_Escape else False)

def label(text, kind=None, **more):
    made = Gtk.Label(label=text, xalign=0, **more)
    if kind:
        made.get_style_context().add_class(kind)
    return made

def button(title, action, **more):
    made = Gtk.Button(label=title, **more)
    made.connect('clicked', lambda *_: action())
    return made

def confirm(parent, title, note, yes='Yes'):
    d = Gtk.MessageDialog(transient_for=parent, modal=True, text=title)
    d.get_style_context().add_class('mm')
    d.format_secondary_text(note)
    d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, yes, Gtk.ResponseType.OK)
    answer = d.run() == Gtk.ResponseType.OK
    d.destroy()
    return answer

def only_one(name):
    """A lock file for 'one copy at a time'; None if another copy holds it."""
    os.makedirs(os.path.expanduser('~/.cache'), exist_ok=True)
    handle = open(os.path.expanduser('~/.cache/%s.lock' % name), 'a+')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle
