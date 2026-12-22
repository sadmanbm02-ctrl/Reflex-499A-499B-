"""Which window an in-app request is about. Shared by the Windows and Linux readers."""

from __future__ import annotations

import os
import re
from typing import Any

from reflex.adapters.base import NotSupported

SKIP_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "Shell_TrayWnd",
                "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}
# Typing or clicking here would get around the no-shell design.
TERMINAL_PROCESSES = {"windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
                      "conhost.exe", "openconsole.exe", "mintty.exe", "wsl.exe", "wt.exe",
                      "alacritty.exe", "wezterm-gui.exe", "putty.exe", "conemu.exe",
                      "conemu64.exe", "hyper.exe", "tabby.exe",
                      # Linux
                      "gnome-terminal-server", "kgx", "ptyxis", "konsole", "xterm", "kitty",
                      "alacritty", "xfce4-terminal", "tilix", "wezterm-gui", "foot",
                      "terminator", "lxterminal"}
# Editors with a built-in terminal: used only when the request names them.
EDITORS = {"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "devenv.exe",
           "idea64.exe", "pycharm64.exe", "zed.exe", "code", "codium", "zed"}
KNOWN_APPS = ("word", "excel", "notepad", "explorer", "powerpoint", "edge", "chrome",
              "firefox", "paint")
# App names that are also everyday words ("the first word", "the left edge"): they count
# as an app only when written like one.
EVERYDAY = {"word", "edge", "paint"}
# What people call an app when its process has another name.
APP_ALIASES = {"winword": "word", "excel": "excel", "powerpnt": "powerpoint",
               "explorer": "explorer", "msedge": "edge"}


def _named_apps(request: str) -> set[str]:
    """The well-known apps the request names."""
    text = request.lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    return {app for app in KNOWN_APPS if app in words and (
        app not in EVERYDAY or re.search(
            rf"\b(?:in|on|with|microsoft|ms)\s+(?:the\s+)?{app}\b|\b{app}\s+(?:window|document)\b",
            text))}


def pick_window(request: str, windows: list[dict[str, Any]]) -> dict[str, Any]:
    """The window the request is about: the app it names, else the topmost usable one.

    ``windows`` are front to back. Never Reflex's own window or a terminal. A named app
    that is not open is an error, not a reason to use another window. Where the order is
    unknown (Linux), ``active`` marks the only window that may be used without being named.
    """
    usable = [w for w in windows
              if w["title"] and w["pid"] != os.getpid() and w["class"] not in SKIP_CLASSES
              and w["process"] not in TERMINAL_PROCESSES and not w["offscreen"]
              # the Run dialog is a shell
              and not (w["process"] == "explorer.exe" and w["title"] == "Run")]

    def names(w):
        stem = w["process"].removesuffix(".exe")
        # "letter - Word" -> "word", "Documents - File Explorer" -> "file explorer"
        return {stem, APP_ALIASES.get(stem, stem), w["title"].rsplit(" - ", 1)[-1].lower()}

    named = _named_apps(request)
    if named:
        for w in usable:
            if named & names(w):
                return w
        raise NotSupported(f"I could not find an open {sorted(named)[0]} window.")
    text = request.lower()
    for w in usable:  # a name of several words ("text editor") says more than one word can
        if any(" " in name and re.search(rf"\b{re.escape(name)}\b", text) for name in names(w)):
            return w
    # "line" is what requests talk about far more often than the LINE app
    words = set(re.findall(r"[a-z0-9]+", text)) - set(KNOWN_APPS) - {"line"}
    for w in usable:
        if words & names(w):
            return w
    for w in usable:
        if w["process"] not in EDITORS and w.get("active", True):
            return w
    raise NotSupported("There is no open window I can work in. Name the app in your request.")
