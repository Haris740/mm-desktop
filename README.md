# MM Desktop

A set of extras for Linux Mint (Cinnamon), switched on and customized from one window.
Made by MM.

## What is in it
- Desktop clock with CPU, RAM and disk rings
- Music card with controls and synced lyrics
- TV screen: big clock and music visualizer for a second monitor
- Rounded panel and menu style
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

This makes `mm-desktop_3.0.0_all.deb`. The source is in `src/`, the feature scripts in `scripts/`, and the Cinnamon extensions in `extensions/`.

## Install
    cd ~/Downloads
    sudo apt install ./mm-desktop_3.0.0_all.deb

Then open **MM Settings** from the menu and switch on what you like.
Nothing changes until you do.
Upgrading? Press **Update everything that is switched on** once.

## Good to know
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

## Credits
Magic lamp and wobbly windows are GPL extensions from the Cinnamon Spices collection
(github.com/linuxmint/cinnamon-spices-extensions): Magic Lamp by klangman,
Compiz windows effect by hermes83. Their licences are included with them.
Dynamic wallpaper is by TobiZog (GPL v3) and is not part of this package.
