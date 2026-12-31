set -e
cd "$(dirname "$0")"
V=4.0.1
r=root; rm -rf $r; mkdir -p $r/DEBIAN $r/usr/lib/mm-desktop $r/usr/bin $r/usr/share/applications
for f in scripts/*.sh; do
  # the package declares what it needs, so the scripts no longer install anything
  sed -E '/^sudo apt install/d; s/^( +)sudo apt install .*$/\1:/' $f > $r/usr/lib/mm-desktop/$(basename $f)
done
cp src/*.py $r/usr/lib/mm-desktop/
cp -r extensions $r/usr/lib/mm-desktop/
rm $r/usr/lib/mm-desktop/extensions/COPYING
printf '#!/bin/sh\nexec /usr/bin/python3 /usr/lib/mm-desktop/mm-settings.py "$@"\n' > $r/usr/bin/mm-settings
printf '[Desktop Entry]\nType=Application\nName=MM Settings\nComment=Customize your MM Desktop\nExec=mm-settings\nIcon=preferences-desktop\nCategories=Settings;\n' > $r/usr/share/applications/mm-settings.desktop
mkdir -p $r/usr/share/nemo/actions
printf '[Nemo Action]\nName=Send to phone\nComment=Copy to MM Drop for the phone remote\nExec=/usr/bin/python3 /usr/lib/mm-desktop/mm_remote.py --share %%F\nIcon-Name=phone\nSelection=notnone\nExtensions=nodirs;\nQuote=double\n' > $r/usr/share/nemo/actions/mm-send.nemo_action
act() { printf '[Nemo Action]\nName=%s\nExec=/usr/bin/python3 /usr/lib/mm-desktop/mm_handy.py %s %%F\nIcon-Name=image-x-generic\nSelection=notnone\nExtensions=png;jpg;jpeg;bmp;webp;\nQuote=double\n' "$2" "$3" > $r/usr/share/nemo/actions/mm-$1.nemo_action; }
act small 'Resize to 1280 px wide (new copy)' 'resize 1280'
act large 'Resize to 1920 px wide (new copy)' 'resize 1920'
act png 'Convert to PNG (new copy)' 'convert png'
act jpg 'Convert to JPEG (new copy)' 'convert jpg'
mkdir -p $r/usr/share/doc/mm-desktop; cp README.md LICENSE extensions/COPYING $r/usr/share/doc/mm-desktop/
cat > $r/DEBIAN/control <<EOF
Package: mm-desktop
Version: $V
Architecture: all
Maintainer: MM <mm@localhost>
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, python3-numpy, gir1.2-gtk-3.0, gir1.2-pango-1.0, gir1.2-wnck-3.0, pulseaudio-utils, playerctl, xclip, qrencode, ffmpeg, fonts-noto-color-emoji, fonts-quicksand, librsvg2-common, dconf-cli, x11-xserver-utils, fonts-dejavu-core, libxss1
Recommends: conky-all, arc-theme, papirus-icon-theme, plank, fastfetch, adb, scrcpy, libnotify-bin, sound-theme-freedesktop, tesseract-ocr, tesseract-ocr-eng, gir1.2-gstreamer-1.0, gstreamer1.0-gtk3, gstreamer1.0-plugins-good, gstreamer1.0-libav
Description: MM Desktop for Cinnamon
 Desktop clock, music card, TV screen, centred search menu, panel style and
 time-of-day colours, switched on and customized from MM Settings.
EOF
find $r -type d -exec chmod 755 {} +; find $r -type f -exec chmod 644 {} +; chmod 755 $r/usr/bin/mm-settings
dpkg-deb --root-owner-group --build $r mm-desktop_${V}_all.deb
