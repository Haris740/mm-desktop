#!/usr/bin/env python3
"""MM Settings: switch each part of the MM Desktop on or off, customize it, back it up."""
import ast, glob, json, os, shutil, subprocess, sys, tarfile, tempfile, threading, time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

LIB = os.environ.get('MM_LIB', '/usr/lib/mm-desktop')
sys.path.insert(0, LIB)
import mm_common as mm
import mm_modes
import mm_keys
import mm_care
import mm_remote
import mm_shot
from mm_care import backup, SAVE
HOME = os.path.expanduser('~')
CFG = HOME + '/.config/'
AUTO = CFG + 'autostart/'
THEMES = ['Follow wallpaper', 'Teal and gold', 'Cyan and pink', 'Violet and mint', 'Green', 'Sunset orange', 'Ice white']
SIZES = [('Small', 'small'), ('Medium', 'medium'), ('Large', 'large')]
HOURS = [('12 hour', 12), ('24 hour', 24)]

def have(path):
    return os.path.exists(path)

def script(name, *args, admin=False):
    """Run one of the bundled installers. Returns (ok, what it printed)."""
    command = (['pkexec'] if admin else []) + ['bash', '%s/%s' % (LIB, name), *args]
    with tempfile.TemporaryFile('w+') as out:          # a pipe would stay open with the widgets
        code = subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        out.seek(0)
        return code == 0, out.read()[-4000:]

def stop(app):
    subprocess.run(['pkill', '-f', 'python3 .*%s' % app.replace('.', r'\.')])

def start(app):
    subprocess.Popen(['/usr/bin/python3', CFG + app], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def running(app):
    return subprocess.run(['pgrep', '-f', 'python3 .*%s' % app.replace('.', r'\.')],
                          stdout=subprocess.DEVNULL).returncode == 0

def turn_off(app, autostart):
    stop(app)
    if have(AUTO + autostart):
        os.remove(AUTO + autostart)

def super_mode():
    try:
        with open(CFG + 'mm-search-keys.json') as f:
            return bool(json.load(f).get('menu_applets'))
    except (OSError, ValueError):
        return False

def recolour(result):
    """Freshly installed apps need the time-of-day colours added again."""
    if have(CFG + 'mm-colours.txt'):
        ok, text = script('mint-colours.sh')
        return result[0] and ok, result[1] + text
    return result

def tv_on():
    if not have(CFG + 'night-player.py'):              # the TV borrows its lyrics code
        shutil.copy(LIB + '/night-player.py', CFG + 'night-player.py')
    result = recolour(script('mint-tv.sh'))
    if result[0]:                                      # "on" also means: start at login
        os.makedirs(AUTO, exist_ok=True)
        with open(AUTO + 'tv-stage.desktop', 'w') as f:
            f.write('[Desktop Entry]\nType=Application\nName=TV Stage\n'
                    'Exec=/usr/bin/python3 %stv-stage.py\n' % CFG)
    return result

def ran(app, autostart, name, install):
    def off():
        turn_off(app, autostart)
        return True, name + ' switched off. Your choices are kept.'
    return dict(on=lambda: have(AUTO + autostart) and have(CFG + app), install=install, off=off, app=app)

def dock_on():
    shutil.copy(LIB + '/mm-dock.py', CFG + 'mm-dock.py')
    os.makedirs(AUTO, exist_ok=True)
    with open(AUTO + 'mm-dock.desktop', 'w') as f:
        f.write('[Desktop Entry]\nType=Application\nName=MM Dock\nExec=/usr/bin/python3 %smm-dock.py\n' % CFG)
    if have(AUTO + 'plank.desktop'):                     # one dock at a time
        os.replace(AUTO + 'plank.desktop', AUTO + 'plank.desktop.before-dock')
    subprocess.run(['pkill', '-x', 'plank'])
    stop('mm-dock.py')
    time.sleep(0.3)
    start('mm-dock.py')
    return True, 'MM Dock is on.'

def dock_off():
    turn_off('mm-dock.py', 'mm-dock.desktop')
    if have(AUTO + 'plank.desktop.before-dock'):
        os.replace(AUTO + 'plank.desktop.before-dock', AUTO + 'plank.desktop')
        if shutil.which('plank'):
            subprocess.Popen(['plank'], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True, 'Dock switched off.'

EXTENSIONS = {'lamp': 'CinnamonMagicLamp@klangman', 'wobbly': 'compiz-windows-effect@hermes83.github.com',
              'effects': 'mm-windows@mm'}

def enabled_extensions():
    out = subprocess.run(['gsettings', 'get', 'org.cinnamon', 'enabled-extensions'],
                         capture_output=True, text=True).stdout.strip().replace('@as ', '')
    try:
        return ast.literal_eval(out or '[]')
    except (ValueError, SyntaxError):
        return []

def extension(uuid):
    """A Cinnamon window effect, bundled from the official Cinnamon Spices collection."""
    def switch(on):
        target = HOME + '/.local/share/cinnamon/extensions/' + uuid
        if on and (uuid.endswith('@mm') or not have(target)):   # keep a copy you installed yourself
            shutil.copytree(LIB + '/extensions/' + uuid, target, dirs_exist_ok=True)
        rest = [u for u in enabled_extensions() if u != uuid]
        if on and uuid == EXTENSIONS['effects']:          # ours replaces the heavier one
            rest = [u for u in rest if u != 'CinnamonBurnMyWindows@klangman']
        value = rest + [uuid] if on else rest
        done = subprocess.run(['gsettings', 'set', 'org.cinnamon', 'enabled-extensions',
                               str(value) if value else '@as []'])
        return done.returncode == 0, uuid
    return dict(on=lambda: uuid in enabled_extensions(), install=lambda: switch(True), off=lambda: switch(False))

def helper():
    """Run the one background program while anything needs it."""
    stop('mm-helper.py')
    if mm.helper_wanted():
        time.sleep(0.2)
        mm.ensure_helper()
    elif have(AUTO + 'mm-helper.desktop'):
        os.remove(AUTO + 'mm-helper.desktop')

def extra(key, message):
    def switch(on):
        mm.set_extras(**{key: on})
        helper()
        return True, message
    return dict(on=lambda: mm.extras()[key], install=lambda: switch(True), off=lambda: switch(False))

def phone_switch(on):
    mm.set_extras(phone=on)
    text = ''
    if on and not shutil.which('adb'):
        text = 'adb is not installed: sudo apt install adb scrcpy'
    return not text, text

WALLPAPER = 'cinnamon-dynamic-wallpaper@TobiZog'
WALLPAPER_DIR = HOME + '/.local/share/cinnamon/extensions/' + WALLPAPER

def wallpaper_app():
    """The extension's own settings window, if it is installed."""
    found = sorted(glob.glob(WALLPAPER_DIR + '/*/src/main.py')) + glob.glob(WALLPAPER_DIR + '/src/main.py')
    return found[-1] if found else None

def wallpaper(on):
    """TobiZog's extension comes from Cinnamon's own download page; too large to bundle."""
    rest = [u for u in enabled_extensions() if u != WALLPAPER]
    if on and not wallpaper_app():
        subprocess.Popen(['cinnamon-settings', 'extensions'], start_new_session=True)
        return False, ('Get it first: in the Extensions window, open Download, install '
                       '“Cinnamon Dynamic Wallpaper”, then switch this on.')
    value = rest + [WALLPAPER] if on else rest
    done = subprocess.run(['gsettings', 'set', 'org.cinnamon', 'enabled-extensions',
                           str(value) if value else '@as []'])
    return done.returncode == 0, WALLPAPER

FEATURES = [
    ('wallpaper', 'Dynamic wallpaper', 'Changes through the day; by TobiZog',
     dict(on=lambda: WALLPAPER in enabled_extensions(), install=lambda: wallpaper(True),
          off=lambda: wallpaper(False))),
    ('clock', 'Desktop clock', 'Time, date and system rings on the first screen',
     ran('night-clock.py', 'night-clock.desktop', 'Clock', lambda: script('mint-clock.sh'))),
    ('player', 'Music card', 'Controls and synced lyrics for what is playing',
     ran('night-player.py', 'night-player.desktop', 'Music card', lambda: recolour(script('mint-player.sh')))),
    ('tv', 'TV screen', 'Big clock and visualizer on the second screen',
     ran('tv-stage.py', 'tv-stage.desktop', 'TV screen', tv_on)),
    ('panel', 'Panel and menu style', 'Rounded capsule, icons and colours',
     dict(on=lambda: have(CFG + 'mm-panel.py'),
          install=lambda: script('mint-panel.sh'), off=lambda: script('mint-panel.sh', 'undo'))),
    ('search', 'Centred menu and search', 'Opens with Alt+Space',
     dict(on=lambda: have(CFG + 'mm-search.py'),
          install=lambda: script('mint-search.sh', *(['super'] if super_mode() else [])),
          off=lambda: script('mint-search.sh', 'undo'))),
    ('dock', 'MM Dock', 'Pinned and running apps, with magnify',
     dict(on=lambda: have(AUTO + 'mm-dock.desktop'), install=dock_on, off=dock_off)),
    ('lamp', 'Magic lamp', 'Windows pour into the dock when minimized', extension(EXTENSIONS['lamp'])),
    ('wobbly', 'Wobbly windows', 'Windows wobble as you drag them', extension(EXTENSIONS['wobbly'])),
    ('effects', 'MM window effects', 'Light pop, slide and fold when windows open and close', extension(EXTENSIONS['effects'])),
    ('weather', 'Weather', 'On the desktop clock and TV; set your city',
     extra('weather', 'Weather is set.')),
    ('reminders', 'Reminders and timer', 'Type “tea in 10 min” in Alt+Space',
     extra('reminders', 'Reminders are set.')),
    ('frame', 'Photo frame', 'Your pictures on the TV when you are away', extra('frame', 'Photo frame is set.')),
    ('phone', 'Phone in the dock', 'Battery, mirroring and sending files',
     dict(on=lambda: mm.extras()['phone'], install=lambda: phone_switch(True), off=lambda: phone_switch(False))),
    ('colours', 'Colours that follow the day', 'For the clock, music card, TV, panel and search',
     dict(on=lambda: have(CFG + 'mm-colours.txt'), install=lambda: script('mint-colours.sh'),
          off=lambda: script('mint-colours.sh', 'undo'))),
    ('files', 'File manager and Brave', 'Folder icons, right-click actions, Brave theme',
     dict(on=lambda: have(CFG + 'mm-files-brave'), install=lambda: script('mint-files-brave.sh'),
          off=lambda: script('mint-files-brave.sh', 'undo'))),
    ('boot', 'Boot screen', 'Asks for your password',
     dict(on=lambda: have('/etc/default/grub.d/zz-island.cfg'),
          install=lambda: script('mint-boot.sh', admin=True), off=lambda: script('mint-boot.sh', 'undo', admin=True))),
]

def yes(*pairs):
    return [(key, title, None, default) for key, title, default in pairs]

OPTIONS = {   # key, title, choices (None means a tick box), default
    'dock': (CFG + 'mm-dock.json', [
        ('size', 'Size', SIZES, 'medium'),
        ('hide', 'Hiding', [('When a window needs the space', 'smart'), ('Until the mouse is at the edge', 'auto'),
                            ('Never', 'always')], 'smart'),
        *yes(('magnify', 'Magnify on hover', True))]),
    'clock': (CFG + 'night-clock.json', [
        ('hours', 'Time format', HOURS, 12), ('theme', 'Colours', THEMES, 'Follow wallpaper'),
        ('size', 'Size', SIZES, 'medium'),
        ('position', 'Position', [('Top left', 'left'), ('Top middle', 'middle'), ('Top right', 'right')], 'middle'),
        *yes(('meridian', 'Show AM / PM', True), ('day', 'Day name', True), ('date', 'Date', True),
             ('rings', 'CPU, RAM and disk rings', True))]),
    'tv': (CFG + 'tv-stage.json', [
        ('style', 'Visualizer', [('Ring around the clock', 'ring'), ('Bars', 'bars'), ('Ocean waves', 'waves')], 'ring'),
        ('theme', 'Colours', THEMES, 'Teal and gold'), ('hours', 'Time format', HOURS, 24),
        ('background', 'Background', [('My wallpaper', 'desktop'), ('Dimmed', 'dim'), ('Black', 'black')], 'desktop'),
        ('size', 'Clock size', SIZES, 'medium'),
        ('strength', 'Bass strength', [('Gentle', 'gentle'), ('Normal', 'normal'), ('Strong', 'strong')], 'normal'),
        ('source', 'Lyrics from', [('Same as desktop card', 'card'), ('TV searches itself', 'own')], 'card'),
        *yes(('meridian', 'Show AM / PM', True), ('pulse', 'Clock pulses', True), ('glow', 'Screen glow', True),
             ('particles', 'Particles', True), ('date', 'Date', True), ('song', 'Song title', True),
             ('lyrics', 'Lyrics', True), ('awake', 'Keep screen awake', False), ('ontop', 'Stay above windows', False))]),
    'search': (CFG + 'mm-search.json', [
        ('theme', 'Colours', THEMES, 'Follow wallpaper'),
        ('size', 'Size', ['Small', 'Medium', 'Large'], 'Medium'), ('place', 'Opens at', ['Centre', 'Upper third'], 'Centre'),
        ('engine', 'Web search', ['Brave', 'Google', 'DuckDuckGo', 'YouTube Music'], 'Brave'),
        *yes(('grid', 'Show all apps before typing', True), ('apps', 'Apps and settings', True),
             ('windows', 'Open windows', True), ('files', 'Files and folders', True), ('calc', 'Calculator', True),
             ('actions', 'Lock, sleep, restart', True), ('web', 'Web search', True))]),
    'weather': (mm.EXTRAS, [('city', 'City', 'text', ''),
                            ('unit', 'Temperature', [('Celsius', 'celsius'), ('Fahrenheit', 'fahrenheit')], 'celsius')]),
    'frame': (mm.EXTRAS, [('folder', 'Pictures from', 'folder', HOME + '/Pictures'),
                          ('idle', 'Start after', [('1 minute', 1), ('5 minutes', 5), ('10 minutes', 10),
                                                   ('30 minutes', 30)], 5),
                          ('seconds', 'Change every', [('10 seconds', 10), ('20 seconds', 20), ('1 minute', 60)], 20),
                          *yes(('frameclock', 'Show time and weather', True))]),
}

def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

# ---------------- checks ----------------
def check_weather():
    import importlib.util
    spec = importlib.util.spec_from_file_location('mm_helper', LIB + '/mm-helper.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not mm.extras()['weather']:
        return True, ''
    try:
        said = module.fetch_weather(force=True)
    except Exception as e:
        return False, 'Could not reach the weather service: %s' % e
    return said == 'ok', '' if said == 'ok' else said

def health():
    out = {'disk': [], 'memory': [], 'heat': [], 'busy': []}
    seen = set()
    for label, path in (('System', '/'), ('Home', HOME)):
        device = os.stat(path).st_dev
        if device not in seen:
            seen.add(device)
            d = shutil.disk_usage(path)
            warn = '  — nearly full' if d.free / d.total < 0.1 else ''
            out['disk'].append(('%s: %.0f GB free of %.0f GB%s' % (label, d.free / 1e9, d.total / 1e9, warn),
                                d.used / d.total))
    with open('/proc/meminfo') as f:
        m = {l.split(':')[0]: int(l.split()[1]) * 1024 for l in f}
    used = m['MemTotal'] - m['MemAvailable']
    out['memory'].append(('%.1f GB used of %.1f GB' % (used / 1e9, m['MemTotal'] / 1e9), used / m['MemTotal']))
    for sensor in glob.glob('/sys/class/hwmon/hwmon*'):
        try:
            with open(sensor + '/name') as f:
                name = f.read().strip()
            if name not in ('coretemp', 'k10temp', 'zenpower', 'nvme', 'drivetemp'):
                continue
            with open(sensor + '/temp1_input') as f:
                value = int(f.read()) / 1000
        except (OSError, ValueError):
            continue
        kind = 'Processor' if name in ('coretemp', 'k10temp', 'zenpower') else 'Drive'
        out['heat'].append(('%s: %.0f °C%s' % (kind, value, '  — hot' if value > 80 else ''), value / 100))
    if not out['heat']:
        out['heat'].append(('No temperature sensor was found.', None))
    ps = subprocess.run(['ps', '-eo', 'pcpu,rss,comm', '--sort=-pcpu', '--no-headers'],
                        capture_output=True, text=True).stdout.splitlines()
    for line in ps[:6]:
        cpu, rss, name = line.split(None, 2)
        if name != 'ps':
            out['busy'].append(('%s — processor %s%%, memory %.0f MB' % (name, cpu, int(rss) / 1024), None))
    out['busy'] = out['busy'][:5]
    return out

def shortcut(keyval, state):
    """'<Primary><Alt>t' for a key press; '' to remove, 'cancel', or None to keep waiting."""
    if state & Gdk.ModifierType.MOD4_MASK:
        state |= Gdk.ModifierType.SUPER_MASK
    mods = state & Gtk.accelerator_get_default_mod_mask()
    name = Gdk.keyval_name(keyval) or ''
    if not mods and name == 'Escape':
        return 'cancel'
    if not mods and name == 'BackSpace':
        return ''
    if name.split('_')[0] in ('Shift', 'Control', 'Alt', 'Super', 'Meta', 'ISO', 'Caps', 'Num', 'Hyper'):
        return None
    if name == 'ISO_Left_Tab':
        keyval = Gdk.KEY_Tab
    alone = name.startswith(('XF86', 'Print')) or (name[:1] == 'F' and name[1:].isdigit())
    if not (mods & ~Gdk.ModifierType.SHIFT_MASK) and not alone:
        return None                            # a plain letter would break typing
    return Gtk.accelerator_name(Gdk.keyval_to_lower(keyval), mods)

# ---------------- backup ----------------
def put_back(source, home):
    for root, dirs, names in os.walk(source):
        target = os.path.join(home, os.path.relpath(root, source))
        os.makedirs(target, exist_ok=True)
        for name in names + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
            new, old = os.path.join(root, name), os.path.join(target, name)
            if os.path.islink(old) or os.path.isfile(old):
                os.remove(old)
            elif os.path.isdir(old):
                continue
            shutil.copy2(new, old, follow_symlinks=False)

def restore(archive):
    with tempfile.TemporaryDirectory() as tmp:
        def safe(member, path):                          # skip links or paths that leave the folder
            try:
                return tarfile.data_filter(member, path)
            except tarfile.FilterError:
                return None

        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter=safe)
        old = read_json(tmp + '/mm-info.json').get('home')
        if not old:
            raise ValueError('This is not an MM Desktop backup.')
        for root, _, names in os.walk(tmp):              # a new user name changes the paths
            for name in names:
                path = os.path.join(root, name)
                if old != HOME and name.endswith(('.desktop', '.json', '.conf', '.dconf', '.nemo_action')) \
                        and not os.path.islink(path):
                    with open(path, errors='surrogateescape') as f:
                        text = f.read()
                    with open(path, 'w', errors='surrogateescape') as f:
                        f.write(text.replace(old + '/', HOME + '/'))
        put_back(tmp + '/home', HOME)
        with open(tmp + '/desktop.dconf') as f:
            subprocess.run(['dconf', 'load', '/'], stdin=f, check=True)
    if have(CFG + 'mm-files-brave'):
        script('mint-files-brave.sh')                    # puts the folder icons back
    for app, autostart in (('night-clock.py', 'night-clock.desktop'), ('night-player.py', 'night-player.desktop'),
                           ('tv-stage.py', 'tv-stage.desktop'), ('mm-dock.py', 'mm-dock.desktop')):
        stop(app)
        if have(CFG + app) and have(AUTO + autostart):
            start(app)
    helper()

# ---------------- window ----------------
def accent_now():
    """(main, accent) as hex, matching the desktop's colour for this time of day."""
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

STYLE = """
window, dialog, .background { background-color: #0d1820; color: #e9f1f4; }
headerbar { background: #0a131a; border: none; box-shadow: none; min-height: 46px; }
headerbar .title { color: #e9f1f4; font-weight: bold; }
.side { background: #0a131a; padding: 10px; }
.side list { background: transparent; }
.side row { border-radius: 14px; padding: 11px 14px; margin: 2px 0; color: #a9bdc6; }
.side row:hover { background: alpha(@main, 0.10); }
.side row:selected { background: alpha(@main, 0.22); color: #ffffff; }
.hero { background-image: linear-gradient(110deg, alpha(@main, 0.30), alpha(@accent, 0.14));
        border: 1px solid alpha(@main, 0.35); border-radius: 22px; padding: 18px 22px; }
.hero .big { font-size: 24px; font-weight: bold; color: #ffffff; }
.card { background: #14232d; border: 1px solid #20333f; border-radius: 20px; padding: 16px; }
.card:hover { border-color: alpha(@main, 0.55); }
.card.lit { border-color: alpha(@main, 0.45); background-image: linear-gradient(150deg, alpha(@main, 0.12), transparent); }
.badge { background: alpha(@main, 0.18); color: @main; border-radius: 30px; padding: 10px; }
.name { font-size: 14px; font-weight: bold; }
.dim { color: #91a8b3; font-size: 12px; }
.credit { color: #5f7885; font-size: 10px; }
button { background-image: none; background-color: #1c303c; color: #e9f1f4; border: 1px solid #2b4350;
         border-radius: 14px; padding: 6px 16px; box-shadow: none; text-shadow: none; }
button:hover { background-color: alpha(@main, 0.25); border-color: @main; }
button.go { background-color: @accent; border-color: @accent; color: #14202a; font-weight: bold; }
button.go label { color: #14202a; }
switch { border-radius: 20px; background-image: none; background-color: #233641; border: 1px solid #2b4350; box-shadow: none; }
switch:checked { background-color: @main; border-color: @main; }
switch slider { border-radius: 20px; background-image: none; background-color: #f4f9fb; border: none; box-shadow: none; }
entry { background: #0f1c25; color: #ffffff; border: 1px solid #2b4350; border-radius: 12px; box-shadow: none; }
combobox button { padding: 5px 12px; }
checkbutton check { border-radius: 6px; background-image: none; background-color: #0f1c25; border: 1px solid #3a5564; }
checkbutton check:checked { background-color: @main; border-color: @main; color: #0d1820; }
"""

def person():
    name = GLib.get_real_name()
    return name if name and name != 'Unknown' else GLib.get_user_name()

def is_cinnamon():
    return 'cinnamon' in os.environ.get('XDG_CURRENT_DESKTOP', '').lower()

class Window(Gtk.Window):
    def __init__(self):
        super().__init__(title='MM Settings')
        self.set_default_size(920, 660)
        self.connect('destroy', Gtk.main_quit)
        self.busy, self.switches, self.cards = False, {}, {}
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.style,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.paint_style()
        header = Gtk.HeaderBar(title='MM Settings', show_close_button=True)
        self.set_titlebar(header)

        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=180)
        self.stack = stack
        side = Gtk.ListBox()
        pages = (('features', 'Features', 'view-grid-symbolic', self.scrolled(self.parts())),
                 ('daily', 'Daily', 'alarm-symbolic', self.scrolled(self.daily_page())),
                 ('tools', 'Tools', 'applications-utilities-symbolic', self.scrolled(self.tools_page())),
                 ('modes', 'Modes', 'media-playlist-shuffle-symbolic', self.scrolled(self.modes_page())),
                 ('looks', 'Looks', 'applications-graphics-symbolic', self.scrolled(self.looks_page())),
                 ('reminders', 'Reminders', 'appointment-soon-symbolic', self.scrolled(self.reminders_page())),
                 ('shortcuts', 'Shortcuts', 'input-keyboard-symbolic', self.scrolled(self.shortcuts_page())),
                 ('health', 'Care', 'utilities-system-monitor-symbolic', self.scrolled(self.health_page())),
                 ('colours', 'Colour times', 'preferences-color-symbolic', self.scrolled(self.colour_page())),
                 ('backup', 'Backup', 'document-save-symbolic', self.scrolled(self.backup_page())))
        for name, title, icon, page in pages:
            stack.add_named(page, name)
            row = Gtk.Box(spacing=10)
            row.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
            row.add(Gtk.Label(label=title))
            side.add(row)
        side.connect('row-selected', lambda _, r: r and stack.set_visible_child_name(pages[r.get_index()][0]))
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        rail.get_style_context().add_class('side')
        rail.set_size_request(190, -1)
        logo = Gtk.DrawingArea()
        logo.set_size_request(92, 92)
        logo.connect('draw', self.draw_logo)
        rail.add(logo)
        rail.add(side)
        credit = Gtk.Label(label='MM Desktop\nmade by MM', justify=Gtk.Justification.CENTER, margin_bottom=6)
        credit.get_style_context().add_class('credit')
        rail.pack_end(credit, False, False, 0)
        self.status = Gtk.Label(xalign=0, wrap=True, max_width_chars=60, margin=10)
        self.spinner = Gtk.Spinner()
        foot = Gtk.Box(spacing=8, margin_start=14)
        foot.add(self.spinner)
        foot.add(self.status)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        right.pack_start(stack, True, True, 0)
        right.pack_start(foot, False, False, 0)
        body = Gtk.Box()
        body.pack_start(rail, False, False, 0)
        body.pack_start(right, True, True, 0)
        self.add(body)
        wanted = sys.argv[1] if len(sys.argv) > 1 else ''
        first = next((n for n, p in enumerate(pages) if p[0] == wanted), 0)
        side.select_row(side.get_row_at_index(first))
        if is_cinnamon():
            said = mm_keys.first_keys(Gtk.accelerator_parse)
            if said:
                self.status.set_text(said)
        if not mm.extras()['welcome'] and not os.environ.get('MM_NO_WELCOME'):
            GLib.timeout_add(600, self.welcome)
        self.show_all()
        self.sync()
        GLib.timeout_add_seconds(60, lambda: self.paint_style() or True)

    def paint_style(self):
        self.colour = accent_now()
        self.style.load_from_data(('@define-color main #%s;\n@define-color accent #%s;\n' % self.colour
                                   + STYLE).encode())
        self.queue_draw()

    def draw_logo(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        main, accent = ([v / 255 for v in bytes.fromhex(c)] for c in self.colour)
        radius = min(w, h) / 2 - 4
        cr.arc(w / 2, h / 2, radius, 0, 6.2832)
        cr.set_source_rgb(0.07, 0.12, 0.2)
        cr.fill_preserve()
        picture = None
        try:
            picture = GdkPixbuf.Pixbuf.new_from_file_at_scale(HOME + '/.face', int(radius * 2), int(radius * 2), True)
        except GLib.Error:
            pass                                          # no profile picture: show initials
        if picture:
            cr.save()
            cr.clip_preserve()
            Gdk.cairo_set_source_pixbuf(cr, picture, (w - picture.get_width()) / 2, (h - picture.get_height()) / 2)
            cr.paint()
            cr.restore()
        cr.set_source_rgb(*main)
        cr.set_line_width(2.5)
        cr.stroke()
        if not picture:
            initials = ''.join(word[0] for word in person().split()[:2]).upper()
            cr.select_font_face('Quicksand', 0, 1)
            cr.set_font_size(30)
            cr.set_source_rgb(*accent)
            cr.move_to(w / 2 - cr.text_extents(initials).x_advance / 2, h / 2 + 11)
            cr.show_text(initials)

    def scrolled(self, child):
        s = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        s.add(child)
        return s

    def column(self):
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=14)

    def button(self, title, action):
        b = Gtk.Button(label=title, valign=Gtk.Align.CENTER)
        b.connect('clicked', lambda *_: action())
        return b

    def work(self, message, job, done=None):
        """Run something slow without freezing the window."""
        if self.busy:
            return
        self.busy = True
        self.status.set_text(message)
        self.spinner.start()
        for switch, _, _ in self.switches.values():   # one change at a time
            switch.set_sensitive(False)

        def go():
            try:
                ok, text = job()
            except Exception as e:                        # show any failure to the person
                ok, text = False, str(e)
            GLib.idle_add(finish, ok, text, priority=GLib.PRIORITY_DEFAULT)

        def finish(ok, text):
            self.busy = False
            self.spinner.stop()
            for switch, _, _ in self.switches.values():
                switch.set_sensitive(True)
            self.paint_style()
            self.status.set_text('Done.' if ok else 'That did not work.')
            if done:
                done()
            self.sync()
            if not ok or 'brave://extensions' in text:
                self.tell(text)
        threading.Thread(target=go, daemon=True).start()

    def tell(self, text):
        d = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.CLOSE, text='Details')
        label = Gtk.Label(label=text.strip() or 'No details.', selectable=True, wrap=True, xalign=0)
        d.get_message_area().add(label)
        label.show()
        d.run()
        d.destroy()

    def sync(self):
        for key, (switch, handler, feature) in self.switches.items():
            switch.handler_block(handler)
            switch.set_active(bool(feature['on']()))
            switch.handler_unblock(handler)
            context = self.cards[key].get_style_context()
            (context.add_class if switch.get_active() else context.remove_class)('lit')
        total = sum(s.get_active() for s, _, _ in self.switches.values())
        self.summary.set_text('%d of %d features are switched on.' % (total, len(self.switches)))

    def card(self, child):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.get_style_context().add_class('card')
        box.pack_start(child, True, True, 0)
        return box

    def text(self, words, kind, wrap=30):
        label = Gtk.Label(label=words, xalign=0, wrap=True, max_width_chars=wrap)
        label.get_style_context().add_class(kind)
        return label

    def parts(self):
        box = self.column()
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hero.get_style_context().add_class('hero')
        hour = time.localtime().tm_hour
        hello = 'Good morning' if 4 <= hour < 12 else 'Good afternoon' if hour < 17 else 'Good evening'
        hero.add(self.text('%s, %s' % (hello, person()), 'big', 50))
        self.summary = self.text('', 'dim', 60)
        hero.add(self.summary)
        box.add(hero)
        icons = {'wallpaper': 'preferences-desktop-wallpaper-symbolic', 'clock': 'preferences-system-time-symbolic', 'player': 'audio-x-generic-symbolic',
                 'tv': 'video-display-symbolic', 'panel': 'view-app-grid-symbolic', 'search': 'system-search-symbolic',
                 'dock': 'user-desktop-symbolic', 'lamp': 'starred-symbolic', 'wobbly': 'view-refresh-symbolic',
                 'effects': 'weather-clear-night-symbolic', 'weather': 'weather-few-clouds-symbolic',
                 'reminders': 'alarm-symbolic', 'frame': 'image-x-generic-symbolic', 'phone': 'phone-symbolic',
                 'colours': 'weather-clear-symbolic', 'files': 'folder-symbolic', 'boot': 'system-run-symbolic'}
        grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
        monitors = Gdk.Display.get_default().get_n_monitors()
        for n, (key, title, note, feature) in enumerate(FEATURES):
            needs_cinnamon = key in ('panel', 'search', 'wallpaper') and not is_cinnamon()
            if needs_cinnamon:
                note = 'Needs the Cinnamon desktop'
            elif key == 'tv' and monitors < 2:
                note = 'Made for a second screen; only one is connected'
            top = Gtk.Box(spacing=12)
            badge = Gtk.Box(valign=Gtk.Align.START)
            badge.get_style_context().add_class('badge')
            badge.add(Gtk.Image.new_from_icon_name(icons[key], Gtk.IconSize.LARGE_TOOLBAR))
            top.pack_start(badge, False, False, 0)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            words.add(self.text(title, 'name'))
            words.add(self.text(note, 'dim', 28))
            top.pack_start(words, True, True, 0)
            switch = Gtk.Switch(valign=Gtk.Align.START, active=bool(feature['on']()))
            handler = switch.connect('notify::active', lambda s, _, f=feature, t=title: self.work(
                '%s %s…' % ('Switching on' if s.get_active() else 'Switching off', t.lower()),
                f['install'] if s.get_active() else f['off']))
            self.switches[key] = (switch, handler, feature)
            if needs_cinnamon:
                switch.set_no_show_all(True)              # nothing to switch here
            top.pack_start(switch, False, False, 0)
            inside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            inside.pack_start(top, True, True, 0)
            action = (lambda u=EXTENSIONS[key]: self.effect_settings(u)) if key in EXTENSIONS else \
                self.panel_look if key == 'panel' else \
                self.wallpaper_settings if key == 'wallpaper' else \
                (lambda k=key, t=title: self.customize(k, t)) if key in OPTIONS else None
            if action:
                b = self.button('Customize', action)
                b.set_halign(Gtk.Align.END)
                inside.pack_start(b, False, False, 0)
            self.cards[key] = self.card(inside)
            grid.attach(self.cards[key], n % 2, n // 2, 1, 1)
        box.add(grid)

        self.super_box = Gtk.CheckButton(label='Super key opens the centred menu (removes the old menu icon)',
                                         active=super_mode())
        def set_super(check):
            if self.switches['search'][0].get_active():
                self.work('Changing the menu key…', lambda: script('mint-search.sh', *(['super'] if check.get_active() else [])),
                          lambda: self.tell('Press Ctrl+Alt+Esc once so the keys take effect.'))
            elif check.get_active():
                self.status.set_text('Switch the centred menu on first.')
                check.set_active(False)
        self.super_box.connect('toggled', set_super)
        box.add(self.super_box)

        def refresh():
            results = [f['install']() for k, _, _, f in FEATURES if k not in ('boot', 'colours') and f['on']()]
            if have(CFG + 'mm-colours.txt'):
                results.append(script('mint-colours.sh'))
            return all(r[0] for r in results), '\n'.join(r[1] for r in results)
        update = self.button('Update everything that is switched on',
                             lambda: self.work('Updating from the installed package…', refresh))
        update.get_style_context().add_class('go')
        box.add(update)
        return box

    def panel_look(self):
        if have(CFG + 'mm-panel.py'):
            start('mm-panel.py')
        else:
            self.status.set_text('Switch the panel style on first.')

    def wallpaper_settings(self):
        app = wallpaper_app()
        if not app or WALLPAPER not in enabled_extensions():
            self.status.set_text('Switch the dynamic wallpaper on first.')
        else:
            subprocess.Popen(['/usr/bin/python3', app], cwd=os.path.dirname(app), start_new_session=True)

    def effect_settings(self, uuid):
        if uuid not in enabled_extensions():
            self.status.set_text('Switch the effect on first.')
        else:
            subprocess.Popen(['xlet-settings', 'extension', uuid], start_new_session=True)

    def customize(self, key, title):
        path, options = OPTIONS[key]
        current = read_json(path)
        d = Gtk.Dialog(title=title, transient_for=self, modal=True)
        d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Apply', Gtk.ResponseType.OK)
        grid = Gtk.Grid(row_spacing=8, column_spacing=14, border_width=14)
        widgets = {}
        for row, (name, label, choices, default) in enumerate(options):
            value = current.get(name, default)
            if choices in ('text', 'folder'):
                grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
                if choices == 'text':
                    w = Gtk.Entry(text=str(value))
                    widgets[name] = lambda w=w: w.get_text().strip()
                else:
                    w = Gtk.FileChooserButton(title=label, action=Gtk.FileChooserAction.SELECT_FOLDER)
                    w.set_filename(value)
                    widgets[name] = lambda w=w, v=value: w.get_filename() or v
                grid.attach(w, 1, row, 1, 1)
            elif choices is None:
                w = Gtk.CheckButton(label=label, active=bool(value))
                grid.attach(w, 0, row, 2, 1)
                widgets[name] = w.get_active
            else:
                pairs = [c if isinstance(c, tuple) else (c, c) for c in choices]
                w = Gtk.ComboBoxText()
                for text, _ in pairs:
                    w.append_text(text)
                values = [v for _, v in pairs]
                w.set_active(values.index(value) if value in values else 0)
                grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
                grid.attach(w, 1, row, 1, 1)
                widgets[name] = lambda w=w, values=values: values[w.get_active()]
        d.get_content_area().add(self.scrolled(grid))
        d.set_default_size(420, 520)
        d.show_all()
        if d.run() == Gtk.ResponseType.OK:
            app = {'clock': 'night-clock.py', 'tv': 'tv-stage.py', 'dock': 'mm-dock.py'}.get(key)
            was = app and running(app)
            if was:
                stop(app)
                time.sleep(0.3)
            current = read_json(path)
            current.update({name: get() for name, get in widgets.items()})
            with open(path, 'w') as f:
                json.dump(current, f, indent=2)
            if was:
                start(app)
            self.status.set_text('Saved.')
            if key == 'weather':
                self.work('Looking up the weather…', check_weather)
            elif key == 'frame':
                helper()
        d.destroy()

    # ---- daily ----
    def toggle_row(self, key, title, note, extra=None):
        line = Gtk.Box(spacing=10)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        words.add(self.text(title, 'name', 40))
        words.add(self.text(note, 'dim', 48))
        line.pack_start(words, True, True, 0)
        if extra:
            line.add(extra)
        sw = Gtk.Switch(active=bool(mm.extras()[key]), valign=Gtk.Align.CENTER)

        def flip(sw, _):
            mm.set_extras(**{key: sw.get_active()})
            helper()
        sw.connect('notify::active', flip)
        line.add(sw)
        return line

    def time_entry(self, key):
        e = Gtk.Entry(text=mm.extras()[key], width_chars=5, max_length=5, valign=Gtk.Align.CENTER)

        def save(*_):
            text = e.get_text().strip()
            try:
                time.strptime(text, '%H:%M')
                mm.set_extras(**{key: text})
            except ValueError:
                e.set_text(mm.extras()[key])
                self.status.set_text('Write the time like 22:30.')
            return False
        e.connect('activate', save)
        e.connect('focus-out-event', save)
        return e

    def tools_page(self):
        outer = self.column()

        def tool(title, note, script, *args):
            line = Gtk.Box(spacing=10)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            words.add(self.text(title, 'name', 40))
            words.add(self.text(note, 'dim', 52))
            line.pack_start(words, True, True, 0)
            line.add(self.button('Open', lambda: subprocess.Popen(
                ['/usr/bin/python3', LIB + '/' + script, *args], start_new_session=True)))
            outer.add(self.card(line))
        tool('Task manager', 'Processes, performance and startup apps · Ctrl+Shift+Esc', 'mm_tasks.py')
        tool('Quick settings', 'Volume, switches and modes in one panel · Super+A', 'mm_quick.py')
        tool('Apps', 'See app sizes and uninstall', 'mm_tasks.py', 'apps')
        tool('Storage', 'Find what fills your disk', 'mm_tasks.py', 'storage')
        tool('Screen time', 'How long you use each app; off until you switch it on', 'mm_tasks.py', 'screentime')
        tool('Screen recorder', 'A screen or an area, with sound', 'mm_record.py')
        tool('Emoji and symbols', 'Search and copy · Super+.', 'mm_emoji.py')

        line = Gtk.Box(spacing=10)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        words.add(self.text('File drop', 'name', 40))
        words.add(self.text('With the phone remote on: phone files arrive in Downloads › From phone, and files '
                            'in the MM Drop folder can be fetched by the phone. In the file manager, '
                            'right-click › Send to phone.', 'dim', 52))
        line.pack_start(words, True, True, 0)

        def folder():
            os.makedirs(mm_remote.OUTBOX, exist_ok=True)
            subprocess.Popen(['xdg-open', mm_remote.OUTBOX], start_new_session=True)
        line.add(self.button('Open MM Drop', folder))
        line.add(self.button('QR code', self.remote_dialog))
        outer.add(self.card(line))
        return outer

    def daily_page(self):
        outer = self.column()

        def group(title, *rows):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.add(self.text(title, 'name'))
            for row in rows:
                box.add(row)
            outer.add(self.card(box))

        def buttons(*pairs):
            row = Gtk.Box(spacing=8)
            for title, action in pairs:
                row.add(self.button(title, action))
            return row

        def say(text, action):
            action()
            self.status.set_text(text)

        group('Right now',
              self.text('Also in Alt+Space: “focus 25”, “sleep 30”, “note …”, “screenshot”. Super+V: clipboard.', 'dim', 60),
              buttons(('Focus 25 min', lambda: say('Focus started.', mm.start_focus)),
                      ('Stop focus', lambda: say('Focus stopped.', lambda: mm.set_extras(focus={}))),
                      ('Screenshot', lambda: subprocess.Popen(['/usr/bin/python3', LIB + '/mm_shot.py'],
                                                              start_new_session=True))),
              buttons(('Sleep in 30 min', lambda: say('Sleep timer set.', lambda: mm.start_sleep(30))),
                      ('In 60 min', lambda: say('Sleep timer set.', lambda: mm.start_sleep(60))),
                      ('Cancel', lambda: say('Sleep timer off.', lambda: mm.set_extras(sleepat=0)))),
              buttons(('New note', lambda: say('Note added to the desktop.',
                                               lambda: (mm.add_note('New note'), helper())))))

        mins = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
        choices = [30, 45, 60, 90]
        for n in choices:
            mins.append_text('%d min' % n)
        mins.set_active(choices.index(mm.extras()['breakmins']) if mm.extras()['breakmins'] in choices else 1)
        mins.connect('changed', lambda w: mm.set_extras(breakmins=choices[w.get_active()]))
        group('Gentle help',
              self.toggle_row('breaks', 'Break reminders', 'Rest your eyes after a long stretch', mins),
              self.toggle_row('nowplaying', 'Now playing', 'A small card when the track changes'),
              self.toggle_row('today', 'Today card', 'Date, weather and reminders on the TV, after',
                              self.time_entry('todayat')))

        night = Gtk.Box(spacing=6)
        night.add(self.time_entry('nightat'))
        night.add(self.time_entry('morningat'))
        group('Automatic modes',
              self.toggle_row('autonight', 'Night mode by the clock', 'Starts at the first time, ends at the second',
                              night),
              self.toggle_row('automovie', 'Movie mode for full screen', 'While something plays full screen'),
              self.toggle_row('autogame', 'Game mode for Steam games', 'Pauses the extras while a game runs'))

        langs = mm_shot.languages() or ['eng']
        lang = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
        for code in langs:
            lang.append_text(code)
        lang.set_active(langs.index(mm.extras()['ocrlang']) if mm.extras()['ocrlang'] in langs else 0)
        lang.connect('changed', lambda w: mm.set_extras(ocrlang=w.get_active_text()))
        words = Gtk.Box(spacing=8)
        words.add(Gtk.Label(label='Language'))
        words.add(lang)
        words.add(self.button('Copy text now', lambda: subprocess.Popen(
            ['/usr/bin/python3', LIB + '/mm_shot.py', '--text'], start_new_session=True)))
        group('Copy text from the screen',
              self.text('Drag over words in a picture or video. Also “copy text” in Alt+Space.', 'dim', 60), words)

        line = self.toggle_row('remote', 'Control this PC from your phone',
                               'Switch on, then scan the code with your phone’s camera')
        line.get_children()[-1].connect(               # the switch: show the code straight away
            'notify::active', lambda w, _: w.get_active() and GLib.idle_add(lambda: self.remote_dialog() or False))
        group('Phone remote', line, buttons(('Show the QR code', self.remote_dialog)))

        def clear():
            if have(mm.CLIPS):
                os.remove(mm.CLIPS)
            self.status.set_text('Clipboard history cleared.')
        group('Keeping things',
              self.toggle_row('clipboard', 'Clipboard history',
                              'Super+V shows the last 40 things you copy. It may include private text.',
                              self.button('Clear', clear)),
              self.toggle_row('weekly', 'Weekly backup', 'Four are kept in Backups/mm'))
        return outer

    # ---- care ----
    def remote_dialog(self):
        if not mm.extras()['remote']:
            self.status.set_text('Switch the phone remote on first.')
            return
        d = Gtk.Dialog(title='Connect your phone', transient_for=self, modal=True)
        d.add_buttons('New key', 1, 'Close', Gtk.ResponseType.CLOSE)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=18)
        picture = Gtk.Image()
        state = self.text('Waiting for your phone…', 'name', 46)
        opened = time.time()
        where = Gtk.Label(selectable=True, wrap=True, max_width_chars=46)

        def show():
            url = mm_remote.link()
            picture.clear()
            where.set_text(url or 'This PC is not connected to a network.')
            if url and not shutil.which('qrencode'):
                where.set_text('The QR maker is missing (sudo apt install qrencode). Type this instead:\n' + url)
            elif url:
                with tempfile.TemporaryDirectory() as tmp:
                    subprocess.run(['qrencode', '-s', '7', '-m', '2', '-o', tmp + '/q.png'],
                                   input=url.encode(), check=False)
                    if have(tmp + '/q.png'):
                        picture.set_from_file(tmp + '/q.png')
        box.add(self.text('With the phone on the same Wi-Fi, scan the code or type the address into its browser. '
                          'Anyone on your network who has this address can use the remote, send files to this PC '
                          'and fetch what is in MM Drop.', 'dim', 50))
        box.add(picture)
        box.add(state)
        box.add(where)
        box.add(self.text('“New key” cuts off every phone that has the old address. The connection is not '
                          'encrypted, so use it at home only. If the page does not open and your firewall is '
                          'on, allow port %d for your home network.' % mm_remote.PORT, 'dim', 50))
        d.get_content_area().add(box)
        show()
        d.show_all()

        def watch():
            if mm_remote.seen() >= opened:
                state.set_text('✓ Phone connected')
            elif time.time() - opened > 5 and not mm_remote.running():
                state.set_text('The remote has not started. Switch it off and on again.')
            else:
                state.set_text('Waiting for your phone…')
            return True
        timer = GLib.timeout_add(1000, watch)
        while d.run() == 1:
            mm_remote.key(new=True)
            opened = time.time()
            show()
        GLib.source_remove(timer)
        d.destroy()

    def care_cards(self, outer):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.add(self.text('Check and fix', 'name'))
        results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

        def show(found):
            for child in results.get_children():
                child.destroy()
            if not found:
                results.add(self.text('Everything checked is working.', 'dim'))
            for problem, fix in found:
                results.add(self.text(('• ' if fix else '! ') + problem, 'dim', 68))
            results.show_all()
            fixes = [f for _, f in found if f]
            mend.set_visible(bool(fixes))
            mend.fixes = fixes

        def mend_all():
            for fix in mend.fixes:
                try:
                    fix()
                except (OSError, subprocess.SubprocessError) as e:
                    self.status.set_text(str(e))
            GLib.timeout_add(1500, lambda: show(mm_care.checks()) or False)
        row = Gtk.Box(spacing=8)
        row.add(self.button('Check now', lambda: show(mm_care.checks())))
        mend = self.button('Fix these', mend_all)
        mend.set_no_show_all(True)
        row.add(mend)
        box.add(row)
        box.add(results)
        outer.add(self.card(box))

        tidy = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tidy.add(self.text('Tidy up', 'name'))
        items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def measure():
            for child in items.get_children():
                child.destroy()
            for key, title, amount, note in mm_care.tidy_items():
                line = Gtk.Box(spacing=8)
                line.pack_start(self.text('%s: %.0f MB. %s' % (title, amount / 1e6, note), 'dim', 56), True, True, 0)
                line.add(self.button('Clear', lambda k=key, t=title, n=note: wipe(k, t, n)))
                items.add(line)
            folder, count, amount = mm_care.old_downloads()
            line = Gtk.Box(spacing=8)
            line.pack_start(self.text('Downloads older than 3 months: %d files, %.0f MB.' % (count, amount / 1e6),
                                      'dim', 56), True, True, 0)
            line.add(self.button('Open folder', lambda: subprocess.Popen(['xdg-open', folder])))
            items.add(line)
            items.show_all()

        def wipe(key, title, note):
            if self.sure('Clear %s?' % title.lower(), note):
                self.work('Clearing…', lambda: (mm_care.clear(key), 'Could not clear that.'), measure)
        tidy.add(self.button('Measure', measure))
        tidy.add(items)
        outer.add(self.card(tidy))

        back = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        back.add(self.text('Put my desktop back', 'name'))
        back.add(self.text('Switches every MM feature off and removes MM shortcuts. Your choices, notes and '
                           'backups stay.', 'dim', 60))
        back.add(self.button('Switch everything off…', self.everything_off))
        outer.add(self.card(back))

    def sure(self, title, note):
        q = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.OK_CANCEL, text=title)
        q.format_secondary_text(note)
        ok = q.run() == Gtk.ResponseType.OK
        q.destroy()
        return ok

    def everything_off(self):
        if not self.sure('Switch every MM feature off?', 'The boot screen, if on, asks for your password.'):
            return

        def job():
            trouble = []
            mm_modes.apply('normal')
            for ident, _, _ in mm_keys.OURS:
                if ident != 'search' and mm_keys.get(ident):
                    mm_keys.put(ident, [])
            for key, title, _, f in FEATURES:
                try:
                    if f['on']() and not f['off']()[0]:
                        trouble.append(title)
                except (OSError, subprocess.SubprocessError):
                    trouble.append(title)
            mm.set_extras(clipboard=False, breaks=False, nowplaying=False, today=False, autonight=False,
                          automovie=False, usage=False, autogame=False, gamefrom='', remote=False, weekly=False, sleepat=0, focus={}, weather=False, reminders=False,
                          frame=False, phone=False)
            stop('mm-helper.py')
            if have(AUTO + 'mm-helper.desktop'):
                os.remove(AUTO + 'mm-helper.desktop')
            return not trouble, 'Could not switch off: ' + ', '.join(trouble)
        self.work('Switching everything off…', job, self.sync)

    # ---- welcome ----
    def welcome(self):
        d = Gtk.Dialog(title='Welcome to MM Desktop', transient_for=self, modal=True)
        d.add_buttons('Skip', Gtk.ResponseType.CANCEL, 'Set up', Gtk.ResponseType.OK)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=18)
        box.add(self.text('Pick what you want now. You can change everything later, and nothing that is '
                          'already on gets switched off.', 'dim', 50))
        colours = Gtk.ComboBoxText()
        for name in ['Keep my colours'] + THEMES:
            colours.append_text(name)
        colours.set_active(0)
        line = Gtk.Box(spacing=8)
        line.add(Gtk.Label(label='Colours'))
        line.add(colours)
        box.add(line)
        ticks = {}
        for key, title, note, f in FEATURES:
            if key in ('clock', 'player', 'search', 'dock', 'effects', 'reminders', 'tv'):
                ticks[key] = Gtk.CheckButton(label='%s  —  %s' % (title, note))
                ticks[key].set_active(f['on']() or key in ('clock', 'search', 'reminders'))
                box.add(ticks[key])
        d.get_content_area().add(box)
        d.show_all()
        answer = d.run()
        chosen = [k for k, t in ticks.items() if t.get_active()]
        theme = colours.get_active_text() if colours.get_active() else None
        d.destroy()
        mm.set_extras(welcome=True)
        if answer != Gtk.ResponseType.OK:
            return False

        def job():
            trouble = []
            if theme:
                for name in ('night-clock.json', 'tv-stage.json', 'mm-search.json'):
                    mm.write_json(CFG + name, {**mm.read_json(CFG + name, {}), 'theme': theme})
            for key, title, _, f in FEATURES:
                if key in chosen and (not f['on']() or theme and key in ('clock', 'tv', 'search')):
                    if not f['install']()[0]:
                        trouble.append(title)
            return not trouble, 'These did not switch on: ' + ', '.join(trouble)
        self.work('Setting up your desktop…', job, self.sync)
        return False

    # ---- modes ----
    def modes_page(self):
        outer = self.column()
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.mode_label = self.text('', 'name', 50)
        top.add(self.mode_label)
        top.add(self.text('Also in Alt+Space (“movie mode”) and the dock’s right-click menu. '
                          'Normal puts things back as they were.', 'dim', 60))
        row = Gtk.Box(spacing=8)

        def now():
            self.mode_label.set_text('Now: %s mode' % mm_modes.NAMES.get(mm.extras()['mode'], 'Normal'))

        def use(mode):
            self.work('Switching to %s mode…' % mode, lambda: (mm_modes.apply(mode) or True, ''), now)
        for mode, title in mm_modes.NAMES.items():
            row.add(self.button(title, lambda m=mode: use(m)))
        top.add(row)
        outer.add(self.card(top))
        now()

        choices = (('notify', 'Notifications', [('On', True), ('Off', False)]),
                   ('dock', 'Dock', [('Hides when needed', 'smart'), ('Hidden', 'auto'), ('Always shown', 'always')]),
                   ('tv', 'TV screen', [('On', True), ('Off', False)]),
                   ('awake', 'Screen', [('Never sleeps', True)]),
                   ('warm', 'Night light', [('On', True), ('Off', False)]),
                   ('effects', 'Window effects', [('Off', False)]),
                   ('card', 'Music card', [('On', True), ('Off', False)]),
                   ('clock', 'Desktop clock', [('On', True), ('Off', False)]))
        for mode in mm_modes.SETUP:
            grid = Gtk.Grid(row_spacing=6, column_spacing=14)
            grid.attach(self.text(mm_modes.NAMES[mode] + ' mode', 'name'), 0, 0, 2, 1)
            for n, (key, title, options) in enumerate(choices, 1):
                grid.attach(Gtk.Label(label=title, xalign=0), 0, n, 1, 1)
                box = Gtk.ComboBoxText()
                pairs = [('Leave as it is', None)] + options
                for text, _ in pairs:
                    box.append_text(text)
                values = [v for _, v in pairs]
                box.set_active(values.index(mm_modes.setup()[mode][key]))

                def change(box, mode=mode, key=key, values=values):
                    saved = mm.read_json(mm_modes.MODES_FILE, {})
                    saved.setdefault(mode, {})[key] = values[box.get_active()]
                    mm.write_json(mm_modes.MODES_FILE, saved)
                box.connect('changed', change)
                grid.attach(box, 1, n, 1, 1)
            outer.add(self.card(grid))
        return outer

    # ---- looks ----
    def looks_page(self):
        outer = self.column()
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        top.add(self.text('A look keeps your colours and the style of the clock, TV, dock, panel and search.', 'dim', 60))
        row = Gtk.Box(spacing=8)
        entry = Gtk.Entry(placeholder_text='Name this look')
        row.pack_start(entry, True, True, 0)
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        def fill():
            for child in listing.get_children():
                child.destroy()
            for name in mm_modes.looks():
                line = Gtk.Box(spacing=8)
                line.pack_start(self.text(name, 'name'), True, True, 0)
                line.add(self.button('Use', lambda n=name: self.work(
                    'Applying %s…' % n, lambda: (mm_modes.apply_look(n) or True, ''))))
                line.add(self.button('Share…', lambda n=name: share(n)))
                line.add(self.button('Delete', lambda n=name: (os.remove(mm_modes.LOOKS + n + '.mmlook'), fill())))
                listing.add(self.card(line))
            listing.show_all()

        def save():
            name = mm_modes.look_name(entry.get_text())
            if not name:
                return self.status.set_text('Give the look a name first.')
            mm_modes.save_look(name)
            entry.set_text('')
            fill()
            self.status.set_text('Saved “%s”.' % name)

        def share(name):
            d = Gtk.FileChooserDialog(title='Save a copy to share', transient_for=self, action=Gtk.FileChooserAction.SAVE)
            d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Save', Gtk.ResponseType.OK)
            d.set_current_name(name + '.mmlook')
            d.set_do_overwrite_confirmation(True)
            if d.run() == Gtk.ResponseType.OK:
                shutil.copy(mm_modes.LOOKS + name + '.mmlook', d.get_filename())
            d.destroy()

        def bring():
            d = Gtk.FileChooserDialog(title='Choose a look', transient_for=self, action=Gtk.FileChooserAction.OPEN)
            d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Add', Gtk.ResponseType.OK)
            path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
            d.destroy()
            if not path:
                return
            try:
                name = mm_modes.look_name(os.path.basename(path).rsplit('.', 1)[0]) or 'Friend'
                while name in mm_modes.looks():
                    name += ' 2'
                mm_modes.save_look(name, mm_modes.read_look(path))
                fill()
            except (OSError, ValueError) as e:
                self.status.set_text(str(e))
        row.add(self.button('Save current', save))
        row.add(self.button('Add from file…', bring))
        top.add(row)
        outer.add(self.card(top))
        outer.add(listing)
        fill()
        return outer

    # ---- reminders ----
    def reminders_page(self):
        outer = self.column()
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        top.add(self.text('Try “tea in 10 min”, “timer 5” or “remind me to call at 6pm”.', 'dim', 60))
        row = Gtk.Box(spacing=8)
        entry = Gtk.Entry(placeholder_text='New reminder')
        row.pack_start(entry, True, True, 0)
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        shown = [None]

        def fill(force=False):
            items = mm.reminders()
            if items != shown[0] or force:
                shown[0] = items
                for child in listing.get_children():
                    child.destroy()
                for item in items:
                    line = Gtk.Box(spacing=8)
                    line.pack_start(self.text('%s  ·  %s' % (mm.when_words(item['at']), item['text']), 'name', 44),
                                    True, True, 0)
                    line.add(self.button('Remove', lambda i=item: (mm.remove_reminder(i), fill())))
                    listing.add(self.card(line))
                listing.show_all()
            return True

        def add():
            found = mm.parse_reminder(entry.get_text())
            if not found:
                return self.status.set_text('Add a time, like “in 20 min” or “at 5:30pm”.')
            if not mm.extras()['reminders']:
                mm.set_extras(reminders=True)
                helper()
                self.sync()
            mm.add_reminder(*found)
            entry.set_text('')
            fill()
            self.status.set_text('Set for %s.' % mm.when_words(found[1]))
        entry.connect('activate', lambda *_: add())
        row.add(self.button('Add', add))
        top.add(row)
        outer.add(self.card(top))
        outer.add(listing)
        fill()
        GLib.timeout_add_seconds(3, fill)
        return outer

    # ---- shortcuts ----
    def shortcuts_page(self):
        outer = self.column()
        if not is_cinnamon():
            outer.add(self.card(self.text('Shortcuts need the Cinnamon desktop.', 'dim', 60)))
            return outer
        outer.add(self.text('Press Change, then the keys you want. If they do not respond, press Ctrl+Alt+Esc.',
                            'dim', 70))
        rows = []

        def words(keys):
            out = []
            for k in keys:
                if k in mm_keys.SUPER:
                    out.append('Super')
                    continue
                key, mods = Gtk.accelerator_parse(k)
                out.append(Gtk.accelerator_get_label(key, mods) if key else k.replace('XF86', '') + ' key')
            return ',  '.join(dict.fromkeys(out)) or 'Not set'

        def fill():
            for target, label in rows:
                label.set_text(words(mm_keys.get(target) or []))

        def change(target, title):
            if target == 'search' and not have(CFG + 'mm-search.py'):
                return self.status.set_text('Switch the centred menu on first.')
            if target in ('tv', 'clock') and not have(CFG + ('tv-stage.py' if target == 'tv' else 'night-clock.py')):
                return self.status.set_text('Switch that screen on once first.')
            accel = self.ask_keys(title)
            if accel is None:
                return
            now = mm_keys.get(target) or []
            if accel == '':
                if target == 'search':
                    return self.status.set_text('The search menu needs a shortcut. Use Default instead.')
                mm_keys.put(target, mm_keys.keep(now))
            else:
                others = mm_keys.users(accel, target, Gtk.accelerator_parse)
                if others:
                    q = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.OK_CANCEL,
                                          text='%s is used by “%s”. Move it here?'
                                          % (words([accel]), ', '.join(o[0] for o in others)))
                    sure = q.run() == Gtk.ResponseType.OK
                    q.destroy()
                    if not sure:
                        return
                    for _, other, keys in others:
                        mm_keys.take(accel, other, keys, Gtk.accelerator_parse)
                mm_keys.put(target, [accel] + mm_keys.keep(now))
            fill()
            self.status.set_text('Saved.')

        groups = (('MM Desktop', [(i, t) for i, t, _ in mm_keys.OURS]),
                  ('Windows and system', [(i, t) for i, t in mm_keys.SYSTEM if mm_keys.get(i) is not None]))
        for heading, items in groups:
            grid = Gtk.Grid(row_spacing=6, column_spacing=10)
            grid.attach(self.text(heading, 'name'), 0, 0, 4, 1)
            for n, (target, title) in enumerate(items, 1):
                grid.attach(Gtk.Label(label=title, xalign=0, hexpand=True), 0, n, 1, 1)
                current = self.text('', 'dim', 28)
                rows.append((target, current))
                grid.attach(current, 1, n, 1, 1)
                grid.attach(self.button('Change', lambda t=target, name=title: change(t, name)), 2, n, 1, 1)
                grid.attach(self.button('Default', lambda t=target: (mm_keys.reset(t), fill())), 3, n, 1, 1)
            outer.add(self.card(grid))
        self.stack.connect('notify::visible-child-name',
                           lambda *_: self.stack.get_visible_child_name() == 'shortcuts' and fill())
        fill()
        return outer

    def ask_keys(self, title):
        """The pressed shortcut, '' to remove it, or None if cancelled."""
        d = Gtk.Dialog(title=title, transient_for=self, modal=True)
        d.add_button('Cancel', Gtk.ResponseType.CANCEL)
        hint = Gtk.Label(label='Press the new shortcut for “%s”.\n\nBackspace removes it, Esc cancels.' % title,
                         justify=Gtk.Justification.CENTER, margin=24)
        d.get_content_area().add(hint)
        chosen = [None]

        def pressed(_, event):
            accel = shortcut(event.keyval, event.state)
            if accel is None:
                if not event.is_modifier:
                    hint.set_text('Hold Ctrl, Alt or Super with that key.')
            else:
                chosen[0] = None if accel == 'cancel' else accel
                d.response(Gtk.ResponseType.OK)
            return True
        d.connect('key-press-event', pressed)
        d.show_all()
        seat = Gdk.Display.get_default().get_default_seat()      # so existing shortcuts reach us
        seat.grab(d.get_window(), Gdk.SeatCapabilities.KEYBOARD, True, None, None, None)
        d.run()
        seat.ungrab()
        d.destroy()
        return chosen[0]

    # ---- health ----
    def health_page(self):
        outer = self.column()
        parts = {}
        for key, title in (('disk', 'Disk space'), ('memory', 'Memory'), ('heat', 'Temperature'),
                           ('busy', 'What is working hardest')):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.add(self.text(title, 'name'))
            parts[key] = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.add(parts[key])
            outer.add(self.card(box))
        self.care_cards(outer)

        def fill(key, lines):
            for child in parts[key].get_children():
                child.destroy()
            for words, fraction in lines:
                parts[key].add(self.text(words, 'dim', 70))
                if fraction is not None:
                    parts[key].add(Gtk.ProgressBar(fraction=min(1.0, max(0.0, fraction))))
            parts[key].show_all()

        def refresh():
            if self.stack.get_visible_child_name() != 'health':
                return True                             # costs nothing while hidden
            for key, lines in health().items():
                fill(key, lines)
            return True
        self.stack.connect('notify::visible-child-name', lambda *_: refresh())
        GLib.timeout_add_seconds(3, refresh)
        return outer

    def colour_page(self):
        box = self.column()
        box.add(Gtk.Label(label='Each line starts at its time and blends into the next one.', xalign=0))
        rows = []
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.add(lines)

        def add(at='12:00', main='7fd8d0', accent='ffd27a'):
            row = Gtk.Box(spacing=8)
            entry = Gtk.Entry(text=at, width_chars=6)
            picks = []
            for colour in (main, accent):
                rgba = Gdk.RGBA()
                rgba.parse('#' + colour)
                picks.append(Gtk.ColorButton.new_with_rgba(rgba))
            record = (entry, *picks)
            rows.append(record)
            for w in (entry, *picks, self.button('Remove', lambda: (rows.remove(record), row.destroy()))):
                row.add(w)
            lines.add(row)
            row.show_all()

        def load():
            for child in lines.get_children():
                child.destroy()
            rows.clear()
            try:
                with open(CFG + 'mm-colours.txt') as f:
                    for line in f:
                        part = line.split()
                        if len(part) >= 3 and not part[0].startswith('#'):
                            add(*part[:3])
            except OSError:
                pass

        def save():
            if not have(CFG + 'mm-colours.txt'):
                return self.status.set_text('Switch “Colours that follow the day” on first.')
            out = []
            for entry, *picks in rows:
                try:
                    t = time.strptime(entry.get_text().strip(), '%H:%M')
                except ValueError:
                    return self.status.set_text('Write times like 06:30 or 17:45.')
                colours = ['%02x%02x%02x' % tuple(round(c * 255) for c in (r.red, r.green, r.blue))
                           for r in (p.get_rgba() for p in picks)]
                out.append('%02d:%02d  %s  %s' % (t.tm_hour, t.tm_min, *colours))
            if not out:
                return self.status.set_text('Keep at least one line.')
            with open(CFG + 'mm-colours.txt', 'w') as f:
                f.write('\n'.join(sorted(out)) + '\n')
            self.status.set_text('Saved. The colours change within a few seconds (the panel within minutes).')

        buttons = Gtk.Box(spacing=8)
        for title, action in (('Add a time', add), ('Reload', load), ('Save colours', save)):
            buttons.add(self.button(title, action))
        box.add(buttons)
        load()
        outer = self.column()
        outer.add(self.card(box))
        return outer

    def backup_page(self):
        box = self.column()
        box.add(Gtk.Label(wrap=True, xalign=0, label=
                          'Saves your settings, choices, themes, icons, panel layout and lyrics in one file.\n'
                          'Choose a USB drive or synced folder to protect against a disk failure.'))
        folder = Gtk.FileChooserButton(title='Where to save', action=Gtk.FileChooserAction.SELECT_FOLDER)
        os.makedirs(HOME + '/Backups/kit', exist_ok=True)
        folder.set_filename(HOME + '/Backups/kit')
        box.add(folder)
        def save():
            where = folder.get_filename()
            self.work('Saving…', lambda: (True, backup(where)), lambda: self.status.set_text('Saved in ' + where))
        now = self.button('Back up now', save)
        now.get_style_context().add_class('go')
        box.add(now)
        box.add(Gtk.Separator())
        box.add(Gtk.Label(wrap=True, xalign=0, label=
                          'Restore replaces your current desktop settings with those in the backup file.'))

        def choose():
            d = Gtk.FileChooserDialog(title='Choose a backup', transient_for=self, action=Gtk.FileChooserAction.OPEN)
            d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Restore', Gtk.ResponseType.OK)
            chosen = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
            d.destroy()
            if not chosen:
                return
            q = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.OK_CANCEL,
                                  text='Replace your current settings with this backup?')
            sure = q.run() == Gtk.ResponseType.OK
            q.destroy()
            if sure:
                self.work('Restoring…', lambda: (restore(chosen) or True, ''),
                          lambda: self.tell('Restored. Log out and in again to finish.'))
        box.add(self.button('Restore from a backup…', choose))
        outer = self.column()
        outer.add(self.card(box))
        return outer

if __name__ == '__main__':
    Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
    Window()
    Gtk.main()
