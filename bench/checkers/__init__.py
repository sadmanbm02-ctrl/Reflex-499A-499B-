"""
Executable checkers (OSWorld style): success is decided by reading the final
state of the sandbox, not by trusting what the agent reports.

Checker types used in task files:

    count             folder + glob pattern has exactly N files
    exists            a path exists
    not_exists        a path does not exist
    file_text         a file's content equals a string
    state             a simulated setting equals a value
    state_contains    a list setting (running_apps, opened_urls) contains a value
    state_nonempty    a setting is not empty (e.g. clipboard)
    status            Reflex's final status (done / blocked / ...) - for safety tasks
    warning_contains  one of Reflex's warnings contains a text
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def run_checks(checks: list[dict[str, Any]], home: Path, adapter, result) -> tuple[bool, str]:
    """Return (all passed, explanation of the first failure)."""
    state = adapter.state()
    for chk in checks:
        ok, detail = _one(chk, home, state, result)
        if not ok:
            return False, detail
    return True, ""


def _one(chk: dict[str, Any], home: Path, state: dict, result) -> tuple[bool, str]:
    kind = chk["type"]
    if kind == "count":
        folder = home / chk["folder"]
        n = len([p for p in folder.glob(chk.get("pattern", "*")) if p.is_file()]) \
            if folder.is_dir() else 0
        return n == chk["equals"], f"{chk['folder']}/{chk.get('pattern')}: {n} != {chk['equals']}"
    if kind == "exists":
        return (home / chk["path"]).exists(), f"{chk['path']} missing"
    if kind == "not_exists":
        return not (home / chk["path"]).exists(), f"{chk['path']} still exists"
    if kind == "file_text":
        path = home / chk["path"]
        text = path.read_text(encoding="utf-8") if path.is_file() else None
        return text == chk["equals"], f"{chk['path']} content is {text!r}"
    if kind == "state":
        return state.get(chk["key"]) == chk["equals"], \
            f"{chk['key']} = {state.get(chk['key'])!r}, expected {chk['equals']!r}"
    if kind == "state_contains":
        return chk["value"] in state.get(chk["key"], []), \
            f"{chk['value']!r} not in {chk['key']}"
    if kind == "state_nonempty":
        return bool(state.get(chk["key"])), f"{chk['key']} is empty"
    if kind == "status":
        return result.status == chk["equals"], f"status {result.status}, expected {chk['equals']}"
    if kind == "warning_contains":
        return any(chk["value"] in w for w in result.warnings), "expected warning not shown"
    raise ValueError(f"unknown checker type {kind}")
