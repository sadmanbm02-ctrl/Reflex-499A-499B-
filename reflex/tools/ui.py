"""
In-app actions (rung R2). Hidden from the R1 planner: they only make sense with
the list of on-screen controls that rung R2 reads first.

``element`` is an id from that list; ``control`` is its name, filled in by the
router so the Safety Shield and the confirmation question can show it.
"""

from __future__ import annotations

import time

from pydantic import BaseModel, Field

from reflex.adapters.base import NotSupported
from reflex.core.schemas import Risk, ToolResult
from reflex.perception import screen
from reflex.perception.desktop import INSTALL
from reflex.tools.registry import register

UNSAVED = ("*", "•", "●")  # how apps mark unsaved changes at the start of the title


class ElementArgs(BaseModel):
    element: str
    control: str = ""
    safe: bool = False  # a toggle or selectable control, filled in by the router


class ClickArgs(ElementArgs):
    on: bool | None = None  # toggles only: the state wanted, not "press it"


class SetTextArgs(ElementArgs):
    text: str


class SelectLineArgs(ElementArgs):
    line: int = Field(ge=1)


def _act(args: ElementArgs, ctx, action: str, value=None, source=None) -> ToolResult:
    source = source or ctx.adapter  # or a web page
    snapshot = ctx.ui_snapshot
    element = next((e for e in snapshot["elements"] if e["id"] == args.element), None)
    if element is None:
        return ToolResult(ok=False, message=f"no control {args.element} in this window")
    name = (element["name"] or element["role"])[:60]
    if action == "select_line":
        ctx.ui_selected = (element, value)
    toggle = action == "click" and "on" in element
    if toggle and value is None:
        return ToolResult(ok=False, message=f"say whether '{name}' should be on or off")
    outcome = source.ui_act(snapshot["handle"], element, action, value)
    if outcome.get("moved"):
        return ToolResult(output={"control": name, "checked": True, "skipped": True,
                                  "moved": True},
                          message=f"the page had changed, so '{name}' waits for a new look")
    if not outcome.get("pressed", True):
        return ToolResult(output={"control": name, "checked": True, "skipped": True},
                          message=f"'{name}' was already {'on' if value else 'off'}, "
                                  "so it was left alone")
    note = "" if outcome["checked"] is not None else " (the app reports nothing to check)"
    if toggle:
        note = f" (now {'on' if outcome['after'] else 'off'})"
    inverse = None
    if action == "set_text":
        inverse = {"handle": snapshot["handle"], "element": element, "action": action,
                   "value": outcome["before"]}
    elif toggle:
        inverse = {"handle": snapshot["handle"], "element": element, "action": action,
                   "value": outcome["before"], "reselect": ctx.ui_selected}
    return ToolResult(output={"control": name, "checked": outcome["checked"]},
                      message=f"{action} '{name}'{note}", inverse=inverse)


def _verify(args, result: ToolResult, ctx) -> bool:
    return result.output["checked"] is not False


def _undo(inverse: dict, ctx) -> None:
    def back(element: dict, action: str, value) -> dict:
        outcome = ctx.adapter.ui_act(inverse["handle"], element, action, value)
        if outcome["checked"] is False:
            raise NotSupported(f"I could not undo this in the app ({action} "
                               f"'{element['name'][:60]}'). Use the app's own undo.")
        return outcome

    if inverse["action"] == "click" and inverse["value"] is None:
        raise NotSupported(f"'{inverse['element']['name'][:60]}' was only partly on before, which "
                           "I cannot restore. Use the app's own undo.")
    if inverse.get("reselect"):  # a format button acts on the selection: put it back first
        element, line = inverse["reselect"]
        back(element, "select_line", line)
    element = inverse["element"]
    if not back(element, inverse["action"], inverse["value"]).get("pressed", True):
        raise NotSupported(f"'{element['name'][:60]}' is already as it was here, so nothing "
                           "was changed. Use the app's own undo.")


@register("ui.click", "Press, toggle or select a control.", ClickArgs, verify=_verify,
          undo=_undo, hidden=True)
def click(args: ClickArgs, ctx) -> ToolResult:
    return _act(args, ctx, "click", args.on)


@register("ui.set_text", "Replace the text of a field.", SetTextArgs, risk=Risk.CONFIRM,
          verify=_verify, undo=_undo, hidden=True)
def set_text(args: SetTextArgs, ctx) -> ToolResult:
    return _act(args, ctx, "set_text", args.text)


@register("ui.select_line", "Select one line of a document.", SelectLineArgs, verify=_verify,
          hidden=True)
def select_line(args: SelectLineArgs, ctx) -> ToolResult:
    return _act(args, ctx, "select_line", args.line)


# -- saving: apps seldom show a Save control, but nearly all of them know Ctrl+S -------------


class SaveArgs(BaseModel):
    window: str  # its title, for the question


def _no_save_undo(inverse: dict, ctx) -> None:
    raise NotSupported(f"'{inverse['window']}' was saved, which I cannot take back. Use the app's "
                       "own undo and save again.")


@register("ui.save", "Save the open document.", SaveArgs, risk=Risk.CONFIRM, verify=_verify,
          undo=_no_save_undo, hidden=True)
def save(args: SaveArgs, ctx) -> ToolResult:
    from reflex.baselines.vision_react import act

    desk = ctx.adapter.screen()
    handle, title = desk.window(args.window, ctx.ui_snapshot["handle"])
    if not desk.activate(handle) or desk.foreground() != handle:  # keys go to the front window
        raise NotSupported(f"I could not bring '{title}' to the front, so I did not save. Press "
                           "Ctrl+S in it.")
    title = desk.window(args.window, handle)[1]
    try:
        act(desk, {"action": "key", "key": "ctrl+s"}, (0, 0))
    except ImportError as exc:
        raise NotSupported(INSTALL) from exc
    checked, until = None, time.monotonic() + 2
    if title.startswith(UNSAVED):
        checked = False
        while not checked and time.monotonic() < until:
            time.sleep(0.05)
            checked = not desk.window(args.window, handle)[1].startswith(UNSAVED)
    else:
        time.sleep(0.5)
    if desk.foreground() != handle:
        raise NotSupported("the app opened another window instead of saving. It may be asking "
                           "where to save the file.")
    note = "" if checked is not None else " (the app reports nothing to check)"
    return ToolResult(output={"control": "Save", "checked": checked},
                      message=f"saved '{title.lstrip(''.join(UNSAVED))}'{note}",
                      inverse={"window": title})


# -- web pages: the same actions in Reflex's own browser (CSE499B) ------------------------


class PageClickArgs(ClickArgs):
    site: str = ""  # filled in by the router, shown in the question


class PageTextArgs(SetTextArgs):
    site: str = ""


def _page_act(args, ctx, action: str, value) -> ToolResult:
    if ctx.page is None:
        return ToolResult(ok=False, message="no web page is open")
    result = _act(args, ctx, action, value, source=ctx.page)
    # Always journalled, so that "undo that" says no instead of undoing an earlier task.
    changed = result.ok and not result.output.get("skipped")
    result.inverse = {"site": args.site} if changed else None
    return result


def _no_page_undo(inverse: dict, ctx) -> None:
    raise NotSupported(f"What was done on a web page ({inverse['site']}) cannot be undone from "
                       "Reflex.")


@register("page.click", "Press, tick or choose a control on a web page.", PageClickArgs,
          verify=_verify, undo=_no_page_undo, hidden=True)
def page_click(args: PageClickArgs, ctx) -> ToolResult:
    return _page_act(args, ctx, "click", args.on)


@register("page.set_text", "Type into a field on a web page.", PageTextArgs, risk=Risk.CONFIRM,
          verify=_verify, undo=_no_page_undo, hidden=True)
def page_set_text(args: PageTextArgs, ctx) -> ToolResult:
    return _page_act(args, ctx, "set_text", args.text)


# -- rung R3: one click on a spot found by looking ------------------------------------------


class ScreenClickArgs(BaseModel):
    control: str
    window: str
    x: int
    y: int


def _no_undo(inverse: dict, ctx) -> None:
    raise NotSupported("A click found by looking cannot be undone. Use the app's own undo.")


# An "undo" that says no, so that "undo that" does not reverse an earlier task instead.
@register("screen.click", "Click a spot found by looking at the screen.", ScreenClickArgs,
          risk=Risk.CONFIRM, undo=_no_undo, hidden=True)
def screen_click(args: ScreenClickArgs, ctx) -> ToolResult:
    found = ctx.screen_found
    if not found or found["point"] != (args.x, args.y):
        return ToolResult(ok=False, message="nothing was found on the screen for this step")
    screen.click(ctx.adapter.screen(), found, found["ask"], ctx.cancelled)
    return ToolResult(output={"control": args.control, "unchecked": True},
                      message=f"clicked where '{args.control}' appears; I could not check the "
                              "result", inverse={"control": args.control})
