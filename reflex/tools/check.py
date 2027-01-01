"""
PC Doctor as a tool: it only looks. The repair is offered by reflex/core/treat.py, so a learned
request repeats the check and never an old repair.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from reflex.checkup import ABOUT, TROUBLE, find
from reflex.tools.registry import ToolResult, register


class CheckArgs(BaseModel):
    problem: Literal["internet", "sound", "slow"] = Field(
        description="internet: pages do not load; sound: nothing is heard; slow: the PC is slow")


@register("pc.check", "Find out why the internet or the sound does not work, or why this computer "
          "is slow, and offer the repair.", CheckArgs, outputs=["cause", "says"],
          when=rf"(?=.*(?:{ABOUT}))(?=.*\b(?:{TROUBLE})\b)")
def check(args: CheckArgs, ctx) -> ToolResult:
    facts = ctx.adapter.facts(args.problem)
    found = find(args.problem, facts)
    what = "why it is slow" if args.problem == "slow" else f"the {args.problem}"
    return ToolResult(output={"cause": found.id, "says": found.says, "facts": facts},
                      message=f"looked at {what}")
