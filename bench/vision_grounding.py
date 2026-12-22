"""Can the local vision model find a control? Windows only. Opens its own neutral windows, keeps
the screenshots in memory, closes what it opened.

    python -m bench.vision_grounding [model]     (notes: docs/499B/results/vision-grounding.md)
"""

import ctypes
import os
import random
import subprocess
import sys
import tempfile
import time

import mss

from reflex.perception import a11y_windows as a11y
from reflex.perception.screen import locate, ollama_asker


def top_windows() -> dict:
    uia, lib = a11y._uia()
    found = uia.GetRootElement().FindAll(lib.TreeScope_Children, uia.CreateTrueCondition())
    elements = [found.GetElement(i) for i in range(found.Length)]
    return {e.CurrentNativeWindowHandle: e for e in elements if e.CurrentName}


def controls(window, rect) -> list:
    """(name, role, box inside the window) for the named controls with a unique name."""
    items = []
    for element, item in a11y._walk(window):
        r = element.CurrentBoundingRectangle
        w, h = r.right - r.left, r.bottom - r.top
        inside = rect.left <= r.left and r.right <= rect.right \
            and rect.top <= r.top and r.bottom <= rect.bottom
        if item["role"] not in ("Document", "Edit") and inside and 8 <= w <= 500 and 8 <= h <= 200:
            items.append((item["name"][:60], item["role"].lower(),
                          (r.left - rect.left, r.top - rect.top, w, h)))
    names = [i[0] for i in items]
    return [i for i in items if names.count(i[0]) == 1]


def open_and_capture(folder: str) -> list:
    user32 = ctypes.windll.user32
    apps = [("Calculator", ["calc.exe"]), ("Character Map", ["charmap.exe"]),
            ("Paint", ["mspaint.exe"]), ("Explorer", ["explorer.exe", folder]),
            ("Reflex", [sys.executable, "-m", "reflex", "gui"])]
    data, opened = [], []
    with mss.MSS() as grab:
        for label, command in apps:
            before = set(top_windows())
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            new = []
            for _ in range(40):
                time.sleep(0.25)
                new = [(h, w) for h, w in top_windows().items() if h not in before]
                if new:
                    break
            if not new:
                print(label, "opened no new window (already open?); skipped")
                continue
            time.sleep(2.5)
            handle, window = new[0]
            opened.append((label, handle, process))
            window.SetFocus()
            user32.SetForegroundWindow(handle)
            time.sleep(0.8)
            if user32.GetForegroundWindow() != handle:
                print(label, "could not be brought to the front; skipped")
                continue
            rect = window.CurrentBoundingRectangle
            shot = grab.grab({"left": rect.left, "top": rect.top,
                              "width": rect.right - rect.left, "height": rect.bottom - rect.top})
            data.append((label, shot, controls(window, rect)))
    for label, handle, process in opened:  # only what this script opened
        user32.PostMessageW(handle, 0x0010, 0, 0)  # WM_CLOSE
        if label in ("Character Map", "Reflex"):
            time.sleep(0.5)
            process.terminate()
    return data


def main(model: str) -> None:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # physical pixels
    ask = ollama_asker("http://127.0.0.1:11434", model, timeout=300)
    random.seed(7)
    with tempfile.TemporaryDirectory(prefix="reflex-vis-", ignore_cleanup_errors=True) as folder:
        for name in ("lecture-notes.txt", "budget.csv", "poster.png", "report.pdf"):
            with open(os.path.join(folder, name), "w") as handle:
                handle.write("x")
        data = open_and_capture(folder)
    there = hit = absent = false = 0
    times = []
    for label, shot, items in data:
        present = {name for name, _, _ in items}
        others = sorted({(n, r) for other, _, rest in data if other != label
                         for n, r, _ in rest if n not in present})
        for name, role, (x, y, w, h) in random.sample(items, min(12, len(items))):
            start = time.perf_counter()
            point = locate(shot.rgb, shot.size, f'"{name}" {role}', ask)
            times.append(time.perf_counter() - start)
            there += 1
            hit += bool(point) and x <= point[0] <= x + w and y <= point[1] <= y + h
        for name, role in random.sample(others, min(6, len(others))):
            absent += 1
            false += locate(shot.rgb, shot.size, f'"{name}" {role}', ask) is not None
        print(f"{label}: {shot.width}x{shot.height}, so far {hit}/{there} right, "
              f"{false}/{absent} false")
    print(f"{model}: right {hit}/{there}, false {false}/{absent}, "
          f"median {sorted(times)[len(times) // 2]:.2f}s per control")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "lfm3-vl:2b")
