"""
Schema-constrained decoding: our compiler from the tool catalogue to an output schema.

A small local model (Qwen) sometimes invents a tool name, drops an argument or
breaks the JSON. Instead of hoping, Reflex compiles its own tool catalogue into
a JSON Schema and hands it to the local inference server (Ollama / llama.cpp). The server
turns the schema into a grammar and only lets the model sample tokens that fit it
(guided generation, Willard & Louf 2023; Geng et al. 2023), so the
reply *cannot* name a tool that does not exist, use an argument the tool does
not have, or be anything but valid JSON.

Every tool becomes one allowed "step shape": ``tool`` is fixed to that tool's
name and ``args`` may only hold that tool's own arguments. A plan is a list of
such steps.

The format is also kept short on purpose. A local model's time is almost all
spent writing the reply, so every token costs: ``needs`` / ``reason`` are written
only when the plan cannot be made. (We also tried leaving out the ids and the empty
``after`` lists: shorter still, but the models then added needless dependencies,
miscounted step numbers, and the 4B model's success fell from 80% to 33%. The
explicit ``"after":[]`` makes the model decide, step by step, what really has to wait;
see docs/results/local-model-comparison.md.)

``validate_plan`` still runs afterwards, because a schema cannot express everything
(dependencies between steps, value ranges after a reference is resolved), but the
common failures of small models are ruled out up front.

The same catalogue drives the prompt (``Tool.schema_for_planner``), the
validator (``validate_plan``) and this grammar, so the three cannot drift apart.
"""

from __future__ import annotations

import functools
from typing import Any

from reflex.core.validate import READ_ONLY
from reflex.tools.registry import REGISTRY, Tool, catalogue

# A step may point at an earlier step's output, e.g. "$s1.paths". That is a
# string, so every argument that is not already plain text also accepts one.
_REF = {"type": "string"}
_NEEDS = ["in_app", "vision", "unsupported"]
# Qwen3 can list steps without end: 68 "close this app" steps in 25 s after a shutdown.
# The longest correct plan in the benchmark has 3; a plan that reaches this is not run.
MAX_STEPS = 12


def _arg_schema(spec: dict[str, Any]) -> dict[str, Any]:
    """One argument: its own type, or a reference string to an earlier step."""
    spec = {k: v for k, v in spec.items() if k not in ("default", "description", "title")}
    if "enum" in spec or spec.get("type") == "string":
        return spec
    return {"anyOf": [spec, _REF]}


def _tool_args(tool: Tool) -> dict[str, Any]:
    schema = tool.schema_for_planner()
    props = {name: _arg_schema(spec) for name, spec in schema["args"].items()}
    out: dict[str, Any] = {"type": "object", "properties": props,
                           "additionalProperties": False}
    if schema["required"]:
        out["required"] = list(schema["required"])
    return out


def _step_shape(tool: Tool) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "tool": {"const": tool.name},
            "args": _tool_args(tool),
            "after": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["id", "tool", "args", "after"],
        "additionalProperties": False,
    }


@functools.lru_cache(maxsize=8)
def _plan_schema(os_name: str, reads: bool, special: tuple[str, ...]) -> dict[str, Any]:
    tools = catalogue(os_name) + [REGISTRY[name] for name in special]
    if reads:  # a forged tool may read too; it is always asked about before it runs
        tools = [t for t in tools if t.name in READ_ONLY or t.name.startswith("forged.")]
    shapes = [_step_shape(t) for t in tools]
    # Two shapes, so the model cannot do both: a plan has steps and nothing else, or it
    # has no steps and says why it cannot (a small model otherwise appends a spurious
    # "needs" to a correct plan).
    plan = {
        "type": "object",
        "properties": {"steps": {"type": "array", "items": {"anyOf": shapes}, "minItems": 1,
                                 "maxItems": 1 if reads else MAX_STEPS}},
        "required": ["steps"],
        "additionalProperties": False,
    }
    cannot = {
        "type": "object",
        "properties": {"steps": {"type": "array", "maxItems": 0},
                       "needs": {"enum": _NEEDS}, "reason": {"type": "string"}},
        "required": ["steps", "needs", "reason"],
        "additionalProperties": False,
    }
    return {"anyOf": [plan, cannot]}


def ui_schema(elements: list[dict], lines: bool = True) -> dict[str, Any]:
    """Output grammar for one rung R2 call: only ids that are on screen can be named."""
    ids = [e["id"] for e in elements]
    toggles = [e["id"] for e in elements if "on" in e]
    # Text goes only into fields, and a field is never "clicked": offered that, the model
    # clicked the search box instead of the search button and called it done.
    texts = [e["id"] for e in elements if e["role"] in ("Document", "Edit")]
    fields = [e["id"] for e in elements if e["role"] in ("Document", "Edit", "ComboBox")
              and e.get("editable", True)]
    others = [i for i in ids if i not in toggles and i not in texts and (lines or i not in fields)]

    def shape(do: str, among: list[str] = ids, **extra: Any) -> dict[str, Any]:
        props = {"do": {"const": do}, "element": {"enum": among}, **extra}
        return {"type": "object", "properties": props, "required": list(props),
                "additionalProperties": False}

    shapes = [shape("set_text", fields, text={"type": "string"})] if fields else []
    if lines and texts:  # a web page has no document lines
        shapes.append(shape("select_line", texts, line={"type": "integer"}))
    if others:
        shapes.append(shape("click", others))
    if toggles:  # a toggle click must say which state is wanted
        shapes.append(shape("click", toggles, on={"type": "boolean"}))
    actions = {"anyOf": shapes}
    return {"type": "object",
            "properties": {"actions": {"type": "array", "items": actions, "maxItems": 6},
                           "done": {"type": "boolean"}},
            "required": ["actions", "done"], "additionalProperties": False}


def plan_schema(os_name: str, reads: bool = False,
                special: tuple[str, ...] = ()) -> dict[str, Any]:
    """JSON Schema for a whole R1 plan on ``os_name`` (cached).

    ``reads`` is for a plain question: one step, and only of a tool that changes nothing.
    ``special`` names the tools that only this request may use (``special_tools``).
    """
    return _plan_schema(os_name, reads, special)


@functools.lru_cache(maxsize=8)
def _react_schema(os_name: str) -> dict[str, Any]:
    shapes = [{"type": "object",
               "properties": {"tool": {"const": t.name}, "args": _tool_args(t)},
               "required": ["tool", "args"], "additionalProperties": False}
              for t in catalogue(os_name)]
    return {
        "anyOf": [
            {"type": "object", "properties": {"step": {"anyOf": shapes}},
             "required": ["step"], "additionalProperties": False},
            {"type": "object",
             "properties": {"done": {"const": True}, "message": {"type": "string"}},
             "required": ["done", "message"], "additionalProperties": False},
            {"type": "object",
             "properties": {"needs": {"enum": _NEEDS}, "reason": {"type": "string"}},
             "required": ["needs", "reason"], "additionalProperties": False},
        ]
    }


def react_schema(os_name: str) -> dict[str, Any]:
    """JSON Schema for one step of the B2 baseline (the same help as Reflex gets)."""
    return _react_schema(os_name)
