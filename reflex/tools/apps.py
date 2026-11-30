"""
Apps and windows tools (proposal Table 5).

Windows: Start-Process / Win32; Ubuntu: gtk-launch / desktop files. Closing an
app may lose unsaved work, so ``apps.close`` is CONFIRM tier.
"""

from __future__ import annotations

import time

import psutil
from pydantic import BaseModel, Field

from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register
from reflex.tools.settings import NoArgs


class AppArgs(BaseModel):
    name: str = Field(description="App name, e.g. 'calculator', 'firefox', 'vs code'")


def _verify_open_app(args: AppArgs, result: ToolResult, ctx) -> bool:
    # Real desktops start apps asynchronously; give it a moment before checking.
    for _ in range(10):
        if ctx.adapter.is_app_running(args.name):
            return True
        if ctx.sandbox:
            break
        time.sleep(0.3)
    # Launchers such as gtk-launch may hand the app to another process name,
    # so on a real desktop a clean launch counts as success.
    return result.ok and not ctx.sandbox


def _undo_open_app(inverse: dict, ctx) -> None:
    ctx.adapter.close_app(inverse["name"])


@register("apps.open", "Open (launch) an application.", AppArgs,
          verify=_verify_open_app, undo=_undo_open_app, outputs=["app"])
def open_app(args: AppArgs, ctx) -> ToolResult:
    already = ctx.adapter.is_app_running(args.name)
    info = ctx.adapter.open_app(args.name)
    # Only undo (close) the app if it was not already running before.
    return ToolResult(output=info, inverse=None if already else {"name": args.name},
                      message=f"opened {args.name}")


def _verify_close_app(args: AppArgs, result: ToolResult, ctx) -> bool:
    return not ctx.adapter.is_app_running(args.name)


@register("apps.close", "Close an application (may lose unsaved work).", AppArgs,
          risk=Risk.CONFIRM, verify=_verify_close_app, outputs=["closed"])
def close_app(args: AppArgs, ctx) -> ToolResult:
    closed = ctx.adapter.close_app(args.name)
    if not closed:
        return ToolResult(ok=False, message=f"{args.name} is not running")
    if not ctx.sandbox:
        time.sleep(0.5)  # give processes time to exit before verify reads back
    return ToolResult(output={"closed": closed}, message=f"closed {', '.join(closed)}")


@register("apps.list", "List running applications.", NoArgs, outputs=["apps"])
def list_apps(args: NoArgs, ctx) -> ToolResult:
    if ctx.sandbox:
        apps = ctx.adapter.state()["running_apps"]
    else:
        apps = sorted({(p.info["name"] or "").removesuffix(".exe")
                       for p in psutil.process_iter(["name"]) if p.info["name"]})
    return ToolResult(output={"apps": apps}, message=f"{len(apps)} app(s) running")

