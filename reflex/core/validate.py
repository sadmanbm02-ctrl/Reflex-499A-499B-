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

# "$s2.paths" or "$s2.paths.0" -> step id "s2", path "paths" / "paths.0"
REF_RE = re.compile(r"^\$([A-Za-z0-9_\-]+)\.([A-Za-z0-9_.]+)$")


class PlanError(ValueError):
    """The plan is malformed (unknown tool, bad argument, cycle, ...)."""


def find_refs(value: Any) -> list[str]:
    """All step ids referenced anywhere inside an argument value."""
    if isinstance(value, str):
        m = REF_RE.match(value)
        return [m.group(1)] if m else []
    if isinstance(value, list):
        return [r for v in value for r in find_refs(v)]
    if isinstance(value, dict):
        return [r for v in value.values() for r in find_refs(v)]
    return []


def validate_plan(plan: Plan, os_name: str) -> Plan:
    """Raise ``PlanError`` if the plan cannot be run safely as written."""
    ids = [s.id for s in plan.steps]
    if len(ids) != len(set(ids)):
        raise PlanError("two steps share the same id")
    known = set(ids)
    for step in plan.steps:
        tool = REGISTRY.get(step.tool)
        if tool is None or (tool.hidden and plan.rung != {"ui": "R2", "screen": "R3"}[tool.area]):
            raise PlanError(f"step {step.id}: unknown tool '{step.tool}'")
        if os_name not in tool.os:
            raise PlanError(f"step {step.id}: {step.tool} is not available on {os_name}")
        allowed = set(tool.args.model_fields)
        extra = set(step.args) - allowed
        if extra:
            raise PlanError(f"step {step.id}: unknown argument(s) {sorted(extra)} for {step.tool}")
        refs = find_refs(step.args)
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
    """Replace "$s2.paths" with the real value from step s2's output."""
    if isinstance(value, str):
        m = REF_RE.match(value)
        if not m:
            return value
        step_id, path = m.groups()
        if step_id not in outputs:
            raise PlanError(f"no output from step {step_id} yet")
        current: Any = outputs[step_id]
        for part in path.split("."):
            if isinstance(current, list) and part.isdigit():
                idx = int(part)
                if idx >= len(current):
                    raise PlanError(f"${step_id}.{path}: nothing found")
                current = current[idx]
            elif isinstance(current, dict) and part in current:
                current = current[part]
            else:
                raise PlanError(f"${step_id}.{path}: no such output")
        return current
    if isinstance(value, list):
        return [resolve_refs(v, outputs) for v in value]
    if isinstance(value, dict):
        return {k: resolve_refs(v, outputs) for k, v in value.items()}
    return value


def _short(exc: ValidationError) -> str:
    errs = exc.errors()
    return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in errs[:3])
