#!/usr/bin/env bash
# A centred menu and search for Cinnamon.
#   bash mint-search.sh                 opens with Alt+Space
#   bash mint-search.sh super           also the Super key, and removes the old menu icon
#   bash mint-search.sh undo
set -e
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
app="$HOME/.config/mm-search.py"
menu="$HOME/.local/share/applications/mm-search.desktop"
setup() { /usr/bin/python3 - "$@" <<'SETUP'
import ast, glob, json, os, subprocess, sys
HOME = os.path.expanduser('~')
STATE = HOME + '/.config/mm-search-keys.json'
APP = HOME + '/.config/mm-search.py'
KB = 'org.cinnamon.desktop.keybindings'
PATH = '/org/cinnamon/desktop/keybindings/custom-keybindings/%s/'
KEYS = {'alt': ['<Alt>space'], 'super-space': ['<Super>space'], 'ctrl': ['<Control>space']}

def gs(*args):
    return subprocess.run(['gsettings', *args], capture_output=True, text=True).stdout.strip()

def array(text):
    return ast.literal_eval(text.replace('@as ', '') or '[]')

def state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'freed': {}, 'menu': {}}

def custom(name, key):
    return gs('get', KB + '.custom-keybinding:' + PATH % name, key)

def names():
    return [n for n in array(gs('get', KB, 'custom-list')) if n != '__dummy__']

def ours():
    return [n for n in names() if 'mm-search.py' in custom(n, 'command')]

def refresh(listed):
    old = array(gs('get', KB, 'custom-list'))
    dummy = [] if '__dummy__' in old else ['__dummy__']       # changing the list makes Cinnamon re-read it
    gs('set', KB, 'custom-list', str(listed + dummy) if listed + dummy else '@as []')

def bind(keys, save):
    mine = ours()
    if mine:                                                  # keep the shortcut you chose
        kept = [k for k in array(custom(mine[0], 'binding')) if not k.startswith('Super_')]
        if kept:
            keys = kept + [k for k in keys if k.startswith('Super_')]
    name = mine[0] if mine else next('custom%d' % i for i in range(99) if 'custom%d' % i not in names())
    schema = KB + '.custom-keybinding:' + PATH % name
    gs('set', schema, 'name', 'MM Search')
    gs('set', schema, 'command', '/usr/bin/python3 ' + APP)
    gs('set', schema, 'binding', str(keys))
    refresh(names() if name in names() else names() + [name])
    for key in gs('list-keys', KB + '.wm').split():           # take the keys off window shortcuts
        now = array(gs('get', KB + '.wm', key))
        if set(now) & set(keys):
            save['freed'].setdefault(key, now)
            left = [k for k in now if k not in keys]
            gs('set', KB + '.wm', key, str(left) if left else '@as []')

def menu_key(off, save):
    """Take the Super key from the normal menu (or give it back)."""
    done = False
    for path in glob.glob(HOME + '/.config/cinnamon/spices/menu@cinnamon.org/*.json'):
        try:
            with open(path) as f:
                data = json.load(f)
            setting = data['overlay-key']
        except (OSError, ValueError, KeyError):
            continue
        if off:
            save['menu'].setdefault(path, setting['value'])
            setting['value'] = '::'
        elif path in save['menu']:
            setting['value'] = save['menu'][path]
        with open(path, 'w') as f:
            json.dump(data, f, indent=4)
        done = True
    return done

def menu_icon(remove, save):
    """Take the normal menu off the panel, or put it back with its own settings."""
    folder = HOME + '/.config/cinnamon/spices/menu@cinnamon.org/'
    applets = array(gs('get', 'org.cinnamon', 'enabled-applets'))
    if remove:
        found = [a for a in applets if ':menu@cinnamon.org:' in a]
        if not found:
            return
        for path in glob.glob(folder + '*.json'):          # Cinnamon may delete these
            with open(path) as f:
                save.setdefault('menu_files', {})[path] = f.read()
        save['menu_applets'] = found
        gs('set', 'org.cinnamon', 'enabled-applets', str([a for a in applets if a not in found]))
    elif save.get('menu_applets'):
        os.makedirs(folder, exist_ok=True)
        for path, text in save.pop('menu_files', {}).items():
            with open(path, 'w') as f:
                f.write(text)
        back = [a for a in save.pop('menu_applets') if a not in applets]
        gs('set', 'org.cinnamon', 'enabled-applets', str(applets + back))

save = state()
if sys.argv[1] == 'undo':
    refresh([n for n in names() if n not in ours()])
    for key, value in save['freed'].items():
        gs('set', KB + '.wm', key, str(value))
    menu_icon(False, save)
    menu_key(False, save)
    if os.path.exists(STATE):
        os.remove(STATE)
else:
    keys = list(KEYS[sys.argv[2]])
    if sys.argv[3] == 'super':
        menu_icon(True, save)          # copy the menu settings before changing them
        menu_key(True, save)
        keys += ['Super_L', 'Super_R']
    else:
        menu_icon(False, save)
        menu_key(False, save)
    bind(keys, save)
    with open(STATE, 'w') as f:
        json.dump(save, f, indent=2)
SETUP
}

if [ "${1:-}" = undo ]; then
  setup undo
  pkill -f 'python3[0-9.]* .*mm-search\.py' || true
  rm -f "$app" "$menu" "$HOME/.config/autostart/mm-search.desktop"
  echo "Removed. Press Ctrl+Alt+Esc once to reload the keys."
  exit 0
fi

sudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0
mkdir -p "$HOME/.config" "$(dirname "$menu")"
cat > "$app" <<'PY'
#!/usr/bin/env python3
"""MM Search: a centred app menu that also searches windows, files, sums, actions and the web."""
import os, socket, sys

SOCK = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', 'mm-search-%d.sock' % os.getuid())

def poke(word):
    """Ask the copy already in memory to open. This is why the menu appears at once."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(SOCK)
            s.sendall(word)
        return True
    except OSError:
        return False

if __name__ == '__main__' and poke(b'ping' if '--background' in sys.argv else b'toggle'):
    sys.exit(0)

import ast, json, operator, shutil, subprocess, threading, time, urllib.parse
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Pango

sys.path.insert(0, os.environ.get('MM_LIB', '/usr/lib/mm-desktop'))
try:
    import mm_common as mm                        # weather and reminders
except ImportError:
    mm = None
try:
    gi.require_version('Wnck', '3.0')
    from gi.repository import Wnck
except (ValueError, ImportError):
    Wnck = None

HOME = os.path.expanduser('~')
CONFIG = HOME + '/.config/mm-search.json'
COLS = 6
ENGINES = {'Brave': 'https://search.brave.com/search?q=', 'Google': 'https://www.google.com/search?q=',
           'DuckDuckGo': 'https://duckduckgo.com/?q=', 'YouTube Music': 'https://music.youtube.com/search?q='}
THEMES = {'Follow wallpaper': None, 'Teal and gold': ('7fd8d0', 'ffd27a'), 'Cyan and pink': ('59e6ff', 'ff73bf'),
          'Violet and mint': ('b399ff', '8cffcc'), 'Green': ('59f28c', 'ccff99'),
          'Sunset orange': ('ff8066', 'ffad4d'), 'Ice white': ('bfdbff', 'f5faff')}
SIZES = {'Small': (620, 420), 'Medium': (760, 520), 'Large': (900, 620)}
PLACES = ['Centre', 'Upper third']
SOURCES = [('apps', 'Apps and settings'), ('windows', 'Open windows'), ('files', 'Files and folders'),
           ('calc', 'Calculator'), ('actions', 'Lock, sleep, restart'), ('web', 'Web search')]
ACTIONS = [('Lock screen', 'system-lock-screen', ['cinnamon-screensaver-command', '--lock']),
           ('Sleep', 'system-suspend', ['systemctl', 'suspend']),
           ('Log out', 'system-log-out', ['cinnamon-session-quit', '--logout']),
           ('Restart', 'system-reboot', ['cinnamon-session-quit', '--reboot']),
           ('Shut down', 'system-shutdown', ['cinnamon-session-quit', '--power-off'])]

def options():
    opt = {'size': 'Medium', 'place': 'Centre', 'theme': 'Follow wallpaper', 'engine': 'Brave',
           'grid': True, **{k: True for k, _ in SOURCES}}
    try:
        with open(CONFIG) as f:
            opt.update(json.load(f))
    except (OSError, ValueError):
        pass
    return opt

def colours(name):
    if THEMES.get(name):
        return THEMES[name]
    try:                                        # the table written by mint-colours.sh
        keys = []
        with open(HOME + '/.config/mm-colours.txt') as f:
            for line in f:
                part = line.split()
                if part and not part[0].startswith('#'):
                    h, m = part[0].split(':')
                    keys.append((int(h) * 60 + int(m), [list(bytes.fromhex(x)) for x in part[1:3]]))
        keys.sort()
        now = time.localtime().tm_hour * 60 + time.localtime().tm_min
        i = max((n for n, k in enumerate(keys) if k[0] <= now), default=len(keys) - 1)
        (a, one), (b, two) = keys[i], keys[(i + 1) % len(keys)]
        mix = ((now - a) % 1440) / ((b - a) % 1440 or 1440)
        return tuple(bytes(round(x + (y - x) * mix) for x, y in zip(c, d)).hex() for c, d in zip(one, two))
    except (OSError, ValueError, IndexError):
        return THEMES['Teal and gold']

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}

def calculate(text):
    """Arithmetic only; returns None for anything else."""
    def walk(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            a, b = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
                raise ValueError
            return OPS[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.operand))
        raise ValueError
    if not any(c in text for c in '+-*/%^x') or len(text) > 60:
        return None
    try:
        v = walk(ast.parse(text.replace('^', '**').replace('x', '*'), mode='eval').body)
        return '{:.10g}'.format(v)
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None

def matches(words, name):
    name = name.lower()
    return all(w in name for w in words)

class Item:
    def __init__(self, title, note, icon, run):
        self.title, self.note, self.run = title, note, run
        self.icon = Gio.ThemedIcon.new(icon) if isinstance(icon, str) else icon

class Finder(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='MM Search')
        self.opt, self.files, self.items, self.index = options(), app.files, [], 0
        self.apps = app.apps()
        screen = self.get_screen()
        if screen.get_rgba_visual():
            self.set_visual(screen.get_rgba_visual())
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_keep_above(True)
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(screen, self.style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.paint_css()

        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, name='frame')
        top = Gtk.Box(spacing=8)
        self.entry = Gtk.SearchEntry(placeholder_text='Search apps, windows, files, sums or the web')
        self.entry.connect('changed', lambda *_: self.refresh())
        gear = Gtk.MenuButton(image=Gtk.Image.new_from_icon_name('emblem-system-symbolic', Gtk.IconSize.BUTTON))
        gear.set_popover(self.settings(gear))
        self.gear = gear
        top.pack_start(self.entry, True, True, 0)
        top.pack_start(gear, False, False, 0)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        frame.pack_start(top, False, False, 0)
        frame.pack_start(self.scroll, True, True, 0)
        power = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        for title, icon, command in (ACTIONS[0], ACTIONS[2], ACTIONS[4]):
            button = Gtk.Button(image=Gtk.Image.new_from_icon_name(icon + '-symbolic', Gtk.IconSize.BUTTON),
                                tooltip_text=title)
            button.connect('clicked', lambda _, c=command: (subprocess.Popen(c), self.dismiss()))
            power.add(button)
        frame.pack_start(power, False, False, 0)
        self.add(frame)

        self.connect('key-press-event', self.key)
        self.connect('focus-out-event', self.lost_focus)
        self.fit()
        self.refresh()
        self.show_all()
        self.present_with_time(now(self))
        self.entry.grab_focus()
        if self.opt['files']:
            threading.Thread(target=self.index_files, daemon=True).start()

    def dismiss(self):
        app = self.get_application()
        if app.window is self:
            app.window = None
        self.destroy()
        if not app.resident:
            app.quit()

    def paint_css(self):
        main, accent = colours(self.opt['theme'])
        try:
            with open(HOME + '/.config/mm-theme.json') as f:
                curve = max(0, min(300, json.load(f)['curve'])) / 100
        except (OSError, ValueError, KeyError, TypeError):
            curve = 1
        rgb = lambda a: 'rgba(%d,%d,%d,%s)' % (*bytes.fromhex(main), a)
        self.style.load_from_data(('''
            window { background: transparent; }
            #frame { background-color: rgba(19,22,48,0.97); border: 1px solid %s; border-radius: %dpx; padding: 20px;
                     }
            #frame label { color: #eef4f6; }
            #frame label.note { color: #9fb4bd; font-size: 11px; }
            #frame label.head { color: #%s; font-weight: bold; }
            #frame entry { background: rgba(0,0,0,0.3); color: #fff; border: 1px solid %s; border-radius: 8px;
                           padding: 9px 14px; font-size: 16px; box-shadow: none; }
            #frame button { background: none; border: none; box-shadow: none; border-radius: 8px; color: #eef4f6; }
            #frame button:hover { background: %s; }
            #frame .item { border-radius: 8px; padding: 7px 10px; }
            #frame .item.picked { background-image: linear-gradient(%s, %s); }
            scrollbar, scrollbar trough { background: transparent; border: none; }
        ''' % (rgb(0.6), round(14 * curve), accent, rgb(0.55), rgb(0.16), rgb(0.28), rgb(0.28))).encode())

    def fit(self):
        d = Gdk.Display.get_default()
        area = (d.get_primary_monitor() or d.get_monitor(0)).get_workarea()
        w, h = SIZES[self.opt['size']]
        self.set_size_request(w, h)
        self.resize(w, h)
        y = (area.height - h) // (2 if self.opt['place'] == 'Centre' else 5)
        self.move(area.x + (area.width - w) // 2, area.y + y)

    # ---- searching ----
    def index_files(self):
        found, skip = [], {'node_modules', '__pycache__', 'snap', 'Android', 'venv', 'build'}
        for root, dirs, names in os.walk(HOME):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in skip]
            found += [(n, os.path.join(root, n)) for n in dirs + names if not n.startswith('.')]
            if len(found) > 60000:
                break
        self.files = self.get_application().files = found
        GLib.idle_add(lambda: self.get_application().window is self and self.entry.get_text()
                      and self.refresh() or False)

    def results(self, text):
        words, o, out = text.lower().split(), self.opt, []
        if mm and mm.extras()['reminders']:
            found = mm.parse_reminder(text)
            if found:
                out.append(Item('Remind: ' + found[0], mm.when_words(found[1]) + ' · press Enter to set',
                                'appointment-soon', lambda f=found: mm.add_reminder(*f)))
        if mm:
            out += [Item(*c) for c in mm.commands(text)]
        if mm and len(words) == 2 and words[1] == 'mode' and words[0] in ('work', 'movie', 'game', 'night', 'normal'):
            lib = os.environ.get('MM_LIB', '/usr/lib/mm-desktop')
            out.append(Item(words[0].title() + ' mode', 'MM Desktop', 'preferences-desktop', lambda m=words[0]:
                            subprocess.Popen(['/usr/bin/python3', lib + '/mm_modes.py', m], start_new_session=True)))
        if o['calc']:
            value = calculate(text.strip())
            if value:
                out.append(Item(value, 'Enter copies the answer', 'accessories-calculator', lambda: self.copy(value)))
        if o['windows'] and Wnck:
            screen = Wnck.Screen.get_default()
            screen.force_update()
            for w in screen.get_windows():
                if not w.is_skip_tasklist() and w.get_name() != 'MM Search' and matches(words, w.get_name()):
                    out.append(Item(w.get_name(), 'Switch to window', 'preferences-system-windows',
                                    lambda w=w: w.activate(int(time.time()))))
        if o['apps']:
            hits = [a for a in self.apps if matches(words, ' '.join(
                (a.get_display_name(), a.get_description() or '', a.get_executable() or '')))]
            hits.sort(key=lambda a: not a.get_display_name().lower().startswith(words[0]))
            out += [Item(a.get_display_name(), a.get_description() or 'Application',
                         a.get_icon() or 'application-x-executable', lambda a=a: a.launch([], None))
                    for a in hits[:8]]
        if o['actions']:
            out += [Item(n, 'Action', i, lambda c=c: subprocess.Popen(c))
                    for n, i, c in ACTIONS if matches(words, n)]
        if o['files'] and len(text.strip()) > 1:
            hits = sorted((f for f in self.files if matches(words, f[0]) and not f[0].endswith('.desktop')),
                          key=lambda f: (not f[0].lower().startswith(words[0]), f[1].count('/'), len(f[0])))
            for name, path in hits[:8]:
                kind = 'folder' if os.path.isdir(path) else Gio.content_type_get_icon(
                    Gio.content_type_guess(name, None)[0])
                out.append(Item(name, path.replace(HOME, '~', 1), kind, lambda p=path: self.open(
                    Gio.File.new_for_path(p).get_uri())))
        if o['web']:
            out.append(Item('Search the web for “%s”' % text.strip(), o['engine'], 'web-browser',
                            lambda: self.open(ENGINES[o['engine']] + urllib.parse.quote_plus(text.strip()))))
        return out

    def refresh(self):
        text = self.entry.get_text()
        grid = not text.strip()
        if grid:
            self.items = [Item(a.get_display_name(), '', a.get_icon() or 'application-x-executable',
                               lambda a=a: a.launch([], None)) for a in self.apps] if self.opt['grid'] else []
        else:
            self.items = self.results(text)
        for child in self.scroll.get_children():
            self.scroll.remove(child)
        box = Gtk.Grid(column_homogeneous=grid, row_spacing=4, column_spacing=4)
        self.cells = []
        for n, item in enumerate(self.items):
            icon = Gtk.Image.new_from_gicon(item.icon, Gtk.IconSize.DIALOG)
            icon.set_pixel_size(48 if grid else 30)
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if grid else Gtk.Orientation.HORIZONTAL,
                           spacing=6 if grid else 12)
            cell.pack_start(icon, False, False, 0)
            name = Gtk.Label(label=item.title, ellipsize=Pango.EllipsizeMode.END,
                             max_width_chars=12 if grid else 60, xalign=0.5 if grid else 0)
            if grid:
                cell.pack_start(name, False, False, 0)
            else:
                lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                note = Gtk.Label(label=item.note, ellipsize=Pango.EllipsizeMode.END, max_width_chars=70, xalign=0)
                note.get_style_context().add_class('note')
                lines.pack_start(name, False, False, 0)
                lines.pack_start(note, False, False, 0)
                cell.pack_start(lines, True, True, 0)
            press = Gtk.EventBox(tooltip_text=item.title)
            press.add(cell)
            cell.get_style_context().add_class('item')
            press.connect('button-release-event', lambda _, e, n=n: e.button == 1 and self.run(n))
            box.attach(press, n % COLS if grid else 0, n // COLS if grid else n, 1, 1)
            if not grid:
                press.set_hexpand(True)
            self.cells.append(cell)
        self.grid, self.index = grid, 0
        self.scroll.add(box)
        self.scroll.show_all()
        self.scroll.get_vadjustment().set_value(0)
        self.pick(0)

    def pick(self, n):
        if not self.cells:
            return
        self.cells[self.index].get_style_context().remove_class('picked')
        self.index = max(0, min(n, len(self.cells) - 1))
        cell = self.cells[self.index]
        cell.get_style_context().add_class('picked')
        a, view = cell.get_parent().get_allocation(), self.scroll.get_vadjustment()
        if a.y >= 0:
            view.clamp_page(a.y, a.y + a.height)

    # ---- doing ----
    def run(self, n):
        if 0 <= n < len(self.items):
            self.hide()
            try:
                self.items[n].run()
            except (OSError, GLib.Error) as e:
                print(e, file=sys.stderr)
            GLib.timeout_add(150, lambda: self.dismiss())

    def open(self, uri):
        Gio.AppInfo.launch_default_for_uri(uri, None)

    def copy(self, value):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(value, -1)
        clip.store()

    def key(self, _, event):
        k, step = event.keyval, COLS if getattr(self, 'grid', False) else 1
        if k == Gdk.KEY_Escape:
            self.dismiss()
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.run(self.index)
        elif k == Gdk.KEY_Down:
            self.pick(self.index + step)
        elif k == Gdk.KEY_Up:
            self.pick(self.index - step)
        elif k in (Gdk.KEY_Left, Gdk.KEY_Right) and self.grid:
            self.pick(self.index + (1 if k == Gdk.KEY_Right else -1))
        else:
            return False
        return True

    def lost_focus(self, *_):
        def check():
            if self.get_application().window is self and not self.is_active() and not self.gear.get_active():
                self.dismiss()
        GLib.timeout_add(150, check)

    # ---- settings ----
    def settings(self, anchor):
        pop = Gtk.Popover(relative_to=anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, border_width=12)

        def put(key, value):
            self.opt[key] = value
            with open(CONFIG, 'w') as f:
                json.dump(self.opt, f, indent=2)
            self.paint_css()
            self.fit()
            self.refresh()

        for key, title, choices in (('theme', 'Colours', THEMES), ('size', 'Size', SIZES),
                                    ('place', 'Opens at', PLACES), ('engine', 'Web search with', ENGINES)):
            box.add(Gtk.Label(label=title, xalign=0))
            combo = Gtk.ComboBoxText()
            for c in choices:
                combo.append(c, c)
            combo.set_active_id(self.opt[key])
            combo.connect('changed', lambda c, key=key: put(key, c.get_active_id()))
            box.add(combo)
        box.add(Gtk.Separator())
        for key, title in [('grid', 'Show all apps before typing')] + SOURCES:
            check = Gtk.CheckButton(label=title, active=self.opt[key])
            check.connect('toggled', lambda c, key=key: put(key, c.get_active()))
            box.add(check)
        box.show_all()
        pop.add(box)
        return pop

def now(window):
    try:
        gi.require_version('GdkX11', '3.0')
        from gi.repository import GdkX11
        return GdkX11.x11_get_server_time(window.get_window())
    except (ValueError, ImportError, TypeError):
        return Gdk.CURRENT_TIME

def one_each(apps):
    """The same program installed twice (system, Flatpak, a copy of your own) is listed once."""
    seen, out = set(), []
    for app in apps:
        name = ' '.join(app.get_display_name().lower().split())
        if name not in seen:
            seen.add(name)
            out.append(app)
    return out

class App(Gtk.Application):
    def __init__(self, resident=True):
        super().__init__(application_id='local.mm.search')
        self.window, self.files, self.known, self.resident = None, [], None, resident

    def apps(self):
        if self.known is None:
            self.known = one_each(sorted((a for a in Gio.AppInfo.get_all() if a.should_show()),
                                         key=lambda a: a.get_display_name().lower()))
        return self.known

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.watcher = Gio.AppInfoMonitor.get()                 # new installs show up
        self.watcher.connect('changed', lambda *_: setattr(self, 'known', None))
        self.apps()
        try:
            if os.path.exists(SOCK):
                os.unlink(SOCK)
            self.server = socket.socket(socket.AF_UNIX)
            self.server.bind(SOCK)
            os.chmod(SOCK, 0o600)
            self.server.listen(4)
            GLib.io_add_watch(self.server.fileno(), GLib.IO_IN, self.knock)
            self.hold()
        except OSError:
            self.resident = False

    def knock(self, *_):
        conn, _ = self.server.accept()
        with conn:
            conn.settimeout(1)
            try:
                word = conn.recv(16)
            except OSError:
                return True
        if word == b'toggle':
            self.toggle()
        return True

    def toggle(self):
        if self.window:                      # pressing the shortcut again closes it
            self.window.dismiss()
        else:
            self.window = Finder(self)

    def do_activate(self):
        if '--background' not in sys.argv or self.window:
            self.toggle()

if __name__ == '__main__':
    App().run([])
PY
pkill -f 'python3[0-9.]* .*mm-search\.py' || true
mkdir -p "$HOME/.config/autostart"
printf '[Desktop Entry]\nType=Application\nName=MM Search (ready)\nNoDisplay=true\nExec=/usr/bin/python3 %s --background\n' "$app" > "$HOME/.config/autostart/mm-search.desktop"
printf '[Desktop Entry]\nType=Application\nName=MM Search\nIcon=system-search\nCategories=Utility;\nExec=/usr/bin/python3 %s\n' "$app" > "$menu"
extra=none; [ "${1:-}" = super ] && extra=super
setup apply alt "$extra"
[ -n "${DISPLAY:-}" ] && setsid -f /usr/bin/python3 "$app" --background >/dev/null 2>&1 || true
echo "Done. Press Ctrl+Alt+Esc once, then try Alt+Space."
