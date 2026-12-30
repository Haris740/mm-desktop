#!/usr/bin/env python3
"""Emoji and symbols (Super+.): search, press Enter, then paste."""
import os, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gtk, Gdk, GLib
import mm_common as mm
import mm_ui
from mm_ui import label

RECENT = mm.HOME + '/.config/mm-emoji.json'
EMOJI = ((0x1F600, 0x1F64F), (0x1F900, 0x1F9FF), (0x1F300, 0x1F5FF), (0x1F680, 0x1F6FF), (0x1FA70, 0x1FAFF),
         (0x2600, 0x27BF), (0x2B50, 0x2B55))
SYMBOLS = ('₹$€£¥¢©®™°±×÷≈≠≤≥∞√∑π∆µΩαβθλ½⅓¼¾²³‰•·…—–‘’“”«»§¶†‡←↑→↓↔↕⇒⇔✓✔✗✘★☆●○■□▲▼◆◇♠♣♥♦♪♫')
ALIASES = {'😂': 'lol laugh haha', '🤣': 'lol rofl laugh', '❤': 'love heart', '👍': 'yes ok like thumbs up',
           '👎': 'no dislike thumbs down', '🙏': 'thanks please namaste pray', '🔥': 'fire lit hot',
           '🎉': 'party congrats celebrate', '😭': 'cry sad', '😍': 'love crush', '😊': 'smile happy',
           '🤔': 'think hmm', '😎': 'cool', '💯': 'hundred perfect', '₹': 'rupee inr money'}

def catalogue():
    """[(character, words to search by)]"""
    out = []
    for first, last in EMOJI:
        for code in range(first, last + 1):
            char = chr(code)
            name = unicodedata.name(char, '')
            if name and not 0x1F3FB <= code <= 0x1F3FF:
                out.append((char, name.lower() + ' ' + ALIASES.get(char, '')))
    for char in SYMBOLS:
        out.append((char, unicodedata.name(char, '').lower() + ' ' + ALIASES.get(char, '')))
    return out

class Picker(mm_ui.Window):
    def __init__(self):
        super().__init__('Emoji and symbols', 500, 440, escape=False)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=10)
        self.add(box)
        self.entry = Gtk.SearchEntry(placeholder_text='Search: heart, party, arrow, rupee…')
        box.add(self.entry)
        self.store = Gtk.ListStore(str, str, str)                  # markup, words, character
        probe = self.create_pango_layout('')
        everything = catalogue()
        names = dict(everything)
        recent = [(c, names[c]) for c in mm.read_json(RECENT, []) if c in names]
        for char, words in recent + [e for e in everything if e not in recent]:
            probe.set_text(char, -1)
            if probe.get_unknown_glyphs_count() == 0:               # only what this PC can draw
                self.add_item(char, words)
        self.shown = self.store.filter_new()
        self.shown.set_visible_func(self.matches)
        self.view = Gtk.IconView(model=self.shown, columns=-1, item_width=38, activate_on_single_click=True)
        self.view.set_markup_column(0)
        self.view.set_tooltip_column(1)
        self.view.connect('item-activated', lambda v, path: self.choose(self.shown[path][2]))
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(self.view)
        box.pack_start(scroll, True, True, 0)
        box.add(label('Click or press Enter to copy, then paste with Ctrl+V.', 'dim'))
        self.entry.connect('search-changed', lambda *_: self.search())
        self.entry.connect('activate', lambda *_: self.first())
        self.connect('key-press-event', lambda _, e: e.keyval == Gdk.KEY_Escape and (self.destroy() or True))
        self.show_all()
        self.entry.grab_focus()
        self.present_with_time(Gtk.get_current_event_time())

    def add_item(self, char, words):
        self.store.append(['<span size="xx-large">%s</span>' % GLib.markup_escape_text(char), words, char])

    def matches(self, model, at, _):
        want = self.entry.get_text().lower().split()
        if not want:
            return True
        return all(any(w.startswith(part) for w in model[at][1].split()) for part in want)

    def search(self):
        self.shown.refilter()

    def first(self):
        if len(self.shown):
            self.choose(self.shown[0][2])

    def choose(self, char):
        mm.copy_text(char)
        recent = mm.read_json(RECENT, [])
        mm.write_json(RECENT, ([char] + [c for c in recent if c != char])[:24])
        self.destroy()

def main():
    lock = mm_ui.only_one('mm-emoji')
    if not lock:
        return
    Picker()
    Gtk.main()

if __name__ == '__main__':
    main()
