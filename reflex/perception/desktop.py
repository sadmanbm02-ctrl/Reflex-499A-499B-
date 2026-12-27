"""
The few things rung R3 needs from a desktop: windows, pixels and the mouse. Windows and X11.

Handles are plain integers. Everything runs inside ``physical()``, so rectangles, screenshots
and the pointer all use real pixels whatever the display scaling is.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager, nullcontext

import psutil

from reflex.adapters.base import NotSupported
from reflex.perception.pick import TERMINAL_PROCESSES, pick_window

INSTALL = "Looking at the screen needs two extra packages: pip install -e \".[vision]\""


class _Desktop:
    def physical(self):
        return nullcontext()

    def grab(self, rect: tuple[int, int, int, int]) -> tuple[bytes, tuple[int, int]]:
        try:
            import mss
        except ImportError as exc:
            raise NotSupported(INSTALL) from exc
        left, top, width, height = rect
        try:
            with mss.MSS() as screen:
                shot = screen.grab({"left": left, "top": top, "width": width, "height": height})
                return shot.rgb, (shot.width, shot.height)
        except mss.exception.ScreenShotError as exc:
            raise NotSupported(f"I could not take a picture of the screen ({exc}).") from exc

    def screenshot(self) -> bytes:
        """Every monitor, as one PNG."""
        return self.picture()[0]

    def picture(self) -> tuple[bytes, tuple[int, int]]:
        try:
            import mss.tools
        except ImportError as exc:
            raise NotSupported(INSTALL) from exc
        try:
            with mss.MSS() as screen:
                shot = screen.grab(screen.monitors[0])
                return mss.tools.to_png(shot.rgb, shot.size), (shot.width, shot.height)
        except mss.exception.ScreenShotError as exc:
            raise NotSupported(f"I could not take a picture of the screen ({exc}).") from exc

    def _mouse(self):
        try:
            from pynput import mouse
        except ImportError as exc:
            raise NotSupported(INSTALL) from exc
        return mouse

    def move(self, x: int, y: int) -> None:
        self._mouse().Controller().position = (x, y)

    def position(self) -> tuple[int, int]:
        x, y = self._mouse().Controller().position
        return int(x), int(y)

    def click(self) -> None:
        """Left click where the pointer is."""
        mouse = self._mouse()
        mouse.Controller().click(mouse.Button.left)


def _clip(left: int, top: int, right: int, bottom: int, screen: tuple) -> tuple:
    """(left, top, width, height) of the part of the window that is on the screen."""
    sx, sy, sw, sh = screen
    left, top = max(left, sx), max(top, sy)
    width, height = min(right, sx + sw) - left, min(bottom, sy + sh) - top
    if width < 8 or height < 8:
        raise NotSupported("That window is off the screen or minimised.")
    return left, top, width, height


class WindowsDesktop(_Desktop):
    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self._ctypes, self._wintypes = ctypes, wintypes
        self._user32 = ctypes.windll.user32

    @contextmanager
    def physical(self):
        ctypes, set_context = self._ctypes, self._user32.SetThreadDpiAwarenessContext
        set_context.restype = ctypes.c_void_p
        set_context.argtypes = [ctypes.c_void_p]
        previous = set_context(ctypes.c_void_p(-4))  # per monitor, this thread only
        try:
            yield
        finally:
            if previous:
                set_context(previous)

    def window(self, request: str, handle: int | None) -> tuple[int, str]:
        """The window R2 already chose, or the one the request is about."""
        from reflex.perception import a11y_windows

        try:
            if handle is None:
                element = a11y_windows._target_window(request)
            else:
                element = a11y_windows._uia()[0].ElementFromHandle(handle)
            if a11y_windows._process_name(element.CurrentProcessId) in TERMINAL_PROCESSES:
                raise NotSupported("Reflex does not control terminals.")
            return element.CurrentNativeWindowHandle, element.CurrentName
        except (NotSupported, ImportError):
            raise
        except Exception as exc:  # COMError: it closed
            raise NotSupported("I could not find the window. Is it still open?") from exc

    def rect(self, handle: int) -> tuple[int, int, int, int]:
        ctypes = self._ctypes
        box = self._wintypes.RECT()
        # the visible frame: GetWindowRect also counts an invisible resize border
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(
                self._wintypes.HWND(handle), 9, ctypes.byref(box), ctypes.sizeof(box)):
            raise NotSupported("That window is not open any more.")
        screen = tuple(self._user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        return _clip(box.left, box.top, box.right, box.bottom, screen)

    def foreground(self) -> int | None:
        return self._user32.GetForegroundWindow() or None

    def activate(self, handle: int) -> bool:
        from reflex.perception import a11y_windows

        if self.foreground() == handle:
            return True
        try:
            a11y_windows._uia()[0].ElementFromHandle(handle).SetFocus()
        except Exception:  # not every window takes focus this way; checked below
            pass
        self._user32.SetForegroundWindow(handle)
        time.sleep(0.5)
        return self._user32.GetForegroundWindow() == handle

    def on_top(self, handle: int, x: int, y: int) -> bool:
        """Would a click at this point land in this window?"""
        hit = self._user32.WindowFromPoint(self._wintypes.POINT(x, y))
        return self._user32.GetAncestor(hit, 2) == handle  # 2 = the top-level window


class X11Desktop(_Desktop):
    def __init__(self) -> None:
        # not WAYLAND_DISPLAY: it can be set while Reflex really runs on an X server
        if os.environ.get("XDG_SESSION_TYPE") == "wayland":
            raise NotSupported("Looking at the screen does not work under Wayland. It needs an "
                               "X11 (Xorg) session.")
        try:
            from Xlib import X, display
            from Xlib.error import XError
        except ImportError as exc:
            raise NotSupported(INSTALL) from exc
        try:
            self._display = display.Display()
        except Exception as exc:
            raise NotSupported("There is no screen to look at (no X11 display).") from exc
        self._x, self._error = X, XError
        self._root = self._display.screen().root

    def _property(self, window, name: str):
        found = window.get_full_property(self._display.intern_atom(name), self._x.AnyPropertyType)
        return found.value if found else None

    def _window(self, handle: int):
        return self._display.create_resource_object("window", handle)

    def _pid(self, window) -> int | None:
        """The X server's own record of the process; Tk, for one, does not publish it."""
        from Xlib.ext import res

        if self._display.has_extension("X-Resource"):
            asked = [{"client": window.id, "mask": res.LocalClientPIDMask}]
            for found in self._display.res_query_client_ids(asked).ids:
                if found.value:
                    return int(found.value[0])
        said = self._property(window, "_NET_WM_PID")
        return None if said is None else int(said[0])

    def _windows(self) -> list[dict]:
        """Front to back, for ``pick_window``."""
        stacked = self._property(self._root, "_NET_CLIENT_LIST_STACKING")
        ids = list(stacked) if stacked is not None else [
            w.id for w in self._root.query_tree().children]  # no window manager
        active = self.foreground()
        out = []
        for handle in reversed(ids):
            try:
                window = self._window(handle)
                if window.get_attributes().map_state != self._x.IsViewable:
                    continue
                pid = self._pid(window)
                if pid is None:  # cannot tell whether it is a terminal: never a target
                    continue
                title = self._property(window, "_NET_WM_NAME") or window.get_wm_name() or ""
                out.append({"handle": int(handle), "pid": pid, "class": "",
                            "title": title.decode("utf-8", "replace")
                            if isinstance(title, bytes) else str(title),
                            "process": psutil.Process(pid).name().lower(),
                            "offscreen": False,
                            "active": active is None or int(handle) == active})
            except (self._error, psutil.Error):  # it closed while being read
                continue
        return out

    def window(self, request: str, handle: int | None) -> tuple[int, str]:
        windows = self._windows()
        if isinstance(handle, int):
            chosen = next((w for w in windows if w["handle"] == handle), None)
            if chosen is None:
                raise NotSupported("That window is not open any more.")
        else:  # R2's handle on Linux is an accessibility one, which X11 does not know
            same = [w for w in windows if handle and w["pid"] == handle[0]]
            chosen = pick_window(request, same or windows)
        if chosen["process"] in TERMINAL_PROCESSES:
            raise NotSupported("Reflex does not control terminals.")
        return chosen["handle"], chosen["title"]

    def rect(self, handle: int) -> tuple[int, int, int, int]:
        try:
            window = self._window(handle)
            size = window.get_geometry()
            corner = self._root.translate_coords(window, 0, 0)
        except self._error as exc:
            raise NotSupported("That window is not open any more.") from exc
        screen = self._root.get_geometry()
        return _clip(corner.x, corner.y, corner.x + size.width, corner.y + size.height,
                     (0, 0, screen.width, screen.height))

    def foreground(self) -> int | None:
        active = self._property(self._root, "_NET_ACTIVE_WINDOW")
        return int(active[0]) or None if active is not None else None

    def activate(self, handle: int) -> bool:
        from Xlib.protocol.event import ClientMessage

        try:
            window = self._window(handle)
            window.configure(stack_mode=self._x.Above)
            if self._property(self._root, "_NET_ACTIVE_WINDOW") is not None:
                self._root.send_event(
                    ClientMessage(window=window, data=(32, [2, self._x.CurrentTime, 0, 0, 0]),
                                  client_type=self._display.intern_atom("_NET_ACTIVE_WINDOW")),
                    event_mask=self._x.SubstructureRedirectMask | self._x.SubstructureNotifyMask)
            self._display.sync()
        except self._error:
            return False
        time.sleep(0.5)
        return True  # on_top() is the check that matters before a click

    def on_top(self, handle: int, x: int, y: int) -> bool:
        window = self._window(handle)  # a window manager wraps it in a frame: go up to the root
        while (parent := window.query_tree().parent) and parent.id != self._root.id:
            window = parent
        for top in reversed(self._root.query_tree().children):
            if top.get_attributes().map_state != self._x.IsViewable:
                continue
            box = top.get_geometry()
            if box.x <= x < box.x + box.width and box.y <= y < box.y + box.height:
                return top.id == window.id
        return False
