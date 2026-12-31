"""Popular apps, installed from your system's own software sources."""
import subprocess

# package, name, what it is for
CATALOG = [('vlc', 'VLC', 'Plays any video'), ('obs-studio', 'OBS Studio', 'Record and stream'),
           ('gimp', 'GIMP', 'Photo editing'), ('inkscape', 'Inkscape', 'Drawing and logos'),
           ('krita', 'Krita', 'Painting'), ('kdenlive', 'Kdenlive', 'Video editing'),
           ('audacity', 'Audacity', 'Audio editing'), ('handbrake', 'HandBrake', 'Convert video'),
           ('blender', 'Blender', '3D'), ('libreoffice', 'LibreOffice', 'Documents and sheets'),
           ('telegram-desktop', 'Telegram', 'Chat'), ('qbittorrent', 'qBittorrent', 'Torrent downloads'),
           ('gparted', 'GParted', 'Disk partitions'), ('timeshift', 'Timeshift', 'System restore points'),
           ('git', 'Git', 'Version control'), ('scrcpy', 'scrcpy', 'See your phone on the PC'),
           ('flameshot', 'Flameshot', 'Screenshots'), ('bleachbit', 'BleachBit', 'Clean up files')]

def installed():
    done = subprocess.run(['dpkg-query', '-W', '-f', '${Package} ${db:Status-Status}\n', *[c[0] for c in CATALOG]],
                          capture_output=True, text=True)
    return {line.split()[0] for line in done.stdout.splitlines() if line.endswith(' installed')}

def available():
    """Packages your software sources can actually provide."""
    done = subprocess.run(['apt-cache', 'policy', *[c[0] for c in CATALOG]], capture_output=True, text=True,
                          env={'LC_ALL': 'C', 'PATH': '/usr/bin:/bin'})
    found, name = set(), ''
    for line in done.stdout.splitlines():
        if not line.startswith(' '):
            name = line.rstrip(':')
        elif line.strip().startswith('Candidate:') and '(none)' not in line:
            found.add(name)
    return found

def install(packages):
    """Asks for your password. Only names from the list above are accepted."""
    wanted = [p for p, _, _ in CATALOG if p in packages]
    if not wanted:
        return False, 'Tick at least one app.'
    done = subprocess.run(['pkexec', 'env', 'DEBIAN_FRONTEND=noninteractive', 'apt-get', 'install', '-y', *wanted],
                          capture_output=True, text=True)
    if done.returncode == 0:
        return True, 'Installed: ' + ', '.join(wanted)
    return False, (done.stderr.strip().splitlines() or ['Nothing was installed.'])[-1]
