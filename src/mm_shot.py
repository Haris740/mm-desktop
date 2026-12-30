#!/usr/bin/env python3
"""Grab part of the screen, mark it up, then copy or save it.
   mm_shot.py --text   copies the words in the area instead"""
import math, os, shutil, subprocess, sys, tempfile, threading, time
import cairo, gi, numpy
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_common as mm
HOME = os.path.expanduser('~')

def languages():
    """Installed reading languages, such as eng or hin."""
    try:
        out = subprocess.run(['tesseract', '--list-langs'], capture_output=True, text=True).stdout
    except OSError:
        return []
    return [l.strip() for l in out.splitlines()[1:] if l.strip() and l.strip() != 'osd']

def readable(picture):
    """Enlarged, grey, and dark letters on light: what the reader handles best."""
    w, h, step = picture.get_width(), picture.get_height(), picture.get_rowstride()
    channels = picture.get_n_channels()
    data = picture.get_pixels()
    data += bytes(step * h - len(data))                  # the last row may be short
    rows = numpy.frombuffer(data, numpy.uint8).reshape(h, step)[:, :w * channels]
    grey = rows.reshape(h, w, channels)[:, :, :3].mean(axis=2)
    if numpy.median(grey) < 110:                         # light letters on dark: flip them
        grey = 255 - grey
    rgb = numpy.repeat(grey.astype(numpy.uint8)[:, :, None], 3, axis=2).tobytes()
    flat = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgb), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)
    scale = min(3.0, max(1.0, 4000 / max(w, h)))
    return flat.scale_simple(int(w * scale), int(h * scale), GdkPixbuf.InterpType.BILINEAR)

def read_text(picture):
    """(ok, the words in the picture, or what went wrong)."""
    if not shutil.which('tesseract'):
        return False, 'The text reader is missing. Run: sudo apt install tesseract-ocr tesseract-ocr-eng'
    big = readable(picture)
    with tempfile.TemporaryDirectory() as folder:
        big.savev(folder + '/area.png', 'png', [], [])
        lang = mm.extras()['ocrlang']
        try:
            done = subprocess.run(['tesseract', folder + '/area.png', 'stdout', '-l', lang],
                                  capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return False, 'That took too long. Try a smaller area.'
    if done.returncode:
        return False, 'Could not read it. Is the “%s” language installed?' % lang
    words = done.stdout.replace('\f', '').strip()
    return (True, words) if words else (False, 'No words were found there.')

class Words(Gtk.Window):
    """What was read, already copied; fix any mistakes and copy again."""
    def __init__(self, picture):
        super().__init__(title='MM Text')
        self.set_default_size(520, 320)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=10)
        self.status = Gtk.Label(label='Reading…', xalign=0, wrap=True)
        box.add(self.status)
        self.view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8, right_margin=8)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.view)
        box.pack_start(scroll, True, True, 0)
        row = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        for title, action in (('Copy again', self.copy), ('Close', self.destroy)):
            b = Gtk.Button(label=title)
            b.connect('clicked', lambda _, a=action: a())
            row.add(b)
        box.add(row)
        self.add(box)
        self.connect('key-press-event', lambda _, e: e.keyval == Gdk.KEY_Escape and self.destroy())
        self.show_all()
        threading.Thread(target=lambda: GLib.idle_add(self.done, *read_text(picture)), daemon=True).start()

    def done(self, ok, words):
        if ok:
            self.view.get_buffer().set_text(words)
            mm.copy_text(words)
            self.status.set_text('Copied. Check it: small or fancy letters can be read wrongly.')
        else:
            self.status.set_text(words)
        return False

    def copy(self):
        buf = self.view.get_buffer()
        mm.copy_text(buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False))
        self.status.set_text('Copied.')

class Picker(Gtk.Window):
    """A still picture of the screen to drag a box on."""
    def __init__(self, shot, done):
        super().__init__(title='MM Screenshot area')
        self.shot, self.done, self.start, self.end = shot, done, None, None
        self.set_decorated(False)
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_keep_above(True)
        self.move(0, 0)
        self.set_size_request(shot.get_width(), shot.get_height())
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect('draw', self.draw)
        self.connect('button-press-event', self.press)
        self.connect('motion-notify-event', self.motion)
        self.connect('button-release-event', self.release)
        self.connect('key-press-event', lambda _, e: e.keyval == Gdk.KEY_Escape and Gtk.main_quit())
        self.show_all()
        Gdk.Display.get_default().get_default_seat().grab(
            self.get_window(), Gdk.SeatCapabilities.ALL, True,
            Gdk.Cursor.new_from_name(self.get_display(), 'crosshair'), None, None)

    def box(self):
        (x1, y1), (x2, y2) = self.start, self.end
        return int(min(x1, x2)), int(min(y1, y2)), int(abs(x2 - x1)), int(abs(y2 - y1))

    def draw(self, _, cr):
        Gdk.cairo_set_source_pixbuf(cr, self.shot, 0, 0)
        cr.paint()
        cr.set_source_rgba(0, 0, 0, 0.45)
        cr.paint()
        if self.start and self.end:
            Gdk.cairo_set_source_pixbuf(cr, self.shot, 0, 0)
            cr.rectangle(*self.box())
            cr.fill_preserve()
            cr.set_source_rgb(0.66, 0.6, 1.0)
            cr.set_line_width(3)
            cr.stroke()
        return True

    def press(self, _, e):
        if e.button != 1:
            Gtk.main_quit()
        self.start = self.end = (e.x, e.y)

    def motion(self, _, e):
        if self.start:
            self.end = (e.x, e.y)
            self.queue_draw()

    def release(self, _, e):
        if not self.start:
            return
        self.end = (e.x, e.y)
        x, y, w, h = self.box()
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.hide()
        self.rect = None
        if w < 8 or h < 8:                       # a click means the whole screen
            self.done(self.shot)
        else:
            x, y = max(0, x), max(0, y)
            self.rect = x, y, min(w, self.shot.get_width() - x), min(h, self.shot.get_height() - y)
            self.done(self.shot.new_subpixbuf(*self.rect))

class Editor(Gtk.Window):
    def __init__(self, picture):
        super().__init__(title='MM Screenshot')
        self.picture, self.marks, self.current, self.tool = picture, [], None, 'arrow'
        pw, ph = picture.get_width(), picture.get_height()
        area = Gdk.Display.get_default().get_monitor(0).get_workarea()
        self.scale = min(1.0, (area.width - 80) / pw, (area.height - 160) / ph)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, border_width=8)
        bar = Gtk.Box(spacing=6)
        first = None
        for key, title in (('arrow', 'Arrow'), ('box', 'Box'), ('pen', 'Pen'), ('hide', 'Hide')):
            b = Gtk.RadioButton.new_with_label_from_widget(first, title)
            b.set_mode(False)
            b.connect('toggled', lambda w, k=key: w.get_active() and setattr(self, 'tool', k))
            first = first or b
            bar.add(b)
        for title, action in (('Save', self.save), ('Copy', self.copy), ('Copy text', lambda: Words(self.result())),
                              ('Undo', self.undo)):
            b = Gtk.Button(label=title)
            b.connect('clicked', lambda _, a=action: a())
            bar.pack_end(b, False, False, 0)
        box.add(bar)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(int(pw * self.scale), int(ph * self.scale))
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                             | Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.area.connect('draw', self.draw)
        self.area.connect('button-press-event', self.press)
        self.area.connect('motion-notify-event', self.motion)
        self.area.connect('button-release-event', self.release)
        box.pack_start(self.area, False, False, 0)
        self.status = Gtk.Label(label='Drag on the picture to mark it.', xalign=0)
        box.add(self.status)
        self.add(box)
        self.connect('destroy', Gtk.main_quit)
        self.show_all()

    def point(self, e):
        ox = max(0, (self.area.get_allocated_width() - self.picture.get_width() * self.scale) / 2)
        return (e.x - ox) / self.scale, e.y / self.scale

    def press(self, _, e):
        p = self.point(e)
        self.current = [self.tool, p, p]

    def motion(self, _, e):
        if self.current:
            if self.current[0] == 'pen':
                self.current.append(self.point(e))
            else:
                self.current[2] = self.point(e)
            self.area.queue_draw()

    def release(self, _, e):
        if self.current:
            self.marks.append(self.current)
            self.current = None
            self.area.queue_draw()

    def undo(self):
        if self.marks:
            self.marks.pop()
            self.area.queue_draw()

    def paint(self, cr, marks):
        Gdk.cairo_set_source_pixbuf(cr, self.picture, 0, 0)
        cr.paint()
        cr.set_line_width(4)
        cr.set_line_cap(cairo.LineCap.ROUND)
        cr.set_line_join(cairo.LineJoin.ROUND)
        for tool, *points in marks:
            (x1, y1), (x2, y2) = points[0], points[-1]
            cr.set_source_rgb(0.95, 0.22, 0.25)
            if tool == 'hide':                   # solid, so nothing can be read back
                cr.set_source_rgb(0.08, 0.1, 0.12)
                cr.rectangle(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
                cr.fill()
            elif tool == 'box':
                cr.rectangle(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1))
                cr.stroke()
            elif tool == 'pen':
                cr.move_to(x1, y1)
                for p in points[1:]:
                    cr.line_to(*p)
                cr.stroke()
            else:
                a = math.atan2(y2 - y1, x2 - x1)
                cr.move_to(x1, y1)
                cr.line_to(x2, y2)
                for side in (2.6, -2.6):
                    cr.move_to(x2, y2)
                    cr.line_to(x2 + 18 * math.cos(a + side), y2 + 18 * math.sin(a + side))
                cr.stroke()

    def draw(self, _, cr):
        ox = max(0, (self.area.get_allocated_width() - self.picture.get_width() * self.scale) / 2)
        cr.translate(ox, 0)
        cr.scale(self.scale, self.scale)
        self.paint(cr, self.marks + ([self.current] if self.current else []))

    def result(self):
        w, h = self.picture.get_width(), self.picture.get_height()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        self.paint(cairo.Context(surface), self.marks)
        return Gdk.pixbuf_get_from_surface(surface, 0, 0, w, h)

    def copy(self):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_image(self.result())
        clip.store()
        self.status.set_text('Copied. Keep this window open until you have pasted it.')

    def save(self):
        folder = HOME + '/Pictures/Screenshots'
        os.makedirs(folder, exist_ok=True)
        path = '%s/Screenshot %s.png' % (folder, time.strftime('%Y-%m-%d %H%M%S'))
        self.result().savev(path, 'png', [], [])
        self.status.set_text('Saved to ' + path.replace(HOME, '~', 1))

def main():
    def grab():
        root = Gdk.get_default_root_window()
        shot = Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())
        def words(picture):
            Words(picture).connect('destroy', lambda *_: Gtk.main_quit())
        Picker(shot, words if '--text' in sys.argv else Editor)
        return False
    GLib.timeout_add(350, grab)                  # let the search window close first
    Gtk.main()

if __name__ == '__main__':
    main()
