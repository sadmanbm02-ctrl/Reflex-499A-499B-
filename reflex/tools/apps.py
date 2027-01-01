"""
Apps and windows tools (proposal Table 5).

Windows: Start-Process / Win32; Ubuntu: gtk-launch / desktop files. Closing an
app may lose unsaved work, so ``apps.close`` is CONFIRM tier.
"""

from __future__ import annotations

import time
from typing import Literal

import psutil
from pydantic import BaseModel, Field

from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register
from reflex.tools.settings import NoArgs


class AppArgs(BaseModel):
    name: str = Field(description="App name, e.g. 'calculator', 'firefox', 'vs code'")


def _becomes(running: bool, args: AppArgs, ctx) -> bool:
    """Programs start and end in their own time: look again until it is so, for up to 3 s."""
    end = time.perf_counter() + 3
    while not (so := ctx.adapter.is_app_running(args.name) == running) and not ctx.sandbox:
        if time.perf_counter() > end:
            break
        time.sleep(0.03)
    return so


def _verify_open_app(args: AppArgs, result: ToolResult, ctx) -> bool:
    if _becomes(True, args, ctx):
        return True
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
    return _becomes(False, args, ctx)


def _not_running(args: AppArgs, ctx) -> str | None:
    return None if ctx.adapter.is_app_running(args.name) else f"{args.name} is not running"


@register("apps.close", "Close or quit an application (may lose unsaved work).", AppArgs,
          risk=Risk.CONFIRM, verify=_verify_close_app, outputs=["closed"], cannot=_not_running)
def close_app(args: AppArgs, ctx) -> ToolResult:
    closed = ctx.adapter.close_app(args.name)
    if not closed:
        return ToolResult(ok=False, message=f"{args.name} is not running")
    if not _becomes(False, args, ctx):  # said here, so that nobody is asked to close it again
        return ToolResult(ok=False, message=f"{args.name} is still open, it may be asking "
                                            "whether to save your work")
    return ToolResult(output={"closed": closed}, message=f"closed {', '.join(closed)}")


class WindowArgs(BaseModel):
    app: str = Field(description="App name or window title, or 'all' (minimize only)")
    action: Literal["focus", "minimize", "maximize", "restore", "left", "right"] = Field(
        description="focus: bring to the front; left/right: fill that half of the screen")


def _undo_window(inverse: dict, ctx) -> None:
    ctx.adapter.restore_windows(inverse["windows"])


@register("apps.window", "Move or size a whole open window, or bring it to the "
          "front. To click or select something inside it, use needs in_app.",
          WindowArgs, undo=_undo_window, os=frozenset({"windows"}), outputs=["count"])
def arrange_window(args: WindowArgs, ctx) -> ToolResult:
    # Windows only: GNOME on Wayland gives programs no way to move another program's window.
    before = ctx.adapter.arrange(args.app, args.action)
    return ToolResult(output={"count": len(before)}, inverse={"windows": before},
                      message=f"{args.action}: "
                              + "; ".join(str(w.get("title") or w["app"])[:60] for w in before))


@register("apps.windows", "List the windows that are open now.", NoArgs, outputs=["windows"])
def list_windows(args: NoArgs, ctx) -> ToolResult:
    windows = ctx.adapter.windows()
    return ToolResult(output={"windows": windows}, message=(
        "; ".join(f"{w['title'][:60]} ({w['app']})" for w in windows) or "no windows are open"))


class ListArgs(BaseModel):
    name: str = Field("", description="Only this app, e.g. chrome")


@register("apps.list", "List running applications.", ListArgs, outputs=["apps"])
def list_apps(args: ListArgs, ctx) -> ToolResult:
    if args.name:
        running = ctx.adapter.is_app_running(args.name)
        return ToolResult(output={"apps": [args.name] if running else []},
                          message=f"{args.name} is {'' if running else 'not '}running")
    try:
        what, apps = "app(s) open", {w["app"] for w in ctx.adapter.windows()}
    except RuntimeError:  # this desktop does not say which windows there are
        what, apps = "program(s) running", {p.info["name"] for p in psutil.process_iter(["name"])}
    names = sorted(apps - {"", None})
    more = f" and {len(names) - 20} more" if len(names) > 20 else ""
    return ToolResult(output={"apps": names}, message=(
        f"{len(names)} {what}" + (f": {', '.join(names[:20])}{more}" if names else "")))

