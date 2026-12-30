"""What the task manager needs to know: processes, load, startup entries, apps and folder sizes."""
import glob, os, re, shutil, signal, subprocess, time

HOME = os.path.expanduser('~')
TICK = os.sysconf('SC_CLK_TCK')
PAGE = os.sysconf('SC_PAGE_SIZE')
# ending these can end the whole session
VITAL = re.compile(r'^(cinnamon|cinnamon-sessio.*|cinnamon-launch.*|Xorg|systemd.*|lightdm|dbus-.*|pipewire.*|'
                   r'wireplumber|pulseaudio|gnome-keyring.*|csd-.*|nemo-desktop|muffin|at-spi.*|xdg-.*)$')

def read(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return b''

def name_of(pid, comm):
    """'python3 night-player.py' is better known as night-player."""
    words = [w.decode('utf-8', 'replace') for w in read('/proc/%d/cmdline' % pid).split(b'\0') if w]
    if not words:
        return comm
    first = os.path.basename(words[0].split(' ')[0]) or comm
    if re.match(r'^(python[\d.]*|bash|sh|zsh|node|perl)$', first):
        for word in words[1:]:
            if word == '-c':
                break
            if not word.startswith('-'):
                return os.path.splitext(os.path.basename(word))[0] or first
    return first if first.startswith(comm[:14]) or len(comm) >= 15 else comm

def processes():
    """{pid: facts} for everything except the kernel's own threads."""
    found = {}
    for entry in os.listdir('/proc'):
        if not entry.isdigit():
            continue
        pid = int(entry)
        stat = read('/proc/%d/stat' % pid).decode('utf-8', 'replace')
        close = stat.rfind(')')
        if close < 0:
            continue
        comm, rest = stat[stat.find('(') + 1:close], stat[close + 2:].split()
        try:
            owner = os.stat('/proc/%d' % pid).st_uid
            statm = read('/proc/%d/statm' % pid).split()
            resident, shared = int(statm[1]), int(statm[2])
            ticks, started = int(rest[11]) + int(rest[12]), int(rest[19])
        except (OSError, IndexError, ValueError):
            continue
        if not resident:                       # kernel threads hold no memory
            continue
        disk = sum(int(n) for n in re.findall(rb'^(?:read|write)_bytes: (\d+)', read('/proc/%d/io' % pid), re.M))
        found[pid] = {'name': name_of(pid, comm), 'uid': owner, 'ticks': ticks, 'started': started,
                      'memory': max(0, resident - shared) * PAGE, 'disk': disk}
    return found

def grouped(now, before, seconds, everyone=False):
    """One entry for each app, as Windows shows them."""
    cores, me, out = os.cpu_count() or 1, os.getuid(), {}
    for pid, p in now.items():
        if not everyone and p['uid'] != me:
            continue
        old = before.get(pid)
        if old and old['started'] != p['started']:
            old = None
        g = out.setdefault((p['name'], p['uid']), {'name': p['name'], 'uid': p['uid'], 'mine': p['uid'] == me,
                                                   'cpu': 0.0, 'memory': 0, 'disk': 0.0, 'pids': []})
        g['memory'] += p['memory']
        g['pids'].append((pid, p['started']))
        if old and seconds > 0:
            g['cpu'] += max(0, p['ticks'] - old['ticks']) / TICK / seconds / cores * 100
            g['disk'] += max(0, p['disk'] - old['disk']) / seconds
    return out

def end(pids, force=False):
    """Ask (or make) these processes stop. Returns how many are still the same processes."""
    left = 0
    for pid, started in pids:
        if pid == os.getpid():
            continue
        stat = read('/proc/%d/stat' % pid).decode('utf-8', 'replace')
        fields = stat[stat.rfind(')') + 2:].split()
        if len(fields) < 20 or int(fields[19]) != started or fields[0] == 'Z':
            continue                            # gone, or the number now belongs to something else
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
            left += 1
        except OSError:
            pass
    return left

def load():
    """Running totals; subtract two of these to get rates."""
    cpu = [int(n) for n in read('/proc/stat').split(b'\n')[0].split()[1:9]]
    mem = dict((k.decode(), int(v) * 1024) for k, v in re.findall(rb'^(\w+):\s+(\d+)', read('/proc/meminfo'), re.M))
    got = sent = 0
    for line in read('/proc/net/dev').decode().splitlines()[2:]:
        card, numbers = line.split(':', 1)
        if card.strip() != 'lo' and not re.match(r'^(docker|veth|br-|virbr)', card.strip()):
            fields = numbers.split()
            got, sent = got + int(fields[0]), sent + int(fields[8])
    disk_read = disk_write = 0
    for line in read('/proc/diskstats').decode().splitlines():
        f = line.split()
        if len(f) > 9 and os.path.exists('/sys/block/' + f[2]) and not re.match(r'^(loop|ram|zram|dm-)', f[2]):
            disk_read, disk_write = disk_read + int(f[5]) * 512, disk_write + int(f[9]) * 512
    return {'at': time.monotonic(), 'busy': sum(cpu) - cpu[3] - cpu[4], 'total': sum(cpu),
            'memory': mem.get('MemTotal', 0) - mem.get('MemAvailable', 0), 'memory_total': mem.get('MemTotal', 1),
            'swap': mem.get('SwapTotal', 0) - mem.get('SwapFree', 0), 'got': got, 'sent': sent,
            'read': disk_read, 'write': disk_write}

def temperature():
    for chip in glob.glob('/sys/class/hwmon/hwmon*'):
        if read(chip + '/name').strip() in (b'coretemp', b'k10temp', b'zenpower'):
            try:
                return int(read(chip + '/temp1_input')) / 1000
            except ValueError:
                pass
    return None

def size(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1000 or unit == 'GB':
            return ('%d %s' if unit in ('B', 'KB') or n >= 100 else '%.1f %s') % (n, unit)
        n /= 1024

# ---- startup apps ----
def keys_of(path):
    """The [Desktop Entry] part of a .desktop file."""
    found, inside = {}, False
    for line in read(path).decode('utf-8', 'replace').splitlines():
        line = line.strip()
        if line.startswith('['):
            inside = line == '[Desktop Entry]'
        elif inside and '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            found[key.strip()] = value.strip()
    return found

def desktop_names(value):
    return {w.lower().replace('x-', '') for w in value.split(';') if w}

def startup(user=None, system='/etc/xdg/autostart'):
    """What opens at login: [{file, name, note, on}]."""
    user = user or HOME + '/.config/autostart'
    files = {}
    for folder in (system, user):              # yours replaces the system one
        for path in glob.glob(folder + '/*.desktop'):
            files[os.path.basename(path)] = path
    out = []
    for file, path in files.items():
        k = keys_of(path)
        only, never = desktop_names(k.get('OnlyShowIn', '')), desktop_names(k.get('NotShowIn', ''))
        if k.get('NoDisplay') == 'true' or (only and 'cinnamon' not in only) or 'cinnamon' in never or not k.get('Name'):
            continue
        out.append({'file': file, 'path': path, 'name': k['Name'], 'note': k.get('Comment') or k.get('Exec', ''),
                    'on': k.get('Hidden') != 'true' and k.get('X-GNOME-Autostart-enabled') != 'false'})
    return sorted(out, key=lambda e: e['name'].lower())

def set_startup(entry, on, user=None):
    """Writes your own copy; the system's file is never touched."""
    user = user or HOME + '/.config/autostart'
    os.makedirs(user, exist_ok=True)
    lines = read(entry['path']).decode('utf-8', 'replace').splitlines()
    lines = [l for l in lines if not re.match(r'^\s*(Hidden|X-GNOME-Autostart-enabled)\s*=', l)]
    start = next((i for i, l in enumerate(lines) if l.strip() == '[Desktop Entry]'), None)
    if start is None:
        return
    lines.insert(start + 1, 'X-GNOME-Autostart-enabled=' + ('true' if on else 'false'))
    with open(os.path.join(user, entry['file']), 'w') as f:
        f.write('\n'.join(lines) + '\n')

# ---- installed apps ----
def run(*args, **more):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=120,
                              env={**os.environ, 'LC_ALL': 'C.UTF-8'}, **more)
    except (OSError, subprocess.SubprocessError) as e:
        return subprocess.CompletedProcess(args, 1, '', str(e))

def apps():
    """Apps with a menu entry: [{name, icon, bytes, kind, id}]."""
    system, out = [], []
    for path in glob.glob('/usr/share/applications/*.desktop'):
        k = keys_of(path)
        if k.get('NoDisplay') != 'true' and k.get('Name') and k.get('Type', 'Application') == 'Application':
            system.append((path, k))
    owner = {}
    if system and shutil.which('dpkg'):
        for line in run('dpkg', '-S', *[p for p, _ in system]).stdout.splitlines():
            package, _, path = line.partition(': ')
            owner[path] = package.split(',')[0].strip()
    sizes = {}
    if owner:
        for line in run('dpkg-query', '-W', '-f=${binary:Package}\t${Installed-Size}\n',
                        *sorted(set(owner.values()))).stdout.splitlines():
            package, _, kb = line.partition('\t')
            sizes[package] = sizes[package.split(':')[0]] = int(kb or 0) * 1024
    seen = set()
    for path, k in system:
        package = owner.get(path)
        if package and package not in seen:
            seen.add(package)
            out.append({'name': k['Name'], 'icon': k.get('Icon', ''), 'bytes': sizes.get(package, 0),
                        'kind': 'deb', 'id': package})
    if shutil.which('flatpak'):
        units = {'bytes': 1, 'kB': 1e3, 'MB': 1e6, 'GB': 1e9}
        for line in run('flatpak', 'list', '--app', '--columns=application,name,size').stdout.splitlines():
            part = line.split('\t')
            if len(part) == 3:
                number = re.match(r'([\d.]+)\s*(\w+)', part[2].replace('\xa0', ' '))
                out.append({'name': part[1], 'icon': part[0], 'kind': 'flatpak', 'id': part[0],
                            'bytes': int(float(number[1]) * units.get(number[2], 1)) if number else 0})
    return sorted(out, key=lambda a: a['name'].lower())

KEEP = re.compile(r'^(cinnamon.*|mint-meta.*|mintsystem|linuxmint-.*|ubuntu-minimal|ubuntu-standard|xorg|xserver-.*|'
                  r'lightdm.*|slick-greeter|nemo|muffin.*|network-manager|systemd|sudo|apt|dpkg|bash|python3|'
                  r'linux-image.*|linux-generic.*|grub.*|mm-desktop|mintupdate|mintinstall)$')

def removal(app):
    """(packages that would go, why not). Nothing is changed."""
    if app['kind'] == 'flatpak':
        return [app['id']], ''
    done = run('apt-get', '-s', 'remove', app['id'])
    gone = re.findall(r'^Remv (\S+)', done.stdout, re.M)
    if done.returncode or not gone:
        return [], 'The system would not work out how to remove it.'
    vital = [p for p in gone if KEEP.match(p.split(':')[0])]
    if vital:
        return [], 'Removing it would also remove %s, which your desktop needs.' % ', '.join(vital[:4])
    return gone, ''

def remove(app):
    """(worked, message). A package asks for your password first."""
    if app['kind'] == 'flatpak':
        done = run('flatpak', 'uninstall', '-y', '--noninteractive', app['id'])
    else:
        done = run('pkexec', 'apt-get', 'remove', '-y', app['id'])
    return done.returncode == 0, (done.stderr or done.stdout).strip()[-600:]

# ---- storage ----
def folder_size(path, device, cancel=lambda: False):
    total = 0
    stack = [path]
    while stack and not cancel():
        try:
            with os.scandir(stack.pop()) as entries:
                for e in entries:
                    try:
                        info = e.stat(follow_symlinks=False)
                        if info.st_dev != device:
                            continue
                        total += info.st_blocks * 512
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                    except OSError:
                        pass
        except OSError:
            pass
    return total

def contents(path, cancel=lambda: False):
    """[(bytes, name, full path, is folder)], largest first."""
    out, device = [], os.stat(path).st_dev
    with os.scandir(path) as entries:
        for e in entries:
            if cancel():
                break
            try:
                info = e.stat(follow_symlinks=False)
                folder = e.is_dir(follow_symlinks=False)
                total = info.st_blocks * 512
                if folder and info.st_dev == device:
                    total += folder_size(e.path, device, cancel)
                out.append((total, e.name, e.path, folder))
            except OSError:
                pass
    return sorted(out, reverse=True)

# ---- screen time ----
USAGE = HOME + '/.cache/mm-usage.json'
