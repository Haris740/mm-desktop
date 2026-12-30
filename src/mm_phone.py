"""The Android phone, over adb (USB or wireless debugging)."""
import os, re, shutil, subprocess

def run(*args, timeout=4):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ''

def find():
    """{'serial', 'name', 'battery'} of a connected phone, or None."""
    if not shutil.which('adb'):
        return None
    for line in run('adb', 'devices', '-l').splitlines()[1:]:
        part = line.split()
        if len(part) >= 2 and part[1] == 'device' and not part[0].startswith('emulator-'):
            model = re.search(r'model:(\S+)', line)
            level = re.search(r'level:\s*(\d+)', run('adb', '-s', part[0], 'shell', 'dumpsys', 'battery'))
            return {'serial': part[0], 'name': model.group(1).replace('_', ' ') if model else 'Phone',
                    'battery': int(level.group(1)) if level else None}
    return None

def mirror(serial):
    if shutil.which('scrcpy'):
        subprocess.Popen(['scrcpy', '-s', serial, '--max-size', '1280'], start_new_session=True)

def send(serial, paths):
    """Copy files to the phone's Download folder; says how it went."""
    good = [p for p in paths if os.path.isfile(p) and
            subprocess.run(['adb', '-s', serial, 'push', p, '/sdcard/Download/'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0]
    message = 'Sent %d of %d to the phone’s Download folder.' % (len(good), len(paths))
    if shutil.which('notify-send'):
        subprocess.Popen(['notify-send', '-a', 'MM Dock', 'Phone', message])
    return message
