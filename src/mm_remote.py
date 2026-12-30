"""Phone remote: a small web page for the phone, on the home network only.
Off until switched on. Every command needs the key from the address shown in MM Settings.
   mm_remote.py --share FILE…   offers copies of these files to the phone"""
import hmac, ipaddress, json, os, re, secrets, shutil, socket, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_common as mm
import mm_keys
import mm_modes

PORT = 8765
KEYFILE = mm.HOME + '/.config/mm-remote.key'
SEEN = mm.HOME + '/.cache/mm-remote-seen'     # touched when a phone with the right key calls
LOCK = threading.Lock()                       # one command at a time

def key(new=False):
    """The secret in the phone's address. Only this account can read it."""
    if not new:
        try:
            with open(KEYFILE) as f:
                have = f.read().strip()
            if len(have) >= 16:
                return have
        except OSError:
            pass
    made = secrets.token_urlsafe(16)
    os.makedirs(os.path.dirname(KEYFILE), exist_ok=True)
    fd = os.open(KEYFILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(made)
    return made

def address():
    """This computer on the home network (nothing is sent to find it out)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('10.255.255.255', 1))
            return s.getsockname()[0]
        except OSError:
            return None

def link():
    ip = address()
    return 'http://%s:%d/#%s' % (ip, PORT, key()) if ip else None

INBOX = mm.HOME + '/Downloads/From phone'
OUTBOX = mm.HOME + '/MM Drop'                 # only what you put here can be fetched
BIGGEST = 2 * 1000 ** 3
TICKETS = {}                                   # one-off download addresses: token -> (file, until)

def safe_name(name):
    """A plain file name, whatever the phone sent."""
    name = os.path.basename(str(name).replace('\\', '/'))
    name = ''.join(c for c in name if c.isprintable()).strip().lstrip('.')
    stem, dot, end = name.rpartition('.')
    if dot and len(end) <= 12:
        name = stem.encode()[:180].decode('utf-8', 'ignore') + '.' + end
    else:
        name = name.encode()[:190].decode('utf-8', 'ignore')
    return name or 'file'

def free_name(folder, name):
    """Never write over something that is there."""
    stem, end = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.lexists(path):
        n += 1
        path = os.path.join(folder, '%s (%d)%s' % (stem, n, end))
    return path

def shared():
    """[(name, bytes)] waiting for the phone; links and folders are not offered."""
    try:
        with os.scandir(OUTBOX) as entries:
            return sorted((e.name, e.stat().st_size) for e in entries
                          if e.is_file(follow_symlinks=False) and not e.name.startswith('.'))[:100]
    except OSError:
        return []

def share(paths):
    """Put copies where the phone can fetch them. Returns how many."""
    os.makedirs(OUTBOX, exist_ok=True)
    count = 0
    for path in paths:
        if os.path.isfile(path):
            shutil.copyfile(path, free_name(OUTBOX, safe_name(path)))
            count += 1
    return count

def tell(title, words):
    if shutil.which('notify-send'):
        later(['notify-send', '-i', 'phone', title, words])

def seen():
    """When a phone last reached the remote (0 if never)."""
    try:
        return os.path.getmtime(SEEN)
    except OSError:
        return 0

def running():
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', PORT)) == 0

def output(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=4).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''

def volume():
    found = re.search(r'(\d+)%', output('pactl', 'get-sink-volume', '@DEFAULT_SINK@'))
    return int(found.group(1)) if found else None

def louder(step):
    now = volume()
    if now is not None:
        output('pactl', 'set-sink-volume', '@DEFAULT_SINK@', '%d%%' % max(0, min(100, now + step)))

def later(args):
    subprocess.Popen(args, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ACTIONS = {                                    # nothing outside this list can be asked for
    'playpause': lambda: output('playerctl', 'play-pause'),
    'next': lambda: output('playerctl', 'next'),
    'previous': lambda: output('playerctl', 'previous'),
    'louder': lambda: louder(5),
    'quieter': lambda: louder(-5),
    'mute': lambda: output('pactl', 'set-sink-mute', '@DEFAULT_SINK@', 'toggle'),
    'tv': lambda: mm_keys.toggle('tv'),
    'clock': lambda: mm_keys.toggle('clock'),
    'sleep30': lambda: mm.start_sleep(30),
    'nosleep': lambda: mm.set_extras(sleepat=0),
    'screenoff': lambda: later(['xset', 'dpms', 'force', 'off']),
    'lock': lambda: later(['cinnamon-screensaver-command', '--lock']),
    **{'mode-' + m: (lambda m=m: mm_modes.apply(m)) for m in mm_modes.NAMES},
}

def state():
    song = output('playerctl', 'metadata', '--format', '{{title}}\n{{artist}}')
    title, _, artist = song.partition('\n')
    return {'title': title[:120], 'artist': artist[:120], 'playing': output('playerctl', 'status') == 'Playing',
            'volume': volume(), 'mode': mm.extras()['mode'],
            'files': [{'name': n, 'size': s} for n, s in shared()]}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>MM Remote</title><style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{background:#10142a}
body{margin:0 auto;padding:16px;color:#f3f4ff;font:16px system-ui,sans-serif;max-width:460px;min-height:100vh}
body::before{content:"";position:fixed;inset:0;z-index:-1;background:radial-gradient(circle at 0 0,#2fd3c466,transparent 45%),
radial-gradient(circle at 100% 10%,#8b7cff77,transparent 50%),radial-gradient(circle at 80% 100%,#ff7ab655,transparent 50%),#10142a}
header{background:linear-gradient(115deg,#7fd8d099,#8b7cff99,#ff7ab688);border:1px solid #ffffff3d;border-radius:26px;padding:20px;
box-shadow:0 10px 28px #8b7cff33}
h2{font-size:12px;color:#c3c8e8;margin:22px 4px 8px;text-transform:uppercase;letter-spacing:1.5px}
#title{font-size:21px;font-weight:bold}#artist,#note{color:#f1efff}
.row{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
button{background:#ffffff17;color:#f3f4ff;border:1px solid #ffffff26;border-radius:18px;padding:18px 6px;font:inherit}
button:active,button.on{background:linear-gradient(115deg,#7fd8d0,#a99bff);border-color:transparent;color:#12132b;font-weight:bold}
button:active{transform:scale(.96)}
#play{background:linear-gradient(115deg,#7fd8d0,#a99bff);border-color:transparent;color:#12132b;font-weight:bold}
textarea,.pick{width:100%;background:#00000047;color:#f3f4ff;border:1px solid #ffffff26;border-radius:16px;padding:12px;font:inherit}
.wide{width:100%;margin-top:8px;padding:13px}
#files a{display:block;color:#b9f2ec;padding:11px 0;border-bottom:1px solid #ffffff1f;word-break:break-all}
#sent{color:#c3c8e8}</style></head><body>
<header><div id="title">MM Remote</div><div id="artist"></div><div id="note"></div></header>
<h2>Music</h2><div class="row"><button data-do="previous">Previous</button><button data-do="playpause" id="play">Play</button>
<button data-do="next">Next</button><button data-do="quieter">Quieter</button><button data-do="mute">Mute</button>
<button data-do="louder">Louder</button></div>
<h2>Screens</h2><div class="row"><button data-do="tv">TV screen</button><button data-do="clock">Clock</button>
<button data-do="screenoff">Screens off</button><button data-do="lock">Lock</button>
<button data-do="sleep30">Sleep in 30</button><button data-do="nosleep">No sleep timer</button></div>
<h2>Modes</h2><div class="row"><button data-do="mode-work">Work</button><button data-do="mode-movie">Movie</button>
<button data-do="mode-game">Game</button><button data-do="mode-night">Night</button>
<button data-do="mode-normal">Normal</button></div>
<h2>Send to the PC</h2><input class="pick" type="file" id="pick" multiple><div id="sent"></div>
<textarea id="words" rows="3" placeholder="Text or a link for the PC's clipboard"></textarea>
<button class="wide" id="sendwords">Copy to the PC</button>
<h2>From the PC</h2><div id="files">Nothing yet. Put files in the MM Drop folder.</div>
<script>
const key = location.hash.slice(1), $ = id => document.getElementById(id);
async function send(what) {
  try {
    const r = await fetch('/do', {method: 'POST', headers: {'X-Key': key}, body: JSON.stringify({do: what})});
    if (!r.ok) { $('note').textContent = r.status == 403 ? 'Wrong key. Scan the code in MM Settings again.' : 'The PC said no.'; return; }
    const s = await r.json();
    $('title').textContent = s.title || 'Nothing playing';
    $('artist').textContent = s.artist;
    $('note').textContent = s.volume === null ? '' : 'Volume ' + s.volume + '%';
    $('play').textContent = s.playing ? 'Pause' : 'Play';
    listed(s.files || []);
    document.querySelectorAll('[data-do^=mode-]').forEach(b => b.classList.toggle('on', b.dataset.do == 'mode-' + s.mode));
  } catch (e) { $('note').textContent = 'Cannot reach the PC.'; }
}
document.querySelectorAll('[data-do]').forEach(b => b.onclick = () => send(b.dataset.do));
let shown = '';
function listed(files) {
  const now = JSON.stringify(files);
  if (now == shown) return;
  shown = now;
  $('files').textContent = files.length ? '' : 'Nothing yet. Put files in the MM Drop folder.';
  for (const f of files) {
    const a = document.createElement('a');
    a.href = '#' + key; a.textContent = f.name + '  (' + (f.size / 1e6).toFixed(1) + ' MB)';
    a.onclick = async e => {
      e.preventDefault();
      const r = await fetch('/ticket', {method: 'POST', headers: {'X-Key': key}, body: JSON.stringify({name: f.name})});
      if (r.ok) location.href = (await r.json()).get;
    };
    $('files').appendChild(a);
  }
}
function upload(file) {
  return new Promise(done => {
    const x = new XMLHttpRequest();
    x.open('POST', '/up');
    x.setRequestHeader('X-Key', key);
    x.setRequestHeader('X-Name', encodeURIComponent(file.name));
    x.upload.onprogress = e => $('sent').textContent = file.name + ' ' + Math.round(100 * e.loaded / e.total) + '%';
    x.onload = () => done(x.status == 200);
    x.onerror = () => done(false);
    x.send(file);
  });
}
$('pick').onchange = async () => {
  let good = 0, all = $('pick').files.length;
  for (const f of $('pick').files) if (await upload(f)) good++;
  $('sent').textContent = good == all ? 'Sent. Look in Downloads, From phone.' : 'Sent ' + good + ' of ' + all + '. Try again.';
  $('pick').value = '';
};
$('sendwords').onclick = async () => {
  const r = await fetch('/text', {method: 'POST', headers: {'X-Key': key}, body: JSON.stringify({text: $('words').value})});
  if (r.ok) { $('words').value = ''; $('sent').textContent = 'Copied. Paste it on the PC with Ctrl+V.'; }
};
send('state');
setInterval(() => document.hidden || send('state'), 4000);
</script></body></html>"""

def at_home(ip):
    try:
        found = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return found.is_private or found.is_link_local

class Handler(BaseHTTPRequestHandler):
    timeout = 10
    wrong = []                                 # times of recent bad keys

    def log_message(self, *_):
        pass

    def reply(self, code, body=b'', kind='text/plain'):
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not at_home(self.client_address[0]):
            return self.reply(404)
        if self.path.startswith('/get/'):
            return self.send_file(self.path[5:])
        if self.path != '/':
            return self.reply(404)
        self.reply(200, PAGE.encode(), 'text/html')

    def send_file(self, token):
        path, until = TICKETS.pop(token, (None, 0))
        if not path or time.time() > until:
            return self.reply(404)
        try:
            handle = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb')
        except OSError:
            return self.reply(404)
        with handle:
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(os.fstat(handle.fileno()).st_size))
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(os.path.basename(path)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            shutil.copyfileobj(handle, self.wfile)

    def allowed(self):
        """True if the request carries the key; otherwise it has been answered."""
        if not at_home(self.client_address[0]):
            self.reply(404)
            return False
        now = time.time()
        Handler.wrong[:] = [t for t in Handler.wrong if now - t < 60]
        if len(Handler.wrong) >= 20:
            self.reply(429)
            return False
        if not hmac.compare_digest(self.headers.get('X-Key', '').encode('utf-8', 'replace'), key().encode()):
            Handler.wrong.append(now)
            self.reply(403)
            return False
        try:
            os.makedirs(os.path.dirname(SEEN), exist_ok=True)
            with open(SEEN, 'w'):
                pass
        except OSError:
            pass
        return True

    def small_json(self, limit):
        length = int(self.headers.get('Content-Length', 0))
        if not 0 < length <= limit:
            raise ValueError
        return json.loads(self.rfile.read(length))

    def do_POST(self):
        if self.path not in ('/do', '/up', '/ticket', '/text'):
            return self.reply(404)
        if not self.allowed():                 # checked before anything is read
            return
        try:
            if self.path == '/up':
                return self.receive()
            if self.path == '/text':
                words = self.small_json(30000)['text']
                if not isinstance(words, str) or not words.strip():
                    raise ValueError
                mm.copy_text(words[:4000])
                tell('From your phone', 'Copied. Paste with Ctrl+V.')
                return self.reply(200)
            if self.path == '/ticket':
                name = self.small_json(2000)['name']
                if name not in [n for n, _ in shared()]:
                    return self.reply(404)
                for old in [t for t, (_, until) in list(TICKETS.items()) if until < time.time()]:
                    TICKETS.pop(old, None)
                token = secrets.token_urlsafe(24)
                TICKETS[token] = (os.path.join(OUTBOX, name), time.time() + 60)
                return self.reply(200, json.dumps({'get': '/get/' + token}).encode(), 'application/json')
            what = self.small_json(200)['do']
            action = None if what == 'state' else ACTIONS[what]
        except (ValueError, KeyError, TypeError):
            return self.reply(400)
        with LOCK:
            if action:
                action()
                time.sleep(0.25)               # let the player catch up
        self.reply(200, json.dumps(state()).encode(), 'application/json')

    def receive(self):
        """One file, streamed to Downloads/From phone."""
        try:
            length = int(self.headers.get('Content-Length', -1))
        except ValueError:
            return self.reply(400)
        os.makedirs(INBOX, exist_ok=True)
        if not 0 <= length <= BIGGEST or length > shutil.disk_usage(INBOX).free - 500 * 1000 ** 2:
            return self.reply(413)
        name = safe_name(unquote(self.headers.get('X-Name', '')))
        part = os.path.join(INBOX, '.' + secrets.token_hex(8) + '.part')
        try:
            with open(part, 'xb') as f:
                left = length
                while left:
                    piece = self.rfile.read(min(left, 1 << 16))
                    if not piece:
                        raise OSError('cut off')
                    f.write(piece)
                    left -= len(piece)
            with LOCK:
                target = free_name(INBOX, name)
                os.rename(part, target)
        except OSError:
            if os.path.exists(part):
                os.remove(part)
            return self.reply(500)
        tell('From your phone', os.path.basename(target) + ' is in Downloads › From phone.')
        self.reply(200)

def serve(port=PORT):
    """Start in the background. Returns the server, or None if the port is taken."""
    os.makedirs(OUTBOX, exist_ok=True)
    try:
        server = ThreadingHTTPServer(('0.0.0.0', port), Handler)
    except OSError as e:
        print('Phone remote:', e)
        return None
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

if __name__ == '__main__' and sys.argv[1:2] == ['--share']:
    n = share(sys.argv[2:])
    words = '%d file%s waiting on the phone remote page.' % (n, '' if n == 1 else 's')
    if not mm.extras()['remote']:
        words += ' Switch the phone remote on in MM Settings.'
    tell('MM Drop', words)
