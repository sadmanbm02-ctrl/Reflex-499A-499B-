"""
Verifier - design principle 2, "verify instead of assuming".

Each tool declares a post-condition (its ``verify`` function) that reads the
system state back, for example reading the volume after setting it. This
wrapper calls it, times it, and turns any exception into a failed check, so
a buggy verify can never crash a task.
"""

from __future__ import annotations

import time
from typing import Any

from reflex.core.schemas import ToolResult
from reflex.tools.registry import Tool


def verify(tool: Tool, args: Any, result: ToolResult, ctx) -> tuple[bool, float, str]:
    """Run ``tool.verify``. Returns (passed, milliseconds, note)."""
    start = time.perf_counter()
    try:
        passed = bool(tool.verify(args, result, ctx))
        note = "" if passed else "post-condition check failed"
    except Exception as exc:  # verification must never crash the executor
        passed, note = False, f"verify raised {type(exc).__name__}: {exc}"
    return passed, (time.perf_counter() - start) * 1000, note
