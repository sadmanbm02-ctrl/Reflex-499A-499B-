"""
Safety Shield - risk tiers (proposal Section 4.8, Table 6).

Every step passes through the Shield twice:

1. ``check_plan``  - before anything runs. If any step is BLOCKED the whole
                     plan is refused, so a dangerous plan never half-runs.
2. ``check_step``  - right before each step runs, with references resolved
                     (e.g. now we know *how many* files ``$s2.paths`` holds).

Tier of a step = the riskier of:

* the tool's own tier (``files.delete`` is BLOCKED, ``apps.close`` is CONFIRM)
* dynamic rules:
    - writing/moving anything outside the user's home folder      -> BLOCKED
    - touching system folders (C:\\Windows, /etc, /usr, ...)        -> BLOCKED
    - moving / copying / trashing more than N files (default 3)    -> CONFIRM
    - overwriting an existing file                                 -> CONFIRM
    - the injection boundary says the step is outside the request  -> BLOCKED
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reflex.adapters.base import ACTS_AT_ONCE
from reflex.core.schemas import Plan, Risk, Step
from reflex.core.validate import INNER_RE
from reflex.safety.scope import _words, out_of_scope_reason
from reflex.tools.registry import REGISTRY

# Tools that change files, and which of their arguments hold paths.
WRITE_PATH_ARGS: dict[str, list[str]] = {
    "files.make_dir": ["path"],
    "files.move": ["sources", "dest"],
    "files.copy": ["dest"],
    "files.rename": ["path"],
    "files.trash": ["paths"],
    "files.delete": ["paths"],
    "files.zip": ["dest"],
    "pdf.join": ["dest"],
    "pdf.pages": ["dest"],
    "files.unzip": ["dest"],
    "files.write_text": ["path"],
    "files.organize_by_type": ["folder"],
    "web.download": ["folder"],
    "screen.capture": ["folder"],
    "data.fetch": ["folder"],
    "data.split": ["path", "out"],
    "data.train": ["path", "model_out"],
    "data.predict": ["path", "out"],
}

# Tools whose "many items" version needs confirmation.
BULK_ARGS: dict[str, str] = {"files.move": "sources", "files.copy": "sources",
                             "files.trash": "paths"}

SYSTEM_DIRS = [
    "C:/Windows", "C:/Program Files", "C:/Program Files (x86)", "C:/ProgramData",
    "/etc", "/usr", "/bin", "/sbin", "/boot", "/lib", "/var", "/sys", "/proc", "/root",
]


RISKY_CONTROL = re.compile(
    r"\b(delete|remove|erase|discard|send|submit|post|publish|share|pay|buy|purchase|order|"
    r"install|uninstall|format drive|overwrite|replace|paste|cut|save|don.t save|close|exit|"
    r"quit|sign out|log out|shut down|restart|accept|agree|allow|yes|ok|confirm|open|run|"
    r"empty|recycle|reset|clear)\b",
    re.IGNORECASE)


@dataclass

class Decision:
    """The Shield's verdict for one step."""

    tier: Risk
    reason: str = ""
    effect: str = ""  # human-readable description shown in confirmation prompts
    person: bool = False  # only a person may answer, not --yes


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    return [value] if isinstance(value, str) else [str(v) for v in value]


def _is_reference(value: Any) -> bool:
    """True if the value starts with a reference ("$s1.path"), not just any "$"."""
    return isinstance(value, str) and INNER_RE.match(value) is not None


class SafetyShield:
    def __init__(self, ctx):
        self.ctx = ctx

    # ------------------------------------------------------------------ #
    def check_plan(self, plan: Plan, request: str) -> list[tuple[Step, Decision]]:
        """Static check of a whole plan before execution (references unresolved)."""
        # Remember which folder each files.find step searches, so that a later
        # "files.trash($s1.paths)" can be scope-checked against that folder.
        ref_roots = {s.id: (str(s.args["root"]), str(s.args.get("pattern", ""))) for s in plan.steps
                     if s.tool == "files.find" and isinstance(s.args.get("root"), str)}
        return [(step, self.check_step(step.tool, step.args, request, ref_roots))
                for step in plan.steps]

    def check_step(self, tool_name: str, args: dict[str, Any], request: str,
                   ref_roots: dict[str, tuple[str, str]] | None = None) -> Decision:
        """Decide the tier of one step. Works with or without resolved references."""
        tool = REGISTRY.get(tool_name)
        if tool is None:
            return Decision(Risk.BLOCKED, f"unknown tool {tool_name}")

        tier = tool.risk
        reasons: list[str] = []
        if tier is Risk.BLOCKED:
            reasons.append(_blocked_reason(tool_name))
        elif tier is Risk.CONFIRM:
            reasons.append(f"{tool_name} is a Confirm-tier action")

        # A desktop file association can launch a program just as apps.open can.
        # A sandbox only records the action. Recheck on replay as well as on a new plan.
        if (not self.ctx.sandbox and tool_name in {"files.open", "apps.open"}
                and not _only_opens(tool_name, args, request, self.ctx)):
            tier = Risk.max(tier, Risk.CONFIRM)
            reasons.append("opens a file or program on your desktop")

        # Rule: paths written to must stay inside the user's home, away from system folders.
        for key in WRITE_PATH_ARGS.get(tool_name, []):
            for raw in _as_list(args.get(key)):
                # Only a plan-time check (ref_roots given) has unfilled references.
                # At run time a leading "$" is just text and is checked like any path.
                if ref_roots is not None and _is_reference(raw):
                    continue
                path = self.ctx.resolve(raw)
                if _is_system_path(path):
                    tier = Risk.BLOCKED
                    reasons.append(f"{raw} is a system folder")
                elif not self.ctx.is_inside_home(path):
                    tier = Risk.BLOCKED
                    reasons.append(f"{raw} is outside your user folders")

        # Rule: a click that cannot be taken back, or on a control we cannot name, is asked.
        if tool_name in ("ui.click", "page.click"):
            control = str(args.get("control", ""))
            if not args.get("safe") or not control or RISKY_CONTROL.search(control):
                tier = Risk.max(tier, Risk.CONFIRM)
                where = "on a web page" if tool_name == "page.click" else "in another app"
                reasons.append(f"presses '{control or 'an unnamed control'}' {where}")

        # Rule: bulk file operations need confirmation.
        bulk_key = BULK_ARGS.get(tool_name)
        if bulk_key and not _is_reference(args.get(bulk_key)):
            count = len(_as_list(args.get(bulk_key)))
            if count > self.ctx.config.confirm_bulk_threshold:
                tier = Risk.max(tier, Risk.CONFIRM)
                reasons.append(f"affects {count} files")

        # Rule: overwriting an existing file needs confirmation.
        if tool_name == "files.write_text" and args.get("overwrite"):
            path = self.ctx.resolve(args.get("path", ""))
            if path.exists():
                tier = Risk.max(tier, Risk.CONFIRM)
                reasons.append("overwrites an existing file")

        # Rule: a line is added without a question only to the file that the user named.
        if tool_name == "files.write_text" and args.get("keep"):
            path = self.ctx.resolve(args.get("path", ""))
            if path.exists() and not _words(path.stem) <= _words(request):
                tier = Risk.max(tier, Risk.CONFIRM)
                reasons.append("adds to a file you did not name")

        # Rule: injection boundary - destructive steps must stay within what the user named.
        scope_reason = out_of_scope_reason(tool_name, args, request, self.ctx, ref_roots)
        if scope_reason:
            tier = Risk.BLOCKED
            reasons.append(scope_reason)

        return Decision(tier, "; ".join(reasons), describe_effect(tool_name, args, self.ctx))


def _only_opens(tool_name: str, args: dict[str, Any], request: str, ctx) -> bool:
    """A folder of yours, or an app that is all your own sentence asks for ("open Photos")."""
    if tool_name == "files.open":  # a folder opens in the file manager and starts nothing
        path = ctx.resolve(args.get("path", ""))
        return ctx.is_inside_home(path) and path.is_dir()
    from reflex.everyday import apps_to_open  # local import: it needs the skill library

    name = str(args.get("name", "")).strip().lower()
    return bool(name) and name in apps_to_open(request, ctx) and not ACTS_AT_ONCE.search(name)


def _blocked_reason(tool_name: str) -> str:
    if tool_name == "files.delete":
        return ("permanent deletion is blocked - you can move items to the trash instead, "
                "or delete them by hand")
    return f"{tool_name} is in the Blocked tier"


def _is_system_path(path: Path) -> bool:
    text = path.as_posix().lower()
    return any(text == d.lower() or text.startswith(d.lower() + "/") for d in SYSTEM_DIRS)


def describe_effect(tool_name: str, args: dict[str, Any], ctx) -> str:
    """Exact effect shown before a Confirm-tier step (file list, process name, ...)."""
    if tool_name.startswith("forged."):
        tool = REGISTRY[tool_name]
        return (f"run the tool you added, '{tool_name}' ({tool.description}), "
                f"with {str(args)[:200]}")
    if tool_name == "rules.add":
        from reflex.rules import planned  # local import: it needs the tools

        rule = planned(str(args.get("text")), ctx)
        if rule is None or isinstance(rule, str):
            return "set up a rule"
        return (f"from now on, {rule.when()}: {rule.then()}, without asking each time"
                + (". The model on this PC looks at every new photo and PDF there"
                   if getattr(rule, "reads", False) else ""))
    if tool_name == "ui.click":
        return f"press '{str(args.get('control') or args.get('element'))[:80]}' in the open window"
    if tool_name == "ui.save":
        return f"save '{str(args.get('window'))[:80]}' with Ctrl+S (this cannot be undone)"
    if tool_name.startswith("page."):
        control = str(args.get("control") or args.get("element"))[:80]
        where = f"on the web page at {args.get('site')}"
        if tool_name == "page.set_text":
            return f"type {str(args.get('text', ''))[:80]!r} into '{control}' {where}"
        return f"press '{control}' {where}"
    if tool_name == "screen.click":
        return (f"click '{str(args.get('control'))[:80]}' at the spot the pointer showed just "
                f"before this question, in '{str(args.get('window'))[:80]}' (found by looking; "
                "this cannot be undone)")
    if tool_name == "ui.set_text":
        return(f"replace the text of '{args.get('control') or args.get('element')}' with "
                f"{str(args.get('text', ''))[:80]!r}")

    def where(value: Any) -> str:
        return value if _is_reference(value) else ctx.pretty(ctx.resolve(str(value)))

    def short(paths: list[str]) -> str:
        names = [Path(p).name for p in paths]
        more = f" (+{len(names) - 5} more)" if len(names) > 5 else ""
        return ", ".join(names[:5]) + more

    if tool_name in ("files.move", "files.copy"):
        verb = "move" if tool_name == "files.move" else "copy"
        srcs = _as_list(args.get("sources"))
        if srcs and _is_reference(srcs[0]):
            return f"{verb} files from {srcs[0]} to {where(args.get('dest'))}"
        return f"{verb} {len(srcs)} file(s) [{short(srcs)}] to {where(args.get('dest'))}"
    if tool_name in ("files.trash", "files.delete"):
        paths = _as_list(args.get("paths"))
        verb = "move to trash" if tool_name == "files.trash" else "PERMANENTLY delete"
        return f"{verb}: {short(paths) if paths and not _is_reference(paths[0]) else paths}"
    if tool_name == "web.download":
        return f"download {args.get('url')} into {where(args.get('folder') or '~/Downloads')}"
    if tool_name == "data.fetch":
        return (f"download the dataset {args.get('name')!r} and save it as CSV in "
                f"{where(args.get('folder') or '~/Downloads')}")
    if tool_name == "apps.open":
        return f"launch application {args.get('name')!r}"
    if tool_name == "files.open":
        return f"open {where(args.get('path', ''))!r} with its default application"
    if tool_name in ("apps.close", "info.end_process"):
        return f"close {args.get('name')} (unsaved work may be lost)"
    if tool_name == "settings.set_proxy":
        return f"turn the proxy {'on' if args.get('enabled', True) else 'off'}"
    if tool_name == "settings.set_wifi":
        return f"turn Wi-Fi {'on' if args.get('enabled', True) else 'off'}"
    if tool_name == "settings.set_bluetooth":
        off = "" if args.get("enabled", True) else " (a Bluetooth mouse or keyboard stops working)"
        return f"turn Bluetooth {'off' if off else 'on'}{off}"
    if tool_name in ("power.sleep", "power.restart", "power.shut_down"):
        return {"power.sleep": "put this computer to sleep now",
                "power.restart": "restart this computer now (save your work first)",
                "power.shut_down": "shut down this computer now (save your work first)"}[tool_name]
    if tool_name == "files.organize_by_type":
        return f"sort every file in {where(args.get('folder'))} into sub-folders"
    if tool_name == "files.write_text":
        path = args.get("path")
        there = not _is_reference(path) and os.path.exists(ctx.resolve(str(path)))
        does = "add to" if args.get("keep") else "overwrite"
        return f"{does if there else 'write'} {where(path)}"
    return f"{tool_name}({', '.join(f'{k}={v!r}' for k, v in args.items())})"
