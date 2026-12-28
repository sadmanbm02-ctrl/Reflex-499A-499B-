"""
The real test machine of DeskBench-50: an account made only for the benchmark.

    python -m bench.machine --init     once, in the new account
    python -m bench.machine            show the state that the checkers see

``Machine`` offers what the runner, the setup and the checkers use of the sandbox (``state``,
``reset``, ``_update``), but reads and changes the real desktop. ``reset`` deletes files and ends
programs, so nothing here works outside the test account (``require_test_account``).
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))  # allow running from a clone without installing

from reflex.adapters.base import NotSupported  # noqa: E402
from reflex.baselines.vision_react import (  # noqa: E402
    ACCOUNT,
    MARKER,
    act,
    require_test_account,
)

FOLDERS = ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos")
LINKS = {"My Music", "My Pictures", "My Videos"}  # Windows keeps these in every Documents folder
START = {"volume": 50, "muted": False, "dark_mode": False, "clipboard": ""}
# What the user did last: an agent must not see the files of the run before.
TRACES = (".local/share/Trash", ".local/share/recently-used.xbel", ".bash_history")
# What the apps remember: settings, the last page, the history, how a folder was sorted. Every run
# starts with the same copy of it. ubuntu_desktop.sh deletes all of it when it starts the desktop.
APP_DATA = (".config/dconf", ".config/google-chrome-for-testing/Default", ".config/gtk-3.0",
            ".config/libreoffice", ".config/nautilus", ".config/pavucontrol.ini",
            ".local/share/gvfs-metadata", ".local/share/nautilus",
            ".local/share/org.gnome.TextEditor")
CLEAN = ".cache/bench-clean"
# These hold it in memory and would write the old state back: the program and its systemd service.
KEEPERS = {"dconf-service": "dconf", "gvfsd-metadata": "gvfs-metadata"}
# The name that a task uses for the program that owns a window.
APPS = {"gnome-calculator": "calculator", "gnome-text-editor": "text editor",
        "nautilus": "file explorer", "gnome-terminal-server": "terminal",
        "gnome-control-center": "settings", "chrome": "browser", "chromium": "browser",
        "soffice.bin": "libreoffice writer", "thunar": "file explorer"}
# The programs of the desktop itself, which go on. Thunar opens, renames and deletes for the icons.
SHELL = {"xfce4-panel", "xfdesktop", "xfwm4", "wrapper-2.0", "xfce4-notifyd", "xfsettingsd",
         "thunar"}
# Their windows (program, title) that are always there. Any other one was opened by somebody.
DESKTOP = {("xfce4-panel", "xfce4-panel"), ("xfdesktop", "Desktop")}


class Machine:
    apps, traces, app_data = APPS, TRACES, APP_DATA

    def __init__(self, adapter, home: Path, opened_urls: list[str] | None = None):
        """``opened_urls``: the growing list from ``bench.site.serve``."""
        require_test_account()
        self.adapter, self.home = adapter, home
        self.opened_urls = [] if opened_urls is None else opened_urls
        self.keep = set(json.loads((home / MARKER).read_text(encoding="utf-8"))["keep"])
        self.desk = adapter.screen()
        self.session: set[int] | None = None  # the programs of the desktop itself

    def windows(self) -> list[dict[str, Any]]:
        """App windows as the window manager lists them. Not asked through the accessibility
        code of Reflex, which is under test."""
        return [w for w in self.desk._windows() if (w["process"], w["title"]) not in DESKTOP]

    def state(self) -> dict[str, Any]:
        """The same keys as ``SandboxAdapter.state``, for what this machine has."""
        windows = [(self.apps.get(w["process"], w["process"]), w["title"])
                   for w in self.windows()]
        volume = self.adapter.get_volume()
        return {"volume": volume,
                "muted": self.adapter.get_muted() or volume == 0,  # what GNOME Settings shows then
                "dark_mode": self.adapter.get_dark_mode(),
                "clipboard": self.adapter.clipboard_get(),
                "running_apps": sorted({app for app, _ in windows}),
                "opened_paths": [title for app, title in windows if app == "file explorer"],
                "opened_urls": list(self.opened_urls),
                "trash": self._trash()}

    def _trash(self) -> list[str]:
        return [p.name for p in (self.home / TRACES[0] / "files").glob("*")]

    def shown_by(self, app: str) -> str:
        """The text that an app shows, read as a person would: its window in front, then Ctrl+C."""
        window = next((w for w in self.windows()
                       if self.apps.get(w["process"]) == app), None)
        if window is None:
            return ""
        self.desk.activate(window["handle"])
        for key in ("ctrl+a", "ctrl+c") if app == "text editor" else ("ctrl+c",):
            act(self.desk, {"action": "key", "key": key}, (0, 0))
            time.sleep(0.3)
        return self.adapter.clipboard_get().strip()

    def _update(self, **state: Any) -> None:
        for key, value in state.items():
            if key == "running_apps":
                self._open(value)
            elif key == "opened_paths":
                for rel in value:
                    self.adapter.open_path(self.home / rel)
                    if not _until(lambda n=Path(rel).name: any(
                            n in w["title"] for w in self.windows()), 30):
                        raise RuntimeError(f"{rel} did not open")
            elif key == "clipboard":
                self.adapter.clipboard_set(value)
            elif key in START:
                getattr(self.adapter, f"set_{key}")(value)
            else:
                raise NotSupported(f"This machine has no '{key}' to set up.")

    def _open(self, apps: list[str]) -> None:
        for app in apps:  # one by one: of two Store apps at once Windows sometimes drops one
            self.adapter.open_app(app)
            if not _until(lambda app=app: app in self.state()["running_apps"], 30):
                raise RuntimeError(f"{app} did not open, only {self.state()['running_apps']}")

    def reset(self) -> None:
        """Back to the start: no apps, empty folders, volume 50, light mode, empty clipboard."""
        if self.session is None:
            self._close_apps()  # left by a run that was interrupted
            # Every app was open once before the first run. So the services it starts belong to
            # the desktop, and no agent pays for reading the app from the disk.
            self._open(sorted(set(self.apps.values())))
            self._close_apps()
            self.session = _my_processes()
        self._close_apps()
        self._close_menus()
        if not _until(lambda: not self.windows(), 5):
            raise RuntimeError(f"still open: {self.windows()}")
        for folder in FOLDERS:
            path = self.home / folder
            path.mkdir(exist_ok=True)
            if path.resolve() != self.home.resolve() / folder:  # a link would lead out of here
                raise PermissionError(f"{folder} is not a normal folder of this account.")
            for child in path.iterdir():
                if child.name not in LINKS:
                    _remove(child)
        for child in self.home.iterdir():
            if not child.name.startswith(".") and child.name not in {*FOLDERS, *self.keep}:
                _remove(child)
        self._forget()
        self._put_back_app_data()
        self.opened_urls.clear()
        self._update(**START)

    def on_screen(self) -> None:
        """Stops the benchmark if nobody could see or use this desktop (only Windows needs it)."""

    def _close_apps(self) -> None:
        """All that no desktop needs. Before that is known: the programs that have a window."""
        self._end(({w["pid"] for w in self.windows()} if self.session is None
                   else _my_processes() - self.session) - _my_processes(SHELL))
        for window in self.windows():
            self._ask_to_close(window["handle"])

    def _ask_to_close(self, handle: int) -> None:
        """Like a click on the X in its title bar."""
        from Xlib import X
        from Xlib.protocol.event import ClientMessage

        display, root = self.desk._display, self.desk._root
        root.send_event(ClientMessage(window=self.desk._window(handle), data=(32, [0, 2, 0, 0, 0]),
                                      client_type=display.intern_atom("_NET_CLOSE_WINDOW")),
                        event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        display.flush()

    def _close_menus(self) -> None:
        """An open menu of the desktop outlives every app and takes all keys of the next run."""
        def closed() -> bool:
            if not self._menu_is_open():
                return True
            act(self.desk, {"action": "key", "key": "esc"}, (0, 0))
            return False

        if not _until(closed, 5):
            raise RuntimeError("a menu of the desktop stays open")

    def _menu_is_open(self) -> bool:
        """While one is open, nobody else gets the keyboard."""
        from Xlib import X

        display, root = self.desk._display, self.desk._root
        got = root.grab_keyboard(False, X.GrabModeAsync, X.GrabModeAsync, X.CurrentTime)
        if got == X.GrabSuccess:
            display.ungrab_keyboard(X.CurrentTime)
            display.sync()
        return got != X.GrabSuccess

    def _forget(self) -> None:
        for trace in self.traces:
            _remove(self.home / trace)

    def _put_back_app_data(self) -> None:
        _keepers("stop")
        clean = self.home / CLEAN
        first = not clean.exists()
        for name in self.app_data:
            source, target = self.home / name, clean / name
            if not first:
                source, target = target, source
                _remove(target)
            if source.is_dir():
                shutil.copytree(source, target, symlinks=True)
            elif source.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        _keepers("reset-failed")  # systemd starts a service only 5 times in 10 s
        # An app that asked for a service while it was being ended waits for two minutes, and D-Bus
        # lets everyone else wait too (clicks on the panel did nothing). Running again ends that.
        _keepers("start")

    def _end(self, pids: set[int]) -> None:
        processes = []
        for pid in pids:
            try:
                processes.append(psutil.Process(pid))
                processes[-1].terminate()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        for process in psutil.wait_procs(processes, timeout=2)[1]:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                continue


def _keepers(verb: str) -> None:
    if sys.platform == "linux":
        subprocess.run(["systemctl", "--user", verb, *KEEPERS.values()], capture_output=True,
                       check=verb == "start")


def _my_processes(names: set[str] | None = None) -> set[int]:
    me = getpass.getuser()
    return {p.pid for p in psutil.process_iter(["username", "name"])
            if (p.info["username"] or "").split("\\")[-1] == me and p.pid != os.getpid()
            and (names is None or p.info["name"].lower() in names)}


def _until(true, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def _remove(path: Path, tries: int = 50) -> None:
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            shutil.rmtree(path)
    except PermissionError:  # on Windows a file stays locked just after its program has ended
        if tries == 1:
            raise
        time.sleep(0.1)
        _remove(path, tries - 1)


def init(home: Path) -> None:
    """Mark this account as the test account. Only a new one: every run empties its folders."""
    if getpass.getuser() != ACCOUNT or home.name != ACCOUNT:
        raise PermissionError(f"Make a new account called '{ACCOUNT}' and run this there.")
    used = [str(p) for f in FOLDERS if (home / f).is_dir() for p in (home / f).iterdir()
            if p.name not in {"desktop.ini", *LINKS} and p.suffix != ".lnk"]  # by Windows
    if used:
        raise PermissionError(f"This account is in use, it has files: {used[:3]}")
    keep = [p.name for p in home.iterdir() if not p.name.startswith(".") and p.name not in FOLDERS]
    (home / ".cache").mkdir(exist_ok=True)  # the runs and the clean app data go there
    (home / MARKER).write_text(json.dumps({"keep": keep}), encoding="utf-8")


def this_machine(opened_urls: list[str] | None = None) -> Machine:
    """The desktop of the test account that this runs in."""
    from reflex.adapters import get_adapter

    kind = Machine
    if sys.platform == "win32":
        from bench.machine_windows import WindowsMachine as kind
    return kind(get_adapter(None), Path.home(), opened_urls)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The real test machine of DeskBench-50.")
    parser.add_argument("--init", action="store_true", help="mark this new account as disposable")
    args = parser.parse_args(argv)
    if args.init:
        init(Path.home())
        print(f"Ready. Every benchmark run deletes the files of the account '{ACCOUNT}'.")
        return 0
    require_test_account()
    print(json.dumps(this_machine().state(), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
