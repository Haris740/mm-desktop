"""Installed icon, cursor and window themes, fonts, and Cinnamon's hot corners."""
import ast, os, subprocess

HOME = os.path.expanduser('~')
INTERFACE = 'org.cinnamon.desktop.interface'
# key: (title, schema, setting)
KINDS = {'icons': ('Icons', INTERFACE, 'icon-theme'), 'cursor': ('Mouse pointer', INTERFACE, 'cursor-theme'),
         'gtk': ('Apps', INTERFACE, 'gtk-theme'), 'desktop': ('Panel and menus', 'org.cinnamon.theme', 'name'),
         'border': ('Title bars and their corners', 'org.cinnamon.desktop.wm.preferences', 'theme'),
         'font': ('Font', INTERFACE, 'font-name')}

def get(schema, key):
    try:
        done = subprocess.run(['gsettings', 'get', schema, key], capture_output=True, text=True)
    except OSError:
        return ''
    text = done.stdout.strip().replace('@as ', '')
    try:
        return ast.literal_eval(text) if done.returncode == 0 else ''
    except (ValueError, SyntaxError):
        return text

def put(schema, key, value):
    return subprocess.run(['gsettings', 'set', schema, key, str(value)]).returncode == 0

def folders(kind):
    base = 'icons' if kind in ('icons', 'cursor') else 'themes'
    return [HOME + '/.local/share/' + base, HOME + '/.' + base, '/usr/share/' + base]

def has(path, kind):
    if kind == 'cursor':
        return os.path.isdir(path + '/cursors')
    if kind == 'icons':
        try:
            with open(path + '/index.theme', errors='ignore') as f:
                return 'Directories=' in f.read()
        except OSError:
            return False
    inside = {'gtk': ('gtk-3.0',), 'desktop': ('cinnamon',), 'border': ('metacity-1',)}[kind]
    return any(os.path.isdir(path + '/' + d) for d in inside)

def choices(kind):
    found = set()
    for folder in folders(kind):
        if os.path.isdir(folder):
            found |= {n for n in os.listdir(folder) if has(folder + '/' + n, kind)}
    return sorted(found - {'default', 'hicolor', 'Default'}, key=str.lower)

def apply(kind, value):
    _, schema, key = KINDS[kind]
    return put(schema, key, value)

# ---- hot corners ----
CORNERS = ('Top left', 'Top right', 'Bottom left', 'Bottom right')
LIB = os.path.dirname(os.path.abspath(__file__))

def actions():
    """[(value Cinnamon stores, words)]"""
    ours = [('mm_quick.py', 'Quick settings'), ('mm_tasks.py', 'Task manager'), ('mm_emoji.py', 'Emoji picker'),
            ('mm_snap.py --pick', 'Snap layouts'), ('mm_shot.py', 'Screenshot'),
            ('mm_handy.py colour', 'Pick a colour')]
    return ([('', 'Nothing'), ('scale', 'All windows'), ('expo', 'All workspaces'), ('desktop', 'Show desktop')]
            + [('/usr/bin/python3 %s/%s' % (LIB, c), words) for c, words in ours])

def corners():
    found = get('org.cinnamon', 'hotcorner-layout')
    found = list(found) if isinstance(found, list) else []
    out = []
    for n in range(4):
        part = (found[n] if n < len(found) else 'expo:false:0').rsplit(':', 2)
        out.append(part[0] if len(part) == 3 and part[1] == 'true' else '')
    return out

def set_corner(n, value):
    found = get('org.cinnamon', 'hotcorner-layout')
    now = list(found) if isinstance(found, list) else []
    now += ['expo:false:0'] * (4 - len(now))
    now[n] = '%s:true:50' % value if value else 'expo:false:0'
    return put('org.cinnamon', 'hotcorner-layout', now)
