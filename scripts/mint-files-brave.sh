#!/usr/bin/env bash
# File manager (Nemo) and Brave in teal and gold.   Undo:  bash mint-files-brave.sh undo
set -u
ICONS="$HOME/.local/share/mm-folders"
ACTIONS="$HOME/.local/share/nemo/actions"
STATE="$HOME/.config/mm-files-brave"
BOOKS="$HOME/.config/gtk-3.0/bookmarks"
BRAVE="$HOME/mm-brave"

xdg() { command -v xdg-user-dir >/dev/null && xdg-user-dir "$1" 2>/dev/null || echo "$HOME/$2"; }
FOLDERS=( "$(xdg DOCUMENTS Documents)|doc" "$(xdg DOWNLOAD Downloads)|down" "$(xdg MUSIC Music)|music"
          "$(xdg PICTURES Pictures)|pic" "$(xdg VIDEOS Videos)|video" "$HOME/Backups|safe" )

if [ "${1:-}" = undo ]; then
    for f in "${FOLDERS[@]}"; do
        d="${f%|*}"; [ -d "$d" ] && [ "$d" != "$HOME" ] && gio set -t unset "$d" metadata::custom-icon 2>/dev/null
    done
    rm -rf "$ICONS"
    rm -f "$ACTIONS"/mm-*
    if [ -f "$STATE/bookmarks" ]; then
        while IFS= read -r line; do
            grep -vxF -- "$line" "$BOOKS" > "$BOOKS.tmp"; mv "$BOOKS.tmp" "$BOOKS"
        done < "$STATE/bookmarks"
    fi
    if [ -f "$STATE/settings" ]; then
        while read -r schema key value; do gsettings set "$schema" "$key" "$value"; done < "$STATE/settings"
    fi
    rm -rf "$STATE"
    echo "File manager is back to before."
    echo "For Brave: open brave://extensions, remove the two 'MM' items, then delete $BRAVE"
    exit 0
fi

mkdir -p "$ICONS" "$ACTIONS" "$STATE" "$(dirname "$BOOKS")" "$BRAVE/theme" "$BRAVE/newtab"
touch "$BOOKS" "$STATE/bookmarks" "$STATE/settings"

echo "==> Folder icons"
folder() {   # name, drawing
    cat > "$ICONS/$1.svg" <<EOF
<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<path d="M10 30q0-10 10-10h28l12 12h48q10 0 10 10v56q0 10-10 10H20q-10 0-10-10z" fill="#14606a"/>
<path d="M10 48q0-8 8-8h92q8 0 8 8v50q0 10-10 10H20q-10 0-10-10z" fill="#1f8f96"/>
<g fill="none" stroke="#f2c46d" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">$2</g>
</svg>
EOF
}
folder doc   '<path d="M46 60h36M46 74h36M46 88h22"/>'
folder down  '<path d="M64 56v30M50 74l14 14 14-14M48 96h32"/>'
folder music '<path d="M56 88V62l26-6v26"/><circle cx="49" cy="88" r="7"/><circle cx="75" cy="82" r="7"/>'
folder pic   '<path d="M40 94l18-24 12 14 8-9 12 19z"/><circle cx="80" cy="62" r="6"/>'
folder video '<path d="M54 58l28 16-28 16z"/>'
folder safe  '<path d="M64 56l22 8v12q-3 15-22 22-19-7-22-22V64z"/>'
for f in "${FOLDERS[@]}"; do
    d="${f%|*}"; kind="${f##*|}"
    [ -d "$d" ] && [ "$d" != "$HOME" ] && gio set "$d" metadata::custom-icon "file://$ICONS/$kind.svg" 2>/dev/null
done

echo "==> Sidebar and views"
setting() {  # schema key value ; remembers the old value once
    gsettings writable "$1" "$2" >/dev/null 2>&1 || return 0
    grep -q "^$1 $2 " "$STATE/settings" || echo "$1 $2 $(gsettings get "$1" "$2")" >> "$STATE/settings"
    gsettings set "$1" "$2" "$3"
}
setting org.nemo.window-state network-expanded false
setting org.nemo.window-state sidebar-width 210
setting org.nemo.preferences sort-directories-first true
setting org.nemo.preferences show-image-thumbnails "'always'"
for d in "$(xdg MUSIC Music)/lyrics" "$(xdg PICTURES Pictures)/Screenshots" "$HOME/Backups/mint"; do
    [ -d "$d" ] || continue
    line="file://${d// /%20}"
    grep -q "^$line\( \|$\)" "$BOOKS" && continue
    [ -s "$BOOKS" ] && [ -n "$(tail -c1 "$BOOKS")" ] && echo >> "$BOOKS"
    echo "$line" >> "$BOOKS"; echo "$line" >> "$STATE/bookmarks"
done

echo "==> Right-click actions"
if ! command -v xclip >/dev/null; then
    echo "    'Copy full path' needs xclip (your password may be asked)"
    sudo apt install -y xclip || echo "    Skipped. Run later: sudo apt install xclip"
fi
cat > "$ACTIONS/mm-copy-path.sh" <<'EOF'
#!/bin/sh
printf '%s\n' "$@" | head -c -1 | xclip -selection clipboard
EOF
cat > "$ACTIONS/mm-dated-copy.sh" <<'EOF'
#!/bin/sh
# name.txt -> name 2026-01-31 1542.txt, next to the original; never overwrites
for f in "$@"; do
    dir=$(dirname -- "$f"); base=$(basename -- "$f"); ext=
    if [ -f "$f" ]; then case "$base" in ?*.*) ext=".${base##*.}"; base="${base%.*}";; esac; fi
    new="$dir/$base $(date '+%Y-%m-%d %H%M')"; n=""
    while [ -e "$new$n$ext" ]; do n=" ($(( $(echo "$n" | tr -dc 0-9 | sed 's/^$/1/') + 1 )))"; done
    cp -a -- "$f" "$new$n$ext"
done
EOF
chmod +x "$ACTIONS"/mm-*.sh
action() {   # file, name, script, selection, icon
    cat > "$ACTIONS/$1.nemo_action" <<EOF
[Nemo Action]
Name=$2
Exec=<$3 %F>
Selection=$4
Extensions=any;
Quote=double
Icon-Name=$5
EOF
}
action mm-copy-path  "Copy full path"    mm-copy-path.sh  notnone edit-copy
action mm-dated-copy "Make a dated copy" mm-dated-copy.sh notnone document-save-as
if command -v code >/dev/null; then
    cat > "$ACTIONS/mm-code.nemo_action" <<'EOF'
[Nemo Action]
Name=Open in VS Code
Exec=code %F
Selection=s
Extensions=dir;
Quote=double
Icon-Name=text-editor
EOF
fi

echo "==> Brave theme and new tab page"
cat > "$BRAVE/theme/manifest.json" <<'EOF'
{ "manifest_version": 3, "name": "MM Teal and Gold", "version": "1.0",
  "theme": { "colors": {
    "frame": [11, 24, 30], "frame_inactive": [16, 30, 36],
    "toolbar": [20, 52, 60], "toolbar_text": [240, 244, 244], "toolbar_button_icon": [242, 196, 109],
    "tab_text": [242, 196, 109], "tab_background_text": [170, 198, 200], "bookmark_text": [228, 236, 236],
    "omnibox_background": [11, 30, 36], "omnibox_text": [240, 244, 244],
    "ntp_background": [11, 24, 30], "ntp_text": [240, 244, 244] } } }
EOF
cat > "$BRAVE/newtab/manifest.json" <<'EOF'
{ "manifest_version": 3, "name": "MM New Tab", "version": "1.0",
  "chrome_url_overrides": { "newtab": "tab.html" }, "permissions": ["search"] }
EOF
cat > "$BRAVE/newtab/tab.html" <<'EOF'
<!doctype html><meta charset="utf-8"><title>New tab</title>
<style>
 body{margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px;
      color:#f3f4ff;font:16px Ubuntu,sans-serif;background:radial-gradient(circle at 12% 10%,#2fd3c455,transparent 45%),
      radial-gradient(circle at 88% 14%,#8b7cff66,transparent 48%),radial-gradient(circle at 78% 95%,#ff7ab655,transparent 48%),#10142a}
 #time{font-size:120px;font-weight:700;line-height:1;background:linear-gradient(100deg,#7fd8d0,#a99bff,#ff7ab6);
       -webkit-background-clip:text;background-clip:text;color:transparent}
 #date{color:#c3c8e8;font-size:20px}
 input{width:min(560px,80vw);padding:14px 22px;border-radius:30px;border:1px solid #ffffff33;background:#ffffff14;backdrop-filter:blur(12px);color:inherit;font:inherit;outline:none}
 input:focus{border-color:#a99bff;box-shadow:0 0 0 3px #a99bff44}
 nav{display:flex;gap:12px;flex-wrap:wrap;justify-content:center}
 a{color:#f3f4ff;text-decoration:none;padding:10px 18px;border-radius:16px;background:#ffffff17;border:1px solid #ffffff24}
 a:hover{background:linear-gradient(115deg,#7fd8d0,#a99bff);color:#12132b}
</style>
<div id="time"></div><div id="date"></div>
<form><input id="q" placeholder="Search the web" autocomplete="off"></form>
<nav>
 <a href="https://music.youtube.com">YouTube Music</a>
 <a href="https://www.youtube.com">YouTube</a>
 <a href="https://mail.google.com">Gmail</a>
 <a href="https://github.com">GitHub</a>
</nav>
<script src="tab.js"></script>
EOF
cat > "$BRAVE/newtab/tab.js" <<'EOF'
const two = n => String(n).padStart(2, '0');
function tick() {
  const d = new Date();
  time.textContent = two(d.getHours() % 12 || 12) + ':' + two(d.getMinutes());
  document.getElementById('date').textContent =
    d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
}
tick(); setInterval(tick, 5000);
document.querySelector('form').addEventListener('submit', e => {
  e.preventDefault();
  const text = q.value.trim();
  if (text) chrome.search.query({ text, disposition: 'CURRENT_TAB' });
});
EOF

nemo -q >/dev/null 2>&1
cat <<EOF

Done. The file manager is ready: open it and have a look.

Brave needs you to switch these on once:
  1. Open  brave://extensions  and turn on "Developer mode" (top right)
  2. "Load unpacked"  ->  $BRAVE/theme
  3. "Load unpacked"  ->  $BRAVE/newtab
  4. Open a new tab. If Brave asks about the changed new tab page, choose to keep it.
Keep the folder $BRAVE where it is.
EOF
