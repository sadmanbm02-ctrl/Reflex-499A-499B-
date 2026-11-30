"""
SandboxAdapter - a simulated operating system used by the demo, tests and
benchmark.

Why it exists: the CSE499A demo must show the whole pipeline working
(ladder, planner, executor, verification, undo, learning, safety) on *any*
machine, including GitHub's CI runners which have no speakers, screen or
desktop session. The sandbox keeps "system settings" (volume, dark mode, ...)
in a small JSON file and gives Reflex a private home folder, so nothing on
the real computer is touched.

Files are real files (inside the sandbox home); only the OS-level settings
are simulated. Read-only information (CPU, RAM, processes) is real data from
psutil.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from reflex.adapters.base import Adapter, NotSupported

# Starting state of the simulated machine.
DEFAULT_STATE: dict[str, Any] = {
    "volume": 50,
    "muted": False,
    "brightness": 70,
    "dark_mode": False,
    "wifi": True,
    "running_apps": [],
    "opened_paths": [],
    "opened_urls": [],
    "notifications": [],
    "clipboard": "",
    "locked": False,
}

# Apps the simulated machine "has installed".
INSTALLED_APPS = {
    "calculator",
    "text editor",
    "notepad",
    "firefox",
    "chrome",
    "vs code",
    "vscode",
    "file explorer",
    "files",
    "terminal",
    "libreoffice writer",
}


class SandboxAdapter(Adapter):
    name = "sandbox"

    def __init__(self, root: Path):
        self.root = Path(root)
        self.home = self.root / "home"
        self.home.mkdir(parents=True, exist_ok=True)
        self.state_file = self.root / "system_state.json"
        self._lock = threading.Lock()  # parallel steps may write at the same time
        if not self.state_file.exists():
            self._write(dict(DEFAULT_STATE))

    # -- tiny JSON "registry" -------------------------------------------------
    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        return {**DEFAULT_STATE, **data}

    def _write(self, data: dict[str, Any]) -> None:
        self.state_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _update(self, **changes: Any) -> None:
        with self._lock:
            data = self._read()
            data.update(changes)
            self._write(data)

    def state(self) -> dict[str, Any]:
        """Whole simulated state (used by the demo and the benchmark checkers)."""
        return self._read()

    def reset(self) -> None:
        self._write(dict(DEFAULT_STATE))

    # -- perception -------------------------------------------------------------
    def capabilities(self) -> set[str]:
        return {"volume", "mute", "brightness", "dark_mode", "wifi", "apps", "web",
                "lock", "notify", "clipboard", "files", "info"}

    def observe(self, scope: str = "summary") -> dict[str, Any]:
        s = self._read()
        return {
            "foreground_app": s["running_apps"][-1] if s["running_apps"] else None,
            "running_apps": s["running_apps"][-10:],
            "volume": s["volume"],
            "dark_mode": s["dark_mode"],
        }

    # -- settings ---------------------------------------------------------------
    def get_volume(self) -> int:
        return int(self._read()["volume"])

    def set_volume(self, level: int) -> None:
        self._update(volume=int(level))

    def get_muted(self) -> bool:
        return bool(self._read()["muted"])

    def set_muted(self, muted: bool) -> None:
        self._update(muted=bool(muted))

    def get_brightness(self) -> int:
        return int(self._read()["brightness"])

    def set_brightness(self, level: int) -> None:
        self._update(brightness=int(level))

    def get_dark_mode(self) -> bool:
        return bool(self._read()["dark_mode"])

    def set_dark_mode(self, enabled: bool) -> None:
        self._update(dark_mode=bool(enabled))

    def get_wifi(self) -> bool:
        return bool(self._read()["wifi"])

    def set_wifi(self, enabled: bool) -> None:
        self._update(wifi=bool(enabled))

    # -- apps -------------------------------------------------------------------
    def open_app(self, name: str) -> dict[str, Any]:
        key = name.lower().strip()
        if key not in INSTALLED_APPS:
            raise NotSupported(f"App '{name}' is not installed (sandbox).")
        with self._lock:
            data = self._read()
            if key not in data["running_apps"]:
                data["running_apps"].append(key)
            self._write(data)
        return {"app": key}

    def close_app(self, name: str) -> list[str]:
        key = name.lower().strip()
        with self._lock:
            data = self._read()
            if key not in data["running_apps"]:
                return []
            data["running_apps"].remove(key)
            self._write(data)
        return [key]

    def is_app_running(self, name: str) -> bool:
        return name.lower().strip() in self._read()["running_apps"]

    def open_path(self, path: str) -> None:
        with self._lock:
            data = self._read()
            data["opened_paths"].append(path)
            self._write(data)

    def open_url(self, url: str) -> None:
        with self._lock:
            data = self._read()
            data["opened_urls"].append(url)
            self._write(data)

    # -- power / notify / clipboard ----------------------------------------------
    def lock_screen(self) -> None:
        self._update(locked=True)

    def notify(self, title: str, message: str) -> None:
        with self._lock:
            data = self._read()
            data["notifications"].append({"title": title, "message": message})
            self._write(data)

    def clipboard_get(self) -> str:
        return str(self._read()["clipboard"])

    def clipboard_set(self, text: str) -> None:
        self._update(clipboard=str(text))

    def battery(self) -> dict[str, Any] | None:
        return {"percent": 80, "plugged_in": True}
