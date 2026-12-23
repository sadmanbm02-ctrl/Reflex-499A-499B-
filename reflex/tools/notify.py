"""
Desktop notifications (Windows toast / notify-send on Ubuntu) and timers.
"""

from __future__ import annotations

import datetime
import re
import time

from pydantic import BaseModel, Field, field_validator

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


def clock_times(text: str) -> set[tuple[int, int]]:
    """The clock times in a text, as (hour, minute): "7 am", "8:15 pm", "17:30"."""
    found = set()
    text = re.sub(r"\bnoon\b", "12 pm", re.sub(r"\bmidnight\b", "12 am", text.lower()))
    for hour, minute, half in re.findall(r"\b(\d{1,2})(?::([0-5]\d))?(?: ?([ap])\.?m\b)?", text):
        hour = int(hour)
        if (minute or half) and hour < 24:
            if half and hour <= 12:
                hour = hour % 12 + (12 if half == "p" else 0)
            found.add((hour, int(minute or 0)))
    return found


_SECONDS = {"s": 1, "m": 60, "h": 3600}
_SHORT = {"sec": "seconds", "min": "minutes", "hr": "hours"}


def _wait_s(when: str) -> float:
    number, unit = when.split()
    return float(number) * _SECONDS[unit[0]]


class TimerArgs(BaseModel):
    # The user's own words: Qwen3 8B wrote 7 am as 420 minutes and 8:15 pm as 18:15.
    when: str = Field(pattern=r"^(\d{1,4}(\.\d{1,2})? (second|minute|hour)s?"
                              r"|\d{1,2}(:[0-5]\d)? [ap]m|\d{1,2}:[0-5]\d|noon|midnight)$",
                      description='The time as the user said it, not converted: "20 minutes", '
                                  '"1.5 hours", "7 am", "8:15 pm" or "17:30"')
    message: str = Field("Time is up", description="What to remind the user of")

    @field_validator("when", mode="before")
    @classmethod
    def _one_spelling(cls, when: object) -> str:
        """ "7 a.m.", "8:15PM", "10 mins", "1 hour and 30 minutes" and "tomorrow at 7 am" (the
        next 7 am, see cannot_do)."""
        text = re.sub(r"([ap])\.m\b\.?", r"\1m", str(when).lower().strip())
        text = re.sub(r"^tomorrow(?: at)? | tomorrow$", "", re.sub(r"(\d)([a-z])", r"\1 \2", text))
        text = re.sub(r"\b(sec|min|hr)s?\b", lambda m: _SHORT[m[1]], text)
        return re.sub(r"^(\d+) hours?(?: and)? (\d+) minutes?$",
                      lambda m: f"{int(m[1]) * 60 + int(m[2])} minutes", text)

    @field_validator("when")
    @classmethod
    def _within_a_day(cls, when: str) -> str:
        if not clock_times(when) and (" " not in when or when[-1] == "m"
                                      or not 0 < _wait_s(when) <= 86400):
            raise ValueError("not a time within a day")
        return when


@register("notify.timer", "Set a timer, alarm or reminder: shows a message once, "
          "later (within a day).",
          TimerArgs, verify=_verify_later, undo=_undo_later, outputs=["due"])
def timer(args: TimerArgs, ctx) -> ToolResult:
    if times := clock_times(args.when):
        now = datetime.datetime.now()
        hour, minute = times.pop()
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if when <= now:
            when += datetime.timedelta(days=1)
        due = when.timestamp()
    else:
        due = time.time() + _wait_s(args.when)
    clock = f"{datetime.datetime.fromtimestamp(due):%H:%M}"
    entry = ctx.adapter.start_later(due, "remind", args.message)
    return ToolResult(output={"due": clock}, inverse=entry,
                      message=f"reminder at {clock}: {args.message} (lost if the PC restarts)")
