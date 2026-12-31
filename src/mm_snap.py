#!/usr/bin/env python3
"""Snap layouts.  mm_snap.py --pick shows them;  mm_snap.py left|right|... places the window in use."""
import os, sys
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Wnck', '3.0')
from gi.repository import Gtk, Gdk, GLib, Wnck

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_ui

T = 1 / 3
# name: (words, x, y, width, height) as parts of the free screen space
LAYOUTS = {'left': ('Left half', 0, 0, .5, 1), 'right': ('Right half', .5, 0, .5, 1),
           'top': ('Top half', 0, 0, 1, .5), 'bottom': ('Bottom half', 0, .5, 1, .5),
           'top-left': ('Top left', 0, 0, .5, .5), 'top-right': ('Top right', .5, 0, .5, .5),
           'bottom-left': ('Bottom left', 0, .5, .5, .5), 'bottom-right': ('Bottom right', .5, .5, .5, .5),
           'third-1': ('First third', 0, 0, T, 1), 'third-2': ('Middle third', T, 0, T, 1),
           'third-3': ('Last third', 2 * T, 0, T, 1), 'wide-left': ('Two thirds left', 0, 0, 2 * T, 1),
           'wide-right': ('Two thirds right', T, 0, 2 * T, 1), 'centre': ('Centre', .17, .1, .66, .8),
           'full': ('Whole screen', 0, 0, 1, 1)}

def target(screen):
    window = screen.get_active_window()
    if window and window.get_window_type() == Wnck.WindowType.NORMAL:
        return window
    for window in reversed(screen.get_windows_stacked()):
        if window.get_window_type() == Wnck.WindowType.NORMAL and not window.is_minimized() \
                and window.get_name() != 'Snap layouts':
            return window
    return None

def place(window, name):
    _, x, y, w, h = LAYOUTS[name]
    display = Gdk.Display.get_default()
    gx, gy, gw, gh = window.get_geometry()
    area = display.get_monitor_at_point(gx + gw // 2, gy + gh // 2).get_workarea()
    window.unmaximize()
    window.unmaximize_horizontally()
    window.unmaximize_vertically()
    left, top = area.x + round(area.width * x), area.y + round(area.height * y)
    wide, tall = round(area.width * w), round(area.height * h)
    cx, cy, cw, ch = window.get_client_window_geometry()
    if (gw, gh) != (cw, ch):                    # a title bar drawn by the window manager
        wide, tall = wide - (gw - cw), tall - (gh - ch)
    mask = Wnck.WindowMoveResizeMask
    window.set_geometry(Wnck.WindowGravity.NORTHWEST, mask.X | mask.Y | mask.WIDTH | mask.HEIGHT,
                        left, top, max(100, wide), max(80, tall))

class Picker(mm_ui.Window):
    def __init__(self, window):
        super().__init__('Snap layouts', 560, 340)
        self.window = window
        self.set_keep_above(True)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10, border_width=16, column_homogeneous=True)
        for n, (name, (words, x, y, w, h)) in enumerate(LAYOUTS.items()):
            picture = Gtk.DrawingArea()
            picture.set_size_request(80, 48)
            picture.connect('draw', self.draw, (x, y, w, h))
            press = Gtk.Button(tooltip_text=words)
            press.add(picture)
            press.connect('clicked', lambda _, name=name: self.choose(name))
            grid.attach(press, n % 5, n // 5, 1, 1)
        self.add(grid)

    def draw(self, area, cr, part):
        wide, tall = area.get_allocated_width(), area.get_allocated_height()
        x, y, w, h = part
        cr.set_source_rgba(1, 1, 1, 0.12)
        cr.rectangle(0, 0, wide, tall)
        cr.fill()
        cr.set_source_rgb(0.62, 0.66, 1.0)
        cr.rectangle(x * wide + 1, y * tall + 1, w * wide - 2, h * tall - 2)
        cr.fill()

    def choose(self, name):
        self.hide()
        if self.window:
            place(self.window, name)
            self.window.activate(Gtk.get_current_event_time())
        GLib.timeout_add(200, Gtk.main_quit)

def main(args):
    screen = Wnck.Screen.get_default()
    screen.force_update()
    window = target(screen)
    if args and args[0] in LAYOUTS:
        if window:
            place(window, args[0])
            Gdk.Display.get_default().sync()
        return
    lock = mm_ui.only_one('mm-snap')
    if lock:
        Picker(window).show_all()
        Gtk.main()

if __name__ == '__main__':
    main(sys.argv[1:])
