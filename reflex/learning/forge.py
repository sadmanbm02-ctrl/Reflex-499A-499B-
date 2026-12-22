"""
Tool Forge - the agent extends its own tool library, safely (Section 4.6, C3).

    1 Draft        a local model writes one function, run(args, ctx)
    2 Static check an allow-list: anything not listed is refused
    3 Trial        run it in a separate process, read every setting back,
                   then put every setting back as it was
    4 Approve      the user sees the code before the trial and the result after it
    5 Adopt        it may change only the settings the preview showed; it joins the
                   registry in the Confirm tier; after
                   ``forge_trust_uses`` (3) verified uses it no longer asks

The forged code cannot touch the computer itself. It can only ask Reflex to run
a command from ``reflex/safety/commands.py``; undo and verify are built by
Reflex from those commands, never written by the model.
"""

from __future__ import annotations

import ast
import json
import queue
import re
import time
from dataclasses import asdict, dataclass, field, replace
from importlib import resources

from pydantic import BaseModel, Field, create_model

from reflex.config import LLMConfig
from reflex.core.context import Cancelled
from reflex.core.planner import build_system_prompt, first_json_object
from reflex.core.schemas import Risk, ToolResult
from reflex.learning.forge_worker import SAFE_NAMES
from reflex.llm import grammar
from reflex.llm.client import LLMClient
from reflex.safety import commands
from reflex.tools.data import spawn_worker
from reflex.tools.registry import REGISTRY, Tool

MAX_CODE = 6000
MAX_CHANGES = 4
CALL_TIMEOUT_S = 30
ALREADY = ("everything is already set that way, so a trial would show nothing "
           "(change the setting by hand first, then try again)")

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

    def __init__(self, ctx, preview: bool = False, allowed: list | None = None):
        self.ctx = ctx
        self.allowed = allowed  # settings the user approved; None only before approval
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
        setting = list(commands.setting_of(argv))
        if self.allowed is not None and setting not in self.allowed:
            raise commands.CommandRefused(
                f"it tried to change a setting you did not approve: {' '.join(setting)}")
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
            return ALREADY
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
    settings: list[list[str]] = field(default_factory=list)  # what it writes, for approval


def trial(code: str, args: dict, changing: bool, ctx, preview: bool = False,
          allowed: list | None = None) -> Trial:
    """Run the tool once, check it, and put everything back.

    It passes only if every command was allowed and worked, and (for a tool that
    changes something) each setting read back as asked, at least one differed from
    before, and all were restored. With ``preview`` nothing is changed: it shows
    what would be.
    """
    broker = Broker(ctx, preview=preview, allowed=allowed)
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
    settings = [list(commands.setting_of(argv)) for argv, _ in broker.changes]
    return Trial(not problem, problem or "passed", broker.log, summary, changes, settings)


# --------------------------------------------------------------------------- #
# 1 Draft
class ForgeError(Exception):
    pass


ARG_TYPES: dict[str, tuple[type, dict]] = {
    # A text argument cannot start like a command switch ("-x", "/x").
    "str": (str, {"pattern": r"^[A-Za-z0-9_][A-Za-z0-9_ .:%'()\-]{0,80}$"}),
    "int": (int, {"ge": -100_000, "le": 1_000_000}),
    "bool": (bool, {}),
}
# The reply's shape. The order matters to a small model: the code comes before the list
# of arguments, and Reflex names the tool itself (models put setting names there).
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "possible": {"type": "boolean"},
        "description": {"type": "string", "maxLength": 120},
        "changes": {"type": "boolean"},
        "code": {"type": "string"},
        "args": {"type": "array", "maxItems": 4, "items": {
            "type": "object",
            "properties": {"name": {"type": "string"},
                           "type": {"enum": list(ARG_TYPES)},
                           "description": {"type": "string"},
                           "example": {"type": ["string", "integer", "boolean"]}},
            "required": ["name", "type", "description", "example"]}},
    },
    "required": ["possible", "description", "changes", "code", "args"],
}


@dataclass
class Draft:
    name: str
    description: str
    args: list[dict]
    code: str
    changes: bool  # False: it only reads
    os: str
    settings: list[list[str]] = field(default_factory=list)  # all it may ever change

    def model(self) -> type[BaseModel]:
        fields = {}
        for arg in self.args:
            kind, limits = ARG_TYPES[arg["type"]]
            fields[arg["name"]] = (kind, Field(description=arg["description"], **limits))
        return create_model(f"Forged_{self.name}", **fields)

    def example(self) -> dict:
        """The arguments of the request itself, typed ("false" becomes False)."""
        return self.model()(**{a["name"]: a["example"] for a in self.args}).model_dump()


def parse_draft(data: dict, os_name: str) -> Draft:
    """Check the model's reply. The name and texts later enter the planner prompt."""
    def line(value: object) -> str:
        return " ".join(str(value).split())[:120]

    description, code = line(data.get("description", "")), str(data.get("code", ""))
    words = "_".join(re.findall(r"[a-z0-9]+", description.lower())[:6])[:40].strip("_")
    name = words if re.fullmatch(r"[a-z][a-z0-9_]{2,}", words) else f"tool_{words}".strip("_")
    args = []
    for arg in list(data.get("args") or [])[:4]:
        key = str(arg.get("name", "")) if isinstance(arg, dict) else ""
        if not re.search(rf"""args(\[|\.get\()\s*['"]{re.escape(key)}['"]""", code):
            continue  # the code ignores it, so offering it to the planner would mislead
        if not (arg.get("type") in ARG_TYPES and re.fullmatch(r"[a-z][a-z0-9_]{0,20}", key)):
            raise ForgeError(f"bad argument (names use a-z, 0-9 and _ only) {str(arg)[:80]}")
        args.append({"name": key, "type": arg["type"],
                     "description": line(arg.get("description", "")),
                     "example": str(arg.get("example", ""))[:80]})
    if len({a["name"] for a in args}) != len(args):
        raise ForgeError("two arguments share a name")
    return Draft(name, description, args, code, bool(data.get("changes", True)), os_name)


def forge_client(config: LLMConfig) -> LLMClient:
    """The model that writes tools: ``forge_model`` if it is installed, else the planner's."""
    slow = replace(config, ollama_keep_alive="2m", max_tokens=2000,
                   timeout_s=max(config.timeout_s, 180.0))
    if config.forge_model:
        client = LLMClient(replace(slow, ollama_model=config.forge_model))
        if client.provider == "ollama" and client.ollama_status()[0]:
            return client
    return LLMClient(slow)


def _from_this_computer(ctx) -> str:
    """Real setting names, so the model does not guess them (read-only commands)."""
    broker = Broker(ctx)
    try:
        if ctx.os_name == "windows":
            query = ["powercfg", "/query", "SCHEME_CURRENT", "SUB_VIDEO", "VIDEOIDLE"]
            return "A query on this computer prints:\n" + broker._read(query)
    except (commands.CommandRefused, commands.CommandError):
        return ""
    lines = []
    for schema in commands.SCHEMAS:
        try:
            keys = broker._read(["gsettings", "list-keys", schema]).split()
        except (commands.CommandRefused, commands.CommandError):
            continue  # not installed here
        lines.append(f"{schema}: {' '.join(keys)}")
    return "Keys on this computer:\n" + "\n".join(lines)


def draft_prompt(ctx) -> str:
    text = resources.files("reflex.llm").joinpath("prompts/forge.md").read_text(encoding="utf-8")
    start, end = f"<{ctx.os_name}>", f"</{ctx.os_name}>"
    programs = text[text.index(start) + len(start):text.index(end)].strip()
    rules = text[:text.index("<windows>")].strip()
    return f"{rules}\n\n{programs}\n{_from_this_computer(ctx)}"


def draft_tool(request: str, llm: LLMClient, ctx, feedback: str = "") -> Draft:
    """One model call. The model sees the user's request, never file or page text."""
    if llm.is_offline:
        raise ForgeError("writing a tool needs a local model (start Ollama)")
    user = f"Request: {json.dumps(request)}"
    if feedback:
        user += f"\n\nYour previous tool did not work:\n{feedback[:3000]}\nWrite a corrected one."
    reply = llm.complete(draft_prompt(ctx), user, schema=DRAFT_SCHEMA)
    data = first_json_object(reply.text)
    if not data.get("possible"):
        raise ForgeError("the model says the allowed commands cannot do this")
    draft = parse_draft(data, ctx.os_name)
    report = static_check(draft.code)
    if not report.ok:
        raise ForgeError("; ".join(report.problems[:5]) + f"\n{draft.code}")
    return draft


# --------------------------------------------------------------------------- #
# 5 Adopt
def save(db, draft: Draft, log: list[str], settings: list[list[str]]) -> str:
    """Store an approved tool. A name is never reused: the undo journal refers to it."""
    name, n = draft.name, 2
    while db.query("SELECT 1 FROM forged_tools WHERE name=?", (name,)):
        name, n = f"{draft.name}_{n}", n + 1
    db.execute("INSERT INTO forged_tools (name, code, static_check, dry_run_log, "
               "approved_by_user) VALUES (?, ?, 'ok', ?, 1)",
               (name, json.dumps(asdict(replace(draft, name=name, settings=settings))),
                "\n".join(log)))
    return name


def forget(db, name: str) -> bool:
    """Stop offering a tool, and drop learned skills that call it."""
    gone = db.execute("UPDATE forged_tools SET approved_by_user=0 "
                      "WHERE name=? AND approved_by_user=1", (name,)).rowcount > 0
    if gone:
        db.execute("DELETE FROM skills WHERE instr(steps, ?) > 0", (f'"forged.{name}"',))
    return gone


def _refresh_caches() -> None:
    build_system_prompt.cache_clear()
    grammar._plan_schema.cache_clear()
    grammar._react_schema.cache_clear()


def load(db, ctx) -> None:
    """Put this database's approved tools into the registry (call before the planner is built)."""
    for key in [k for k in REGISTRY if k.startswith("forged.")]:
        del REGISTRY[key]
    for row in db.query("SELECT * FROM forged_tools WHERE approved_by_user=1"):
        try:
            draft = Draft(**json.loads(row["code"]))
            if draft.os != ctx.os_name or not static_check(draft.code).ok:
                continue  # checked again: the database is only a file
            REGISTRY[f"forged.{draft.name}"] = _tool(db, ctx.config, draft, row["verified_uses"])
        except (ValueError, TypeError, KeyError):
            continue  # a damaged row is ignored
    _refresh_caches()


def _tier(uses: int, config) -> Risk:
    return Risk.SAFE if uses >= config.forge_trust_uses else Risk.CONFIRM


def _label(setting: list[str]) -> str:
    """A setting in words the planner can match a request against."""
    name = setting[-1]
    if setting[0] == "timeout":
        name = name.replace("-ac", " when plugged in").replace("-dc", " on battery")
    return name


def _tool(db, config, draft: Draft, uses: int) -> Tool:
    full = f"forged.{draft.name}"

    def count(passed: bool) -> None:
        """Verified uses in a row decide the tier; a failure starts again."""
        db.execute("UPDATE forged_tools SET verified_uses = "
                   "CASE WHEN ? THEN verified_uses + 1 ELSE 0 END WHERE name=?",
                   (passed, draft.name))
        row = db.query("SELECT verified_uses FROM forged_tools WHERE name=?", (draft.name,))
        REGISTRY[full].risk = _tier(row[0]["verified_uses"], config)

    def run(args: BaseModel, ctx) -> ToolResult:
        broker = Broker(ctx, allowed=draft.settings)
        try:
            summary = run_forged(draft.code, args.model_dump(), broker)["summary"]
            problem = "; ".join(broker.problems) or ("" if broker.ran else "it ran no command")
        except Cancelled:
            lost = broker.restore()
            if lost:
                return ToolResult(ok=False, message="Stopped. " + lost_text(lost))
            raise
        except Exception as exc:  # anything at all: fall through and put settings back
            summary, problem = "", str(exc)
        if problem:
            lost = broker.restore()
            count(False)
            return ToolResult(ok=False, message=problem + (f". {lost_text(lost)}" if lost else ""))
        done = [commands.describe_change(argv, old) for argv, old in broker.changes]
        if done and REGISTRY[full].risk is Risk.CONFIRM:
            done.append(f"not what you meant? 'reflex undo', then 'reflex forge --forget "
                        f"{draft.name}'")
        return ToolResult(
            output={"summary": summary, "commands": [argv for argv, _ in broker.changes],
                    "unchecked": not broker.changes,  # a read proves nothing: never trusted
                    # setting what was already set proves nothing either
                    "changed": any(not commands.same_value(old, commands.wanted_value(argv))
                                   for argv, old in broker.changes)},
            message=" | ".join([*done, summary]),
            inverse={"restore": broker.restores()} if broker.changes else None)

    def verify(args: BaseModel, result: ToolResult, ctx) -> bool:
        if not result.output["commands"]:
            return True
        broker = Broker(ctx)
        broker.changes = [(argv, "") for argv in result.output["commands"]]
        try:
            passed = not broker.unmet()
        except (commands.CommandRefused, commands.CommandError):
            passed = False
        if result.output["changed"] or not passed:
            count(passed)
        return passed

    def undo(inverse: dict, ctx) -> None:
        lost = commands.apply_restores(inverse["restore"], ctx.os_name, Broker(ctx).run)
        if lost:
            raise RuntimeError(lost_text(lost))

    sets = ", ".join(dict.fromkeys(_label(s) for s in draft.settings))
    return Tool(name=full, args=draft.model(),
                description=f"{draft.description} (sets {sets})" if sets else draft.description,
                risk=_tier(uses, config), run=run, verify=verify, undo=undo,
                os=frozenset({draft.os}), outputs=["summary"])
