# MM Launcher

A quiet Android home screen to go with MM Desktop: the same island, changing with the time of day.
About 0.6 MB, with no internet access.

## What it does

- Home with a big clock, favourites and a dock; swipe up for apps, down for notifications, double tap to lock
- A widget screen to the right: battery and storage, music player, quick buttons, to-do, calendar, note and your Android widgets
- Folders, drag and drop, app shortcuts, app kinds and your own groups
- Search for apps, sums, settings pages, contacts (optional) and the web
- Themed icons, grid options, hidden apps, private apps behind your fingerprint, backup and restore
- A music live wallpaper, a lock screen picture, and its own swipe gestures for phones (such as MIUI) that drop theirs

## Permissions, all optional except the first three

| Permission | Used for |
|---|---|
| Wallpaper, set alarm, uninstall request, expand status bar | basic launcher actions |
| Contacts | showing contacts in search, if you turn it on |
| Accessibility ("MM gestures") | swipe gestures and double tap to lock; it cannot read the screen |
| Notification access ("MM music card") | the song name and cover; no notification is read |
| WRITE_SECURE_SETTINGS (granted from a PC) | hiding the three navigation buttons |

To hide the buttons: `adb shell pm grant in.mm.launcher android.permission.WRITE_SECURE_SETTINGS`

## Build

No Gradle. On Ubuntu or Mint:

    sudo apt install aapt apksigner zipalign dalvik-exchange android-sdk-platform-23 default-jdk zip
    ./build.sh          # the APK lands in out/mm-launcher.apk

The first build makes your own signing key in `keys/`. Keep it: updates need the same key.

## Credits

- Island artwork composed from the "island" image set of
  [TobiZog/cinnamon-dynamic-wallpaper](https://github.com/TobiZog/cinnamon-dynamic-wallpaper), GPL-3.0
- [Quicksand](https://github.com/andrew-paglinawan/QuicksandFamily) font, SIL Open Font License

GPL-3.0, like the rest of this repository.
