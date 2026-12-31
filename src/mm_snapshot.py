"""Safety snapshots: your Cinnamon settings and MM choices, saved so a change can be undone."""
import os, subprocess, tarfile, tempfile, time

HOME = os.path.expanduser('~')
FOLDER = HOME + '/.local/share/mm-snapshots'
CONFIG = HOME + '/.config'
KEEP = 15

def ours():
    return sorted(n for n in (os.listdir(CONFIG) if os.path.isdir(CONFIG) else [])
                  if n.startswith('mm-') and n.endswith(('.json', '.txt', '.by-time')))

def take(label='Snapshot'):
    os.makedirs(FOLDER, mode=0o700, exist_ok=True)
    label = ''.join(c for c in label if c.isalnum() or c in ' -')[:40].strip() or 'Snapshot'
    stamp = time.strftime('%Y-%m-%d %H.%M.%S')
    path, n = '%s/%s  %s.tar.gz' % (FOLDER, stamp, label), 2
    while os.path.exists(path):
        path, n = '%s/%s  %s %d.tar.gz' % (FOLDER, stamp, label, n), n + 1
    dump = subprocess.run(['dconf', 'dump', '/org/cinnamon/'], capture_output=True, check=True).stdout
    with tarfile.open(path, 'w:gz') as tar, tempfile.TemporaryDirectory() as tmp:
        with open(tmp + '/cinnamon.dconf', 'wb') as f:
            f.write(dump)
        tar.add(tmp + '/cinnamon.dconf', 'cinnamon.dconf')
        for name in ours():
            tar.add(CONFIG + '/' + name, 'config/' + name)
    for old in listing()[KEEP:]:
        os.remove(old[1])
    return path

def listing():
    """[(words, path)], newest first."""
    if not os.path.isdir(FOLDER):
        return []
    names = sorted((n for n in os.listdir(FOLDER) if n.endswith('.tar.gz')),
                   key=lambda n: os.path.getmtime(FOLDER + '/' + n), reverse=True)
    return [(n[:-7], FOLDER + '/' + n) for n in names]

def restore(path):
    with tarfile.open(path) as tar:
        members = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
    dump = members.get('cinnamon.dconf', b'')
    if dump.strip():                      # never clear the settings without something to put back
        subprocess.run(['dconf', 'reset', '-f', '/org/cinnamon/'], check=True)
        subprocess.run(['dconf', 'load', '/org/cinnamon/'], input=dump, check=True)
    saved = {n[7:]: data for n, data in members.items() if n.startswith('config/') and '/' not in n[7:]
             and n[7:].startswith('mm-')}
    for name in ('mm-theme.json', 'mm-colours.txt.by-time'):      # did not exist back then
        if name not in saved and os.path.exists(CONFIG + '/' + name):
            os.remove(CONFIG + '/' + name)
    os.makedirs(CONFIG, exist_ok=True)
    for name, data in saved.items():
        with open(CONFIG + '/' + name, 'wb') as f:
            f.write(data)
