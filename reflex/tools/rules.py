"""
Rules for new files: "whenever a PDF lands in Downloads, move it to Documents/PDFs".

The planner never sees these tools. Only the sentence itself leads to them (reflex/rules.py),
so no model and no text in a file can set up something that runs again and again.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register


def _change(numbers: list[int], state: str, ctx) -> dict:
    """Set the state of these rules. Returns what undo needs."""
    old = {saved.id: saved.state for saved in ctx.rules.all() if saved.id in numbers}
    for number in old:
        ctx.rules.change(number, state)
    return {"states": list(old.items())}


def _undo(inverse: dict, ctx) -> None:
    for number, state in inverse["states"]:
        ctx.rules.change(number, state)


class AddArgs(BaseModel):
    text: str = Field(description="The rule in the person's own words")


def _cannot_add(args: AddArgs, ctx) -> str | None:
    from reflex import moments
    from reflex.rules import Rule, cannot_read, planned  # only here: most requests are no rule
    from reflex.safety.policy import SafetyShield

    rule = planned(args.text, ctx)
    if isinstance(rule, moments.Moment):
        return moments.cannot(rule, ctx) or _there_already(rule, ctx)
    if not isinstance(rule, Rule):
        return rule or "That is not a rule."
    folder = ctx.resolve(rule.folder)
    if not folder.is_dir():
        return f"There is no folder {ctx.pretty(folder)}, so no file can land there."
    shield = SafetyShield(ctx)
    for step in rule.steps([folder / "new file"]):
        decision = shield.check_step(step.tool, step.args, args.text)
        if decision.tier is not Risk.SAFE:  # when the rule runs there is nobody to ask
            return f"A rule cannot do that: {decision.reason}."
    for what, to in rule.do:
        if what != "tell" and ctx.resolve(to) == folder:
            return f"The files are in {ctx.pretty(folder)} already, so there is nothing to {what}."
    return _there_already(rule, ctx) or ((cannot_read(ctx) or None) if rule.slow else None)


def _there_already(rule, ctx) -> str | None:
    for saved in ctx.rules.all():
        if (saved.rule.when(), saved.rule.then()) == (rule.when(), rule.then()):
            return (f"You have this rule already: it is rule {saved.id}"
                    + (f', and it is paused. Say "resume rule {saved.id}".'
                       if saved.state == "paused" else "."))
    return None


@register("rules.add", "Set up a rule: new files, time or battery.", AddArgs, risk=Risk.CONFIRM,
          undo=_undo, hidden=True, cannot=_cannot_add)
def add(args: AddArgs, ctx) -> ToolResult:
    from reflex.rules import Rule, planned

    rule = planned(args.text, ctx)
    number = ctx.rules.add(args.text, rule,
                           ctx.resolve(rule.folder) if isinstance(rule, Rule) else None)
    return ToolResult(
        output={"number": number}, inverse={"states": [(number, "removed")]},
        message=f"rule {number} is on: {rule.when()}, {rule.then()}. It works while the window "
                'is open, or with "reflex watch"')


class ChangeArgs(BaseModel):
    state: Literal["on", "paused", "removed"]
    number: int = Field(-1, description="The rule; 0: all of them; -1: the only one")


def _numbers(args: ChangeArgs, ctx) -> list[int]:
    there = [saved.id for saved in ctx.rules.all()]
    return there if args.number == 0 or args.number == -1 and len(there) == 1 else [
        n for n in there if n == args.number]


def _cannot_change(args: ChangeArgs, ctx) -> str | None:
    if _numbers(args, ctx):
        return None
    if not (there := [str(saved.id) for saved in ctx.rules.all()]):
        return "You have no rules."
    return ("Which rule? Say its number: " if args.number < 1 else
            f"There is no rule {args.number}. You have: ") + ", ".join(there) + "."


@register("rules.change", "Pause, resume or remove a rule.", ChangeArgs, undo=_undo, hidden=True,
          cannot=_cannot_change)
def change(args: ChangeArgs, ctx) -> ToolResult:
    numbers = _numbers(args, ctx)
    what = "rule" + ("s " if len(numbers) > 1 else " ") + ", ".join(map(str, numbers))
    return ToolResult(
        output={"numbers": numbers}, inverse=_change(numbers, args.state, ctx),
        message=f"{what}: {args.state}" + (
            ". Files that came meanwhile are next" if args.state == "on" else ""))


class ListArgs(BaseModel):
    pass


@register("rules.list", "Show the rules.", ListArgs, hidden=True)
def show(args: ListArgs, ctx) -> ToolResult:
    from reflex.rules import Rule

    lines = []
    for saved in ctx.rules.all():
        of_files = isinstance(saved.rule, Rule)
        count = ctx.rules.handled(saved.id) if of_files else ctx.rules.runs(saved.id)
        what = ("file" if of_files else "run") + ("" if count == 1 else "s")
        lines.append(f"rule {saved.id} is {saved.state}: {saved.rule.when()}, "
                     f"{saved.rule.then()}. {count} {what} so far")
    return ToolResult(
        output={"text": "\n".join(lines), "count": len(lines)},
        message="\n".join(lines) or 'you have no rules yet. Say for example: "whenever a PDF '
                                    'lands in Downloads, move it to Documents/PDFs"')
