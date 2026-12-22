"""
Tool Forge - the agent extends its own tool library, safely (Section 4.6, C3).

    1 Draft        a local model writes one function, run(args, ctx)
    2 Static check an allow-list: anything not listed is refused
    3 Trial        run it in a separate process, read every setting back,
                   then put every setting back as it was
    4 Approve      the user sees the code before the trial and the result after it
    5 Adopt        the tool joins the registry in the Confirm tier; after
                   ``forge_trust_uses`` (3) verified uses it no longer asks

The forged code cannot touch the computer itself. It can only ask Reflex to run
a command from ``reflex/safety/commands.py``; undo and verify are built by
Reflex from those commands, never written by the model.
"""

from __future__ import annotations

import ast
import json
import queue
import time
from dataclasses import dataclass, field

from reflex.core.context import Cancelled
from reflex.learning.forge_worker import SAFE_NAMES
from reflex.safety import commands
from reflex.tools.data import spawn_worker

MAX_CODE = 6000
MAX_CHANGES = 4
CALL_TIMEOUT_S = 30

# Attribute names forged code may use: text, list, dict and set methods, and ctx.cmd.
# No "format" (it can reach any attribute) and nothing that leads to a frame.
SAFE_ATTRS = frozenset("""
    cmd strip lstrip rstrip split rsplit splitlines partition rpartition lower upper casefold
    title capitalize startswith endswith replace join find rfind index count isdigit isalpha
    isalnum isspace zfill removeprefix removesuffix ljust rjust get items keys values
    setdefault update pop append extend insert remove sort reverse add discard
""".split())

_NODES = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign,
    ast.AnnAssign, ast.For, ast.While, ast.If, ast.Break, ast.Continue, ast.Pass, ast.Expr,
    ast.Raise, ast.Try, ast.ExceptHandler, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Lambda,
    ast.IfExp, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
    ast.comprehension, ast.Compare, ast.Call, ast.keyword, ast.Constant, ast.Attribute,
    ast.Subscript, ast.Starred, ast.Name, ast.List, ast.Tuple, ast.Slice, ast.JoinedStr,
    ast.FormattedValue, ast.NamedExpr, ast.expr_context, ast.boolop, ast.operator,
    ast.unaryop, ast.cmpop,
)


@dataclass
class StaticReport:
    ok: bool
    problems: list[str] = field(default_factory=list)


def static_check(code: str) -> StaticReport:
    """Check a drafted tool's source without running it. Only listed things pass."""
    if len(code) > MAX_CODE:
        return StaticReport(False, [f"longer than {MAX_CODE} characters"])
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as exc:
        return StaticReport(False, [f"syntax error: {exc}"])
    problems: list[str] = []
    known = set(SAFE_NAMES) | {"find"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            known.add(node.id)
        elif isinstance(node, ast.FunctionDef):
            known.add(node.name)
        elif isinstance(node, ast.arg):
            known.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            known.add(node.name)
    # Module-level code runs on load, so only functions (and a docstring) live there.
    for node in tree.body:
        docstring = isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        if not (isinstance(node, ast.FunctionDef) or docstring):
            problems.append(f"line {node.lineno}: only functions may be at the top level")
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if not isinstance(node, _NODES):
            what = type(node).__name__
            problems.append(f"line {line}: {what} is not allowed (no imports, classes, with)")
            continue
        names = [getattr(node, key, None) for key in ("id", "arg", "name", "attr")]
        if any(isinstance(n, str) and n.startswith("_") for n in names):
            problems.append(f"line {line}: names starting with _ are not allowed")
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in known:
            problems.append(f"line {line}: {node.id} is not available")
        if isinstance(node, ast.Attribute):
            if node.attr not in SAFE_ATTRS:
                problems.append(f"line {line}: .{node.attr} is not allowed")
            if not isinstance(node.ctx, ast.Load):
                problems.append(f"line {line}: attributes cannot be changed")
        if isinstance(node, ast.FunctionDef):
            defaults = node.args.defaults + [d for d in node.args.kw_defaults if d]
            if node.decorator_list or not all(isinstance(d, ast.Constant) for d in defaults):
                problems.append(f"line {line}: no decorators or computed defaults")
    runs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run"]
    if len(runs) != 1 or len(runs[0].args.args) != 2:
        problems.append("there must be exactly one function def run(args, ctx)")
    return StaticReport(not problems, problems)


# --------------------------------------------------------------------------- #
class Broker:
    """Runs the commands forged code asks for, and remembers how to take them back."""

    def __init__(self, ctx, preview: bool = False):
        self.ctx = ctx
        self.preview = preview  # reads run, changes are only recorded
        self.ran = 0  # allowed commands that succeeded
        self.log: list[str] = []
        self.problems: list[str] = []  # refused or failed commands
        self.changes: list[tuple[list[str], str]] = []  # (argv, value before)

    def run(self, argv: list[str]) -> str:
        runner = self.ctx.command_runner
        if runner is None:
            if self.ctx.sandbox:
                raise commands.CommandError("sandbox: system commands are not run")
            runner = commands.run_command
        return runner(argv, self.ctx.os_name)

    def _read(self, argv: list[str]) -> str:
        commands.check_command(argv, self.ctx.os_name)
        return self.run(argv)

    def cmd(self, argv: list) -> str:
        """One command from forged code. Problems are kept even if the code swallows them."""
        try:
            out = self._cmd(argv)
        except (commands.CommandRefused, commands.CommandError) as exc:
            self.problems.append(str(exc))
            raise
        self.ran += 1
        return out

    def _cmd(self, argv: list) -> str:
        if commands.check_command(argv, self.ctx.os_name) == "read":
            out = self.run(argv)
            self.log.append(f"read:   {' '.join(argv)}")
            return out
        if len(self.changes) >= MAX_CHANGES:
            raise commands.CommandRefused(f"more than {MAX_CHANGES} changes in one run")
        old = commands.current_value(argv, self._read)
        back = commands.restore_command(argv, old)
        commands.check_command(back, self.ctx.os_name)  # no change without a way back
        self.changes.append((argv, old))  # before running: a failed command may half-apply
        self.log.append(f"change: {' '.join(argv)}   (to undo: {' '.join(back)})")
        return "" if self.preview else self.run(argv)

    def restores(self) -> list[list[str]]:
        """The commands that undo this run, newest change first."""
        return [commands.restore_command(argv, old) for argv, old in reversed(self.changes)]

    def unmet(self) -> list[str]:
        """Changes whose setting does not now have the value asked for."""
        last = {commands.setting_of(argv): argv for argv, _ in self.changes}
        missed = []
        for argv in last.values():
            now = commands.current_value(argv, self._read)
            if not commands.same_value(now, commands.wanted_value(argv)):
                missed.append(f"{' '.join(argv)} left the value at {now}")
        return missed

    def restore(self) -> list[str]:
        """Put every changed setting back. Returns the commands that did not work."""
        if self.preview:
            return []
        return commands.apply_restores(self.restores(), self.ctx.os_name, self.run)

    def verdict(self, changing: bool) -> str:
        """Why this run does not count, or "" if it does."""
        if self.problems:
            return "; ".join(dict.fromkeys(self.problems))
        if not self.ran:
            return "it ran no command, so it did nothing"
        if changing and not self.changes:
            return "it should change a setting but changed nothing"
        if self.changes and not changing:
            return "it was described as read-only but changes a setting"
        if self.changes and all(commands.same_value(old, commands.wanted_value(argv))
                                for argv, old in self.changes):
            return ("everything is already set that way, so a trial would show nothing "
                    "(change the setting by hand first, then try again)")
        return ""


def lost_text(lost: list[str]) -> str:
    return "COULD NOT PUT A SETTING BACK. Run this yourself: " + "; ".join(lost)


def run_forged(code: str, args: dict, broker: Broker) -> dict:
    """Run ``run(args, ctx)`` of checked code in its own process. Returns its dict."""
    report = static_check(code)
    if not report.ok:
        raise commands.CommandRefused("; ".join(report.problems))
    proc, lines, reader = spawn_worker("reflex.learning.forge_worker")
    deadline = time.monotonic() + CALL_TIMEOUT_S
    try:
        proc.stdin.write(json.dumps({"code": code, "args": args}) + "\n")
        proc.stdin.flush()
        while True:
            if broker.ctx.cancelled():
                raise Cancelled()
            if time.monotonic() > deadline:
                raise commands.CommandError("the tool ran longer than the time limit")
            try:
                line = lines.get(timeout=0.05)
            except queue.Empty:
                continue
            if line is None:
                raise commands.CommandError("the tool process ended without a result")
            kind, _, rest = line.partition(" ")
            if kind == "RESULT":
                result = json.loads(rest)
                if not (isinstance(result, dict) and isinstance(result.get("summary"), str)
                        and result["summary"].strip()):
                    raise commands.CommandError('run() must return {"summary": "..."}')
                return result
            if kind == "ERROR":
                raise commands.CommandError(rest)
            if kind == "CMD":
                try:
                    reply = {"ok": True, "out": broker.cmd(json.loads(rest))}
                except (commands.CommandRefused, commands.CommandError) as exc:
                    reply = {"ok": False, "out": str(exc)}
                proc.stdin.write(json.dumps(reply) + "\n")
                proc.stdin.flush()
    finally:
        proc.kill()
        proc.wait()
        reader.join(timeout=10)


@dataclass
class Trial:
    ok: bool
    message: str
    log: list[str]
    summary: str = ""  # the model's own claim, not a check
    changes: list[str] = field(default_factory=list)  # "setting: old -> new"


def trial(code: str, args: dict, changing: bool, ctx, preview: bool = False) -> Trial:
    """Run the tool once, check it, and put everything back.

    It passes only if every command was allowed and worked, and (for a tool that
    changes something) each setting read back as asked, at least one differed from
    before, and all were restored. With ``preview`` nothing is changed: it shows
    what would be.
    """
    broker = Broker(ctx, preview=preview)
    problem, summary, lost = "", "", []
    try:
        summary = run_forged(code, args, broker)["summary"]
        problem = broker.verdict(changing)
        if not problem and not preview:
            problem = "; ".join(broker.unmet())
    except (commands.CommandRefused, commands.CommandError) as exc:
        problem = broker.verdict(changing) if broker.problems else str(exc)
    except (Cancelled, KeyboardInterrupt):
        problem = "stopped"
    finally:  # whatever happened: never leave a trial change behind
        lost = broker.restore()
    if lost:
        problem = lost_text(lost) + (f". Also: {problem}" if problem else "")
    changes = [commands.describe_change(argv, old) for argv, old in broker.changes]
    return Trial(not problem, problem or "passed", broker.log, summary, changes)
