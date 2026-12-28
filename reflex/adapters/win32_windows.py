"""Find, move and size the windows of other programs (user32). Windows only."""

from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from typing import Any

import psutil

from reflex.adapters.base import APP_ALIASES, NotSupported
from reflex.perception.pick import APP_ALIASES as PROCESS_NAMES
from reflex.perception.pick import SKIP_CLASSES

SHOW = {"maximize": 3, "minimize": 6, "restore": 9}
_DESKTOP = SKIP_CLASSES - {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"}


class _Placement(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("show", wintypes.UINT),
                ("min", wintypes.POINT), ("max", wintypes.POINT), ("normal", wintypes.RECT)]


class _Monitor(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("whole", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi")
_CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_user32.EnumWindows.argtypes = [_CALLBACK, wintypes.LPARAM]
_user32.MonitorFromWindow.restype = wintypes.HMONITOR
_user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_Monitor)]
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
for _name in ("GetWindowPlacement", "SetWindowPlacement"):
    getattr(_user32, _name).argtypes = [wintypes.HWND, ctypes.POINTER(_Placement)]


def _text(call, hwnd) -> str:
    buffer = ctypes.create_unicode_buffer(512)
    call(wintypes.HWND(hwnd), buffer, 512)
    return buffer.value


def app_of(process: str, title: str) -> str:
    if process == "applicationframehost":  # it draws the frame of every Store app
        return title.rsplit(" - ", 1)[-1].lower()
    return PROCESS_NAMES.get(process, process)


def listing() -> list[dict[str, Any]]:
    """The windows a person would see on the taskbar, front to back."""
    out: list[dict[str, Any]] = []

    def visit(hwnd, _param):
        hidden = wintypes.DWORD()  # a window of a suspended app is "visible" but cloaked
        _dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(hidden), 4)
        tool = _user32.GetWindowLongW(wintypes.HWND(hwnd), -20) & 0x80  # floating tool windows
        title = _text(_user32.GetWindowTextW, hwnd)
        if (not _user32.IsWindowVisible(wintypes.HWND(hwnd)) or hidden.value or tool or not title
                or _text(_user32.GetClassNameW, hwnd) in _DESKTOP):
            return True
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        try:
            process = psutil.Process(pid.value).name().lower().removesuffix(".exe")
        except psutil.Error:
            process = ""
        out.append({"handle": hwnd, "pid": pid.value, "title": title,
                    "process": app_of(process, title)})
        return True

    _user32.EnumWindows(_CALLBACK(visit), 0)
    return out


def windows_of(app: str, windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The windows of this app: its process has the name, or the title ends with it."""
    names = {app, *APP_ALIASES.get(app, [])}
    return [w for w in windows
            if names & {w["process"], w["title"].rsplit(" - ", 1)[-1].lower()}]


def close(windows: list[dict[str, Any]]) -> list[str]:
    """Close them the way their X does, so an app can still ask about unsaved work."""
    for w in windows:
        _user32.PostMessageW(wintypes.HWND(w["handle"]), 0x10, 0, 0)  # WM_CLOSE
    return [w["title"] for w in windows]


def find(app: str, windows: list[dict[str, Any]]) -> dict[str, Any]:
    """The window ``app`` names. Never a guess: no match is an error."""
    name = re.sub(r"^(?:the|my)\s+|\s+(?:window|app)$", "", app.lower().strip())
    if found := windows_of(name, windows):
        return found[0]
    for w in windows:
        if name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", w["title"].lower()):
            return w
    raise NotSupported(f"There is no open window of '{app}'.")


def _placement(hwnd) -> _Placement:
    place = _Placement(length=ctypes.sizeof(_Placement))
    if not _user32.GetWindowPlacement(wintypes.HWND(hwnd), ctypes.byref(place)):
        raise NotSupported("That window is not open any more.")
    return place


def _half(hwnd, side: str) -> None:
    """Fill the left or right half of the screen the window is on."""
    handle = wintypes.HWND(hwnd)
    info = _Monitor(cbSize=ctypes.sizeof(_Monitor))
    _user32.GetMonitorInfoW(_user32.MonitorFromWindow(handle, 2), ctypes.byref(info))
    outer, seen = wintypes.RECT(), wintypes.RECT()
    _user32.GetWindowRect(handle, ctypes.byref(outer))
    # the frame counts an invisible border, which would leave a gap between two halves
    _dwm.DwmGetWindowAttribute(handle, 9, ctypes.byref(seen), ctypes.sizeof(seen))
    work, half = info.work, (info.work.right - info.work.left) // 2
    left = work.left + (half if side == "right" else 0) - (seen.left - outer.left)
    top = work.top - (seen.top - outer.top)
    right = (work.left + half if side == "left" else work.right) + outer.right - seen.right
    bottom = work.bottom + outer.bottom - seen.bottom
    # keep the order and the focus, and do not wait for a program that hangs
    if not _user32.SetWindowPos(handle, None, left, top, right - left, bottom - top, 0x4014):
        raise NotSupported("Windows did not let Reflex move that window (it may run as "
                           "administrator).")


def _done(hwnd, action: str) -> bool:
    handle = wintypes.HWND(hwnd)
    if action == "minimize":
        return bool(_user32.IsIconic(handle))
    if action == "maximize":
        return bool(_user32.IsZoomed(handle))
    if action == "focus":
        return _user32.GetForegroundWindow() == hwnd
    return not _user32.IsIconic(handle) and not _user32.IsZoomed(handle)


def arrange(app: str, action: str) -> list[dict[str, Any]]:
    from reflex.perception.desktop import WindowsDesktop

    windows = listing()
    if app.lower().strip() == "all":
        if action != "minimize":
            raise NotSupported("All windows at once can only be minimised.")
        chosen = [w for w in windows if not _user32.IsIconic(wintypes.HWND(w["handle"]))]
    else:
        chosen = [find(app, windows)]
    desktop, before = WindowsDesktop(), []
    with desktop.physical():
        for w in chosen:
            hwnd = w["handle"]
            old = _placement(hwnd)
            if action == "focus":
                if _user32.IsIconic(wintypes.HWND(hwnd)):
                    _user32.ShowWindowAsync(wintypes.HWND(hwnd), SHOW["restore"])
                    time.sleep(0.2)
                desktop.activate(hwnd)
            else:
                _user32.ShowWindowAsync(wintypes.HWND(hwnd), SHOW.get(action, SHOW["restore"]))
            deadline = time.perf_counter() + 2
            while not _done(hwnd, action) and time.perf_counter() < deadline:
                time.sleep(0.02)
            if not _done(hwnd, action):
                if len(chosen) > 1:
                    continue
                raise NotSupported(f"'{w['title'][:60]}' did not follow. It may run as "
                                   "administrator, or have a question open.")
            if action in ("left", "right"):
                _half(hwnd, action)
            before.append({"handle": hwnd, "title": w["title"], "show": old.show,
                           "normal": [old.normal.left, old.normal.top, old.normal.right,
                                      old.normal.bottom]})
    return before


def restore(before: list[dict[str, Any]]) -> None:
    from reflex.perception.desktop import WindowsDesktop

    with WindowsDesktop().physical():  # the numbers were read in real pixels
        for old in before:
            place = _placement(old["handle"])  # an error if it was closed
            place.show, place.normal = old["show"], wintypes.RECT(*old["normal"])
            _user32.SetWindowPlacement(wintypes.HWND(old["handle"]), ctypes.byref(place))
