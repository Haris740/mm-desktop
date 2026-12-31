"""Shared by MM Desktop: small settings files, weather and reminders."""
import datetime, json, os, re, subprocess, time

HOME = os.path.expanduser('~')
EXTRAS = HOME + '/.config/mm-extras.json'
REMINDERS = HOME + '/.config/mm-reminders.json'
WEATHER = HOME + '/.cache/mm-weather.json'
DEFAULTS = {'weather': False, 'city': '', 'unit': 'celsius', 'reminders': False, 'frame': False,
            'folder': HOME + '/Pictures', 'idle': 5, 'seconds': 20, 'frameclock': True,
            'phone': False, 'mode': 'normal',
            'clipboard': False, 'breaks': False, 'breakmins': 45, 'nowplaying': False, 'today': False,
            'todayat': '07:00', 'autonight': False, 'nightat': '22:00', 'morningat': '07:00', 'automovie': False,
            'clipkey': False, 'autogame': False, 'gamefrom': '', 'remote': False, 'usage': False, 'taskkey': False, 'quickkey': False, 'emojikey': False, 'snapkey': False, 'ocrlang': 'eng', 'weekly': False, 'welcome': False, 'sleepat': 0, 'focus': {}}

def read_json(path, fallback):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, type(fallback)) else fallback
    except (OSError, ValueError):
        return fallback

def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.part', 'w') as f:
        json.dump(data, f, indent=2)
    os.replace(path + '.part', path)          # readers never see half a file

def extras():
    return {**DEFAULTS, **read_json(EXTRAS, {})}

def set_extras(**changes):
    write_json(EXTRAS, {**read_json(EXTRAS, {}), **changes})

# ---- weather ----
SKY = {0: 'Clear', 1: 'Mostly clear', 2: 'Partly cloudy', 3: 'Cloudy', 45: 'Fog', 48: 'Fog',
       51: 'Drizzle', 53: 'Drizzle', 55: 'Drizzle', 61: 'Light rain', 63: 'Rain', 65: 'Heavy rain',
       66: 'Freezing rain', 67: 'Freezing rain', 71: 'Light snow', 73: 'Snow', 75: 'Heavy snow',
       77: 'Snow', 80: 'Showers', 81: 'Showers', 82: 'Heavy showers', 85: 'Snow showers',
       86: 'Snow showers', 95: 'Thunderstorm', 96: 'Thunderstorm', 99: 'Thunderstorm'}

def weather_line():
    """'27° Partly cloudy', or '' when off or out of date."""
    if not extras()['weather']:
        return ''
    w = read_json(WEATHER, {})
    try:
        if time.time() - w['at'] > 3 * 3600:
            return ''
        return ('%d° %s' % (round(w['temp']), SKY.get(w['code'], ''))).strip()
    except (KeyError, TypeError, ValueError):
        return ''

# ---- reminders ----
UNIT = {'s': 1, 'sec': 1, 'secs': 1, 'second': 1, 'seconds': 1, 'm': 60, 'min': 60, 'mins': 60,
        'minute': 60, 'minutes': 60, 'h': 3600, 'hr': 3600, 'hrs': 3600, 'hour': 3600, 'hours': 3600}
LEAD = re.compile(r'^(?:remind(?:er| me)?(?: to)?|timer(?: for)?|alarm(?: for)?)\b\s*', re.I)
IN = re.compile(r'\bin\s+(\d+(?:\.\d+)?)\s*([a-z]+)\b', re.I)
BARE = re.compile(r'^(\d+(?:\.\d+)?)\s*([a-z]*)\b', re.I)
AT = re.compile(r'\b(?:(tomorrow)\s+)?(?:at\s+)(\d{1,2})(?::(\d\d))?\s*(am|pm)?(?![\w:])(?:\s+(tomorrow))?', re.I)

def parse_reminder(text, now=None):
    """(message, unix time) from 'tea in 10 min', 'timer 5', 'remind me to call at 6pm'; else None."""
    now = now or time.time()
    text = text.strip()
    lead = LEAD.match(text)
    rest = text[lead.end():] if lead else text
    timer = bool(lead) and lead.group(0).lower().startswith(('timer', 'alarm'))
    when = span = None
    m = IN.search(rest)
    if m and m.group(2).lower() in UNIT:
        when, span = now + float(m.group(1)) * UNIT[m.group(2).lower()], m.span()
    if when is None:
        m = AT.search(rest)
        if m and (m.group(3) or m.group(4)):          # "at 5" alone is too vague
            hour, minute, half = int(m.group(2)), int(m.group(3) or 0), (m.group(4) or '').lower()
            if minute < 60 and (1 <= hour <= 12 if half else hour < 24):
                if half:
                    hour = hour % 12 + (12 if half == 'pm' else 0)
                base = datetime.datetime.fromtimestamp(now)
                due = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if m.group(1) or m.group(5) or due <= base:
                    due += datetime.timedelta(days=1)
                when, span = due.timestamp(), m.span()
    if when is None and timer:
        m = BARE.match(rest)
        if m and (m.group(2).lower() or 'min') in UNIT:
            when, span = now + float(m.group(1)) * UNIT[m.group(2).lower() or 'min'], m.span()
    if when is None or not now < when < now + 366 * 86400:
        return None
    message = (rest[:span[0]] + rest[span[1]:]).strip(' ,.-')
    message = re.sub(r'^to\s+', '', message)
    return message or ('Timer' if timer else 'Reminder'), int(round(when))

def reminders():
    return [r for r in read_json(REMINDERS, []) if isinstance(r, dict) and 'at' in r and 'text' in r]

def add_reminder(message, at):
    write_json(REMINDERS, sorted(reminders() + [{'text': message, 'at': at}], key=lambda r: r['at']))

def remove_reminder(item):
    write_json(REMINDERS, [r for r in reminders() if r != item])

def when_words(at):
    day = '' if time.strftime('%j', time.localtime(at)) == time.strftime('%j') else time.strftime('%a ', time.localtime(at))
    return day + time.strftime('%I:%M %p', time.localtime(at)).lstrip('0')

# ---- notes and clipboard ----
NOTES = HOME + '/.config/mm-notes.json'
CLIPS = HOME + '/.cache/mm-clipboard.json'

def notes():
    return [n for n in read_json(NOTES, []) if isinstance(n, dict) and 'id' in n and 'text' in n]

def add_note(text):
    have = notes()
    number = max((n['id'] for n in have), default=0) + 1
    write_json(NOTES, have + [{'id': number, 'text': text[:2000]}])

def clips():
    return [c for c in read_json(CLIPS, []) if isinstance(c, str)]

def add_clip(text):
    if not text or not text.strip() or len(text) > 4000:
        return
    os.makedirs(os.path.dirname(CLIPS), exist_ok=True)
    fd = os.open(CLIPS + '.part', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)     # private
    with os.fdopen(fd, 'w') as f:
        json.dump(([text] + [c for c in clips() if c != text])[:40], f)
    os.replace(CLIPS + '.part', CLIPS)

# ---- the background helper ----
def helper_wanted():
    e = extras()
    return bool(any(e[k] for k in ('weather', 'reminders', 'frame', 'clipboard', 'breaks', 'nowplaying', 'today',
                                   'autonight', 'automovie', 'autogame', 'gamefrom', 'remote', 'usage', 'weekly', 'sleepat', 'focus')) or notes() or reminders())

def ensure_helper():
    """Start it now and at login. A second copy quits by itself."""
    lib = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(HOME + '/.config/autostart', exist_ok=True)
    with open(HOME + '/.config/autostart/mm-helper.desktop', 'w') as f:
        f.write('[Desktop Entry]\nType=Application\nName=MM Helper\nExec=/usr/bin/python3 %s/mm-helper.py\n' % lib)
    subprocess.Popen(['/usr/bin/python3', lib + '/mm-helper.py'], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# ---- things you can type in Alt+Space ----
def start_focus(work=25, rest=5):
    set_extras(focus={'phase': 'work', 'end': time.time() + work * 60, 'work': work, 'rest': rest, 'round': 1})
    ensure_helper()

def start_sleep(minutes):
    set_extras(sleepat=time.time() + minutes * 60)
    ensure_helper()

def copy_text(text):
    subprocess.run(['xclip', '-selection', 'clipboard'], input=text.encode(), check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def commands(text):
    """[(title, note, icon, action)] for notes, clipboard, focus, sleep timer and screenshots."""
    t, out = text.strip(), []
    low = t.lower()
    lib = os.path.dirname(os.path.abspath(__file__))
    m = re.match(r'^note\s+(.+)$', t, re.I)
    if m:
        out.append(('Note: ' + m.group(1), 'Stick it on the desktop', 'accessories-text-editor',
                    lambda n=m.group(1): (add_note(n), ensure_helper())))
    m = re.match(r'^clip(?:board)?(?:\s+(.*))?$', low)
    if m:
        if not extras()['clipboard']:
            out.append(('Clipboard history is off', 'Switch it on in MM Settings › Daily', 'edit-paste',
                        lambda: subprocess.Popen(['mm-settings', 'daily'], start_new_session=True)))
        for c in [c for c in clips() if (m.group(1) or '') in c.lower()][:8]:
            out.append((' '.join(c.split())[:70], 'Enter copies it again', 'edit-paste', lambda c=c: copy_text(c)))
    m = re.match(r'^focus(?:\s+(\d{1,3}))?$', low)
    if m:
        mins = max(1, int(m.group(1) or 25))
        out.append(('Focus for %d minutes' % mins, 'Then a 5 minute break', 'alarm',
                    lambda n=mins: start_focus(n)))
    if low in ('stop focus', 'focus stop') and extras()['focus']:
        out.append(('Stop focus timer', 'MM Desktop', 'process-stop', lambda: set_extras(focus={})))
    m = re.match(r'^sleep\s+(?:in\s+)?(\d{1,3})(?:\s*m(?:in(?:ute)?s?)?)?$', low)
    if m and int(m.group(1)) > 0:
        out.append(('Sleep timer: %s minutes' % m.group(1), 'Pause the music, then screens off',
                    'weather-clear-night', lambda n=int(m.group(1)): start_sleep(n)))
    if low in ('cancel sleep', 'sleep cancel') and extras()['sleepat']:
        out.append(('Cancel the sleep timer', 'MM Desktop', 'process-stop', lambda: set_extras(sleepat=0)))
    if low in ('text', 'copy text', 'ocr'):
        out.append(('Copy text from the screen', 'Drag over the words', 'edit-copy', lambda: subprocess.Popen(
            ['/usr/bin/python3', lib + '/mm_shot.py', '--text'], start_new_session=True)))
    for words, title, note, icon, script, args in (
            (('task manager', 'tasks', 'taskmgr'), 'Task manager', 'Processes and performance', 'utilities-system-monitor', 'mm_tasks.py', []),
            (('uninstall', 'apps'), 'Apps', 'Sizes and uninstall', 'system-software-install', 'mm_tasks.py', ['apps']),
            (('startup',), 'Startup apps', 'What opens at login', 'system-run', 'mm_tasks.py', ['startup']),
            (('storage', 'disk'), 'Storage', 'What fills the disk', 'drive-harddisk', 'mm_tasks.py', ['storage']),
            (('screen time',), 'Screen time', 'Time in each app', 'alarm', 'mm_tasks.py', ['screentime']),
            (('quick', 'quick settings'), 'Quick settings', 'Volume and switches', 'preferences-system', 'mm_quick.py', []),
            (('emoji', 'symbol', 'symbols'), 'Emoji and symbols', 'Search and copy', 'face-smile', 'mm_emoji.py', []),
            (('record', 'screen record'), 'Record the screen', 'Video with sound', 'media-record', 'mm_record.py', [])):
        if low in words:
            out.append((title, note, icon, lambda s=script, a=args: subprocess.Popen(
                ['/usr/bin/python3', lib + '/' + s, *a], start_new_session=True)))
    if low in ('shot', 'screenshot'):
        out.append(('Screenshot and mark up', 'MM Desktop', 'applets-screenshooter', lambda: subprocess.Popen(
            ['/usr/bin/python3', lib + '/mm_shot.py'], start_new_session=True)))
    return out
