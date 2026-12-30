"""The shared look of MM's small windows."""
import fcntl, os
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

CSS = b'''
window.mm, .mm viewport, .mm list, .mm treeview.view, .mm flowbox { background-color: #0d1820; color: #eef6f8; }
.mm label, .mm checkbutton, .mm radiobutton { color: #eef6f8; }
.mm .dim { color: #92abb6; }
.mm .big { font-size: 20px; font-weight: bold; }
.mm button { background: #1c303c; color: #eef6f8; border: 1px solid #2b4350; border-radius: 12px;
             box-shadow: none; text-shadow: none; }
.mm button:hover { background: #274250; }
.mm button:checked, .mm button.on { background: #7fd8d0; color: #0d1820; }
.mm button:checked label, .mm button.on label { color: #0d1820; }
.mm button:disabled label { color: #5c737e; }
.mm entry { background: #14232d; color: #ffffff; border-radius: 12px; }
.mm iconview { background-color: #0d1820; color: #eef6f8; }
.mm iconview:selected { background-color: #24464f; border-radius: 8px; }
.mm row:selected, .mm treeview.view:selected { background-color: #24464f; color: #ffffff; }
.mm treeview.view header button { background: #14232d; border-radius: 0; }
.mm notebook header { background: #0a1218; }
.mm notebook tab { padding: 8px 16px; }
.mm notebook stack { background: #0d1820; }
.mm progressbar trough { background: #14232d; min-height: 8px; }
.mm progressbar progress { background: #7fd8d0; min-height: 8px; }
.mm .card { background: #14232d; border-radius: 16px; padding: 12px; }
.mm .emoji { font-size: 24px; background: transparent; border: none; padding: 2px; }
'''

_provider = None

def style():
    global _provider
    if not _provider:
        _provider = Gtk.CssProvider()
        _provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), _provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

class Window(Gtk.Window):
    """A dark window that quits the program when closed."""
    def __init__(self, title, width, height, escape=True):
        super().__init__(title=title)
        style()
        self.get_style_context().add_class('mm')
        self.set_default_size(width, height)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect('destroy', lambda *_: Gtk.main_quit())
        if escape:
            self.connect('key-press-event',
                         lambda _, e: self.destroy() or True if e.keyval == Gdk.KEY_Escape else False)

def label(text, kind=None, **more):
    made = Gtk.Label(label=text, xalign=0, **more)
    if kind:
        made.get_style_context().add_class(kind)
    return made

def button(title, action, **more):
    made = Gtk.Button(label=title, **more)
    made.connect('clicked', lambda *_: action())
    return made

def confirm(parent, title, note, yes='Yes'):
    d = Gtk.MessageDialog(transient_for=parent, modal=True, text=title)
    d.get_style_context().add_class('mm')
    d.format_secondary_text(note)
    d.add_buttons('Cancel', Gtk.ResponseType.CANCEL, yes, Gtk.ResponseType.OK)
    answer = d.run() == Gtk.ResponseType.OK
    d.destroy()
    return answer

def only_one(name):
    """A lock file for 'one copy at a time'; None if another copy holds it."""
    os.makedirs(os.path.expanduser('~/.cache'), exist_ok=True)
    handle = open(os.path.expanduser('~/.cache/%s.lock' % name), 'a+')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle
