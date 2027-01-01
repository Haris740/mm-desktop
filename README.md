<p align="center"><img src="docs/banner.png" alt="MM Desktop" width="100%"></p>

<h1 align="center">MM Desktop: Linux Mint Cinnamon customization app</h1>

<p align="center"><b>Themes, dock, desktop widgets, app launcher, task manager and phone remote for Linux Mint, in one <code>.deb</code>.</b><br>
Switch things on when you want them. Nothing changes until you do.</p>

<p align="center">
<a href="https://github.com/Haris740/mm-desktop/releases">Download</a> ·
<a href="#install">Install</a> ·
<a href="#what-is-in-it">Features</a> ·
<a href="#good-to-know">Privacy and limits</a></p>

MM Desktop is a free, open-source tool for customizing (ricing) the Linux Mint Cinnamon desktop without editing
config files: change the look from one settings app, save it, and switch it off again.

## Screenshots

| Features | Tools |
|---|---|
| ![Features page](docs/settings.png) | ![Tools page](docs/tools.png) |

| Quick settings | Music card | Phone remote |
|---|---|---|
| <img src="docs/quick.png" alt="MM Desktop quick settings panel" width="260"> | <img src="docs/player.png" alt="MM Desktop music card with lyrics controls" width="300"> | <img src="docs/phone.png" alt="MM Desktop phone remote web page" width="220"> |

| Screen time | Emoji picker |
|---|---|
| ![Screen time](docs/screentime.png) | ![Emoji picker](docs/emoji.png) |

| TV screen | Browser start page |
|---|---|
| <img src="docs/tv.png" alt="MM Desktop tv screen clock" width="320"> | <img src="docs/tab.png" alt="MM Desktop browser start page" width="460"> |

<sub>Screenshots were taken on a test display with sample data.</sub>

## Install

1. Download the `.deb` from [Releases](https://github.com/Haris740/mm-desktop/releases), or build it yourself (below).
2. Install it:

       cd ~/Downloads
       sudo apt install ./mm-desktop_4.0.1_all.deb

3. Open **MM Settings** from the menu and switch on what you like.

Upgrading? Press **Update everything that is switched on** once.

## What is in it
- Studio: corner curve, glass, corner colour and accent sliders; five ready-made themes; icon, pointer, app, panel, title bar and font picker
- Dock options (bottom, left or right; glass, solid or clear); Super+1…9 opens dock items
- Snap layouts (Super+Z), desktop widgets (calendar, to-do, system, weather), hot corners, video wallpapers
- Colour picker, screen ruler, picture resize and convert, app installer, safety snapshots
- Desktop clock with CPU, RAM and disk rings
- Music card with controls and synced lyrics
- TV screen: big clock and music visualizer for a second monitor
- Flat panel and menu style
- Centred app menu and search (Alt+Space, optionally the Super key)
- Colours that change through the day
- Folder icons, right-click actions, a Brave theme and new tab page
- Boot screen
- MM Dock, and magic lamp, wobbly and MM window effects
- Modes (Work, Movie, Game, Night), also from Alt+Space and the dock
- Looks: save a style and share it as a small file
- Weather on the clock and TV, reminders and timers, photo frame
- Phone in the dock (battery, mirroring, sending files), over adb
- Health page: disk space, memory, temperature, busiest programs
- Shortcuts page: set your own keys for MM actions and common window and system keys
- Switch and set up the Cinnamon Dynamic Wallpaper extension (installed separately from Extensions)
- Daily: sticky notes, clipboard history (Super+V), focus and sleep timers, break reminders, now playing, today card
- Automatic Night, Movie and Game modes (Game mode follows Steam games)
- Copy text from the screen
- Task manager (Ctrl+Shift+Esc): processes, performance, startup apps, app uninstall, storage, screen time
- Quick settings panel (Super+A), emoji and symbol picker (Super+.), screen recorder
- File drop between phone and PC, through the phone remote
- Phone remote for music, volume, screens and modes, over home Wi-Fi
- Screenshot tool with arrows, boxes, pen and hide
- Care: check and fix, tidy up, switch everything off
- Welcome setup on first open; weekly backup
- Backup and restore

## Build

On Linux Mint, Ubuntu or Debian, from this folder:

    ./build.sh

This makes `mm-desktop_4.0.1_all.deb`. The source is in `src/`, the feature scripts in `scripts/`, and the Cinnamon extensions in `extensions/`.

## Good to know
- Video wallpapers use noticeably more processor than anything else here; leave them off on slower PCs.
- Developed for Linux Mint with Cinnamon 6.8. Other versions and desktops are untested.
- For lyrics, the music card and TV send the song title and artist to lrclib.net.
- Weather sends your city name to open-meteo.com (free for personal use).
- Clipboard history is off until you switch it on. It is a plain file in ~/.cache that only your account can read.
- Phone remote is off until you switch it on. It listens on port 8765, needs the key in its address,
  and is not encrypted: use it on your home network only.
- File drop: phone files go to Downloads/From phone (2 GB each at most). The phone can fetch only what is
  in the MM Drop folder. The connection is not encrypted.
- Screen time is off until you switch it on; it stays on this PC for 14 days.
- Uninstall shows every package that would go and refuses if the desktop needs one.
- Copy text reads the screen on this PC (tesseract); nothing is uploaded. It can make mistakes.
- The boot screen asks for your password because it changes the GRUB settings.
- Colour times suit a day with sunrise near 6:00 and sunset near 18:00. Edit them under "Colour times".
- A backup file holds your personal settings. Do not share it.

## Remove
Switch everything off and remove your MM shortcuts in MM Settings first, then:

    sudo apt remove mm-desktop

## Licence

MM Desktop is released under the GNU General Public License v3.0 (see `LICENSE`).
The bundled extensions in `extensions/` keep their own licences.

## Phone companion

[MM Launcher](phone/) is a light Android home screen in the same island theme: widget screen, folders, drag and drop, gestures and more.

## Credits
Magic lamp and wobbly windows are GPL extensions from the Cinnamon Spices collection
(github.com/linuxmint/cinnamon-spices-extensions): Magic Lamp by klangman,
Compiz windows effect by hermes83. Their licences are included with them.
Dynamic wallpaper is by TobiZog (GPL v3) and is not part of this package.
