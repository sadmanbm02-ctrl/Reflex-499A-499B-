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

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import psutil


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

    def app_names(self) -> list[str]:
        """App names apps.open understands for sure (others may work too).

        Given to the planner so a model says "text editor" rather than guessing
        an executable name that this machine does not have.
        """
        return sorted(APP_ALIASES)

    def user_folders(self) -> dict[str, Path]:
        """Where the standard folders (Desktop, Documents, ...) really are.

        Only folders that exist are returned. ``build_reflex`` keeps the ones
        that are not simply ``home/<name>``: on Windows with OneDrive backup the
        Desktop is ``~/OneDrive/Desktop``, and on Ubuntu the XDG folders can
        have other names. Without this, "the Desktop" would be a folder the
        user never sees.
        """
        return {}

    def a11y_tree(self, request: str, max_nodes: int = 150) -> dict[str, Any]:
        """Rung R2: {"window", "handle", "elements"} for the window the request is about."""
        raise NotAvailableYet("In-app control is not built for this system yet.")

    def ui_act(self, handle: Any, element: dict[str, Any], action: str,
               value: Any = None) -> dict[str, Any]:
        """Rung R2: do one action on a control; returns {"before", "after", "checked"}."""
        raise NotAvailableYet("In-app control is not built for this system yet.")

    def screenshot(self, window: str | None = None) -> bytes:
        """Screenshot for rung R3 - arrives in CSE499B."""
        raise NotAvailableYet("Vision fallback (R3) is planned for CSE499B.")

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
        for proc in _matching_processes(name):
            try:
                proc.terminate()
                closed.append(f"{proc.info['name']} (pid {proc.pid})")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return closed

    def is_app_running(self, name: str) -> bool:
        return any(True for _ in _matching_processes(name))

    @abstractmethod
    def open_path(self, path: str) -> None: ...

    @abstractmethod
    def open_url(self, url: str) -> None: ...

    # ------------------------------------------------------------------ #
    # Power, notifications, clipboard
    # ------------------------------------------------------------------ #
    @abstractmethod
    def lock_screen(self) -> None: ...

    @abstractmethod
    def notify(self, title: str, message: str) -> None: ...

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
    "terminal": ["wt", "cmd", "gnome-terminal", "ptyxis"],
}


def _matching_processes(name: str):
    """Yield psutil processes whose executable name matches ``name`` or an alias."""
    wanted = {n.lower() for n in APP_ALIASES.get(name.lower().strip(), [name.lower().strip()])}
    for proc in psutil.process_iter(["name"]):
        pname = (proc.info.get("name") or "").lower()
        stem = pname.removesuffix(".exe")
        if stem in wanted or pname in wanted:
            yield proc
