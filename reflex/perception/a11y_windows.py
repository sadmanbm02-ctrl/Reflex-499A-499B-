"""
Windows UI Automation - rung R2 ("Ground"): read a window's controls and act on them.

Uses ``comtypes`` only (already part of the ``windows`` extra). No screen
coordinates and no keystrokes: actions go through the controls' own patterns.
Every call initialises COM for its thread and passes plain dictionaries
between threads, never COM objects.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import psutil

from reflex.adapters.base import NotAvailableYet, NotSupported
from reflex.perception.pick import TERMINAL_PROCESSES, pick_window, same_text, text_field

ROLES = ["Document", "Edit", "Button", "CheckBox", "ComboBox", "Hyperlink", "ListItem",
         "MenuItem", "RadioButton", "SplitButton", "TabItem", "TreeItem"]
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


def _target_window(request: str, app: set[str] | None = None):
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
    return pick_window(request, windows, app)["element"]


def _walk(window) -> list[tuple[Any, dict[str, Any]]]:
    """(element, description) for every usable on-screen control of ``window``."""
    uia, lib = _uia()
    cache = uia.CreateCacheRequest()
    for prop in ("Name", "ControlType", "IsEnabled", "IsPassword", "RuntimeId",
                 "IsTogglePatternAvailable", "ToggleToggleState", "IsSelectionItemPatternAvailable",
                 "IsValuePatternAvailable", "ValueValue", "ValueIsReadOnly",
                 "IsTextPatternAvailable"):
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
        if role in ("Document", "Edit", "ComboBox"):
            has_value = bool(prop("IsValuePatternAvailable"))
            text_field(item, str(prop("ValueValue") or "") if has_value else "",
                       has_value and not prop("ValueIsReadOnly"))
        if prop("IsTextPatternAvailable") and role in ("Document", "Edit"):
            item["text"] = True
        out.append((element, item))
    # text surfaces first, so the node cap never drops the document itself
    out.sort(key=lambda pair: pair[1]["role"] not in ("Document", "Edit"))
    return out


def get_tree(request: str, max_nodes: int = 150, app: set[str] | None = None) -> dict[str, Any]:
    try:
        return _read_window(request, max_nodes, app)
    except (NotSupported, NotAvailableYet, ImportError):
        raise
    except Exception as exc:  # COMError: it closed while being read, or stopped answering
        raise NotSupported("I could not read the window. Is it still open?") from exc


def _read_window(request: str, max_nodes: int, app: set[str] | None) -> dict[str, Any]:
    window = _target_window(request, app)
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
    text = _pattern(element, "Text")
    if text is None:
        raise NotSupported("That part of the window has no lines to select.")
    text_range = text.DocumentRange.Clone()
    text_range.MoveEndpointByRange(end, text_range, start)
    if number > 1 and text_range.Move(lib.TextUnit_Line, number - 1) < number - 1:
        raise NotSupported(f"The document has no line {number}.")
    text_range.ExpandToEnclosingUnit(lib.TextUnit_Line)
    return text_range


def _text_state(found: list, name: str) -> int | None:
    """Bold, italic or underline as the selected text has it: 0 off, 1 on, 2 mixed.

    A ribbon button can still show the state of the previous selection. None means
    the text cannot tell (another button, no selection, not reported)."""
    attribute, is_on = {"bold": ("FontWeight", lambda v: v >= 600),
                        "italic": ("IsItalic", bool),
                        "underline": ("UnderlineStyle", bool),
                        }.get(name.split(" (")[0].strip().lower(), (None, None))
    if attribute is None:
        return None
    uia, lib = _uia()
    for node, item in found:  # documents come first
        if not item.get("text"):
            continue
        selected = _pattern(node, "Text").GetSelection()
        if not selected.Length or not selected.GetElement(0).GetText(1):
            continue  # only a caret here
        got = selected.GetElement(0).GetAttributeValue(getattr(lib, f"UIA_{attribute}AttributeId"))
        if uia.CheckNotSupported(got):
            return None
        return int(is_on(got)) if isinstance(got, (int, float)) else 2
    return None


def act(handle: int, element: dict[str, Any], action: str, value: Any = None) -> dict[str, Any]:
    """Do one action and report what could be read back: {"before", "after", "checked"}."""
    uia, _lib = _uia()
    window = uia.ElementFromHandle(handle)
    if _process_name(window.CurrentProcessId) in TERMINAL_PROCESSES:
        raise NotSupported("Reflex does not control terminals.")
    found = _walk(window)
    target = next((e for e, item in found if item["runtime_id"] == element["runtime_id"]), None)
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
        return {"before": before, "after": after, "checked": same_text(after, str(value))}

    # click: the gentlest pattern the control has (selecting a file never opens it)
    toggle = _pattern(target, "Toggle")
    if toggle is not None:
        def read() -> int:  # 0 off, 1 on, 2 mixed
            state = _text_state(found, element["name"])
            return _pattern(target, "Toggle").CurrentToggleState if state is None else state

        wanted = int(bool(value))  # (mixed: press)
        time.sleep(0.15)  # the app updates a button a moment after the selection moves
        before = after = read()
        # a partly bold line turns all bold on the first press, so "off" needs a second one
        for _press in range(2 if before == 2 else int(before != wanted)):
            toggle.Toggle()
            for _ in range(10):
                after = read()
                if after == wanted:
                    break
                time.sleep(0.05)
            if after == wanted:
                break
        # a mixed state has no "before" to go back to
        return {"before": None if before == 2 else before == 1, "after": after == 1,
                "checked": after == wanted, "pressed": before != wanted}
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
