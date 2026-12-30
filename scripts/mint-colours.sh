#!/usr/bin/env bash
# Widget, player and TV colours that follow the time of day, like your wallpaper.
#   bash mint-colours.sh                install
#   bash mint-colours.sh show sunset    preview: dawn, day, sunset or night
#   bash mint-colours.sh show auto      back to following the clock
#   bash mint-colours.sh undo
# Run it again if you ever re-run mint-night, mint-player or mint-tv.
set -e
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo."; exit 1; }
P="$HOME/.config/mm-colours.txt"

auto_table() { cat <<'EOF'
# time   main    accent      (colours blend smoothly from one line to the next; edit freely)
04:30  7fd8d0  ffd27a
05:45  7fd8d0  ffd27a
06:00  f4a6b8  ffcf9e
08:15  f4a6b8  ffcf9e
08:30  7fd6ff  ffe08a
17:30  7fd6ff  ffe08a
17:45  ff9a7a  ffbe5c
18:15  ff9a7a  ffbe5c
18:30  7fd8d0  ffd27a
EOF
}

if [ "${1:-}" = show ]; then
  case "${2:-}" in
    dawn)   echo "00:00 f4a6b8 ffcf9e" > "$P" ;;
    day)    echo "00:00 7fd6ff ffe08a" > "$P" ;;
    sunset) echo "00:00 ff9a7a ffbe5c" > "$P" ;;
    night)  echo "00:00 7fd8d0 ffd27a" > "$P" ;;
    auto)   auto_table > "$P" ;;
    *) echo "Use: show dawn | day | sunset | night | auto"; exit 1 ;;
  esac
  echo "The colours change within about 10 seconds."
  exit 0
fi

mode=apply; [ "${1:-}" = undo ] && mode=undo
[ $mode = apply ] && [ ! -f "$P" ] && auto_table > "$P"
tvrun=; pgrep -f "python3 .*tv-stage.py" >/dev/null && tvrun=1
pkill -f "python3 .*tv-stage.py" || true
sleep 1

python3 - "$mode" <<'PY'
import json, os, sys
mode = sys.argv[1]
home = os.path.expanduser('~')

READ = '''
# --- mm-colours: colours that follow the time of day ---
import time as _time
_mm = [0.0, None]
def mm_colours():
    """(main, accent) as 0-255 lists for right now, or None."""
    if _time.monotonic() - _mm[0] < 10:
        return _mm[1]
    _mm[0], _mm[1] = _time.monotonic(), None
    try:
        keys = []
        with open(os.path.expanduser('~/.config/mm-colours.txt')) as f:
            for line in f:
                part = line.split()
                if not part or part[0].startswith('#'):
                    continue
                h, m = part[0].split(':')
                keys.append((int(h) * 60 + int(m), [list(bytes.fromhex(x)) for x in part[1:3]]))
        keys.sort()
        t = _time.localtime()
        now = t.tm_hour * 60 + t.tm_min
        i = max((n for n, k in enumerate(keys) if k[0] <= now), default=len(keys) - 1)
        (a, first), (b, second) = keys[i], keys[(i + 1) % len(keys)]
        span = (b - a) % 1440 or 1440
        mix = ((now - a) % 1440) / span
        _mm[1] = [[round(x + (y - x) * mix) for x, y in zip(c, d)] for c, d in zip(first, second)]
    except (OSError, ValueError, IndexError):
        pass
    return _mm[1]
# --- end mm-colours ---
'''

LUA = '''
-- --- mm-colours: colours that follow the time of day ---
local mm_read = 0
local function mm_follow()
  if os.time() - mm_read < 10 then return end
  mm_read = os.time()
  local f = io.open(os.getenv('HOME') .. '/.config/mm-colours.txt')
  local keys = {}
  if f then
    for line in f:lines() do
      local h, m, a, b = line:match('^(%d+):(%d+)%s+(%x%x%x%x%x%x)%s+(%x%x%x%x%x%x)')
      if h then keys[#keys + 1] = { at = h * 60 + m, a, b } end
    end
    f:close()
  end
  if #keys == 0 then
    keys = { { at = 0, '80d9d1', 'ffd17a' } }
  end
  table.sort(keys, function(x, y) return x.at < y.at end)
  local now = tonumber(os.date('%H')) * 60 + tonumber(os.date('%M'))
  local i = #keys
  for n, k in ipairs(keys) do if k.at <= now then i = n end end
  local from, to = keys[i], keys[i % #keys + 1]
  local span = (to.at - from.at) % 1440
  if span == 0 then span = 1440 end
  local mix = ((now - from.at) % 1440) / span
  for c, colour in ipairs({ TEAL, GOLD }) do
    for j = 1, 3 do
      local x = tonumber(from[c]:sub(2 * j - 1, 2 * j), 16)
      local y = tonumber(to[c]:sub(2 * j - 1, 2 * j), 16)
      colour[j] = (x + (y - x) * mix) / 255
    end
  end
end
-- --- end mm-colours ---
'''

CARD = '''    def follow_colours(self):
        now = mm_colours()
        if now == getattr(self, 'painted', None):
            return
        self.painted = now
        main, accent = now or ([127, 216, 208], [255, 210, 122])
        self.accent = '#%02x%02x%02x' % tuple(accent)
        css = CSS.replace(b'#7fd8d0', b'#%02x%02x%02x' % tuple(main))
        self.style.load_from_data(css.replace(b'127,216,208', b'%d,%d,%d' % tuple(main)))

'''

FILES = {
    'widgets': (home + '/.config/conky/night.lua', [
        ("local FONT = 'Quicksand'\n", "local FONT = 'Quicksand'\n" + LUA),
        ("  if conky_window == nil then return end\n",
         "  if conky_window == nil then return end\n  mm_follow()\n"),
    ]),
    'player': (home + '/.config/night-player.py', [
        ("\nCSS = b", READ + "\nCSS = b"),
        ("        style.load_from_data(CSS)\n", "        self.style = style\n        style.load_from_data(CSS)\n"),
        ("    def tick(self):\n", CARD + "    def tick(self):\n        self.follow_colours()\n"),
        ("""'<span foreground="#ffd27a" weight="bold" size="large">%s</span>' % text""",
         """'<span foreground="%s" weight="bold" size="large">%s</span>' % (getattr(self, 'accent', '#ffd27a'), text)"""),
    ]),
    'TV screen': (home + '/.config/tv-stage.py', [
        ("\nCONFIG = os.path", "THEMES = {'Follow wallpaper': (TEAL, GOLD), **THEMES}\n" + READ + "\nCONFIG = os.path"),
        ("        return THEMES.get(self.opt['theme'], THEMES['Teal and gold'])\n",
         """        now = mm_colours() if self.opt['theme'] == 'Follow wallpaper' else None
        if now:
            return tuple(tuple(v / 255 for v in c) for c in now)
        return THEMES.get(self.opt['theme'], THEMES['Teal and gold'])
"""),
        ("    def make_glow(self):\n", "    def make_glow(self):\n        self.glowing = self.colours()\n"),
        ("        self.queue_draw()\n        return True\n",
         "        if self.colours() != self.glowing:\n            self.make_glow()\n        self.queue_draw()\n        return True\n"),
    ]),
}

done = set()
for name, (path, edits) in FILES.items():
    if not os.path.exists(path):
        print('  %s: not installed, skipped' % name)
        continue
    with open(path) as f:
        text = f.read()
    patched = 'mm-colours' in text
    if patched == (mode == 'apply'):
        print('  %s: already %s' % (name, 'done' if patched else 'original'))
        done.add(name)
        continue
    for old, new in edits:
        a, b = (old, new) if mode == 'apply' else (new, old)
        if text.count(a) != 1:
            print('  %s: this file is different from what I expected, left unchanged' % name)
            break
        text = text.replace(a, b)
    else:
        with open(path + '.part', 'w') as f:
            f.write(text)
        os.replace(path + '.part', path)
        print('  %s: %s' % (name, 'updated' if mode == 'apply' else 'restored'))
        done.add(name)

config = home + '/.config/tv-stage.json'
if 'TV screen' in done:
    try:
        with open(config) as f:
            opt = json.load(f)
    except (OSError, ValueError):
        opt = {}
    if mode == 'apply':
        opt['theme'] = 'Follow wallpaper'
    elif opt.get('theme') == 'Follow wallpaper':
        opt['theme'] = 'Teal and gold'
    with open(config, 'w') as f:
        json.dump(opt, f, indent=2)
PY

[ $mode = undo ] && rm -f "$P"
if [ -f "$HOME/.config/conky/night.lua" ] && pgrep -x conky >/dev/null; then
  pkill -x conky || true
  setsid -f conky -c "$HOME/.config/conky/conky.conf" >/dev/null 2>&1 || true
fi
if [ -f "$HOME/.config/night-player.py" ]; then
  pkill -f "python3 .*night-player.py" || true
  sleep 1
  setsid -f /usr/bin/python3 "$HOME/.config/night-player.py" > "$HOME/night-player.log" 2>&1
fi
if [ -n "$tvrun" ]; then setsid -f /usr/bin/python3 "$HOME/.config/tv-stage.py" >/dev/null 2>&1; fi
echo "Done."
