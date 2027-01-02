"""
Plan validation and dependency handling.

"A plan is a list of tool calls checked by Pydantic before anything runs; an
invalid argument is rejected before it can reach the OS." (Section 4.4)

This module:
* checks a plan against the tool registry (``validate_plan``),
* splits it into *waves* of steps that can run in parallel (``waves``),
* resolves references such as ``"$s2.paths"`` from earlier outputs (``resolve_refs``).
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from reflex.core.schemas import Plan, Step
from reflex.tools.registry import REGISTRY

# "$s2.paths" or "$s2.paths.0" -> step id "s2", path "paths" / "paths.0". A field name
# starts with a letter, so "$5.00" is money. REF_RE: the whole argument (keeps the raw
# value, e.g. a list). INNER_RE: a reference inside longer text.
_FIELD = r"[A-Za-z_][A-Za-z0-9_]*"
_REF = rf"\$([A-Za-z0-9_\-]+)\.({_FIELD}(?:\.(?:{_FIELD}|\d+))*)"
REF_RE = re.compile(rf"^{_REF}$")
INNER_RE = re.compile(_REF)


# These end everything else, so they wait for every other step (and a failed step cancels them).
POWERS_OFF = ("power.sleep", "power.restart", "power.shut_down")

# These change nothing, so a plan made only of them needs no second question.
READ_ONLY = frozenset({
    "ai.ask", "apps.list", "apps.windows", "clipboard.paste", "data.info", "files.find",
    "files.read_text", "info.clock", "info.ip_address", "info.system", "info.top_processes",
    "pc.check", "pdf.count",
    "power.battery", "settings.get_volume", "settings.read", "web.read"})
# These only make new files, and the answer names them: a second look costs more than it saves.
MAKES_COPIES = frozenset({"files.shrink", "pdf.join", "pdf.pages", "photos.change"})


class PlanError(ValueError):
    """The plan is malformed (unknown tool, bad argument, cycle, ...)."""


def find_refs(value: Any, ids: set[str]) -> list[str]:
    """All step ids referenced anywhere inside an argument value.

    Inside longer text only the plan's own ``ids`` count; other "$" text is left alone.
    """
    if isinstance(value, str):
        m = REF_RE.match(value)
        if m:
            return [m.group(1)]
        return [step_id for step_id, _ in INNER_RE.findall(value) if step_id in ids]
    if isinstance(value, list):
        return [r for v in value for r in find_refs(v, ids)]
    if isinstance(value, dict):
        return [r for v in value.values() for r in find_refs(v, ids)]
    return []


# These save under another name when theirs is taken ("split (1)"), and output the real "path".
_SAVES_AS = {"data.split": "out", "data.train": "model_out", "data.predict": "out",
             "files.zip": "dest"}


def _saved_as(step: Step) -> str:
    """The path a step was told to save to, as the plan spells it ("" = not known)."""
    a = step.args
    if step.tool in _SAVES_AS:
        path = a.get(_SAVES_AS[step.tool])
    elif step.tool == "data.fetch":
        path = f"{a.get('folder', '~/Downloads')}/{a.get('name')}.csv"
    elif step.tool == "web.download":
        name = a.get("name") or str(a.get("url")).split("?")[0].rpartition("/")[2]
        path = name and f"{a.get('folder', '~/Downloads')}/{name}"
    else:
        return ""
    return str(path or "").rstrip("/")


def _use_result(value: Any, saved: str, ref: str) -> Any:
    """``saved``, or a path inside it, becomes the reference ``ref``."""
    if isinstance(value, list):
        return [_use_result(v, saved, ref) for v in value]
    if isinstance(value, str) and (value.rstrip("/") == saved or value.startswith(saved + "/")):
        return ref + value.rstrip("/")[len(saved):]
    return value


def use_results(steps: list[Step]) -> None:
    """A later step must read what an earlier one made, not an older file with that name."""
    for i, step in enumerate(steps):
        if saved := _saved_as(step):
            for later in steps[i + 1:]:
                later.args = {k: _use_result(v, saved, f"${step.id}.path")
                              for k, v in later.args.items()}


def validate_plan(plan: Plan, os_name: str) -> Plan:
    """Raise ``PlanError`` if the plan cannot be run safely as written."""
    ids = [s.id for s in plan.steps]
    if len(ids) != len(set(ids)):
        raise PlanError("two steps share the same id")
    known = set(ids)
    last = [s for s in plan.steps if s.tool in POWERS_OFF]
    if len(last) > 1:
        raise PlanError("only one of sleep, restart and shut down can be in a plan")
    for step in last:
        step.after = [i for i in ids if i != step.id]
    use_results(plan.steps)
    for step in plan.steps:
        tool = REGISTRY.get(step.tool)
        rung = {"ui": "R2", "screen": "R3"}
        if tool is None or (tool.hidden and plan.rung != rung.get(tool.area)):
            raise PlanError(f"step {step.id}: unknown tool '{step.tool}'")
        if os_name not in tool.os:
            raise PlanError(f"step {step.id}: {step.tool} is not available on {os_name}")
        allowed = set(tool.args.model_fields)
        extra = set(step.args) - allowed
        if extra:
            raise PlanError(f"step {step.id}: unknown argument(s) {sorted(extra)} for {step.tool}")
        if _ref_inside_url(step.args.get("url"), known - {step.id}):
            raise PlanError(f"step {step.id}: {_NO_URL_REF}")
        # qwen3.5:9b split "$s2.target": that is data.fetch's label column, never its file.
        if found := re.fullmatch(r"\$([\w\-]+)\.target", str(step.args.get("path"))):
            step.args["path"] = f"${found[1]}.path"
        refs = find_refs(step.args, known - {step.id})
        for ref in refs:
            if ref not in known:
                raise PlanError(f"step {step.id}: refers to missing step '{ref}'")
            if ref not in step.after:
                step.after.append(ref)  # a reference is always a dependency
        for dep in step.after:
            if dep not in known:
                raise PlanError(f"step {step.id}: waits for missing step '{dep}'")
        if not refs:
            # No references: the arguments can be fully validated right now.
            try:
                tool.args.model_validate(step.args)
            except ValidationError as exc:
                raise PlanError(f"step {step.id}: invalid arguments for {step.tool}: "
                                f"{_short(exc)}") from None
    waves(plan)  # raises on cycles
    return plan


def waves(plan: Plan) -> list[list[Step]]:
    """Group steps into layers; every step in a layer only depends on earlier layers.

    Steps in the same wave are independent and the executor runs them in
    parallel (plan-once batching, Section 4.3).
    """
    done: set[str] = set()
    remaining = list(plan.steps)
    layers: list[list[Step]] = []
    while remaining:
        ready = [s for s in remaining if all(d in done for d in s.after)]
        if not ready:
            raise PlanError("the plan has a dependency cycle")
        layers.append(ready)
        done |= {s.id for s in ready}
        remaining = [s for s in remaining if s.id not in done]
    return layers


def resolve_refs(value: Any, outputs: dict[str, dict[str, Any]]) -> Any:
    """Replace "$s2.paths" with the real value from step s2's output, and a file name that was
    taken with the name the new file got instead."""
    if isinstance(value, str):
        m = REF_RE.match(value)
        if not m:
            value = INNER_RE.sub(lambda found: _inside_text(found, outputs), value)
            return next((o["path"] for o in outputs.values() if o.get("instead_of") == value),
                        value)
        step_id, path = m.groups()
        if step_id not in outputs:
            raise PlanError(f"no output from step {step_id} yet")
        current: Any = outputs[step_id]
        for part in path.split("."):
            current = _field(current, part, value)
        return current
    if isinstance(value, list):
        return [resolve_refs(v, outputs) for v in value]
    if isinstance(value, dict):
        if _ref_inside_url(value.get("url"), outputs):  # again: replays skip validate_plan
            raise PlanError(_NO_URL_REF)
        return {k: resolve_refs(v, outputs) for k, v in value.items()}
    return value


_NO_URL_REF = "a reference inside a web address is not allowed"


def _ref_inside_url(url: Any, ids) -> bool:
    """web.read and web.open_url run unasked: text put into an address would leave the PC."""
    return (isinstance(url, str) and not REF_RE.match(url)
            and any(step_id in ids for step_id, _ in INNER_RE.findall(url)))


def _field(current: Any, part: str, ref: str) -> Any:
    if isinstance(current, list) and part.isdigit():
        if int(part) >= len(current):
            raise PlanError(f"{ref}: nothing found")
        return current[int(part)]
    if isinstance(current, dict) and part in current:
        return current[part]
    raise PlanError(f"{ref}: no such output")


def _inside_text(found: re.Match, outputs: dict[str, dict[str, Any]]) -> str:
    step_id, path = found.groups()
    if step_id not in outputs:
        return found[0]  # not a step of this plan: ordinary text
    current: Any = outputs[step_id]
    parts = path.split(".")
    rest = ""
    for i, part in enumerate(parts):
        if i and not isinstance(current, (dict, list)):
            rest = "." + ".".join(parts[i:])  # "$s1.name.txt": ".txt" is text
            break
        current = _field(current, part, found[0])
    text = ", ".join(map(str, current)) if isinstance(current, list) else str(current)
    return text + rest


def _short(exc: ValidationError) -> str:
    errs = exc.errors()
    return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in errs[:3])
