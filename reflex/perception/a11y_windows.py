"""
Windows UI Automation - rung R2 ("Ground"): read a window's controls and act on them.

Uses ``comtypes`` only (already part of the ``windows`` extra). No screen
coordinates and no keystrokes: actions go through the controls' own patterns.
Every call initialises COM for its thread and passes plain dictionaries
between threads, never COM objects.
"""

from __future__ import annotations

import os
import re
import threading
from typing import Any

import psutil

from reflex.adapters.base import NotSupported

# Typing or clicking here would get around the no-shell design.
TERMINAL_PROCESSES = {"windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
                      "conhost.exe", "openconsole.exe", "mintty.exe", "wsl.exe", "wt.exe",
                      "alacritty.exe", "wezterm-gui.exe", "putty.exe", "conemu.exe",
                      "conemu64.exe", "hyper.exe", "tabby.exe"}
# Editors with a built-in terminal: used only when the request names them.
EDITORS = {"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "devenv.exe",
           "idea64.exe", "pycharm64.exe", "zed.exe"}
KNOWN_APPS = ("word", "excel", "notepad", "explorer", "powerpoint", "edge", "chrome",
              "firefox", "paint")
# App names that are also everyday words ("the first word", "the left edge"): they count
# as an app only when written like one.
EVERYDAY = {"word", "edge", "paint"}
SKIP_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "Shell_TrayWnd",
                "Shell_SecondaryTrayWnd", "Progman", "WorkerW"}
ROLES = ["Document", "Edit", "Button", "CheckBox", "ComboBox", "Hyperlink", "ListItem",
         "MenuItem", "RadioButton", "SplitButton", "TabItem", "TreeItem"]
# What people call an app when its process has another name.
APP_ALIASES = {"winword": "word", "excel": "excel", "powerpnt": "powerpoint",
               "explorer": "explorer", "msedge": "edge"}

_local = threading.local()


def _uia():
    """This thread's IUIAutomation object and the generated type library."""
    if not hasattr(_local, "uia"):
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as lib

        _local.uia = comtypes.client.CreateObject(lib.CUIAutomation, interface=lib.IUIAutomation)
        _local.lib = lib
    return _local.uia, _local.lib


def _process_name(pid: int) -> str:
    try:
        return psutil.Process(pid).name().lower()
    except psutil.Error:
        return ""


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
    that is not open is an error, not a reason to use another window.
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
    words = set(re.findall(r"[a-z0-9]+", request.lower())) - set(KNOWN_APPS)
    for w in usable:
        if words & names(w):
            return w
    for w in usable:
        if w["process"] not in EDITORS:
            return w
    raise NotSupported("There is no open window I can work in.")


def _target_window(request: str):
    uia, _lib = _uia()
    found = uia.GetRootElement().FindAll(_lib.TreeScope_Children, uia.CreateTrueCondition())
    windows = []
    for i in range(found.Length):  # front to back
        element = found.GetElement(i)
        windows.append({"element": element, "title": element.CurrentName or "",
                        "pid": element.CurrentProcessId,
                        "process": _process_name(element.CurrentProcessId),
                        "class": element.CurrentClassName,
                        "offscreen": bool(element.CurrentIsOffscreen)})
    return pick_window(request, windows)["element"]


def _walk(window) -> list[tuple[Any, dict[str, Any]]]:
    """(element, description) for every usable on-screen control of ``window``."""
    uia, lib = _uia()
    cache = uia.CreateCacheRequest()
    for prop in ("Name", "ControlType", "IsEnabled", "IsPassword", "RuntimeId",
                 "IsTogglePatternAvailable", "ToggleToggleState", "IsSelectionItemPatternAvailable",
                 "IsValuePatternAvailable", "ValueValue", "IsTextPatternAvailable"):
        cache.AddProperty(getattr(lib, f"UIA_{prop}PropertyId"))
    condition = uia.CreateAndCondition(
        uia.ControlViewCondition,
        uia.CreatePropertyCondition(lib.UIA_IsOffscreenPropertyId, False))
    found = window.FindAllBuildCache(lib.TreeScope_Descendants, condition, cache)
    types = {getattr(lib, f"UIA_{role}ControlTypeId"): role for role in ROLES}
    out = []
    for i in range(found.Length):
        element = found.GetElement(i)

        def prop(name, element=element):
            return element.GetCachedPropertyValue(getattr(lib, f"UIA_{name}PropertyId"))

        role = types.get(element.CachedControlType)
        name = (element.CachedName or "").strip()
        if role is None or not element.CachedIsEnabled or element.CachedIsPassword:
            continue
        if not name and role not in ("Document", "Edit"):
            continue
        # the name is kept whole so a risky word at its end is still seen
        item = {"role": role, "name": name[:500], "runtime_id": list(prop("RuntimeId") or [])}
        if prop("IsTogglePatternAvailable"):
            item["on"] = prop("ToggleToggleState") == 1
        # toggling and selecting can be taken back; anything else is asked first
        item["safe"] = "on" in item or bool(prop("IsSelectionItemPatternAvailable"))
        if role in ("Edit", "ComboBox") and prop("IsValuePatternAvailable"):
            item["value"] = str(prop("ValueValue") or "")[:80]
        if prop("IsTextPatternAvailable") and role in ("Document", "Edit"):
            item["text"] = True
        out.append((element, item))
    # text surfaces first, so the node cap never drops the document itself
    out.sort(key=lambda pair: pair[1]["role"] not in ("Document", "Edit"))
    return out


def get_tree(request: str, max_nodes: int = 150) -> dict[str, Any]:
    window = _target_window(request)
    items = [item for _, item in _walk(window)[:max_nodes]]
    for n, item in enumerate(items, start=1):
        item["id"] = f"e{n}"
    return {"window": window.CurrentName, "handle": window.CurrentNativeWindowHandle,
            "pid": window.CurrentProcessId, "elements": items}


def _pattern(element, name: str):
    _uia_object, lib = _uia()
    found = element.GetCurrentPattern(getattr(lib, f"UIA_{name}PatternId"))
    return found.QueryInterface(getattr(lib, f"IUIAutomation{name}Pattern")) if found else None


def _line(element, number: int):
    """The text range of line ``number`` (1 = first)."""
    _uia_object, lib = _uia()
    start, end = lib.TextPatternRangeEndpoint_Start, lib.TextPatternRangeEndpoint_End
    text_range = _pattern(element, "Text").DocumentRange.Clone()
    text_range.MoveEndpointByRange(end, text_range, start)
    if number > 1 and text_range.Move(lib.TextUnit_Line, number - 1) < number - 1:
        raise NotSupported(f"The document has no line {number}.")
    text_range.ExpandToEnclosingUnit(lib.TextUnit_Line)
    return text_range


def act(handle: int, element: dict[str, Any], action: str, value: Any = None) -> dict[str, Any]:
    """Do one action and report what could be read back: {"before", "after", "checked"}."""
    uia, _lib = _uia()
    window = uia.ElementFromHandle(handle)
    if _process_name(window.CurrentProcessId) in TERMINAL_PROCESSES:
        raise NotSupported("Reflex does not control terminals.")
    target = next((e for e, item in _walk(window)
                   if item["runtime_id"] == element["runtime_id"]), None)
    if target is None:
        raise NotSupported(f"The control '{element['name']}' is not on screen any more.")

    if action == "select_line":
        text_range = _line(target, int(value))
        wanted = text_range.GetText(200).strip()
        text_range.Select()
        selected = _pattern(target, "Text").GetSelection()
        got = selected.GetElement(0).GetText(200).strip() if selected.Length else ""
        return {"before": "", "after": got, "checked": got == wanted}
    if action == "set_text":
        pattern = _pattern(target, "Value")
        if pattern is None or pattern.CurrentIsReadOnly:
            raise NotSupported(f"'{element['name']}' does not accept text.")
        before = pattern.CurrentValue
        pattern.SetValue(str(value))
        after = _pattern(target, "Value").CurrentValue
        return {"before": before, "after": after, "checked": after == str(value)}

    # click: the gentlest pattern the control has (selecting a file never opens it)
    toggle = _pattern(target, "Toggle")
    if toggle is not None:
        before = toggle.CurrentToggleState
        if value is not None and before == value:  # undo: the wanted state is already there
            raise NotSupported(f"'{element['name']}' is already as it was here, so nothing was "
                               "changed. Use the app's own undo.")
        toggle.Toggle()
        after = _pattern(target, "Toggle").CurrentToggleState
        return {"before": before, "after": after, "checked": before != after}
    choose = _pattern(target, "SelectionItem")
    if choose is not None:
        choose.Select()
        return {"before": False, "after": True,
                "checked": bool(_pattern(target, "SelectionItem").CurrentIsSelected)}
    for name, method in (("Invoke", "Invoke"), ("ExpandCollapse", "Expand")):
        pattern = _pattern(target, name)
        if pattern is not None:
            getattr(pattern, method)()
            return {"before": "", "after": "", "checked": None}  # nothing to read back
    raise NotSupported(f"'{element['name']}' cannot be clicked.")
