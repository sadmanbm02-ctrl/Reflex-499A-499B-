"""A small GTK editor for the Linux rung R2 test. Writes its state to the file in argv[1]."""

import json
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

GLib.set_prgname("reflextest")
window = Gtk.Window(title="notes - reflextest")
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
bold = Gtk.ToggleButton(label="Bold")
view = Gtk.TextView()
text = view.get_buffer()
text.set_text("First line of the test.\nSecond line stays plain.")
tag = text.create_tag("bold", weight=Pango.Weight.BOLD)
for widget in (bold, view):
    box.add(widget)
window.add(box)


def save(*_):
    lines = [n + 1 for n in range(text.get_line_count()) if text.get_iter_at_line(n).has_tag(tag)]
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump({"bold_lines": lines}, f)


def toggled(button):
    selection = text.get_selection_bounds()
    if selection:
        (text.apply_tag if button.get_active() else text.remove_tag)(tag, *selection)
    save()


bold.connect("toggled", toggled)
window.connect("destroy", Gtk.main_quit)
window.show_all()
save()
Gtk.main()
