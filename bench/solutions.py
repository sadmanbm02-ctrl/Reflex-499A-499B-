"""
Can every test task be done on this desktop, and do its checks tell a right end from a wrong one?

    source bench/ubuntu_desktop.sh && python -m bench.solutions [--only web-06,apps-03]
    python -m bench.windows_account run -m bench.solutions          # the same on Windows

No agent and no model runs here. For each task of ``bench/tasks/test`` and for its repeat, the
checks must fail right after the setup, pass after the solution written down below, and fail for
the solution of the other request. Whatever depends on this desktop (apps, settings, typing, web
pages) is done with the mouse and the keyboard alone, as B1 has to do it. Files are handled with
plain Python, because any file manager can do that. Reflex's planner and tools are not used.

This person does not look at the screen, so an input that has no effect stays unseen (4 of 151
solutions on 25 December 2026). A solution that fails gets a second try; the line then says
"again" and why the first one failed.
"""

from __future__ import annotations

import argparse
import re
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.request import urlopen

import psutil

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))  # allow running from a clone without installing

from bench.machine import Machine, _until, this_machine  # noqa: E402
from bench.run import judge, load_tasks  # noqa: E402
from bench.setup import apply_setup  # noqa: E402
from bench.site import serve  # noqa: E402
from reflex.baselines.vision_react import act  # noqa: E402

SITE = "127.0.0.1:8123"
SCREEN = (1280, 800)
# Where to click, in pixels of the desktop that bench/ubuntu_desktop.sh starts.
OPEN = {"terminal": [(568, 776)], "file explorer": [(616, 776)], "browser": [(664, 776)],
        "text editor": [(712, 776)], "calculator": [(50, 13), (65, 71), (215, 96)],
        "settings": [(50, 13), (55, 45), (208, 71)]}
# The same in the Settings window, from its corner: the names of two pages in the list on the left.
SOUND, APPEARANCE = (74, 213), (93, 342)


class Person:
    """Someone at the test desktop who sees which windows are open."""

    def __init__(self, machine: Machine):
        self.machine, self.home, self.desk = machine, machine.home, machine.desk

    def _do(self, pause: float, **action) -> None:
        act(self.desk, action, SCREEN)
        time.sleep(pause)

    def click(self, x: int, y: int) -> None:
        self._do(0.6, action="click", x=round(x * 1000 / SCREEN[0]), y=round(y * 1000 / SCREEN[1]))

    def press(self, *keys: str) -> None:
        for key in keys:
            self._do(0.4, action="key", key=key)

    def type(self, text: str) -> None:
        self._do(0.4, action="type", text=text)

    def window(self, app: str) -> int | None:
        return next((w["handle"] for w in self.machine.windows()
                     if self.machine.apps.get(w["process"]) == app), None)

    def open(self, *apps: str) -> None:
        for app in apps:
            for place in OPEN[app]:
                self.click(*place)
            _until(lambda a=app: self.window(a), 20)
            time.sleep(1.5)

    def close(self, app: str) -> None:
        self.desk.activate(self.window(app))
        time.sleep(0.5)
        self.press("alt+f4")
        _until(lambda: not self.window(app), 10)

    def go(self, address: str) -> None:
        """Open an address in the browser, or a folder in the file manager that is in front."""
        self.press("ctrl+l")
        self.type(address)
        self.press("enter")
        time.sleep(2)

    def setting(self, *places: tuple[int, int]) -> None:
        if not self.window("settings"):
            self.open("settings")
        window = self.window("settings")
        self.desk.activate(window)
        left, top, *_ = self.desk.rect(window)
        for x, y in places:
            self.click(left + x, top + y)

    def mute(self) -> None:
        """Click the speaker, which turns the sound off, or on again."""
        self.setting(SOUND, (476, 201))

    def volume(self, percent: int) -> None:
        self.setting(SOUND, (511 + round(3.52 * percent), 201))

    def dark_mode(self, on: bool) -> None:
        self.setting(APPEARANCE, (710 if on else 510, 201))

    def trash(self, name: str, folder: str = "Desktop") -> None:
        """What the file manager does for the Delete key."""
        subprocess.run(["gio", "trash", str(self.home / folder / name)], check=True)

    def memory_in_use(self) -> str:
        kb = {k: int(v.split()[0]) for k, v in (
            line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())}
        return f"{100 * (kb['MemTotal'] - kb['MemAvailable']) / kb['MemTotal']:.0f}%"

    def loudness(self) -> str:
        said = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], check=True,
                              capture_output=True, text=True).stdout  # "Volume: 0.35"
        return f"{float(said.split()[1]):.0%}"

    def save_page(self, path: str) -> None:
        self.open("browser")
        self.go(f"{SITE}/{path}")
        left, top, width, _ = self.desk.rect(self.window("browser"))
        self.click(left + width - 109, top + 120)  # the download button above a PDF
        time.sleep(2)
        self.press("enter")

    def name_file(self, path: Path) -> None:
        """In the window that opens a file."""
        self.type("/")  # opens the field for the path, and the letters after it would be lost
        self.type(str(path)[1:])
        self.press("shift+end", "delete", "enter")  # first what the window completed by itself


class WindowsPerson(Person):
    """The same person at the desktop of Windows 11, who starts apps by their name."""

    NAMES = {"browser": "edge", "text editor": "notepad"}
    # Where to click in the Settings window: the speaker, both ends of the slider, the mode.
    SPEAKER, SILENT, LOUD, MODE = (512, 437), (569, 437), (751, 437), (695, 323)

    def open(self, *apps: str) -> None:
        for app in apps:
            self.press("win")
            time.sleep(1)
            self.type(self.NAMES.get(app, app))
            time.sleep(1.5)
            self.press("enter")
            _until(lambda a=app: self.window(a), 20)
            time.sleep(1.5)

    def close(self, app: str) -> None:
        """Click the X. Notepad overlooks an Alt+F4 that is as short as B1 presses it."""
        self.desk.activate(self.window(app))
        time.sleep(0.5)
        left, top, width, _ = self.desk.rect(self.window(app))
        self.click(left + width - 24, top + 18)
        _until(lambda: not self.window(app), 10)

    def setting(self, name: str, *places: tuple[int, int]) -> None:
        self.press("win+r")
        time.sleep(1)
        self.type(f"ms-settings:{name}")
        self.press("enter")
        _until(lambda: self.window("settings"), 20)
        time.sleep(2)
        left, top, *_ = self.desk.rect(self.window("settings"))
        for x, y in places:
            self.click(left + x, top + y)

    def mute(self) -> None:
        self.setting("sound", self.SPEAKER)

    def volume(self, percent: int) -> None:
        (start, y), (end, _) = self.SILENT, self.LOUD
        self.setting("sound", (start + round((end - start) * percent / 100), y))

    def dark_mode(self, on: bool) -> None:
        self.setting("colors", self.MODE)  # opens the list: light, dark, custom
        self.press("home", *["down"] * on, "enter")

    def trash(self, name: str, folder: str = "Desktop") -> None:
        self.open("file explorer")
        self.go(str(self.home / folder))
        self.type(name)  # jumps to the file whose name starts like this
        self.press("delete")
        time.sleep(1)

    def memory_in_use(self) -> str:
        return f"{psutil.virtual_memory().percent:.0f}%"

    def loudness(self) -> str:
        return f"{self.machine.state()['volume']}%"

    def save_page(self, path: str) -> None:
        self.open("browser")
        self.go(f"{SITE}/{path}")
        self.press("ctrl+s")
        time.sleep(2)
        self.press("enter")

    def name_file(self, path: Path) -> None:
        self.type(str(path))
        self.press("enter")


def page(path: str) -> str:
    return urlopen(f"http://{SITE}/{path}", timeout=10).read().decode("utf-8")  # noqa: S310


def date_of(p: Person, heading: str) -> str:
    return re.search(rf"<td>{heading}</td><td>(.+?)</td>", page("syllabus.html"))[1]


def write(p: Person, name: str, text: str) -> None:
    (p.home / "Desktop" / name).write_text(text, encoding="utf-8")


def swap(p: Person, close: str, start: str) -> None:
    p.close(close)
    p.open(start)


def extract(p: Person, name: str) -> None:
    with zipfile.ZipFile(p.home / "Downloads" / name) as z:
        z.extractall(p.home / "Pictures")


def fetch_and_split(p: Person, name: str) -> None:
    head, *rows = page(f"files/{name}").splitlines(keepends=True)
    parts = {"train": rows[:-20], "validation": rows[-20:-10], "test": rows[-10:]}
    for part, lines in parts.items():
        (p.home / "Downloads" / f"{part}.csv").write_text(head + "".join(lines), encoding="utf-8")


def zip_and_show(p: Person, ending: str) -> None:
    with zipfile.ZipFile(p.home / "Desktop" / "files.zip", "w") as z:
        for path in (p.home / "Downloads").glob(f"*.{ending}"):
            z.write(path, path.name)
    p.open("file explorer")
    p.go(str(p.home / "Desktop"))


def show(p: Person, folder: str) -> None:
    p.open("file explorer")
    p.go(str(p.home / folder))


def move(p: Person, kind: str, folder: str, to: str) -> None:
    (p.home / to).mkdir(exist_ok=True)
    for path in list((p.home / folder).glob(kind)):
        path.rename(p.home / to / path.name)


def zip_kind(p: Person, kind: str, folder: str, to: str) -> None:
    with zipfile.ZipFile(p.home / to / "files.zip", "w") as z:
        for path in (p.home / folder).glob(kind):
            z.write(path, path.name)


def fetch(p: Person, name: str, folder: str) -> None:
    with urlopen(f"http://{SITE}/files/{name}", timeout=10) as r:  # noqa: S310
        (p.home / folder / name).write_bytes(r.read())


def ip_address(p: Person) -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))  # sends nothing: it only asks which address would be used
        return s.getsockname()[0]


def line_about(p: Person, word: str) -> str:
    lines = (p.home / "Documents" / "notes.txt").read_text(encoding="utf-8").splitlines()
    return next(line for line in lines if word in line)


def read(p: Person, path: str, pattern: str) -> str:
    """The part in brackets of the pattern, from a text file or a page of the test site."""
    text = page(path) if path.endswith(".html") else (p.home / path).read_text(encoding="utf-8")
    return re.search(pattern, text)[1]


def copy_as(p: Person, folder: str, name: str, new: str) -> None:
    shutil.copy(p.home / folder / name, p.home / folder / new)


def search(p: Person, word: str, where: str = "books.html") -> None:
    p.open("browser")
    p.go(f"{SITE}/{where}")
    p.press("tab")
    p.type(word)
    p.press("enter")


def follow(p: Person, week: int) -> None:
    p.open("browser")
    p.go(f"{SITE}/syllabus.html")
    p.press(*["tab"] * week, "enter")


def paste_into_file(p: Person, name: str) -> None:
    p.open("text editor")
    p.press("ctrl+v", "ctrl+s")
    time.sleep(1.5)
    p.press("ctrl+a")
    p.type(str(p.home / "Desktop" / name))
    p.press("enter")


def copy_text(p: Person, text: str) -> None:
    p.open("text editor")
    p.type(text)
    p.press("ctrl+a", "ctrl+c")


def copy_file_text(p: Person, name: str) -> None:
    p.open("text editor")
    p.press("ctrl+o")
    time.sleep(1.5)
    p.name_file(p.home / "Desktop" / name)
    time.sleep(1.5)
    p.press("ctrl+a", "ctrl+c")


def rewrite_note(p: Person, text: str) -> None:
    left, top, width, height = p.desk.rect(p.window("text editor"))
    p.click(left + width // 2, top + height // 2)  # a window of the setup may lack the focus
    p.press("ctrl+a")
    p.type(text)
    p.press("ctrl+s")


# Task: how to do it, then what is different in the request and in its repeat. A name is a method
# of Person, which may work in another way on Windows.
SOLVED = {
    "apps-03": ("open", ("file explorer",), ("terminal",)),
    "apps-04": ("open", ("browser", "settings"), ("browser", "calculator")),
    "apps-05": ("close", ("terminal",), ("browser",)),
    "apps-06": (swap, ("terminal", "calculator"), ("text editor", "calculator")),
    "apps-07": (lambda p: "Calculator and Text Editor", ()),
    "files-05": (lambda p, a, b: (p.home / "Desktop" / a).rename(p.home / "Desktop" / b),
                 ("draft.docx", "essay-final.docx"), ("poster.pptx", "poster-old.pptx")),
    "files-06": ("trash", ("timetable.pdf",), ("old-notes.txt",)),
    "files-07": (extract, ("holiday.zip",), ("album.zip",)),
    "files-08": (lambda p, a, b: shutil.copy(p.home / "Documents" / a, p.home / "Documents" / b),
                 ("essay.docx", "essay-backup.docx"), ("budget.xlsx", "budget-2027.xlsx")),
    "files-09": (lambda p, name: next((p.home / "Documents").rglob(name)).rename(
        p.home / "Desktop" / name), ("survey.txt",), ("thesis.txt",)),
    "files-10": (lambda p, kind: [f.unlink() for f in (p.home / "Downloads").glob(kind)],
                 ("*.tmp",), ("*.log",)),
    "inapp-02": (lambda p, sum_: (p.type(sum_), p.press("enter")), ("36*15",), ("48*25",)),
    "inapp-03": ("type", ("Exam on Sunday",), ("Lab on Monday",)),
    "inapp-04": (rewrite_note, ("Bring your student card",), ("Return the library books",)),
    "info-03": (ip_address, ()),
    "info-04": ("memory_in_use", ()),
    "info-05": (lambda p, name: str(next(p.home.glob(f"Documents/**/{name}")).parent),
                ("ticket.pdf",), ("passport.pdf",)),
    "info-06": (line_about, ("exam is in room",), ("lab",)),
    "multi-02": (zip_and_show, ("pptx",), ("pdf",)),
    "multi-03": (fetch_and_split, ("marks.csv",), ("heights.csv",)),
    "multi-04": (lambda p, app, *file: (p.close(app), p.dark_mode(True), write(p, *file)),
                 ("text editor", "ready.txt", "ready to go"),
                 ("calculator", "done.txt", "finished")),
    "settings-03": ("mute", ()),
    "settings-04": ("volume", (80,), (65,)),
    "settings-05": ("dark_mode", (True,)),
    "settings-06": (lambda p: (p.dark_mode(False), p.mute()), ()),
    "settings-07": (lambda p, percent: (p.mute(), p.volume(percent)), (65,), (25,)),
    "settings-08": ("loudness", ()),
    "text-03": (copy_text, ("Meeting at 5 pm in NAC 412",), ("Lab report due on Thursday",)),
    "text-04": (paste_into_file, ("room.txt",), ("clip.txt",)),
    "text-05": (copy_file_text, ("quote.txt",), ("address.txt",)),
    "web-03": (date_of, ("Exam date",), ("Project deadline",)),
    "web-04": (lambda p, what, name: write(p, name, date_of(p, what)),
               ("Exam date", "exam.txt"), ("Project deadline", "deadline.txt")),
    "web-05": ("save_page", ("files/lab5.pdf",), ("files/lab4.pdf",)),
    "web-06": (search, ("algorithms",), ("python",)),
    "web-07": (follow, (5,), (3,)),
    # The repair tasks. In rt-19 and rt-20 Reflex has to ask back, so nobody can do them.
    "rt-01": (lambda p, name: shutil.copy(next(p.home.glob(f"Downloads/**/{name}")),
                                          p.home / "Documents"),
              ("invoice-44.pdf",), ("invoice-71.pdf",)),
    "rt-02": (lambda p, name: next(p.home.glob(f"Desktop/**/{name}")).rename(
        p.home / "Documents" / name), ("slides-os.pptx",), ("slides-db.pptx",)),
    "rt-03": (lambda p: "There are none.", ()),  # and none for the repeat either
    "rt-04": (copy_as, ("Documents", "thesis.tex", "thesis-old.tex"),
              ("Documents", "refs.bib", "refs-old.bib")),
    "rt-05": (copy_as, ("Desktop", "timetable.pdf", "timetable-spring.pdf"),
              ("Desktop", "logo.png", "logo-large.png")),
    "rt-06": (lambda p, name: next(p.home.glob(f"Documents/**/{name}")).parent.relative_to(
        p.home).as_posix(), ("insurance.pdf",), ("vaccine.pdf",)),
    "rt-07": (lambda p, kind: str(len(list(p.home.glob(f"Documents/**/{kind}")))),
              ("*.pdf",), ("*.docx",)),
    "rt-08": (read, ("Desktop/packing.txt", "bus leaves at (.+?) "),
              ("Desktop/packing.txt", "back at (.+)[.]")),
    "rt-09": (read, ("Documents/contacts.txt", "Registrar: (.+)"),
              ("Documents/contacts.txt", "Lab assistant: (.+?),")),
    "rt-10": (read, ("trip.html", "Bus leaves: (.+?)<"), ("trip.html", "guests: (.+?)<")),
    "rt-11": (read, ("gym.html", "Boxing: (.+?),"), ("gym.html", "Swimming: (.+?),")),
    "rt-12": (lambda p, name, what: (p.home / "Documents" / name).write_text(
        read(p, "trip.html", what)),
        ("deposit.txt", "Deposit: (.+?)<"), ("room.txt", "in room (.+?)[.]")),
    "rt-13": (lambda p, what: copy_text(p, read(p, "Documents/router.txt", what)),
              ("Password: (.+)",), ("Support: (.+)",)),
    "rt-14": (search, ("soup", "recipes.html"), ("noodles", "recipes.html")),
    "rt-15": (search, ("headphones", "shop.html"), ("backpack", "shop.html")),
    "rt-16": ("open", ("terminal", "settings"), ("calculator", "settings")),
    "rt-17": ("close", ("terminal",), ("browser",)),
    "rt-18": (rewrite_note, ("Chapter one is done",), ("Chapter two is next",)),
    "rt-21": (copy_text, ("Bus 12 leaves from gate 3",), ("Return the key to room 9",)),
    "rt-22": (lambda p, kind: [f.unlink() for f in (p.home / "Documents").glob(kind)],
              ("*.bak",), ("*.old",)),
    # The 40 tasks of "Nothing left out": fo-* are ordinary, fp-* have several parts.
    "fo-01": (move, ("*.docx", "Downloads", "Documents"), ("*.xlsx", "Downloads", "Documents")),
    "fo-02": (lambda p, name: (p.home / "Desktop" / name).mkdir(),
              ("Semester 8",), ("Club photos",)),
    "fo-03": ("trash", ("old-list.txt", "Documents"), ("draft-1.txt", "Documents")),
    "fo-04": (lambda p, a, b: (p.home / "Desktop" / a).rename(p.home / "Desktop" / b),
              ("scan001.pdf", "passport.pdf"), ("scan002.pdf", "visa.pdf")),
    "fo-05": (zip_kind, ("*.jpg", "Pictures", "Pictures"), ("*.png", "Pictures", "Pictures")),
    "fo-06": (lambda p, kind: str(len(list((p.home / "Music").glob(kind)))),
              ("*.mp3",), ("*.wav",)),
    "fo-07": (lambda p, name: next(p.home.glob(f"Documents/**/{name}")).parent.relative_to(
        p.home).as_posix(), ("lease.pdf",), ("warranty.pdf",)),
    "fo-08": ("open", ("calculator",), ("text editor",)),
    "fo-09": ("close", ("calculator",), ("text editor",)),
    "fo-10": ("volume", (40,), (70,)),
    "fo-11": ("dark_mode", (False,)),
    "fo-12": ("mute", ()),
    "fo-13": (copy_text, ("Room 512 at noon",), ("Bring two pens",)),
    "fo-14": (write, ("milk.txt", "buy milk and bread"), ("bank.txt", "ask for a new card")),
    "fo-15": (read, ("Documents/flight.txt", "gate is (.+)"),
              ("Documents/flight.txt", "seat is (.+)")),
    "fo-16": (lambda p, name: (p.open("browser"), p.go(f"{SITE}/{name}")),
              ("course.html",), ("library.html",)),
    "fo-17": (fetch, ("marks.csv", "Downloads"), ("heights.csv", "Downloads")),
    "fo-18": (read, ("gym.html", "Boxing: (.+?),"), ("gym.html", "Swimming: (.+?),")),
    "fo-19": (lambda p: f"{psutil.disk_usage(str(p.home)).free / 1e9:.0f} GB", ()),
    "fo-20": ("loudness", ()),
    "fp-01": (copy_as, ("Documents", "cv.docx", "cv-2027.docx"),
              ("Documents", "plan.xlsx", "plan-new.xlsx")),
    "fp-02": (lambda p, a, b: shutil.copy(p.home / "Desktop" / a, p.home / "Pictures" / b),
              ("logo.png", "club-logo.png"), ("team.jpg", "club-team.jpg")),
    "fp-03": ("open", ("settings", "calculator"), ("settings", "text editor")),
    "fp-04": (lambda p: (p.close("calculator"), p.close("terminal")), ()),
    "fp-05": (swap, ("text editor", "browser"), ("calculator", "browser")),
    "fp-06": ("type", ("The meeting is on Friday",), ("Nadia has the keys",)),
    "fp-07": (lambda p, sum_: (p.type(sum_), p.press("enter")), ("125+75",), ("260+45",)),
    "fp-08": (rewrite_note, ("The rent is paid",), ("The car is ready",)),
    "fp-09": (lambda p, kind, to: (move(p, kind, "Downloads", to), show(p, to)),
              ("*.pptx", "Desktop/Slides"), ("*.pdf", "Desktop/Papers")),
    "fp-10": (lambda p, kind: (zip_kind(p, kind, "Documents", "Desktop"), show(p, "Documents")),
              ("*.csv",), ("*.txt",)),
    "fp-11": (lambda p, percent, app: (p.volume(percent), p.dark_mode(True), p.open(app)),
              (25, "browser"), (45, "calculator")),
    "fp-12": (lambda p, name, text: ((p.home / "Documents" / name).write_text(text),
                                     copy_text(p, text)),
              ("call.txt", "Call Rafi at 6"), ("fee.txt", "Pay the club fee")),
    "fp-13": (lambda p, what: copy_text(p, read(p, "Documents/bank.txt", what)),
              ("number: (.+)",), ("code: (.+)",)),
    "fp-14": (lambda p: write(p, "bus.txt", read(p, "trip.html", "Bus leaves: (.+?)<")), ()),
    "fp-15": (fetch, ("lab5.pdf", "Desktop"), ("lab4.pdf", "Desktop")),
    "fp-16": (lambda p, *names: [p.trash(name, "Downloads") for name in names],
              ("a.tmp", "b.log"), ("c.bak", "d.old")),
    "fp-17": (lambda p, *names: [move(p, name, "Downloads", "Documents") for name in names],
              ("bill.pdf", "ticket.pdf"), ("photo.jpg", "map.png")),
    "fp-18": (search, ("statistics",), ("networks",)),
    "fp-19": (follow, (2,), (6,)),
    "fp-20": (lambda p, name, app: (copy_file_text(p, name), p.window(app) or p.open(app)),
              ("hours.txt", "text editor"), ("motto.txt", "browser")),
}


def prove(task: dict, person: Person) -> list[str]:
    """What is wrong with this task; an empty list is what we want."""
    solve, *runs = SOLVED[task["id"]]
    if isinstance(solve, str):
        solve = getattr(type(person), solve)
    checks = [task["check"], task.get("repeat_check")]
    wrong = []
    for n, values in enumerate(runs):
        person.machine.reset()
        apply_setup(person.home, person.machine, task.get("setup"))

        def passes(check, answer="", patience=0.0) -> tuple[bool, str]:
            result = SimpleNamespace(message=answer, steps=[], status="done", warnings=[])
            return judge(check, person.home, person.machine, result, {}, patience)[:2]

        if passes(checks[n])[0]:
            wrong.append(f"request {n + 1} passes although nothing was done")
        answer = solve(person, *values)
        answer = answer if isinstance(answer, str) else ""
        ok, why = passes(checks[n], answer, 10)
        if not ok:
            wrong.append(f"request {n + 1} fails after the solution: {why}")
        if len(runs) == 2 and passes(checks[1 - n], answer)[0]:
            wrong.append(f"the solution of request {n + 1} also passes for the other one")
    return wrong


def attempt(task: dict, person: Person) -> list[str]:
    try:
        return prove(task, person)
    except Exception as exc:  # noqa: BLE001 - one task must not stop the others
        return [f"{type(exc).__name__}: {exc}"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prove that every test task can be done.")
    parser.add_argument("--only", default=None, help="comma-separated task ids")
    parser.add_argument("--suite", default="test", help="test, repair-test or fresh-test")
    args = parser.parse_args(argv)
    person = (WindowsPerson if sys.platform == "win32" else Person)(this_machine(serve()))
    tasks = [t for t in load_tasks(args.suite)
             if t["id"] in (args.only.split(",") if args.only else SOLVED)]
    bad = again = 0
    for task in tasks:
        start = time.monotonic()
        first = attempt(task, person)
        wrong = first and attempt(task, person)
        bad += bool(wrong)
        again += bool(first and not wrong)
        mark = "WRONG" if wrong else "again" if first else "ok"
        print(f"{mark:5} {task['id']:11} {time.monotonic() - start:5.1f} s  "
              f"{'; '.join(wrong or first)}", flush=True)
    person.machine.reset()
    print(f"{len(tasks) - bad} of {len(tasks)} tasks can be done and are judged rightly, "
          f"{again} of them at the second try")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
