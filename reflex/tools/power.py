"""
Power and session tools: lock the screen, battery status.

Sleep / restart / shut down arrive in CSE499B (they will be CONFIRM tier).
"""

from __future__ import annotations

from reflex.core.schemas import ToolResult
from reflex.tools.registry import register
from reflex.tools.settings import NoArgs


@register("power.lock", "Lock the screen.", NoArgs)
def lock(args: NoArgs, ctx) -> ToolResult:
    ctx.adapter.lock_screen()
    return ToolResult(message="screen locked")


@register("power.battery", "Battery percentage and charging state.", NoArgs,
          outputs=["percent", "plugged_in"])
def battery(args: NoArgs, ctx) -> ToolResult:
    info = ctx.adapter.battery()
    if info is None:
        return ToolResult(output={"percent": None, "plugged_in": True},
                          message="no battery (desktop or VM)")
    return ToolResult(output=info, message=f"battery {info['percent']}%"
                      + (" (charging)" if info["plugged_in"] else ""))

