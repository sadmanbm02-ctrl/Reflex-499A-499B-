"""
Linux AT-SPI - rung R2 ("Ground"): read a window's controls and act on them.

Uses the system's PyGObject (``python3-gi`` and ``gir1.2-atspi-2.0``). No screen
coordinates and no keystrokes, so it also works under Wayland. AT-SPI gives no
window order: the request has to name the app, or its window must be active.
"""

from __future__ import annotations

import time
from typing import Any

import psutil

from reflex.adapters.base import NotAvailableYet, NotSupported
from reflex.perception.pick import SHOWN, TERMINAL_PROCESSES, pick_window, same_text, text_field

MAX_VISITED = 3000  # a safety net for huge trees (web pages, spreadsheets)


def _atspi():
    try:
        import gi

        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except (ImportError, ValueError) as exc:
        raise NotAvailableYet(
            "In-app control needs python3-gi and gir1.2-atspi-2.0, and a virtual "
            "environment made with --system-site-packages.") from exc
    Atspi.set_timeout(2000, 5000)  # an app that hangs must not hang Reflex
    return Atspi


def _children(node):
    for i in range(node.get_child_count()):
        child = node.get_child_at_index(i)
        if child is not None:
            yield child


def _windows() -> list[dict[str, Any]]:
    atspi = _atspi()
    out = []
    for app in _children(atspi.get_desktop(0)):
        try:
            pid = app.get_process_id()
            process = psutil.Process(pid).name().lower()
            for index, window in enumerate(_children(app)):
                states = window.get_state_set()
                out.append({"element": window, "title": window.get_name() or "", "pid": pid,
                            "index": index, "process": process, "class": "",
                            "offscreen": not states.contains(atspi.StateType.SHOWING),
                            "active": states.contains(atspi.StateType.ACTIVE)})
        except (psutil.Error, RuntimeError):  # the app closed, or does not answer (GLib.Error)
            continue
    out.sort(key=lambda w: not w["active"])
    return out


def _role(node, atspi) -> str | None:
    """Our control type for an AT-SPI role; None for anything not usable."""
    role = node.get_role_name()
    if role == "text":
        multi = node.get_state_set().contains(atspi.StateType.MULTI_LINE)
        return "Document" if multi else "Edit"
    return {"entry": "Edit", "document text": "Document", "document frame": "Document",
            "push button": "Button", "button": "Button", "toggle button": "Button",
            "check box": "CheckBox", "radio button": "RadioButton", "combo box": "ComboBox",
            "link": "Hyperlink", "list item": "ListItem", "menu item": "MenuItem",
            "check menu item": "MenuItem", "radio menu item": "MenuItem",
            "page tab": "TabItem", "tree item": "TreeItem"}.get(role)  # no "password text"


TOGGLES = {"toggle button", "check box", "radio button", "check menu item", "radio menu item"}


def _is_on(node, atspi) -> bool:
    node.clear_cache_single()
    states = node.get_state_set()
    return (states.contains(atspi.StateType.CHECKED)
            or states.contains(atspi.StateType.PRESSED))


def _selects(node) -> bool:
    """A list, tree or tab item its parent can select. Selecting it never opens it."""
    if node.get_role_name() not in ("list item", "tree item", "page tab"):
        return False
    parent = node.get_parent()
    return parent is not None and parent.get_selection_iface() is not None


def _walk(window) -> list[tuple[Any, dict[str, Any]]]:
    """(node, description) for every usable control showing in ``window``."""
    atspi = _atspi()
    out, stack, visited = [], [(window, [])], 0
    while stack and visited < MAX_VISITED:
        node, path = stack.pop()
        visited += 1
        states = node.get_state_set()
        if path and not states.contains(atspi.StateType.SHOWING):
            continue
        stack.extend((child, [*path, i]) for i, child in
                     reversed(list(enumerate(_children(node)))))
        role = _role(node, atspi)
        if role is None or not states.contains(atspi.StateType.SENSITIVE):
            continue
        name = (node.get_name() or "").strip()
        if not name and role not in ("Document", "Edit"):
            continue
        item = {"role": role, "name": name[:500], "runtime_id": path}
        if node.get_role_name() in TOGGLES:
            item["on"] = _is_on(node, atspi)
        # anything else is asked first
        item["safe"] = "on" in item or _selects(node)
        if role in ("Document", "Edit") and node.get_text_iface() is not None:
            item["text"] = True
            text_field(item, _read(node, SHOWN + 1), states.contains(atspi.StateType.EDITABLE)
                       and node.get_editable_text_iface() is not None)
            if not (name or item["value"] or item["editable"]):
                continue  # an empty message area
        out.append((node, item))
    out.sort(key=lambda pair: pair[1]["role"] not in ("Document", "Edit"))
    return out


def _read(node, most: int | None = None) -> str:
    atspi = _atspi()
    node.clear_cache_single()
    count = atspi.Text.get_character_count(node)
    return atspi.Text.get_text(node, 0, count if most is None else min(count, most))


def line_span(text: str, number: int) -> tuple[int, int]:
    """Character offsets of line ``number`` (1 = first), without its newline."""
    lines = text.split("\n")
    if number > len(lines):
        raise NotSupported(f"The document has no line {number}.")
    start = sum(len(line) + 1 for line in lines[:number - 1])
    return start, start + len(lines[number - 1])


def get_tree(request: str, max_nodes: int = 150, app: set[str] | None = None) -> dict[str, Any]:
    try:
        return _read_window(request, max_nodes, app)
    except (NotSupported, NotAvailableYet):
        raise
    except Exception as exc:  # GLib.Error: it closed while being read, or stopped answering
        raise NotSupported("I could not read the window. Is it still open?") from exc


def _read_window(request: str, max_nodes: int, app: set[str] | None) -> dict[str, Any]:
    window = pick_window(request, _windows(), app)
    items = [item for _, item in _walk(window["element"])[:max_nodes]]
    for n, item in enumerate(items, start=1):
        item["id"] = f"e{n}"
    # a plain list, so it can go into the undo journal
    return {"window": window["title"], "handle": [window["pid"], window["index"]],
            "pid": window["pid"], "elements": items}


def act(handle: list[int], element: dict[str, Any], action: str,
        value: Any = None) -> dict[str, Any]:
    """Do one action and report what could be read back: {"before", "after", "checked"}."""
    atspi = _atspi()
    window = next((w for w in _windows() if [w["pid"], w["index"]] == list(handle)), None)
    if window is None:
        raise NotSupported("That window is not open any more.")
    if window["process"] in TERMINAL_PROCESSES:
        raise NotSupported("Reflex does not control terminals.")
    # AT-SPI has no lasting ids: the same place in the tree, with the same role and name
    found = [(node, item) for node, item in _walk(window["element"])
             if item["role"] == element["role"] and item["name"] == element["name"]]
    target = next((node for node, item in found if item["runtime_id"] == element["runtime_id"]),
                  found[0][0] if len(found) == 1 else None)
    if target is None:
        raise NotSupported(f"The control '{element['name']}' is not on screen any more.")

    if action == "select_line":
        text = _read(target)
        start, end = line_span(text, int(value))
        if atspi.Text.get_n_selections(target):
            atspi.Text.set_selection(target, 0, start, end)
        else:
            atspi.Text.add_selection(target, start, end)
        got = atspi.Text.get_selection(target, 0) if atspi.Text.get_n_selections(target) else None
        after = text[got.start_offset:got.end_offset] if got else ""
        return {"before": "", "after": after, "checked": after == text[start:end]}
    if action == "set_text":
        if target.get_editable_text_iface() is None:
            raise NotSupported(f"'{element['name']}' does not accept text.")
        before = _read(target)
        atspi.EditableText.set_text_contents(target, str(value))
        after = _read(target)
        return {"before": before, "after": after, "checked": same_text(after, str(value))}

    toggle = target.get_role_name() in TOGGLES
    if toggle:
        wanted = bool(value)
        time.sleep(0.15)  # the app updates the button a moment after the selection moves
        before = _is_on(target, atspi)
        if before == wanted:
            return {"before": before, "after": before, "checked": True, "pressed": False}
    elif _selects(target):
        ok = atspi.Selection.select_child(target.get_parent(), target.get_index_in_parent())
        return {"before": False, "after": ok, "checked": bool(ok)}
    count = atspi.Action.get_n_actions(target) if target.get_action_iface() else 0
    names = [atspi.Action.get_action_name(target, i) for i in range(count)]
    index = next((i for i, n in enumerate(names) if n in ("click", "toggle", "press")), None)
    if index is None:
        raise NotSupported(f"'{element['name']}' cannot be clicked.")
    atspi.Action.do_action(target, index)
    if not toggle:
        return {"before": "", "after": "", "checked": None}  # nothing to read back
    for _ in range(20):  # the app reports the new state a moment later
        after = _is_on(target, atspi)
        if after == wanted:
            break
        time.sleep(0.05)
    return {"before": before, "after": after, "checked": after == wanted, "pressed": True}
