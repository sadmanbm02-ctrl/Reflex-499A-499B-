"""
Terminal output for the CLI: colours, rung badges, step lines, timing breakdown.

This replaces the PySide6 "activity panel" from the original proposal: the
same information (each step, which rung handled it, how long it took) is
printed in the terminal.

Colours are plain ANSI codes. They are switched off automatically when the
output is not a terminal, when ``NO_COLOR`` is set, or with ``--no-color``.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pydantic takes 100 ms; `reflex --version` does not need it
    from reflex.core.schemas import EpisodeResult, StepRecord

_CODES = {"reset": "0", "bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33",
          "blue": "34", "magenta": "35", "cyan": "36", "grey": "90"}

RUNG_STYLE = {
    "R0": ("green", "R0 REFLEX", "learned skill, no model call"),
    "R1": ("blue", "R1 PLAN", "one planning call"),
    "R2": ("yellow", "R2 GROUND", "accessibility tree"),
    "R3": ("red", "R3 SEE", "screenshot"),
}


def _ansi_console() -> None:
    """Switch ANSI escape codes on in the Windows console."""
    import ctypes

    kernel32 = ctypes.windll.kernel32
    for number in (-11, -12):  # stdout, stderr
        handle, mode = kernel32.GetStdHandle(number), ctypes.c_ulong()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 4)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING


class Display:
    def __init__(self, color: bool | None = None, verbose: bool = False, stream=None):
        self.stream = stream or sys.stdout
        if color is None:
            color = (hasattr(self.stream, "isatty") and self.stream.isatty()
                     and "NO_COLOR" not in os.environ)
        self.color = color
        self.verbose = verbose
        if color and os.name == "nt":
            _ansi_console()
        enc = (getattr(self.stream, "encoding", "") or "").lower()
        unicode_ok = "utf" in enc
        self.ok_mark = "✓" if unicode_ok else "OK"
        self.fail_mark = "✗" if unicode_ok else "X"
        self.warn_mark = "⚠" if unicode_ok else "!"
        self.arrow = "→" if unicode_ok else "->"

    # ---- basics ---------------------------------------------------------
    def c(self, text: str, *styles: str) -> str:
        """Colour ``text`` (no-op when colours are off)."""
        if not self.color or not styles:
            return text
        codes = ";".join(_CODES[s] for s in styles)
        return f"\033[{codes}m{text}\033[0m"

    def print(self, text: str = "") -> None:
        try:
            print(text, file=self.stream, flush=True)
        except OSError:  # the reader went away, as in `reflex tools | head -3`
            self.stream = open(os.devnull, "w", encoding="utf-8")

    def badge(self, rung: str) -> str:
        color, label, _ = RUNG_STYLE.get(rung, ("grey", rung, ""))
        return self.c(f" {label} ", "bold", color)

    def heading(self, text: str) -> None:
        self.print()
        self.print(self.c(text, "bold"))

    # ---- one result -------------------------------------------------------
    def result(self, res: EpisodeResult) -> None:
        """Print an EpisodeResult the way the activity panel would show it."""
        status_color = "green" if res.success else ("red" if res.status in ("blocked", "failed")
                                                   else "yellow")
        mark = self.ok_mark if res.success else (
            self.warn_mark if res.status == "found" else self.fail_mark)
        calls = f"{res.model_calls} model call{'s' if res.model_calls != 1 else ''}"
        cost = f" · ${res.cost_usd:.4f}" if res.cost_usd else ""
        status = self.c(mark + " " + res.status, "bold", status_color)
        self.print(f"  {self.badge(res.rung)} {status}"
                   f"  {self.c(f'{res.total_ms:.0f} ms', 'bold')} · {calls}{cost}")
        for rec in res.steps:
            self.step(rec, answer=rec is res.steps[-1])
        if res.message and res.message != "done":
            color = "grey" if res.success else status_color
            self.print("  " + self.c(res.message, color))
        if res.stage_ms:
            parts = " · ".join(f"{k} {v:.1f}" for k, v in res.stage_ms.items() if v)
            self.print("  " + self.c(f"stages (ms): {parts}", "dim"))
        for w in res.warnings:
            self.print("  " + self.c(f"{self.warn_mark} {w}", "yellow"))
        if res.skill_compiled:
            self.print("  " + self.c(f"learned skill '{res.skill_compiled}' {self.arrow} next time "
                                     "this request runs at R0 with no model call", "green"))

    def step(self, rec: StepRecord, answer: bool = False) -> None:
        mark = self.c(self.ok_mark, "green") if rec.ok else self.c(self.fail_mark, "red")
        risk = {"safe": "grey", "confirm": "yellow", "blocked": "red"}[rec.risk.value]
        timing = ""
        if rec.stage_ms:
            timing = self.c(" · ".join(f"{k} {v:.1f} ms" for k, v in rec.stage_ms.items()), "dim")
        self.print(f"    {mark} {self.c(rec.step_id, 'dim')} {rec.tool:<24} "
                   f"{self.c('[' + rec.risk.value + ']', risk)} {rec.message}  {timing}")
        self._output_details(rec, answer)

    def _output_details(self, rec: StepRecord, answer: bool) -> None:
        """Show the useful part of a tool's output (file text, process list, ...)."""
        out = rec.output
        if rec.tool in ("files.read_text", "clipboard.paste") and "text" in out:
            text = str(out["text"])
            shown = text if len(text) <= 600 else text[:600] + " ..."
            self.print("      " + self.c("content (untrusted data, shown as-is):", "dim"))
            for line in shown.splitlines() or [""]:
                self.print("      " + self.c("│ ", "dim") + line)
        elif rec.tool == "info.top_processes" and out.get("processes"):
            for p in out["processes"]:
                self.print(f"      {p['name'][:28]:<28} {p['memory_mb']:>7} MB  "
                           f"cpu {p['cpu_percent']:>5.1f}%")
        elif rec.tool == "files.find" and (answer or self.verbose):
            paths = out.get("paths", [])
            for path in paths[:15]:
                self.print("      " + self.c(path, "dim"))
            if len(paths) > 15:
                self.print("      " + self.c(f"... and {len(paths) - 15} more", "dim"))

    # ---- tables -------------------------------------------------------------
    def table(self, headers: list[str], rows: list[list[str]]) -> None:
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(_strip(cell)))
        line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        self.print("  " + self.c(line, "bold"))
        for row in rows:
            cells = [cell + " " * (widths[i] - len(_strip(cell))) for i, cell in enumerate(row)]
            self.print("  " + "  ".join(cells))


def _strip(text: str) -> str:
    """Length of text without ANSI codes (for column alignment)."""
    import re

    return re.sub(r"\033\[[0-9;]*m", "", text)
