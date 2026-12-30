#!/usr/bin/env python3
"""Clipboard history in its own small window (Super+V)."""
import fcntl, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib, Pango
import mm_common as mm

class Picker(Gtk.Window):
    def __init__(self):
        super().__init__(title='Clipboard history')
        self.set_default_size(480, 460)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        css = Gtk.CssProvider()
        css.load_from_data(b'window.mm-clip, .mm-clip list { background: #0d1820; color: #eef6f8; }'
                           b'.mm-clip row { border-radius: 12px; padding: 9px 12px; } .mm-clip row:selected '
                           b'{ background: #24464f; } .mm-clip entry { background: #14232d; color: #ffffff; '
                           b'border-radius: 12px; } .mm-clip label { color: #eef6f8; }')
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.get_style_context().add_class('mm-clip')
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=12)
        self.add(self.box)
        self.connect('destroy', Gtk.main_quit)
        self.connect('key-press-event', self.key)
        self.focused = False                    # close on clicking away, not on a passing flicker
        self.connect('focus-in-event', lambda *_: setattr(self, 'focused', True))
        self.connect('focus-out-event', lambda *_: GLib.timeout_add(250, self.left) and False)
        self.fill_window()
        self.show_all()
        self.present_with_time(Gtk.get_current_event_time())

    def left(self):
        if self.focused and self.get_window() and not self.is_active():
            self.destroy()
        return False

    def fill_window(self):
        for child in self.box.get_children():
            child.destroy()
        if not mm.extras()['clipboard']:
            self.box.add(Gtk.Label(label='Clipboard history is off.\nWhat you copy from now on can be kept '
                                         'on this PC, including private text.', wrap=True, margin=30))
            on = Gtk.Button(label='Switch it on', halign=Gtk.Align.CENTER)
            on.connect('clicked', lambda *_: (mm.set_extras(clipboard=True), mm.ensure_helper(), self.destroy()))
            self.box.add(on)
            return
        mm.ensure_helper()                      # in case nothing is collecting
        self.entry = Gtk.SearchEntry(placeholder_text='Search what you copied')
        self.entry.connect('search-changed', lambda *_: self.fill_list())
        self.entry.connect('activate', lambda *_: self.choose(self.list.get_selected_row()))
        self.box.add(self.entry)
        self.list = Gtk.ListBox()
        self.list.connect('row-activated', lambda _, row: self.choose(row))
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.list)
        self.box.pack_start(scroll, True, True, 0)
        self.box.add(Gtk.Label(label='Enter copies it, then paste with Ctrl+V. Esc closes.', xalign=0))
        self.fill_list()

    def fill_list(self):
        for row in self.list.get_children():
            row.destroy()
        want = self.entry.get_text().lower()
        found = [c for c in mm.clips() if want in c.lower()]
        for text in found:
            row = Gtk.ListBoxRow()
            row.text = text
            row.add(Gtk.Label(label=' '.join(text.split())[:300], xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              max_width_chars=50))
            self.list.add(row)
        if not found:
            row = Gtk.ListBoxRow(selectable=False, activatable=False)
            row.add(Gtk.Label(label='Nothing here yet. Copy some text, then press Super+V again.' if not want
                              else 'No match.', wrap=True, margin=20))
            self.list.add(row)
        self.list.show_all()
        if found:
            self.list.select_row(self.list.get_row_at_index(0))

    def choose(self, row):
        if row is not None and hasattr(row, 'text'):
            mm.copy_text(row.text)
            self.destroy()

    def key(self, _, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down) and mm.extras()['clipboard']:
            row = self.list.get_selected_row()
            index = (row.get_index() if row else 0) + (1 if event.keyval == Gdk.KEY_Down else -1)
            other = self.list.get_row_at_index(max(0, index))
            if other and other.get_selectable():
                self.list.select_row(other)
                other.grab_focus()
                self.entry.grab_focus_without_selecting()
            return True
        return False

def main():
    os.makedirs(mm.HOME + '/.cache', exist_ok=True)
    lock = open(mm.HOME + '/.cache/mm-clip.lock', 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return                                       # already open
    Picker()
    Gtk.main()

if __name__ == '__main__':
    main()
