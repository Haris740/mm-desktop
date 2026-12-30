"""Backup, check and fix, and tidying up."""
import glob, json, os, shutil, subprocess, tarfile, tempfile, time
import mm_common as mm
import mm_modes
import mm_keys

HOME = mm.HOME
CFG = HOME + '/.config/'
AUTO = CFG + 'autostart/'
LIB = os.path.dirname(os.path.abspath(__file__))
FOLDER = HOME + '/Backups/mm'
SAVE = ['.config/' + n for n in (
    'night-player.py', 'night-player.json', 'night-clock.py', 'night-clock.json', 'tv-stage.py', 'tv-stage.json',
    'mm-panel.py', 'mm-panel.json', 'mm-search.py', 'mm-search.json', 'mm-search-keys.json', 'mm-colours.txt',
    'mm-files-brave', 'mm-dock.py', 'mm-dock.json', 'mm-extras.json', 'mm-reminders.json', 'mm-modes.json',
    'mm-notes.json', 'mm-looks', 'autostart', 'conky', 'fastfetch', 'cinnamon/spices', 'gtk-3.0/bookmarks')] + [
    '.themes/MM-Panel', '.local/share/icons', '.local/share/applications', '.local/share/nemo/actions',
    '.local/share/mm-folders', '.local/share/cinnamon', 'mm-brave', 'Music/lyrics', '.zshrc', '.bashrc', '.face']

def backup(folder, prefix='mm-setup-'):
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, prefix + time.strftime('%Y-%m-%d_%H%M%S') + '.tar.gz')
    with tempfile.TemporaryDirectory() as tmp:
        with open(tmp + '/desktop.dconf', 'w') as f:
            subprocess.run(['dconf', 'dump', '/'], stdout=f, check=True)
        with open(tmp + '/mm-info.json', 'w') as f:
            json.dump({'home': HOME}, f)
        old = os.umask(0o077)                            # the file holds personal settings
        try:
            with tarfile.open(target + '.part', 'w:gz') as tar:
                for name in ('desktop.dconf', 'mm-info.json'):
                    tar.add(tmp + '/' + name, arcname=name)
                for rel in SAVE:
                    if os.path.exists(os.path.join(HOME, rel)):
                        tar.add(os.path.join(HOME, rel), arcname='home/' + rel)
            os.replace(target + '.part', target)
        finally:
            os.umask(old)
    return target

def weekly_backup(keep=4):
    """One a week in ~/Backups/mm; only the automatic ones are ever pruned."""
    made = sorted(glob.glob(FOLDER + '/mm-auto-*.tar.gz'))
    if made and time.time() - os.path.getmtime(made[-1]) < 7 * 86400:
        return None
    try:
        new = backup(FOLDER, 'mm-auto-')
    except (OSError, subprocess.SubprocessError) as e:
        print('Weekly backup:', e)
        return None
    for old in sorted(glob.glob(FOLDER + '/mm-auto-*.tar.gz'))[:-keep]:
        os.remove(old)
    return new

# ---- check and fix ----
def checks():
    """[(problem, fix or None)]; an empty list means all is well."""
    found = []
    for app, entry, name in (('night-clock.py', 'night-clock.desktop', 'Desktop clock'),
                             ('night-player.py', 'night-player.desktop', 'Music card'),
                             ('tv-stage.py', 'tv-stage.desktop', 'TV screen'),
                             ('mm-dock.py', 'mm-dock.desktop', 'MM Dock')):
        if not os.path.exists(AUTO + entry):
            continue
        if not os.path.exists(CFG + app):
            found.append(('%s starts at login but its program is missing.' % name,
                          lambda e=entry: os.remove(AUTO + e)))
        elif not mm_modes.app_running(app) and not (app != 'mm-dock.py' and mm.extras()['mode'] in ('movie', 'game')):
            found.append(('%s is switched on but not running.' % name, lambda a=app: mm_modes.app_start(a)))
    if mm.helper_wanted() and not mm_modes.app_running('mm-helper.py'):
        found.append(('The background helper is not running.', mm.ensure_helper))
    enabled = mm_keys.array(mm_keys.gs('get', 'org.cinnamon', 'enabled-extensions'))
    for uuid in enabled:
        if not any(os.path.isdir(d + uuid) for d in (HOME + '/.local/share/cinnamon/extensions/',
                                                     '/usr/share/cinnamon/extensions/')):
            bundled = LIB + '/extensions/' + uuid
            if os.path.isdir(bundled):
                found.append(('The extension %s is on but missing.' % uuid, lambda b=bundled, u=uuid: shutil.copytree(
                    b, HOME + '/.local/share/cinnamon/extensions/' + u, dirs_exist_ok=True)))
            else:
                found.append(('The extension %s is on but not installed.' % uuid,
                              lambda u=uuid: mm_modes.set_extensions([x for x in mm_modes.extensions() if x != u])))
    if os.path.exists(CFG + 'mm-search.py') and not mm_keys.get('search'):
        found.append(('The centred menu has no shortcut.', lambda: mm_keys.put('search', ['<Alt>space'])))
    e = mm.extras()
    needs = [('playerctl', True, 'playerctl'), ('xclip', e['clipboard'], 'xclip'), ('adb', e['phone'], 'adb'),
             ('scrcpy', e['phone'], 'scrcpy'), ('xset', bool(e['sleepat']), 'x11-xserver-utils'),
             ('conky', os.path.exists(AUTO + 'conky.desktop'), 'conky-all')]
    for tool, wanted, package in needs:
        if wanted and not shutil.which(tool):
            found.append(('%s is not installed. Run: sudo apt install %s' % (tool, package), None))
    if e['weather'] and not e['city'].strip():
        found.append(('Weather has no city. Set it under Features › Weather › Customize.', None))
    return found

# ---- tidy up ----
def size(path):
    total = 0
    for root, _, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total

def empty(path):
    for entry in os.scandir(path):
        if entry.is_dir(follow_symlinks=False):
            shutil.rmtree(entry.path, ignore_errors=True)
        else:
            os.remove(entry.path)

def tidy_items():
    """[(key, title, bytes, what clearing does)]"""
    trash = HOME + '/.local/share/Trash'
    return [('trash', 'Trash', size(trash + '/files'), 'Deletes what is in the trash for good.'),
            ('thumbs', 'Picture previews', size(HOME + '/.cache/thumbnails'), 'They are made again when needed.'),
            ('apt', 'Downloaded installers', size('/var/cache/apt/archives'), 'Needs your password.')]

def clear(key):
    trash = HOME + '/.local/share/Trash'
    if key == 'trash':
        for part in ('files', 'info', 'expunged'):
            if os.path.isdir(trash + '/' + part):
                empty(trash + '/' + part)
    elif key == 'thumbs' and os.path.isdir(HOME + '/.cache/thumbnails'):
        empty(HOME + '/.cache/thumbnails')
    elif key == 'apt':
        return subprocess.run(['pkexec', 'apt-get', 'clean']).returncode == 0
    return True

def old_downloads(days=90):
    folder, limit = HOME + '/Downloads', time.time() - days * 86400
    try:
        old = [e for e in os.scandir(folder) if e.is_file(follow_symlinks=False) and e.stat().st_mtime < limit]
    except OSError:
        return folder, 0, 0
    return folder, len(old), sum(e.stat().st_size for e in old)
