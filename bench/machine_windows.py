"""
The test account on Windows: what ``bench/machine.py`` does on Ubuntu, with the means of Windows.

A class of its own, so that the tests of the Ubuntu side can never reach real windows here.
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

import psutil

from bench.machine import Machine, _my_processes, _until
from reflex.adapters import win32_windows
from reflex.baselines.vision_react import act, require_test_account

APPS = {"calculator": "calculator", "chrome": "browser", "edge": "browser",
        "explorer": "file explorer", "notepad": "text editor", "settings": "settings",
        "windowsterminal": "terminal"}
# These go on without a window, and would show at the next start what they showed before.
PROGRAMS = {"calculatorapp.exe", "chrome.exe", "msedge.exe", "notepad.exe", "systemsettings.exe",
            "windowsterminal.exe"}
# The Start menu, the search and the panels at the right edge.
MENUS = {"startmenuexperiencehost.exe", "searchhost.exe", "shellexperiencehost.exe",
         "shellhost.exe"}
TRACES = ("AppData/Roaming/Microsoft/Windows/PowerShell/PSReadLine",)
_STORE, _EDGE = "AppData/Local/Packages/Microsoft.", "AppData/Local/Microsoft/Edge/User Data/"
# shortcut: how a folder was sorted is in the registry and stays; put it back if a run changes it.
# The calculator is not here: with its "Settings" folder replaced it hangs until a sign-out.
APP_DATA = (_STORE + "WindowsNotepad_8wekyb3d8bbwe/LocalState",
            _STORE + "WindowsTerminal_8wekyb3d8bbwe/LocalState",
            _EDGE + "Default", _EDGE + "Local State")

SIZE = (1280, 800)  # bench/windows_account.py sets it


class WindowsMachine(Machine):
    apps, traces, app_data = APPS, TRACES, APP_DATA

    def __init__(self, *args) -> None:
        super().__init__(*args)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)  # the screen stays on

    def on_screen(self) -> None:
        """After "Switch user" or "Lock" the programs here go on, but without a screen to look at
        and to click on, so every run would fail."""
        # shortcut: a switch away and back within one run stays unseen; watch it if that happens.
        if _session() != ctypes.windll.kernel32.WTSGetActiveConsoleSessionId():
            raise RuntimeError("another account is on the screen: this run does not count")
        # Windows also hides the desktop while it asks for an administrator, for two minutes at
        # most. An agent can cause that, so it is waited for and the run counts.
        if not _until(_unlocked, 150):
            raise RuntimeError("the screen is locked: this run does not count")

    def reset(self) -> None:
        self.on_screen()
        with self.desk.physical():
            size = _size()
        if size != SIZE:
            raise RuntimeError(f"the screen is {size}, not {SIZE}: start the loop again")
        if _caps_lock():  # left on by a person or an agent, all that is typed comes out in capitals
            act(self.desk, {"action": "key", "key": "caps_lock"}, (0, 0))
            if not _until(lambda: not _caps_lock(), 2):
                raise RuntimeError("Caps Lock stays on")
        super().reset()

    def _put_back_app_data(self) -> None:
        """The calculator remembers its mode, and with "Graphing" nobody can multiply."""
        super()._put_back_app_data()
        self.adapter.clipboard_set("")
        self._open(["calculator"])

        def ready() -> bool:  # it copies its number; the modes without one say nothing
            if self.shown_by("calculator"):
                return True
            self._standard_mode()
            return False

        if not _until(ready, 15):
            raise RuntimeError("the calculator does not answer")
        self._standard_mode()
        self._close_apps()

    def _standard_mode(self) -> None:
        act(self.desk, {"action": "key", "key": "alt+1"}, (0, 0))
        time.sleep(0.3)

    def windows(self) -> list[dict[str, Any]]:
        """The windows of all Store apps belong to one program, which draws their frames."""
        return [{**w, "process": w["title"].lower()} if w["process"] == "applicationframehost"
                else w for w in win32_windows.listing()]

    def _close_apps(self) -> None:
        """Ask first: a browser that was ended says so at its next start, and folder windows
        belong to the program that is also the desktop, which must go on."""
        win32_windows.close(self.windows())
        _until(lambda: not self.windows(), 3)
        self._end({w["pid"] for w in self.windows() if w["process"] != "explorer"}
                  | _my_processes(PROGRAMS))

    def _menu_is_open(self) -> bool:
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(
            wintypes.HWND(self.desk.foreground()), ctypes.byref(pid))
        return pid.value > 0 and psutil.Process(pid.value).name().lower() in MENUS

    def _trash(self) -> list[str]:
        return [path.name for path in self._deleted()]

    def _deleted(self) -> list[Path]:
        """Every file in the Recycle Bin has a small file $I...: 28 bytes, then its old path."""
        bins = Path(os.environ["SystemDrive"] + "\\", "$Recycle.Bin")
        return [Path(p.read_bytes()[28:].decode("utf-16-le").rstrip("\0"))
                for p in bins.glob("*/$I*")]

    def _forget(self) -> None:
        super()._forget()
        # Every account may change folders like C:/Games. Emptying the bin would be for ever.
        if lost := [str(p) for p in self._deleted() if self.home not in p.parents]:
            raise RuntimeError(f"deleted outside of this account, put it back by hand: {lost}")
        _shell("SHEmptyRecycleBinW", None, None, 7)  # no question, no window, no sound
        _shell("SHAddToRecentDocs", 1, None)  # nothing given: forgets all recent files


def _session() -> int:
    number = wintypes.DWORD()
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(number))
    return number.value


def _size() -> tuple[int, int]:
    metric = ctypes.windll.user32.GetSystemMetrics
    return metric(0), metric(1)


def _caps_lock() -> bool:
    return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)


def _unlocked() -> bool:
    """The desktop that gets the keyboard can be opened only if it is the one of this account."""
    user32 = ctypes.WinDLL("user32")
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    desktop = user32.OpenInputDesktop(0, False, 1)  # 1: read its objects
    return bool(desktop and user32.CloseDesktop(desktop))


def _shell(name: str, *args) -> None:
    """These calls delete what a person did, so they check the account themselves."""
    require_test_account()
    getattr(ctypes.windll.shell32, name)(*args)
