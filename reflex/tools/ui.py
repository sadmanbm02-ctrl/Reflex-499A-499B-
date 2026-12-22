"""
In-app actions (rung R2). Hidden from the R1 planner: they only make sense with
the list of on-screen controls that rung R2 reads first.

``element`` is an id from that list; ``control`` is its name, filled in by the
router so the Safety Shield and the confirmation question can show it.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register


class ElementArgs(BaseModel):
    element: str
    control: str = ""


class SetTextArgs(ElementArgs):
    text: str


class SelectLineArgs(ElementArgs):
    line: int = Field(ge=1)


def _act(args: ElementArgs, ctx, action: str, value=None) -> ToolResult:
    snapshot = ctx.ui_snapshot
    element = next((e for e in snapshot["elements"] if e["id"] == args.element), None)
    if element is None:
        return ToolResult(ok=False, message=f"no control {args.element} in this window")
    outcome = ctx.adapter.ui_act(snapshot["handle"], element, action, value)
    name = element["name"] or element["role"]
    note = "" if outcome["checked"] is not None else " (the app reports nothing to check)"
    inverse = None
    if action == "set_text":
        inverse = {"handle": snapshot["handle"], "element": element, "action": action,
                   "value": outcome["before"]}
    elif action == "click" and "on" in element:
        inverse = {"handle": snapshot["handle"], "element": element, "action": action,
                   "value": None}
    return ToolResult(output={"control": name, "checked": outcome["checked"]},
                      message=f"{action} '{name}'{note}", inverse=inverse)


def _verify(args, result: ToolResult, ctx) -> bool:
    return result.output["checked"] is not False


def _undo(inverse: dict, ctx) -> None:
    ctx.adapter.ui_act(inverse["handle"], inverse["element"], inverse["action"], inverse["value"])


@register("ui.click", "Press, toggle or select a control.", ElementArgs, verify=_verify,
          undo=_undo, hidden=True)
def click(args: ElementArgs, ctx) -> ToolResult:
    return _act(args, ctx, "click")


@register("ui.set_text", "Replace the text of a field.", SetTextArgs, risk=Risk.CONFIRM,
          verify=_verify, undo=_undo, hidden=True)
def set_text(args: SetTextArgs, ctx) -> ToolResult:
    return _act(args, ctx, "set_text", args.text)


@register("ui.select_line", "Select one line of a document.", SelectLineArgs, verify=_verify,
          hidden=True)
def select_line(args: SelectLineArgs, ctx) -> ToolResult:
    return _act(args, ctx, "select_line", args.line)
