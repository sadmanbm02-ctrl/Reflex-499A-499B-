"""A window whose buttons are only drawn, so no accessibility tree can see them (rung R3).

    python tests/canvas_app.py LOGFILE

Every click on a drawn button appends its name to LOGFILE.
"""

import sys
import tkinter as tk

root = tk.Tk()
root.title("Drawing board")
root.geometry("640x360+120+120")
canvas = tk.Canvas(root, bg="white", highlightthickness=0)
canvas.pack(fill="both", expand=True)


def button(name: str, x: int, y: int, colour: str) -> None:
    tag = name.replace(" ", "_")
    canvas.create_rectangle(x, y, x + 140, y + 48, fill=colour, outline="black", tags=tag)
    canvas.create_text(x + 70, y + 24, text=name, font=("Segoe UI", 14), tags=tag)
    canvas.tag_bind(tag, "<Button-1>", lambda _event: log(name))


def log(name: str) -> None:
    with open(sys.argv[1], "a", encoding="utf-8") as handle:
        handle.write(name + "\n")


button("Export", 60, 80, "#cfe3ff")
button("Export all", 260, 80, "#d9f2d0")
button("Delete", 460, 240, "#ffd6d6")
root.mainloop()
