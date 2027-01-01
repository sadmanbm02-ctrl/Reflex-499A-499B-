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
import os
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
    "bluetooth": False,
    "power_mode": "balanced",
    "asleep": False,
    "waiting": [],  # timers and shutdowns that were asked for
    "window_actions": {},  # app -> the last thing done to its window
    # What the PC Doctor looks at: a test or a demo makes a fault by changing these.
    "cable": False,
    "network": True,  # with the Wi-Fi on, it is connected to a network
    "internet": True,
    "names": True,  # names of websites are found (DNS)
    "sign_in": False,  # the network wants a sign-in first
    "proxy": "",
    "proxy_on": False,
    "proxy_answers": True,
    "proxy_script": "",
    "speaker": "Speakers",
    "plugged_in": True,
    "load": {},  # running app -> [its part of the processor, its part of the memory]
    "disk_free": 0.5,
    # The simulated open document (rung R2).
    "document_lines": ["Reflex project notes", "Second line."],
    "document_selected_line": 0,
    "document_first_line_bold": False,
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
        # Parallel steps read and write the state at the same time. Every read
        # and write holds this lock (re-entrant, so _update can call _read).
        self._lock = threading.RLock()
        if not self.state_file.exists():
            self._write(dict(DEFAULT_STATE))

    # -- rung R2: one simulated text editor ------------------------------------
    def a11y_tree(self, request: str, max_nodes: int = 150,
                  app: set[str] | None = None) -> dict[str, Any]:
        state = self._read()
        if app and not any(self.is_app_running(name) for name in app):
            raise NotSupported(f"I could not find an open {min(app)} window.")
        bold = state["document_selected_line"] == 1 and state["document_first_line_bold"]
        elements = [
            {"id": "e1", "role": "Document", "name": "Text editor", "text": True},
            {"id": "e2", "role": "Button", "name": "Bold", "on": bold, "safe": True},
            {"id": "e3", "role": "Button", "name": "Delete all"},
        ]
        return {"window": "notes - Text editor (simulated)", "handle": 1, "elements": elements}

    def ui_act(self, handle: Any, element: dict[str, Any], action: str,
               value: Any = None) -> dict[str, Any]:
        with self._lock:
            state = self._read()
            name = element["name"]
            if action == "select_line" and 1 <= int(value) <= len(state["document_lines"]):
                state["document_selected_line"] = int(value)
                before, after = "", state["document_lines"][int(value) - 1]
            elif action == "click" and name == "Bold" and state["document_selected_line"] == 1:
                before = state["document_first_line_bold"]
                after = state["document_first_line_bold"] = bool(value)
                self._write(state)
                return {"before": before, "after": after, "checked": True,
                        "pressed": before != after}
            elif action == "click" and name == "Delete all":
                before, after = state["document_lines"], []
                state["document_lines"] = after
            else:
                return {"before": "", "after": "", "checked": False}
            self._write(state)
        return {"before": before, "after": after, "checked": True}

    # -- tiny JSON "registry" -------------------------------------------------
    def _read(self) -> dict[str, Any]:
        with self._lock:
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
        return {**DEFAULT_STATE, **data}

    def _write(self, data: dict[str, Any]) -> None:
        # Write a temporary file and swap it in, so a reader (this process or
        # another `reflex --sandbox` command) never sees a half-written file.
        with self._lock:
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp, self.state_file)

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

    def app_names(self) -> list[str]:
        return sorted(INSTALLED_APPS)

    # -- perception -------------------------------------------------------------
    def user_folders(self) -> dict[str, Path]:
        """The sandbox home always uses plain ``home/<name>`` folders."""
        return {}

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

    def screenshot(self) -> bytes:
        return b"\x89PNG simulated"

    def get_bluetooth(self) -> bool:
        return bool(self._read()["bluetooth"])

    def set_bluetooth(self, enabled: bool) -> None:
        self._update(bluetooth=bool(enabled))

    def get_power_mode(self) -> str:
        return str(self._read()["power_mode"])

    def set_power_mode(self, mode: str) -> None:
        self._update(power_mode=mode)

    # -- apps -------------------------------------------------------------------
    def windows(self) -> list[dict[str, str]]:
        return [{"title": app.title(), "app": app} for app in self._read()["running_apps"]]

    def arrange(self, app: str, action: str) -> list[dict[str, Any]]:
        with self._lock:
            state = self._read()
            names = [n for n in state["running_apps"] if app.lower() in ("all", n)]
            if not names:
                raise NotSupported(f"There is no open window of '{app}'.")
            before = [{"app": n, "action": state["window_actions"].get(n)} for n in names]
            self._update(window_actions={**state["window_actions"],
                                         **dict.fromkeys(names, action)})
        return before

    def restore_windows(self, before: list[dict[str, Any]]) -> None:
        with self._lock:
            self._update(window_actions={**self._read()["window_actions"],
                                         **{b["app"]: b["action"] for b in before}})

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

    def sleep(self) -> None:
        self._update(asleep=True)

    def start_later(self, due: float, action: str, text: str = "") -> dict[str, Any]:
        entry = {"due": due, "action": action, "text": text}
        with self._lock:
            self._update(waiting=[*self._read()["waiting"], entry])
        return entry

    def is_waiting(self, entry: dict[str, Any]) -> bool:
        return entry in self._read()["waiting"]

    def cancel_later(self, entry: dict[str, Any]) -> None:
        with self._lock:
            self._update(waiting=[e for e in self._read()["waiting"] if e != entry])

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
        return {"percent": 80, "plugged_in": self._read()["plugged_in"]}

    # -- PC Doctor ---------------------------------------------------------------
    def get_proxy(self) -> bool:
        return bool(self._read()["proxy_on"])

    def set_proxy(self, enabled: bool) -> None:
        self._update(proxy_on=bool(enabled))

    def facts(self, area: str) -> dict[str, Any]:
        """The same facts as on a real computer (reflex/checkup.py), from the state above."""
        s = self._read()
        if area == "internet":
            up = bool(s["cable"] or (s["wifi"] and s["network"]))
            loads = "changed" if s["sign_in"] else "ok"
            direct = loads if up and s["internet"] and s["names"] else "none"
            proxy = s["proxy"] if s["proxy_on"] else ""
            answers = (up and s["proxy_answers"]) if proxy else None
            return {"page": (loads if answers else "none") if proxy else direct,
                    "direct": direct if proxy else None, "names": up and s["names"],
                    "address": up and s["internet"], "proxy": proxy, "proxy_answers": answers,
                    "script": s["proxy_script"], "wifi": s["wifi"], "way_out": up, "ms": 40}
        if area == "sound":
            there = bool(s["speaker"])
            return {"device": s["speaker"], "muted": s["muted"] if there else None,
                    "volume": s["volume"] if there else None}
        load = {n: s["load"][n] for n in s["running_apps"] if n in s["load"]}
        used = min(1.0, 0.05 + sum(cpu for cpu, _ in load.values()))
        free = max(0.0, 0.7 - sum(memory for _, memory in load.values()))
        busiest = max(load, key=lambda n: load[n][0], default="")
        biggest = max((n for n in load if n != "ollama"), key=lambda n: load[n][1], default="")
        kept = "it is the local model that Reflex plans with" if busiest == "ollama" else ""
        return {"load": [used, used], "busiest": busiest, "busiest_kept": kept,
                "busiest_part": load[busiest][0] / used if busiest else 0.0,
                "memory_free": free, "biggest": biggest,
                "biggest_part": load[biggest][1] if biggest else 0.0,
                "most_memory": [[n, round(load[n][1] * 16, 1)]
                                for n in sorted(load, key=lambda n: -load[n][1])[:3]],
                "disk_free": s["disk_free"], "disk_free_gb": s["disk_free"] * 500, "files": [],
                "power_mode": s["power_mode"], "plugged_in": s["plugged_in"]}
