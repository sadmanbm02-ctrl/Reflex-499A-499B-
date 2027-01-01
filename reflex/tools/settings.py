"""
System settings tools: volume, mute, brightness, dark mode, Wi-Fi, Bluetooth, power mode.

Design principle 2, "verify instead of assuming": every setter reads the
value back through the adapter and compares it with what was asked. The
previous value is saved as the ``inverse`` so "undo that" restores it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from reflex.core.schemas import Risk, ToolResult
from reflex.tools.registry import register


class NoArgs(BaseModel):
    """For tools that take no arguments."""


class LevelArgs(BaseModel):
    level: int = Field(ge=0, le=100, description="0-100 percent")


class MuteArgs(BaseModel):
    muted: bool = Field(True, description="true to mute, false to unmute")


class EnabledArgs(BaseModel):
    enabled: bool = Field(True, description="true to turn on, false to turn off")


class ReadArgs(BaseModel):
    # "other" gives the model a way out: for "Is my VPN on?" it picked "wifi" without it
    setting: Literal["brightness", "dark_mode", "wifi", "bluetooth", "power_mode", "other"]


@register("settings.read", "Tell the brightness, the power mode, or whether dark mode, Wi-Fi or "
          "Bluetooth is on. Changes nothing.", ReadArgs, outputs=["value"])
def read(args: ReadArgs, ctx) -> ToolResult:
    if args.setting == "other":
        return ToolResult(ok=False, message="Reflex cannot read that setting")
    value = getattr(ctx.adapter, f"get_{args.setting}")()
    shown = ("on" if value else "off") if isinstance(value, bool) else value
    name = "Wi-Fi" if args.setting == "wifi" else args.setting.replace("_", " ")
    unit = "%" if args.setting == "brightness" else ""
    return ToolResult(output={"value": value}, message=f"{name} is {shown}{unit}")


# ---- volume -----------------------------------------------------------------
@register("settings.get_volume", "Tell the volume (0-100) and whether the sound is muted.", NoArgs,
          outputs=["level", "muted"])
def get_volume(args: NoArgs, ctx) -> ToolResult:
    level, muted = ctx.adapter.get_volume(), ctx.adapter.get_muted()
    return ToolResult(output={"level": level, "muted": muted},
                      message=f"volume is {level}%, {'muted' if muted else 'not muted'}")


def _verify_volume(args: LevelArgs, result: ToolResult, ctx) -> bool:
    # Read back; allow +-1 because some audio APIs round.
    return abs(ctx.adapter.get_volume() - args.level) <= 1


def _undo_volume(inverse: dict, ctx) -> None:
    ctx.adapter.set_volume(inverse["level"])


@register("settings.set_volume", "Set the output volume to a percentage.", LevelArgs,
          verify=_verify_volume, undo=_undo_volume, outputs=["level", "previous"])
def set_volume(args: LevelArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_volume()
    ctx.adapter.set_volume(args.level)
    return ToolResult(output={"level": args.level, "previous": previous},
                      inverse={"level": previous},
                      message=f"volume {previous}% -> {args.level}%")


def _verify_mute(args: MuteArgs, result: ToolResult, ctx) -> bool:
    return ctx.adapter.get_muted() == args.muted


def _undo_mute(inverse: dict, ctx) -> None:
    ctx.adapter.set_muted(inverse["muted"])


@register("settings.mute", "Mute or unmute the speakers.", MuteArgs,
          verify=_verify_mute, undo=_undo_mute, outputs=["muted"])
def mute(args: MuteArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_muted()
    ctx.adapter.set_muted(args.muted)
    return ToolResult(output={"muted": args.muted}, inverse={"muted": previous},
                      message="muted" if args.muted else "unmuted")


# ---- brightness -------------------------------------------------------------
def _verify_brightness(args: LevelArgs, result: ToolResult, ctx) -> bool:
    return abs(ctx.adapter.get_brightness() - args.level) <= 2


def _undo_brightness(inverse: dict, ctx) -> None:
    ctx.adapter.set_brightness(inverse["level"])


@register("settings.set_brightness", "Set screen brightness to a percentage.", LevelArgs,
          verify=_verify_brightness, undo=_undo_brightness, outputs=["level", "previous"])
def set_brightness(args: LevelArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_brightness()
    ctx.adapter.set_brightness(args.level)
    return ToolResult(output={"level": args.level, "previous": previous},
                      inverse={"level": previous},
                      message=f"brightness {previous}% -> {args.level}%")


# ---- louder, darker ("volume up"; the planner sets a level, so it never sees this) ------
class StepArgs(BaseModel):
    setting: Literal["volume", "brightness"]
    by: int = Field(ge=-100, le=100, description="percent more, or less with a minus")


def _verify_step(args: StepArgs, result: ToolResult, ctx) -> bool:
    now = getattr(ctx.adapter, f"get_{args.setting}")()
    return abs(now - result.output["level"]) <= 2


def _undo_step(inverse: dict, ctx) -> None:
    getattr(ctx.adapter, f"set_{inverse['setting']}")(inverse["level"])


@register("settings.step", "Turn the volume or the screen brightness up or down.", StepArgs,
          verify=_verify_step, undo=_undo_step, outputs=["level", "previous"], hidden=True)
def step(args: StepArgs, ctx) -> ToolResult:
    previous = getattr(ctx.adapter, f"get_{args.setting}")()
    lowest = 0 if args.setting == "volume" else min(previous, 5)  # never down to a black screen
    level = min(100, max(lowest, previous + args.by))
    getattr(ctx.adapter, f"set_{args.setting}")(level)
    muted = args.setting == "volume" and ctx.adapter.get_muted()
    return ToolResult(output={"level": level, "previous": previous},
                      inverse={"setting": args.setting, "level": previous},
                      message=f"{args.setting} {previous}% -> {level}%"
                              + (", but the sound is muted" if muted else ""))


# ---- dark mode --------------------------------------------------------------
def _verify_dark(args: EnabledArgs, result: ToolResult, ctx) -> bool:
    return ctx.adapter.get_dark_mode() == args.enabled


def _undo_dark(inverse: dict, ctx) -> None:
    ctx.adapter.set_dark_mode(inverse["enabled"])


@register("settings.set_dark_mode", "Turn dark mode on or off.", EnabledArgs,
          verify=_verify_dark, undo=_undo_dark, outputs=["enabled"])
def set_dark_mode(args: EnabledArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_dark_mode()
    ctx.adapter.set_dark_mode(args.enabled)
    return ToolResult(output={"enabled": args.enabled}, inverse={"enabled": previous},
                      message=f"dark mode {'on' if args.enabled else 'off'}")


# ---- Wi-Fi (changing network state needs confirmation, Table 6) --------------
def _verify_wifi(args: EnabledArgs, result: ToolResult, ctx) -> bool:
    return ctx.adapter.get_wifi() == args.enabled


def _undo_wifi(inverse: dict, ctx) -> None:
    ctx.adapter.set_wifi(inverse["enabled"])


@register("settings.set_wifi", "Turn Wi-Fi on or off.", EnabledArgs, risk=Risk.CONFIRM,
          verify=_verify_wifi, undo=_undo_wifi, outputs=["enabled"])
def set_wifi(args: EnabledArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_wifi()
    ctx.adapter.set_wifi(args.enabled)
    return ToolResult(output={"enabled": args.enabled}, inverse={"enabled": previous},
                      message=f"Wi-Fi {'on' if args.enabled else 'off'}")


# ---- Proxy (only the PC Doctor uses it, so the planner never sees it) ----------
def _verify_proxy(args: EnabledArgs, result: ToolResult, ctx) -> bool:
    return ctx.adapter.get_proxy() == args.enabled


def _undo_proxy(inverse: dict, ctx) -> None:
    ctx.adapter.set_proxy(inverse["enabled"])


@register("settings.set_proxy", "Use the proxy of the internet settings, or not.", EnabledArgs,
          risk=Risk.CONFIRM, verify=_verify_proxy, undo=_undo_proxy, outputs=["enabled"],
          hidden=True)
def set_proxy(args: EnabledArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_proxy()
    ctx.adapter.set_proxy(args.enabled)
    return ToolResult(output={"enabled": args.enabled}, inverse={"enabled": previous},
                      message=f"proxy {'on' if args.enabled else 'off'}")


# ---- Bluetooth (asked: a mouse or keyboard may depend on it) -------------------
def _verify_bluetooth(args: EnabledArgs, result: ToolResult, ctx) -> bool:
    return ctx.adapter.get_bluetooth() == args.enabled


def _undo_bluetooth(inverse: dict, ctx) -> None:
    ctx.adapter.set_bluetooth(inverse["enabled"])


@register("settings.set_bluetooth", "Turn Bluetooth on or off (it cannot pair or connect devices).",
          EnabledArgs, risk=Risk.CONFIRM, verify=_verify_bluetooth, undo=_undo_bluetooth,
          outputs=["enabled"])
def set_bluetooth(args: EnabledArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_bluetooth()
    ctx.adapter.set_bluetooth(args.enabled)
    return ToolResult(output={"enabled": args.enabled}, inverse={"enabled": previous},
                      message=f"Bluetooth {'on' if args.enabled else 'off'}")


# ---- power mode ----------------------------------------------------------------
class ModeArgs(BaseModel):
    mode: Literal["saver", "balanced", "performance"]


def _verify_mode(args: ModeArgs, result: ToolResult, ctx) -> bool:
    return ctx.adapter.get_power_mode() == args.mode


def _undo_mode(inverse: dict, ctx) -> None:
    ctx.adapter.set_power_mode(inverse["mode"])


@register("settings.set_power_mode", "Choose the power mode: battery saver, balanced or best "
          "performance.", ModeArgs, verify=_verify_mode, undo=_undo_mode,
          outputs=["mode", "previous"])
def set_power_mode(args: ModeArgs, ctx) -> ToolResult:
    previous = ctx.adapter.get_power_mode()
    ctx.adapter.set_power_mode(args.mode)
    return ToolResult(output={"mode": args.mode, "previous": previous},
                      inverse=None if previous == "other" else {"mode": previous},
                      message=f"power mode {previous} -> {args.mode}")
