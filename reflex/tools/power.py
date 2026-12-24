"""
Power and session tools: lock, sleep, restart, shut down, battery status.

Sleep, restart and shut down are always asked about, run after every other step of the
plan (core/validate.py), and never force an app to close.
"""

from __future__ import annotations

import time

from reflex.core.schemas import Risk, ToolResult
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
                      + (" (charging)" if info["plugged_in"] else " (not charging)"))


WAIT_S = 30  # time to change your mind, and for Reflex to finish its records


def _undo_later(inverse: dict, ctx) -> None:
    ctx.adapter.cancel_later(inverse)


def _verify_later(args, result: ToolResult, ctx) -> bool:
    return ctx.adapter.is_waiting(result.inverse)


@register("power.sleep", "Put the whole computer to sleep now: one step, never close the apps "
          "first. Not after some minutes, not a sleep setting, not the screen.",
          NoArgs, risk=Risk.CONFIRM)
def sleep(args: NoArgs, ctx) -> ToolResult:
    ctx.adapter.sleep()
    return ToolResult(message="the computer went to sleep")


@register("power.shut_down", "Shut down the whole computer now: one step, never close the "
          "apps first. Not for an app, not at a later time.",
          NoArgs, risk=Risk.CONFIRM, verify=_verify_later, undo=_undo_later)
def shut_down(args: NoArgs, ctx) -> ToolResult:
    entry = ctx.adapter.start_later(time.time() + WAIT_S, "shut_down")
    return ToolResult(inverse=entry, message=f"shutting down in {WAIT_S} seconds; "
                                             "\"undo that\" stops it")


@register("power.restart", "Restart the whole computer now: one step, never close the "
          "apps first. Not for an app, not at a later time.",
          NoArgs, risk=Risk.CONFIRM, verify=_verify_later, undo=_undo_later)
def restart(args: NoArgs, ctx) -> ToolResult:
    entry = ctx.adapter.start_later(time.time() + WAIT_S, "restart")
    return ToolResult(inverse=entry, message=f"restarting in {WAIT_S} seconds; "
                                             "\"undo that\" stops it")
