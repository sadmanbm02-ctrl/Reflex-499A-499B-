"""
The Adapter interface (proposal Appendix A.2, ``class Adapter(Protocol)``).

Design principle 4 of the proposal: "One core, two operating systems". The
ladder, planner, memory and safety code are OS-neutral; only these thin
adapters differ. Every OS-specific action (volume, dark mode, launching an
app, ...) is a method here, and each concrete adapter implements it with the
native route listed in proposal Table 5.

If an adapter cannot do something it raises ``NotSupported`` with a clear
message; the executor turns that into a failed step instead of crashing.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import psutil

from reflex import later


class NotSupported(RuntimeError):
    """Raised when an adapter cannot perform an action on this machine."""


class NotAvailableYet(NotSupported):
    """Raised for features scheduled for CSE499B (R2 accessibility tree, R3 vision)."""


class Adapter(ABC):
    """Base class for Windows, Linux and Sandbox adapters."""

    #: short name shown in ``reflex doctor`` ("windows", "linux", "sandbox")
    name: str = "base"

    # ------------------------------------------------------------------ #
    # Perception (A.2 contract)
    # ------------------------------------------------------------------ #
    def capabilities(self) -> set[str]:
        """Names of the things this adapter can do on this machine right now."""
        return set()

    def observe(self, scope: str = "summary") -> dict[str, Any]:
        """Structured state for the planner (cheap: no screenshots)."""
        return {}

    def facts(self, area: str) -> dict[str, Any]:
        """What the PC Doctor measures for "internet", "sound" or "slow"; reflex/checkup.py
        says what it means. Nothing is changed, and None means "could not be measured"."""
        raise NotSupported("Reflex cannot look for the cause of this on this system yet.")

    def app_names(self) -> list[str]:
        """App names apps.open understands for sure (others may work too).

        Given to the planner so a model says "text editor" rather than guessing
        an executable name that this machine does not have.
        """
        return sorted(APP_ALIASES)

    def has_app(self, name: str) -> bool:
        """Is there an app with exactly this name? Answers at once, so a "no" can also mean that
        nobody has looked yet."""
        return name.lower().strip() in self.app_names()

    def user_folders(self) -> dict[str, Path]:
        """Where the standard folders (Desktop, Documents, ...) really are.

        Only folders that exist are returned. ``build_reflex`` keeps the ones
        that are not simply ``home/<name>``: on Windows with OneDrive backup the
        Desktop is ``~/OneDrive/Desktop``, and on Ubuntu the XDG folders can
        have other names. Without this, "the Desktop" would be a folder the
        user never sees.
        """
        return {}

    def a11y_tree(self, request: str, max_nodes: int = 150,
                  app: set[str] | None = None) -> dict[str, Any]:
        """Rung R2: {"window", "handle", "elements"} for the window the request is about, or
        for a window of ``app`` (all names of that app)."""
        raise NotAvailableYet("In-app control is not built for this system yet.")

    def ui_act(self, handle: Any, element: dict[str, Any], action: str,
               value: Any = None) -> dict[str, Any]:
        """Rung R2: do one action on a control; returns {"before", "after", "checked"}."""
        raise NotAvailableYet("In-app control is not built for this system yet.")

    def screenshot(self) -> bytes:
        """The whole screen as a PNG file."""
        desktop = self.screen()
        with desktop.physical():
            return desktop.screenshot()

    def screen(self) -> Any:
        """Rung R3: the windows, pixels and mouse of this desktop (perception/desktop.py)."""
        raise NotAvailableYet("There is no screen to look at here.")

    # ------------------------------------------------------------------ #
    # System settings
    # ------------------------------------------------------------------ #
    @abstractmethod
    def get_volume(self) -> int: ...

    @abstractmethod
    def set_volume(self, level: int) -> None: ...

    @abstractmethod
    def get_muted(self) -> bool: ...

    @abstractmethod
    def set_muted(self, muted: bool) -> None: ...

    @abstractmethod
    def get_brightness(self) -> int: ...

    @abstractmethod
    def set_brightness(self, level: int) -> None: ...

    @abstractmethod
    def get_dark_mode(self) -> bool: ...

    @abstractmethod
    def set_dark_mode(self, enabled: bool) -> None: ...

    @abstractmethod
    def get_wifi(self) -> bool: ...

    @abstractmethod
    def set_wifi(self, enabled: bool) -> None: ...

    def get_proxy(self) -> bool:
        raise NotSupported("Reflex cannot change the proxy on this system yet.")

    def set_proxy(self, enabled: bool) -> None:
        """Use the proxy server that is stored in the settings, or not."""
        raise NotSupported("Reflex cannot change the proxy on this system yet.")

    def get_bluetooth(self) -> bool:
        raise NotSupported("Reflex cannot see a Bluetooth adapter here.")

    def set_bluetooth(self, enabled: bool) -> None:
        raise NotSupported("Reflex cannot see a Bluetooth adapter here.")

    def get_power_mode(self) -> str:
        """"saver", "balanced" or "performance"."""
        raise NotSupported("This computer has no power modes to choose from.")

    def set_power_mode(self, mode: str) -> None:
        raise NotSupported("This computer has no power modes to choose from.")

    # ------------------------------------------------------------------ #
    # Apps, files, web
    # ------------------------------------------------------------------ #
    @abstractmethod
    def open_app(self, name: str) -> dict[str, Any]: ...

    def close_app(self, name: str) -> list[str]:
        """Close every process whose name matches ``name``. Returns what was closed.

        psutil works the same on both systems, so this default is shared.
        """
        closed = []
        for proc in _matching_processes(self.process_names(name)):
            try:
                proc.terminate()
                closed.append(f"{proc.info['name']} (pid {proc.pid})")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return closed

    def windows(self) -> list[dict[str, str]]:
        """Open windows as {"title", "app"}."""
        raise NotSupported("Reflex cannot list the windows here.")

    def arrange(self, app: str, action: str) -> list[dict[str, Any]]:
        """Move or size the window of ``app`` ("all": every one). Returns how they were before."""
        raise NotSupported("Reflex cannot move windows here.")

    def restore_windows(self, before: list[dict[str, Any]]) -> None:
        raise NotSupported("Reflex cannot move windows here.")

    def is_app_running(self, name: str) -> bool:
        return any(True for _ in _matching_processes(self.process_names(name)))

    def process_names(self, name: str) -> set[str]:
        """The names that the processes of this app can have."""
        name = name.lower().strip()
        return set(APP_ALIASES.get(name, [name]))

    @abstractmethod
    def open_path(self, path: str) -> None: ...

    @abstractmethod
    def open_url(self, url: str) -> None: ...

    # ------------------------------------------------------------------ #
    # Power, notifications, clipboard
    # ------------------------------------------------------------------ #
    @abstractmethod
    def lock_screen(self) -> None: ...

    def sleep(self) -> None:
        raise NotSupported("Reflex cannot put this computer to sleep.")

    def power_off(self, restart: bool) -> None:
        """Shut down or restart now, without forcing apps to close."""
        raise NotSupported("Reflex cannot shut down this computer.")

    def start_later(self, due: float, action: str, text: str = "") -> dict[str, Any]:
        """Do ``action`` (remind, shut_down, restart) at ``due``, even after Reflex exits."""
        return later.start(due, action, text)

    def is_waiting(self, entry: dict[str, Any]) -> bool:
        return later.running(entry)

    def cancel_later(self, entry: dict[str, Any]) -> None:
        later.cancel(entry)

    @abstractmethod
    def notify(self, title: str, message: str) -> None: ...

    def remind(self, message: str) -> None:
        """A timer went off: a message that stays until it is seen."""
        self.notify("Reflex", message)

    @abstractmethod
    def clipboard_get(self) -> str: ...

    @abstractmethod
    def clipboard_set(self, text: str) -> None: ...

    def battery(self) -> dict[str, Any] | None:
        """Battery status via psutil (shared). ``None`` on desktops without a battery."""
        info = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if info is None:
            return None
        return {"percent": round(info.percent), "plugged_in": bool(info.power_plugged)}


# Common aliases so "chrome" finds "chrome.exe" and "text editor" finds gedit, etc.
#: Start menu entries that act as soon as they are opened, or run what they are given
ACTS_AT_ONCE = re.compile(
    r"uninst|remov|delet|reset|repair|restor|recover|clean|instal|setup|updat|restart|shut ?down|"
    r"\bstop|disabl|enabl|admin|regist|regedit|command|prompt|shell|termin|bash|cmd|script|\brun\b",
    re.IGNORECASE)

APP_ALIASES: dict[str, list[str]] = {
    "chrome": ["chrome", "google-chrome", "chromium"],
    "firefox": ["firefox"],
    "vs code": ["code"],
    "vscode": ["code"],
    "calculator": ["calc", "calculator", "gnome-calculator", "calculatorapp"],
    "text editor": ["notepad", "gedit", "gnome-text-editor"],
    "notepad": ["notepad"],
    "file explorer": ["explorer", "nautilus"],
    "files": ["explorer", "nautilus"],
    "terminal": ["wt", "cmd", "gnome-terminal", "gnome-terminal-server", "ptyxis"],
}


def _matching_processes(wanted: set[str]):
    """Yield psutil processes whose executable name is one of ``wanted`` (lower case)."""
    for proc in psutil.process_iter(["name"]):
        pname = (proc.info.get("name") or "").lower()
        stem = pname.removesuffix(".exe")
        if stem in wanted or pname in wanted:
            yield proc
