"""Which window an in-app request is about. Shared by the Windows and Linux readers."""

from __future__ import annotations

import os
import re
from typing import Any

from reflex.adapters.base import NotSupported
from reflex.core.schemas import Step
from reflex.safety.guard import QUOTED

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
               "explorer": "explorer", "msedge": "edge", "windowsterminal": "terminal"}


SHOWN = 1000  # so many characters of a text the model gets to see


def text_field(item: dict[str, Any], text: str, editable: bool) -> None:
    """Add what a text control holds and whether it may be filled in. That replaces all of its
    text, so a text of which the model sees only the beginning is left alone."""
    item["value"] = text[:SHOWN]
    item["editable"] = editable and len(text) <= SHOWN


def same_text(shown: str, typed: str) -> bool:
    """Apps change spaces and line ends: a calculator shows "125 + 75" as "125+ 75"."""
    return "".join(shown.split()) == "".join(typed.split())


# Orders for work inside an app, where an order stands: "open it so that I can write" is not one.
_ORDER = re.compile(
    r"(?:^|[,;.:]|\b(?:and|then|please|you(?:\s+to)?|use\b.{1,40}?\bto))\s*"
    r"(?:(?:then|please|just)\s+)*(?:type|write|enter|put|insert|calculate|compute|work\s+out|"
    r"solve|add|subtract|multiply|divide|click|press|tap|tick|select|choose|search|fill|draw|"
    r"play)\b"  # and "I need the words ... written into the text editor"
    r"|\b(?:need|want|like)\b.+?\b(?:typed|written|entered|put|inserted|added)\s+(?:in|into|to|on)\b",
    re.IGNORECASE)
_FILES = re.compile(  # ".txt" is the end of a file name, the ".14" of 3.14 is not
    r"\b(?:files?|folders?|desktop|documents|downloads|save)\b|\.(?!\d+\b)\w{2,4}\b",
    re.IGNORECASE)
_STAND_INS = {"apps.open", "files.write_text", "files.open", "clipboard.copy", "ai.ask",
              "clipboard.paste", "apps.list", "apps.windows", "web.open_url"}
# Work in the document that is open: "replace the text of the open note with ..."
_THE_OPEN_ONE = re.compile(
    r"\b(?:the|my|this|that) (?:\w+ )?open(?:ed)? (?:text |word )?(?:document|doc|note|"
    r"file(?! explorer| manager)|memo|draft|letter|text|sheet|editor)\b"
    r"|\b(?:document|doc|file|note|memo|draft|letter|text|sheet) "
    r"(?:that(?:'s| is)|which is|i have|i've got) (?:\w+ )?open(?:ed)?\b",
    re.IGNORECASE)
_EDITS = re.compile(r"\b(?:replace|change|swap|overwrite|rewrite|type|write|put|insert|add|append|"
                    r"enter|fill|clear|make|set|say)\b", re.IGNORECASE)
_ELSEWHERE = re.compile(r"\b(?:desktop|documents|downloads|pictures|copy|clipboard|zip|move)\b",
                        re.IGNORECASE)


# Words in quotes and numbers: what a request gives to work with.
_GIVEN = re.compile(rf"{QUOTED}|\b\d+(?:[.,]\d+)*\b")


def changes_open_document(request: str) -> bool:
    """Does it change what stands in an open document? A new file is no answer to that."""
    text = re.sub(QUOTED, " ", request).replace("\u2019", "'")
    return bool(_THE_OPEN_ONE.search(text) and _EDITS.search(text)
                and not _ELSEWHERE.search(text))


def _stands_in(step: Step, request: str) -> bool:
    """A step the model plans instead of the work in the app."""
    if step.tool == "apps.window":
        return step.args.get("action") == "focus"
    if step.tool == "apps.close":  # opened and closed again, with nothing in between
        return not re.search(r"\b(?:clos|quit|exit|shut)", request, re.IGNORECASE)
    return step.tool in _STAND_INS


def app_left_alone(request: str, steps: list[Step], apps: list[str]) -> str | None:
    """The app a request wants something typed, worked out or pressed in, if the plan leaves
    that out: it only opens the app, or does something else instead, such as writing a file
    that nobody asked for. With no steps: the app that has to be opened for work in it."""
    if _FILES.search(re.sub(QUOTED, " ", request)):  # "file" in a text to type is no file
        return None
    opened = " ".join(s.args["name"] for s in steps if s.tool == "apps.open")
    unused = any(given not in opened for given in _GIVEN.findall(request))
    if not unused and not _ORDER.search(request):
        return None
    if len(steps) == 1 and steps[0].tool == "apps.open":
        return steps[0].args["name"]
    if not all(_stands_in(s, request) for s in steps):
        return None
    before = "in|into|to|on|with|use|using" if steps else "open|launch|start|use"
    if any(s.tool == "files.write_text" for s in steps):  # "open the editor with the words ..."
        before += "|open|launch|start"
    name = next((name for name in sorted([*apps, "editor"], key=len, reverse=True) if re.search(
        rf"\b(?:{before})\s+(?:(?:the|my|an?|open|new|empty)\s+)*{re.escape(name)}\b"
        + (rf"|^\W*{re.escape(name)}(?: app)?\s*[,:]" if steps else ""),  # "Text editor: add ..."
        request, re.IGNORECASE)), None)
    return "text editor" if name == "editor" else name


def without_keypad(elements: list[dict]) -> list[dict]:
    """The controls without the keys of a calculator that can be typed in: the model mixed both,
    and what it typed after a key replaced everything before."""
    def label(element: dict) -> str:
        return element["name"].strip("\u200e ")

    if not (set("0123456789") <= {label(e) for e in elements}
            and any(e.get("editable") for e in elements)):
        return elements
    return [e for e in elements if e["role"] != "Button" or label(e) == "="
            or re.search(r"[^\W\d_]", label(e))]


def _named_apps(request: str) -> set[str]:
    """The well-known apps the request names."""
    text = request.lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    return {app for app in KNOWN_APPS if app in words and (
        app not in EVERYDAY or re.search(
            rf"\b(?:in|on|with|microsoft|ms)\s+(?:the\s+)?{app}\b|\b{app}\s+(?:window|document)\b",
            text))}


def pick_window(request: str, windows: list[dict[str, Any]],
                app: set[str] | None = None) -> dict[str, Any]:
    """The window the request is about: the app it names, else the topmost usable one.

    ``windows`` are front to back. Never Reflex's own window or a terminal. A named app
    that is not open is an error, not a reason to use another window. Where the order is
    unknown (Linux), ``active`` marks the only window that may be used without being named.
    With ``app`` (all names of one app) only a window of that app will do.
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

    named = app or _named_apps(request)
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
