#!/usr/bin/env python3
"""Screen recorder. Run it again (same shortcut) to stop."""
import os, signal, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib
import mm_common as mm
import mm_shot, mm_ui
from mm_ui import label, button

FOLDER = mm.HOME + '/Videos/Recordings'

def pactl(*args):
    try:
        return subprocess.run(['pactl', *args], capture_output=True, text=True, timeout=4).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''

def sound_source(kind):
    if kind == 'computer':
        sink = pactl('get-default-sink')
        return sink + '.monitor' if sink else None
    if kind == 'mic':
        return pactl('get-default-source') or None
    return None

def command(rect, sound, target, display=None):
    """The ffmpeg call for this area (x, y, width, height)."""
    x, y, w, h = rect
    w, h = w - w % 2, h - h % 2                              # the video format needs even sizes
    args = ['ffmpeg', '-loglevel', 'error', '-y', '-f', 'x11grab', '-framerate', '30', '-video_size',
            '%dx%d' % (w, h), '-i', '%s+%d,%d' % (display or os.environ.get('DISPLAY', ':0'), x, y)]
    if sound:
        args += ['-f', 'pulse', '-thread_queue_size', '512', '-i', sound]
    args += ['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '26', '-pix_fmt', 'yuv420p']
    if sound:
        args += ['-c:a', 'aac', '-b:a', '160k']
    return args + [target]

class Recorder:
    def __init__(self):
        self.process, self.window, self.errors, self.target = None, None, None, None
        self.setup()

    def setup(self):
        w = self.window = mm_ui.Window('MM Screen Recorder', 380, 200)
        w.set_keep_above(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=16)
        w.add(box)
        display = Gdk.Display.get_default()
        self.choices = []
        for n in range(display.get_n_monitors()):
            m = display.get_monitor(n)
            g, f = m.get_geometry(), m.get_scale_factor()
            rect = (g.x * f, g.y * f, g.width * f, g.height * f)
            self.choices.append(('Screen %d (%d × %d)' % (n + 1, rect[2], rect[3]), rect))
        self.choices.append(('An area I drag', None))
        self.area = Gtk.ComboBoxText()
        for title, _ in self.choices:
            self.area.append_text(title)
        primary = next((n for n in range(display.get_n_monitors()) if display.get_monitor(n).is_primary()), 0)
        self.area.set_active(primary)
        self.sound = Gtk.ComboBoxText()
        for key, title in (('none', 'No sound'), ('computer', 'Computer sound'), ('mic', 'Microphone')):
            self.sound.append(key, title)
        self.sound.set_active_id('computer')
        for title, box_ in (('Record', self.area), ('Sound', self.sound)):
            row = Gtk.Box(spacing=10)
            row.add(label(title, width_chars=8))
            row.pack_start(box_, True, True, 0)
            box.add(row)
        box.add(mm_ui.add_class(button('● Start recording', self.go), 'go'))
        box.add(label('Saved in Videos › Recordings.', 'dim'))
        w.show_all()

    def go(self):
        rect = self.choices[self.area.get_active()][1]
        sound = sound_source(self.sound.get_active_id())
        self.window.hide()                                   # destroying it would end the program
        self.window = None

        def begin(area):
            os.makedirs(FOLDER, exist_ok=True)
            self.target = '%s/recording-%s.mp4' % (FOLDER, time.strftime('%Y-%m-%d-%H%M%S'))
            self.errors = tempfile.TemporaryFile('w+')
            try:
                self.process = subprocess.Popen(command(area, sound, self.target), stdin=subprocess.PIPE,
                                                stdout=subprocess.DEVNULL, stderr=self.errors)
            except OSError:
                return self.message('ffmpeg is missing. Run: sudo apt install ffmpeg')
            self.controls()

        def later():
            if rect:
                return begin(rect)
            root = Gdk.get_default_root_window()
            shot = Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())

            def chosen(_):
                area = picker.rect or (0, 0, shot.get_width(), shot.get_height())
                picker.destroy()
                GLib.timeout_add(300, lambda: begin(area) and False)
            picker = mm_shot.Picker(shot, chosen)
        GLib.timeout_add(350, lambda: later() and False)

    def controls(self):
        w = self.window = Gtk.Window(title='Recording')
        mm_ui.style()
        w.get_style_context().add_class('mm')
        w.set_decorated(False)
        w.set_keep_above(True)
        w.set_accept_focus(False)
        w.stick()
        row = Gtk.Box(spacing=10, border_width=8)
        self.clock = label('● 0:00')
        row.add(self.clock)
        row.add(button('Stop', self.stop))
        w.add(row)
        w.connect('delete-event', lambda *_: self.stop() or True)
        w.show_all()
        display = Gdk.Display.get_default()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
        w.move(area.x + area.width - 190, area.y + 12)
        self.began = time.monotonic()
        GLib.timeout_add(500, self.watch)

    def watch(self):
        if not self.process:
            return False
        if self.process.poll() is not None:                  # it gave up by itself
            self.errors.seek(0)
            self.process = None
            self.message('Recording stopped: ' + self.errors.read().strip()[-300:])
            return False
        s = int(time.monotonic() - self.began)
        self.clock.set_text('● %d:%02d' % (s // 60, s % 60))
        return True

    def stop(self, *_):
        process, self.process = self.process, None
        if not process:
            Gtk.main_quit()                                  # nothing running: just close
            return False
        try:
            process.stdin.write(b'q')                        # lets ffmpeg finish the file properly
            process.stdin.close()
            process.wait(timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            process.terminate()
            process.wait()
        self.window.destroy()
        self.window = None
        ok = os.path.exists(self.target) and os.path.getsize(self.target) > 0
        self.message('Saved: ' + self.target if ok else 'Nothing was recorded.', ok)
        return False

    def message(self, text, saved=False):
        if self.window:
            self.window.destroy()
        w = self.window = mm_ui.Window('MM Screen Recorder', 420, 120)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=16)
        box.add(label(text, wrap=True, max_width_chars=52, selectable=True))
        if saved:
            box.add(button('Open the folder', lambda: (subprocess.Popen(['xdg-open', FOLDER]), w.destroy())))
        w.add(box)
        w.set_keep_above(True)
        w.show_all()

def main():
    lock = mm_ui.only_one('mm-record')
    if not lock:                                             # the shortcut again: stop the one running
        try:
            with open(mm.HOME + '/.cache/mm-record.lock') as f:
                pid = int(f.read().strip())
            with open('/proc/%d/cmdline' % pid, 'rb') as f:
                if b'mm_record' in f.read():
                    os.kill(pid, signal.SIGUSR1)
        except (OSError, ValueError):
            pass
        return
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    recorder = Recorder()

    def signalled():
        recorder.stop()
        return True
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, signalled)
    Gtk.main()

if __name__ == '__main__':
    main()
