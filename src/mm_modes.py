#!/usr/bin/env python3
"""Modes (one click for several settings) and Looks (saved styles).
   mm_modes.py work|movie|game|night|normal"""
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_common as mm

CFG = mm.HOME + '/.config/'
MODES_FILE = CFG + 'mm-modes.json'
NAMES = {'work': 'Work', 'movie': 'Movie', 'game': 'Game', 'night': 'Night', 'normal': 'Normal'}
# None means: leave it alone
SETUP = {'work':  {'notify': True, 'dock': 'smart', 'tv': True, 'awake': None, 'warm': False, 'effects': None, 'card': None, 'clock': None},
         'movie': {'notify': False, 'dock': 'auto', 'tv': False, 'awake': True, 'warm': None, 'effects': False, 'card': None, 'clock': None},
         'game':  {'notify': False, 'dock': 'auto', 'tv': False, 'awake': True, 'warm': None, 'effects': False, 'card': False, 'clock': False},
         'night': {'notify': False, 'dock': 'auto', 'tv': None, 'awake': None, 'warm': True, 'effects': None, 'card': None, 'clock': None}}
GSETTINGS = {'notify': [('org.cinnamon.desktop.notifications', 'display-notifications', 'true', 'false')],
             'warm': [('org.cinnamon.settings-daemon.plugins.color', 'night-light-enabled', 'true', 'false')],
             'awake': [('org.cinnamon.desktop.session', 'idle-delay', 'uint32 0', 'uint32 600'),
                       ('org.cinnamon.settings-daemon.plugins.power', 'sleep-display-ac', '0', '600')]}
EFFECTS = ['mm-windows@mm', 'compiz-windows-effect@hermes83.github.com', 'CinnamonMagicLamp@klangman']

def setup():
    saved = mm.read_json(MODES_FILE, {})
    return {m: {**d, **{k: v for k, v in saved.get(m, {}).items() if k in d}} for m, d in SETUP.items()}

def gsettings(*args):
    try:
        done = subprocess.run(['gsettings', *args], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else None
    except OSError:
        return None

def app_running(app):
    return subprocess.run(['pgrep', '-f', 'python3 .*' + app.replace('.', r'\.')], stdout=subprocess.DEVNULL).returncode == 0

def app_stop(app):
    subprocess.run(['pkill', '-f', 'python3 .*' + app.replace('.', r'\.')])

def app_start(app):
    subprocess.Popen(['/usr/bin/python3', CFG + app], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def extensions():
    out = (gsettings('get', 'org.cinnamon', 'enabled-extensions') or '[]').replace('@as ', '')
    return re.findall(r"'([^']+)'", out)

def set_extensions(value):
    gsettings('set', 'org.cinnamon', 'enabled-extensions', str(value) if value else '@as []')

def set_dock(hide):
    path = CFG + 'mm-dock.json'
    data = mm.read_json(path, {})
    if data and data.get('hide', 'smart') != hide:
        running = app_running('mm-dock.py')
        app_stop('mm-dock.py')
        time.sleep(0.2)
        data['hide'] = hide
        mm.write_json(path, data)
        if running:
            app_start('mm-dock.py')

APPS = {'tv': 'tv-stage.py', 'card': 'night-player.py', 'clock': 'night-clock.py'}

def set_app(name, on):
    app = APPS[name]
    if not os.path.exists(CFG + app) or on == app_running(app):
        return
    app_start(app) if on else app_stop(app)

def snapshot():
    """What things look like now, so Normal can put them back."""
    before = {'gs': [], 'dock': mm.read_json(CFG + 'mm-dock.json', {}).get('hide', 'smart'),
              **{n: app_running(a) for n, a in APPS.items()},
              'extensions': [e for e in extensions() if e in EFFECTS]}
    for items in GSETTINGS.values():
        for schema, key, _, _ in items:
            value = gsettings('get', schema, key)
            if value is not None:
                before['gs'].append([schema, key, value])
    return before

def restore(before):
    for schema, key, value in before.get('gs', []):
        gsettings('set', schema, key, value)
    set_dock(before.get('dock', 'smart'))
    for name in APPS:
        if name in before:              # older snapshots only knew the TV
            set_app(name, before[name])
    missing = [e for e in before.get('extensions', []) if e not in extensions()]
    if missing:
        set_extensions(extensions() + missing)

def apply(mode):
    if mode not in NAMES:
        raise ValueError('Unknown mode: %s' % mode)
    saved = mm.read_json(MODES_FILE, {})
    if 'before' in saved:                  # always start again from how things were
        restore(saved['before'])
    elif mode != 'normal':
        saved['before'] = snapshot()
    if mode == 'normal':
        saved.pop('before', None)
    else:
        want = setup()[mode]
        for name, items in GSETTINGS.items():
            if want[name] is not None:
                for schema, key, yes, no in items:
                    if name != 'awake' or want[name]:
                        gsettings('set', schema, key, yes if want[name] else no)
        if want['dock']:
            set_dock(want['dock'])
        for name in APPS:
            if want[name] is not None:
                set_app(name, want[name])
        if want['effects'] is False:
            set_extensions([e for e in extensions() if e not in EFFECTS])
    mm.write_json(MODES_FILE, saved)
    mm.set_extras(mode=mode)

# ---------------- looks ----------------
# only appearance settings travel in a look
LOOK = {'night-clock.json': ['theme', 'size', 'position', 'hours', 'meridian', 'day', 'date', 'rings'],
        'tv-stage.json': ['theme', 'style', 'background', 'size', 'strength', 'hours', 'meridian', 'pulse',
                          'glow', 'particles', 'date', 'song', 'lyrics'],
        'mm-search.json': ['theme', 'size', 'place', 'grid'],
        'mm-dock.json': ['size', 'hide', 'magnify'],
        'mm-panel.json': ['style', 'colour', 'icons', 'clock']}
LOOKS = CFG + 'mm-looks/'
COLOUR_LINE = re.compile(r'^\d{1,2}:\d\d\s+[0-9a-fA-F]{6}\s+[0-9a-fA-F]{6}$')

def looks():
    try:
        return sorted(n[:-7] for n in os.listdir(LOOKS) if n.endswith('.mmlook'))
    except OSError:
        return []

def look_name(text):
    return re.sub(r'[^\w -]', '', text).strip()[:40]

def capture():
    look = {'mmlook': 1, 'files': {}}
    for name, keys in LOOK.items():
        data = mm.read_json(CFG + name, {})
        chosen = {k: data[k] for k in keys if k in data}
        if chosen:
            look['files'][name] = chosen
    try:
        with open(CFG + 'mm-colours.txt') as f:
            look['colours'] = [l.strip() for l in f if COLOUR_LINE.match(l.strip())]
    except OSError:
        pass
    return look

def save_look(name, look=None):
    mm.write_json(LOOKS + name + '.mmlook', look or capture())

def read_look(path):
    """A look may come from a friend, so take only known settings with simple values."""
    if os.path.getsize(path) > 100000:
        raise ValueError('That file is too big to be a look.')
    raw = mm.read_json(path, {})
    if raw.get('mmlook') != 1 or not isinstance(raw.get('files'), dict):
        raise ValueError('This is not an MM look.')
    look = {'mmlook': 1, 'files': {}}
    for name, keys in LOOK.items():
        data = raw['files'].get(name)
        if isinstance(data, dict):
            look['files'][name] = {k: v for k, v in data.items()
                                   if k in keys and type(v) in (str, int, bool) and len(str(v)) < 60}
    colours = raw.get('colours')
    if isinstance(colours, list):
        look['colours'] = [l for l in colours[:48] if isinstance(l, str) and COLOUR_LINE.match(l)]
    return look

def apply_look(name):
    look = read_look(LOOKS + name + '.mmlook')
    running = [a for a in ('night-clock.py', 'tv-stage.py', 'mm-dock.py') if app_running(a)]
    for app in running:
        app_stop(app)
    time.sleep(0.3)
    for filename, chosen in look['files'].items():
        data = mm.read_json(CFG + filename, {})
        if data or filename != 'mm-panel.json':
            mm.write_json(CFG + filename, {**data, **chosen})
    if look.get('colours') and os.path.exists(CFG + 'mm-colours.txt'):
        with open(CFG + 'mm-colours.txt', 'w') as f:
            f.write('\n'.join(look['colours']) + '\n')
    for app in running:
        app_start(app)
    panel = look['files'].get('mm-panel.json')
    if panel and os.path.exists(CFG + 'mm-panel.py'):     # the panel needs its theme rebuilt
        code = ('import importlib.util as u;s=u.spec_from_file_location("p",%r);p=u.module_from_spec(s);'
                's.loader.exec_module(p);p.apply(p.load())' % (CFG + 'mm-panel.py'))
        subprocess.run(['/usr/bin/python3', '-c', code], stdout=subprocess.DEVNULL)

if __name__ == '__main__':
    apply(sys.argv[1] if len(sys.argv) > 1 else 'normal')
