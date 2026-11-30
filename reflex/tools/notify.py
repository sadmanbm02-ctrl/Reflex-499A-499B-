"""
Desktop notifications (Windows toast / notify-send on Ubuntu).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from reflex.core.schemas import ToolResult
from reflex.tools.registry import register


class NotifyArgs(BaseModel):
    title: str = Field("Reflex", description="Notification title")
    message: str = Field(description="Notification text")


@register("notify.send", "Show a desktop notification.", NotifyArgs)
def notify(args: NotifyArgs, ctx) -> ToolResult:
    ctx.adapter.notify(args.title, args.message)
    return ToolResult(message=f"notification: {args.message}")
