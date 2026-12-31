#!/usr/bin/env python3
"""Keyboard shortcuts, stored where Cinnamon keeps its own.
   mm_keys.py tv|clock     switches that screen on or off"""
import ast, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_modes
import mm_common as mm

LIB = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')
KB = 'org.cinnamon.desktop.keybindings'
PATH = '/org/cinnamon/desktop/keybindings/custom-keybindings/%s/'
PY = '/usr/bin/python3'
SUPER = ('Super_L', 'Super_R')

# id, title, command
OURS = [('search', 'Search and menu', '%s %s/.config/mm-search.py' % (PY, HOME)),
        ('work', 'Work mode', '%s %s/mm_modes.py work' % (PY, LIB)),
        ('movie', 'Movie mode', '%s %s/mm_modes.py movie' % (PY, LIB)),
        ('game', 'Game mode', '%s %s/mm_modes.py game' % (PY, LIB)),
        ('night', 'Night mode', '%s %s/mm_modes.py night' % (PY, LIB)),
        ('normal', 'Normal mode', '%s %s/mm_modes.py normal' % (PY, LIB)),
        ('tv', 'TV screen on or off', '%s %s/mm_keys.py tv' % (PY, LIB)),
        ('clock', 'Desktop clock on or off', '%s %s/mm_keys.py clock' % (PY, LIB)),
        ('frame', 'Show the photo frame now', '%s %s/mm-helper.py --frame' % (PY, LIB)),
        ('reminder', 'New reminder', 'mm-settings reminders'),
        ('clip', 'Clipboard history', '%s %s/mm_clip.py' % (PY, LIB)),
        ('shot', 'Screenshot and mark up', '%s %s/mm_shot.py' % (PY, LIB)),
        ('text', 'Copy text from the screen', '%s %s/mm_shot.py --text' % (PY, LIB)),
        ('tasks', 'Task manager', '%s %s/mm_tasks.py' % (PY, LIB)),
        ('quick', 'Quick settings', '%s %s/mm_quick.py' % (PY, LIB)),
        ('emoji', 'Emoji and symbols', '%s %s/mm_emoji.py' % (PY, LIB)),
        ('record', 'Start or stop screen recording', '%s %s/mm_record.py' % (PY, LIB)),
        ('snap', 'Snap layouts', '%s %s/mm_snap.py --pick' % (PY, LIB)),
        ('colour', 'Pick a colour from the screen', '%s %s/mm_handy.py colour' % (PY, LIB)),
        ('ruler', 'Screen ruler', '%s %s/mm_handy.py ruler' % (PY, LIB)),
        ('settings', 'Open MM Settings', 'mm-settings')]
# given once, only if nothing else has the keys: (id, keys, remembered as, words)
FIRST = [('clip', '<Super>v', 'clipkey', 'Super+V'), ('tasks', '<Primary><Shift>Escape', 'taskkey', 'Ctrl+Shift+Esc'),
         ('quick', '<Super>a', 'quickkey', 'Super+A'), ('emoji', '<Super>period', 'emojikey', 'Super+.'),
         ('snap', '<Super>z', 'snapkey', 'Super+Z')]
# id (schema tail, key), title
SYSTEM = [(('media-keys', 'terminal'), 'Terminal'), (('media-keys', 'home'), 'File manager'),
          (('media-keys', 'screensaver'), 'Lock the screen'), (('media-keys', 'screenshot'), 'Screenshot'),
          (('media-keys', 'area-screenshot'), 'Screenshot of an area'), (('wm', 'show-desktop'), 'Show desktop'),
          (('wm', 'switch-windows'), 'Switch windows'), (('wm', 'close'), 'Close window'),
          (('wm', 'minimize'), 'Minimize window'), (('wm', 'toggle-maximized'), 'Maximize window'),
          (('wm', 'push-tile-left'), 'Tile window left'), (('wm', 'push-tile-right'), 'Tile window right')]

def gs(*args):
    try:
        done = subprocess.run(['gsettings', *args], capture_output=True, text=True)
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None

def array(text):
    try:
        value = ast.literal_eval((text or '[]').replace('@as ', ''))
    except (ValueError, SyntaxError):
        return []
    return [value] if isinstance(value, str) and value else list(value or [])

def custom_list():
    return [n for n in array(gs('get', KB, 'custom-list')) if n != '__dummy__']

def custom(name, key):
    return gs('get', KB + '.custom-keybinding:' + PATH % name, key)

def refresh(names):
    """Changing the list makes Cinnamon read the shortcuts again."""
    dummy = [] if '__dummy__' in array(gs('get', KB, 'custom-list')) else ['__dummy__']
    value = names + dummy
    gs('set', KB, 'custom-list', str(value) if value else '@as []')

def find(ident):
    command = next(c for i, _, c in OURS if i == ident)
    for name in custom_list():
        have = (custom(name, 'command') or '').strip("'")
        if have == command or (ident == 'search' and 'mm-search.py' in have):
            return name
    return None

def get(target):
    """Keys bound to one of ours ('tv') or a system one (('wm', 'close')); None if unavailable."""
    if isinstance(target, str):
        name = find(target)
        return array(custom(name, 'binding')) if name else []
    value = gs('get', '%s.%s' % (KB, target[0]), target[1])
    return None if value is None else array(value)

def put(target, keys):
    if not isinstance(target, str):
        gs('set', '%s.%s' % (KB, target[0]), target[1], str(keys) if keys else '@as []')
        return
    name, names = find(target), custom_list()
    if not keys:
        if name:
            refresh([n for n in names if n != name])
            gs('reset-recursively', KB + '.custom-keybinding:' + PATH % name)
        return
    if not name:
        name = next('custom%d' % i for i in range(999) if 'custom%d' % i not in names)
        title, command = next((t, c) for i, t, c in OURS if i == target)
        schema = KB + '.custom-keybinding:' + PATH % name
        gs('set', schema, 'name', 'MM ' + title)
        gs('set', schema, 'command', command)
        names = names + [name]
    gs('set', KB + '.custom-keybinding:' + PATH % name, 'binding', str(keys))
    refresh(names)

def hotkeys_of_window_list(on):
    """Cinnamon's window list also answers Super+number; only one of the two may."""
    import glob, json
    saved = HOME + '/.config/mm-supernum.json'
    before = mm.read_json(saved, {})
    for path in glob.glob(HOME + '/.config/cinnamon/spices/grouped-window-list@cinnamon.org/*.json'):
        data = mm.read_json(path, {})
        entry = data.get('super-num-hotkeys')
        if not isinstance(entry, dict):
            continue
        if not on:
            before.setdefault(path, entry.get('value', True))
            entry['value'] = False
        elif path in before:
            entry['value'] = before[path]
        mm.write_json(path, data)
    if not on:
        mm.write_json(saved, before)
    elif os.path.exists(saved):
        os.remove(saved)

def dock_numbers(on):
    """Super+1 … Super+9 open the 1st … 9th icon on MM Dock."""
    ours = {}
    for name in custom_list():
        have = (custom(name, 'command') or '').strip("'")
        if 'mm-dock.py --open ' in have:
            ours[have.rsplit(' ', 1)[-1]] = name
    names = custom_list()
    if not on:
        if ours:
            refresh([n for n in names if n not in ours.values()])
            for name in ours.values():
                gs('reset-recursively', KB + '.custom-keybinding:' + PATH % name)
            hotkeys_of_window_list(True)
        return
    if len(ours) == 9:
        return
    for number in map(str, range(1, 10)):
        if number in ours:
            continue
        name = next('custom%d' % i for i in range(999) if 'custom%d' % i not in names)
        schema = KB + '.custom-keybinding:' + PATH % name
        gs('set', schema, 'name', 'MM Dock ' + number)
        gs('set', schema, 'command', '%s %s/.config/mm-dock.py --open %s' % (PY, HOME, number))
        gs('set', schema, 'binding', str(['<Super>' + number]))
        names = names + [name]
    hotkeys_of_window_list(False)
    refresh(names)

def keep(keys):
    """Keys that stay when you choose a new shortcut: media keys, and Super for the menu."""
    return [k for k in keys if k.startswith('XF86') or k in SUPER]

def users(accel, same, parse):
    """Everything else using this shortcut: [(title, target, its keys)]."""
    want, found, seen = parse(accel), [], set()
    def check(title, target, keys):
        if target != same and any(parse(k) == want for k in keys):
            found.append((title, target, keys))
    for ident, title, _ in OURS:
        name = find(ident)
        if name:
            seen.add(name)
            check(title, ident, array(custom(name, 'binding')))
    for name in custom_list():
        if name not in seen:
            check((custom(name, 'name') or name).strip("'"), ('custom', name), array(custom(name, 'binding')))
    titles = dict(SYSTEM)
    for tail in ('wm', 'media-keys'):
        for line in (gs('list-recursively', '%s.%s' % (KB, tail)) or '').splitlines():
            part = line.split(' ', 2)
            if len(part) == 3 and part[2].startswith(('[', '@as')):
                target = (tail, part[1])
                check(titles.get(target, part[1].replace('-', ' ').capitalize()), target, array(part[2]))
    return found

def take(accel, target, keys, parse):
    """Remove the shortcut from whoever has it."""
    left = [k for k in keys if parse(k) != parse(accel)]
    if isinstance(target, tuple) and target[0] == 'custom':
        gs('set', KB + '.custom-keybinding:' + PATH % target[1], 'binding', str(left) if left else '@as []')
        refresh(custom_list())
    else:
        put(target, left)

def reset(target):
    if isinstance(target, str):
        keys = get(target)
        first = {'search': ['<Alt>space'] + [k for k in keys if k in SUPER], 'clip': ['<Super>v'],
                 **{i: [k] for i, k, _, _ in FIRST if i != 'clip'}}
        put(target, first.get(target, []))
    else:
        gs('reset', '%s.%s' % (KB, target[0]), target[1])

def first_keys(parse):
    """Give the new windows their usual shortcuts once. Returns what to tell the person."""
    given, taken = [], []
    for ident, accel, flag, words in FIRST:
        if mm.extras()[flag] or get(ident):
            continue
        others = users(accel, ident, parse)
        if others:
            taken.append('%s is used by “%s”' % (words, others[0][0]))
        else:
            put(ident, [accel])
            given.append('%s: %s' % (words, next(t for i, t, _ in OURS if i == ident).lower()))
            mm.set_extras(**{flag: True})
    said = 'New shortcuts — %s.' % ', '.join(given) if given else ''
    if taken and given:
        said += ' %s; set those on the Shortcuts page.' % '; '.join(taken)
    return said

def toggle(what):
    app = {'tv': 'tv-stage.py', 'clock': 'night-clock.py'}[what]
    if mm_modes.app_running(app):
        mm_modes.app_stop(app)
    elif os.path.exists(mm_modes.CFG + app):
        mm_modes.app_start(app)

if __name__ == '__main__' and len(sys.argv) > 1:
    toggle(sys.argv[1])
