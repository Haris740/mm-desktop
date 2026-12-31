#!/usr/bin/env python3
"""Small tools.  mm_handy.py colour | ruler | resize WIDTH files... | convert png|jpg files..."""
import math, os, sys
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_common as mm
import mm_ui

def note(words):
    try:
        import subprocess
        subprocess.Popen(['notify-send', 'MM Desktop', words])
    except OSError:
        print(words)

class Screen(Gtk.Window):
    """A still picture of the screen to point at or measure on."""
    def __init__(self, ruler):
        super().__init__(title='MM Handy', type=Gtk.WindowType.POPUP)
        self.ruler, self.start, self.end, self.mouse = ruler, None, None, (0, 0)
        self.set_app_paintable(True)                      # or GTK paints its background over the picture
        root = Gdk.get_default_root_window()
        self.picture = Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())
        self.resize(root.get_width(), root.get_height())
        self.move(0, 0)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect('draw', self.draw)
        self.connect('button-press-event', self.press)
        self.connect('button-release-event', self.release)
        self.connect('motion-notify-event', self.motion)
        self.connect('key-press-event', lambda _, e: e.keyval == Gdk.KEY_Escape and Gtk.main_quit())
        self.show_all()
        GLib.timeout_add(100, self.grab)

    def grab(self):
        seat = Gdk.Display.get_default().get_default_seat()
        seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True,
                  Gdk.Cursor.new_from_name(self.get_display(), 'crosshair'), None, None)
        return False

    def at(self, x, y):
        x = max(0, min(self.picture.get_width() - 1, int(x)))
        y = max(0, min(self.picture.get_height() - 1, int(y)))
        offset = y * self.picture.get_rowstride() + x * self.picture.get_n_channels()
        return '#%02x%02x%02x' % tuple(self.picture.get_pixels()[offset:offset + 3])

    def label(self, cr, words, x, y):
        cr.select_font_face('Ubuntu', 0, 1)
        cr.set_font_size(15)
        wide = cr.text_extents(words).x_advance
        x = x + 18 if x + wide + 40 < self.picture.get_width() else x - wide - 30
        y = y + 34 if y + 50 < self.picture.get_height() else y - 20
        cr.set_source_rgba(0.08, 0.09, 0.2, 0.94)
        cr.rectangle(x - 8, y - 19, wide + 16, 28)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x, y)
        cr.show_text(words)

    def draw(self, _, cr):
        Gdk.cairo_set_source_pixbuf(cr, self.picture, 0, 0)
        cr.paint()
        x, y = self.mouse
        if not self.ruler:
            colour = self.at(x, y)
            cr.arc(x, y - 44, 22, 0, 2 * math.pi)
            cr.set_source_rgb(*(v / 255 for v in bytes.fromhex(colour[1:])))
            cr.fill_preserve()
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(3)
            cr.stroke()
            self.label(cr, colour + '  ·  click to copy', x, y)
        elif self.start:
            (ax, ay), (bx, by) = self.start, self.end or self.mouse
            cr.set_source_rgb(0.66, 0.6, 1.0)
            cr.set_line_width(2)
            cr.rectangle(min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))
            cr.stroke()
            cr.move_to(ax, ay)
            cr.line_to(bx, by)
            cr.stroke()
            self.label(cr, '%d × %d px  ·  %d px' % (abs(bx - ax), abs(by - ay), math.hypot(bx - ax, by - ay)), bx, by)
        else:
            self.label(cr, 'Drag to measure  ·  Esc closes', x, y)

    def press(self, _, e):
        if e.button != 1:
            return Gtk.main_quit()
        if self.ruler:
            self.start, self.end = (e.x, e.y), None
        else:
            colour = self.at(e.x, e.y)
            mm.copy_text(colour)
            note('%s copied' % colour)
            Gtk.main_quit()

    def release(self, _, e):
        if self.ruler and self.start:
            self.end = (e.x, e.y)
            self.queue_draw()

    def motion(self, _, e):
        self.mouse = (e.x, e.y)
        self.queue_draw()

def fresh(path, ending, kind):
    """A new name next to the original; nothing is ever written over."""
    base, n = os.path.splitext(path)[0], 2
    name = '%s-%s.%s' % (base, ending, kind)
    while os.path.exists(name):
        name, n = '%s-%s-%d.%s' % (base, ending, n, kind), n + 1
    return name

def save(picture, path, kind):
    if kind == 'jpg' and picture.get_has_alpha():        # JPEG has no see-through: put it on white
        picture = picture.composite_color_simple(picture.get_width(), picture.get_height(),
                                                 GdkPixbuf.InterpType.BILINEAR, 255, 8, 0xffffff, 0xffffff)
    keys, values = (['quality'], ['92']) if kind == 'jpg' else ([], [])
    picture.savev(path, 'jpeg' if kind == 'jpg' else 'png', keys, values)

def pictures(job, value, paths):
    """Returns the new files."""
    made = []
    for path in paths:
        try:
            picture = GdkPixbuf.Pixbuf.new_from_file(path)
            picture = picture.apply_embedded_orientation() or picture
        except GLib.Error:
            continue
        ext = os.path.splitext(path)[1].lower()
        if job == 'resize':
            width = int(value)
            if picture.get_width() <= width:
                continue
            picture = picture.scale_simple(width, max(1, round(picture.get_height() * width / picture.get_width())),
                                           GdkPixbuf.InterpType.HYPER)
            kind = 'jpg' if ext in ('.jpg', '.jpeg') else 'png'
            out = fresh(path, '%dpx' % width, kind)
        else:
            kind, out = value, fresh(path, 'copy', value)
        save(picture, out, kind)
        made.append(out)
    return made

def main(args):
    if args[:1] in (['colour'], ['ruler']):
        Screen(args[0] == 'ruler')
        Gtk.main()
    elif len(args) > 2 and (args[0] == 'resize' and args[1].isdigit() or args[0] == 'convert' and args[1] in ('png', 'jpg')):
        made = pictures(args[0], args[1], args[2:])
        note('%d new picture%s made' % (len(made), '' if len(made) == 1 else 's') if made
             else 'Nothing to do: not a picture, or already that small')
    else:
        print(__doc__)

if __name__ == '__main__':
    main(sys.argv[1:])
