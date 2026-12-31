#!/usr/bin/env python3
"""Live wallpaper: a video behind your windows, paused while something covers the screen."""
import os, signal, subprocess, sys
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Wnck', '3.0')
from gi.repository import Gtk, Gdk, GLib, Wnck

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_common as mm
import mm_ui

HOME = os.path.expanduser('~')
CONFIG = HOME + '/.config/mm-live.json'
AUTO = HOME + '/.config/autostart/mm-live.desktop'
VIDEOS = ('.mp4', '.webm', '.mkv', '.mov')

def ready():
    """None if video can be played here, else what is missing."""
    try:
        gi.require_version('Gst', '1.0')
        from gi.repository import Gst
        Gst.init(None)
        if Gst.ElementFactory.make('gtksink', None) is None:
            return 'Install gstreamer1.0-gtk3 to play video wallpapers.'
    except (ValueError, ImportError):
        return 'Install gir1.2-gstreamer-1.0 to play video wallpapers.'
    return None

def off():
    subprocess.run(['pkill', '-f', r'python3 .*mm_live\.py$'])
    if os.path.exists(AUTO):
        os.remove(AUTO)

def on(video):
    off()
    mm.write_json(CONFIG, {'video': video})
    lib = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.dirname(AUTO), exist_ok=True)
    with open(AUTO, 'w') as f:
        f.write('[Desktop Entry]\nType=Application\nName=MM Live wallpaper\nExec=/usr/bin/python3 %s/mm_live.py\n' % lib)
    subprocess.Popen(['/usr/bin/python3', lib + '/mm_live.py'], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def covered(screen, area):
    """Is this monitor hidden behind a full screen or maximized window?"""
    space = screen.get_active_workspace()
    for window in screen.get_windows():
        if window.is_minimized() or window.get_window_type() != Wnck.WindowType.NORMAL:
            continue
        if space and not window.is_visible_on_workspace(space):
            continue
        x, y, w, h = window.get_geometry()
        if area.x <= x + w // 2 < area.x + area.width and area.y <= y + h // 2 < area.y + area.height \
                and (window.is_fullscreen() or window.is_maximized()):
            return True
    return False

def main():
    lock = mm_ui.only_one('mm-live')
    video = mm.read_json(CONFIG, {}).get('video', '')
    if not lock or ready() or not os.path.isfile(video):
        return
    from gi.repository import Gst
    player = Gst.ElementFactory.make('playbin', None)
    sink = Gst.ElementFactory.make('gtksink', None)
    player.set_property('video-sink', sink)
    player.set_property('uri', Gst.filename_to_uri(video))
    player.set_property('flags', 1)                      # picture only: no sound
    area = (Gdk.Display.get_default().get_primary_monitor()
            or Gdk.Display.get_default().get_monitor(0)).get_geometry()
    window = Gtk.Window(title='MM Live wallpaper')
    window.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
    window.set_decorated(False)
    window.set_keep_below(True)
    window.set_accept_focus(False)
    window.set_skip_taskbar_hint(True)
    window.stick()
    window.add(sink.get_property('widget'))
    window.set_default_size(area.width, area.height)
    window.move(area.x, area.y)
    window.show_all()
    bus = player.get_bus()
    bus.add_signal_watch()
    bus.connect('message::eos', lambda *_: player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, 0))
    bus.connect('message::error', lambda *_: Gtk.main_quit())
    player.set_state(Gst.State.PLAYING)
    screen, playing = Wnck.Screen.get_default(), [True]

    def watch():
        screen.force_update()
        wanted = not covered(screen, area)
        if wanted != playing[0]:
            playing[0] = wanted
            player.set_state(Gst.State.PLAYING if wanted else Gst.State.PAUSED)
        return True
    GLib.timeout_add(1500, watch)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    Gtk.main()
    player.set_state(Gst.State.NULL)

if __name__ == '__main__':
    main()
