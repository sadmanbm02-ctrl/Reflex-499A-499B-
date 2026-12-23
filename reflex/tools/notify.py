"""
Desktop notifications (Windows toast / notify-send on Ubuntu) and timers.
"""

from __future__ import annotations

import datetime
import time

from pydantic import BaseModel, Field, model_validator

from reflex.core.schemas import ToolResult
from reflex.tools.power import _undo_later, _verify_later
from reflex.tools.registry import register


class NotifyArgs(BaseModel):
    title: str = Field("Reflex", description="Notification title")
    message: str = Field(description="Notification text")


@register("notify.send", "Show a desktop notification.", NotifyArgs)
def notify(args: NotifyArgs, ctx) -> ToolResult:
    ctx.adapter.notify(args.title, args.message)
    return ToolResult(message=f"notification: {args.message}")


class TimerArgs(BaseModel):
    minutes: float | None = Field(None, gt=0, le=1440, description="Minutes from now")
    at: str | None = Field(None, pattern=r"^([01]?\d|2[0-3]):[0-5]\d$",
                           description="Or a clock time, 24-hour HH:MM")
    message: str = Field("Time is up", description="What to remind the user of")

    @model_validator(mode="after")
    def _one_time(self):
        if (self.minutes is None) == (self.at is None):
            raise ValueError("give either minutes or at")
        return self


@register("notify.timer", "Set a timer or reminder: shows a message once, later (within a day).",
          TimerArgs, verify=_verify_later, undo=_undo_later, outputs=["due"])
def timer(args: TimerArgs, ctx) -> ToolResult:
    if args.at:
        now = datetime.datetime.now()
        hour, minute = map(int, args.at.split(":"))
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if when <= now:
            when += datetime.timedelta(days=1)
        due = when.timestamp()
    else:
        due = time.time() + args.minutes * 60
    clock = f"{datetime.datetime.fromtimestamp(due):%H:%M}"
    entry = ctx.adapter.start_later(due, "remind", args.message)
    return ToolResult(output={"due": clock}, inverse=entry,
                      message=f"reminder at {clock}: {args.message} (lost if the PC restarts)")
