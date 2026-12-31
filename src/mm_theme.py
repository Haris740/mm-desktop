"""The look everything shares (curve, glass, glow, colours), and ready-made themes."""
import json, os, shutil, subprocess
import mm_common as mm

HOME = os.path.expanduser('~')
FILE = HOME + '/.config/mm-theme.json'
TABLE = HOME + '/.config/mm-colours.txt'
KEPT = TABLE + '.by-time'
PLAIN = {'curve': 100, 'glass': 100, 'glow': 0, 'main': '', 'accent': ''}
# name: (main, accent, curve, glass, glow, dock style, wallpaper colours)
PRESETS = {'Aurora': ('7fd8d0', 'a99bff', 100, 100, 0, 'glass', ('#0b1030', '#1d6f74', '#7b5cd6')),
           'Sunset': ('ffad66', 'ff6fa8', 100, 100, 0, 'glass', ('#2a0f33', '#a93a63', '#f39a53')),
           'Ocean': ('59c8ff', '7fe8c0', 100, 100, 0, 'glass', ('#06142b', '#0d4f7c', '#2fb3a4')),
           'Neon': ('ff5fd2', '5ff2ff', 100, 100, 0, 'clear', ('#0a0614', '#3a0ca3', '#f72585')),
           'Graphite': ('b8c2d6', 'e6e9f2', 60, 60, 0, 'solid', ('#0d0f14', '#232834', '#4a5266'))}

def load():
    return {**PLAIN, **mm.read_json(FILE, {})}

def save(**changes):
    mm.write_json(FILE, {**load(), **changes})

def set_colours(main, accent):
    """One fixed pair for everything, or '' to follow the time of day again."""
    if main:
        if os.path.exists(TABLE) and not os.path.exists(KEPT):
            shutil.copy(TABLE, KEPT)
        os.makedirs(os.path.dirname(TABLE), exist_ok=True)
        with open(TABLE, 'w') as f:
            f.write('00:00 %s %s\n' % (main, accent))
    elif os.path.exists(KEPT):
        os.replace(KEPT, TABLE)
    elif load()['main'] and os.path.exists(TABLE):
        os.remove(TABLE)                        # it only held the fixed pair
    save(main=main, accent=accent)

def wallpaper(name, width=1920, height=1080):
    """Paint the theme's wallpaper and use it. Returns the file."""
    import cairo
    base, one, two = (tuple(v / 255 for v in bytes.fromhex(c[1:])) for c in PRESETS[name][6])
    picture = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(picture)
    cr.set_source_rgb(*base)
    cr.paint()
    for x, y, reach, colour in ((0.12, 0.1, 0.75, one), (0.95, 0.85, 0.8, two), (0.75, 0.0, 0.4, two)):
        glow = cairo.RadialGradient(x * width, y * height, 0, x * width, y * height, reach * width)
        glow.add_color_stop_rgba(0, *colour, 0.9)
        glow.add_color_stop_rgba(1, *colour, 0)
        cr.set_source(glow)
        cr.paint()
    folder = HOME + '/.local/share/mm-desktop/wallpapers'
    os.makedirs(folder, exist_ok=True)
    path = '%s/%s.png' % (folder, name)
    picture.write_to_png(path)
    subprocess.run(['gsettings', 'set', 'org.cinnamon.desktop.background', 'picture-uri', 'file://' + path])
    return path

def apply(name, with_wallpaper=True):
    main, accent, curve, glass, glow, dock, _ = PRESETS[name]
    set_colours(main, accent)
    save(curve=curve, glass=glass, glow=glow)
    options = HOME + '/.config/mm-dock.json'
    if os.path.exists(options):
        mm.write_json(options, {**mm.read_json(options, {}), 'style': dock})
    if with_wallpaper:
        wallpaper(name)

def refresh_running():
    """Dock and panel read the theme when they start."""
    for app in ('mm-dock.py', 'mm-panel.py'):
        path = HOME + '/.config/' + app
        if not os.path.exists(path):
            continue
        if app == 'mm-dock.py':
            if subprocess.run(['pkill', '-f', r'python3 .*mm-dock\.py$']).returncode:
                continue
        subprocess.Popen(['/usr/bin/python3', path], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
