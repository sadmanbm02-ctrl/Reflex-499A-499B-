"""
The tool registry (proposal Section 4.4 and Appendix A.2 ``class Tool``).

Each tool is a Python function registered with:

* a dotted ``name``           e.g. "settings.set_volume"
* a ``description``           shown to the planner model
* a Pydantic ``args`` schema  invalid arguments are rejected before the OS is touched
* a ``risk`` tier             SAFE / CONFIRM / BLOCKED (the Shield may raise it further)
* the ``os`` set it supports  {"windows", "linux"}
* ``run``                     does the work, returns a ToolResult
* ``verify``                  reads the state back and returns True/False
* ``undo``                    reverses the change using ToolResult.inverse (or None)

How to add a new tool (example)::

    class EchoArgs(BaseModel):
        text: str

    def _verify_echo(args, result, ctx) -> bool:
        return result.output.get("text") == args.text

    @register("demo.echo", "Repeat the text back.", EchoArgs,
              risk=Risk.SAFE, verify=_verify_echo)
    def echo(args: EchoArgs, ctx) -> ToolResult:
        return ToolResult(output={"text": args.text})
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from reflex.core.schemas import Risk, ToolResult

ALL_OS = frozenset({"windows", "linux"})

RunFn = Callable[[Any, Any], ToolResult]
VerifyFn = Callable[[Any, ToolResult, Any], bool]
UndoFn = Callable[[dict, Any], None]
CannotFn = Callable[[Any, Any], str | None]


@dataclass
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    risk: Risk
    run: RunFn
    verify: VerifyFn
    undo: UndoFn | None = None
    os: frozenset[str] = ALL_OS
    # Fields in the output that later steps may reference (documentation for the planner).
    outputs: list[str] = field(default_factory=list)
    hidden: bool = False  # not offered to the R1 planner (in-app actions, rung R2)
    cannot: CannotFn | None = None  # why it cannot work now, so that nobody is asked for nothing
    # A pattern: the planner hears of this tool only for a request that fits it. Every other
    # request is planned with the instructions of version 1.0.1, and no new tool can shake it.
    when: str = ""

    @property
    def area(self) -> str:
        """The catalogue area, e.g. "files" for "files.move"."""
        return self.name.split(".", 1)[0]

    def schema_for_planner(self) -> dict[str, Any]:
        """Compact description of the tool that goes into the planner prompt."""
        schema = self.args.model_json_schema()
        props = {
            key: {k: v for k, v in spec.items() if k in ("type", "description", "default",
                                                          "items", "enum", "minimum",
                                                          "maximum", "anyOf")}
            for key, spec in schema.get("properties", {}).items()
        }
        return {
            "name": self.name,
            "description": self.description,
            "args": props,
            "required": schema.get("required", []),
            "risk": self.risk.value,
            "outputs": self.outputs,
        }


def _always_true(args: Any, result: ToolResult, ctx: Any) -> bool:
    """Default verify for read-only tools: the call itself succeeding is the check."""
    return result.ok


# The global catalogue, filled in by the @register decorators when
# ``reflex.tools`` is imported.
REGISTRY: dict[str, Tool] = {}


def register(
    name: str,
    description: str,
    args: type[BaseModel],
    *,
    risk: Risk = Risk.SAFE,
    verify: VerifyFn | None = None,
    undo: UndoFn | None = None,
    os: frozenset[str] = ALL_OS,
    outputs: list[str] | None = None,
    hidden: bool = False,
    cannot: CannotFn | None = None,
    when: str = "",
) -> Callable[[RunFn], RunFn]:
    """Decorator that adds a function to the tool catalogue."""

    def decorator(fn: RunFn) -> RunFn:
        if name in REGISTRY:
            raise ValueError(f"Tool {name} registered twice")
        REGISTRY[name] = Tool(
            name=name,
            description=description,
            args=args,
            risk=risk,
            run=fn,
            verify=verify or _always_true,
            undo=undo,
            os=os,
            outputs=outputs or [],
            hidden=hidden,
            cannot=cannot,
            when=when,
        )
        return fn

    return decorator


def get_tool(name: str) -> Tool:
    """Look up a tool by name, with a helpful error message."""
    try:
        return REGISTRY[name]
    except KeyError:
        raise KeyError(f"Unknown tool '{name}'. Run `reflex tools` to list them.") from None


def catalogue(os_name: str | None = None) -> list[Tool]:
    """The planner's tools (optionally only those for ``os_name``), sorted by name."""
    tools = [t for t in REGISTRY.values()
             if not t.hidden and not t.when and (os_name is None or os_name in t.os)]
    return sorted(tools, key=lambda t: t.name)


def special_tools(request: str, os_name: str) -> tuple[str, ...]:
    """Names of the tools that the planner hears of for this request only (``Tool.when``)."""
    return tuple(sorted(t.name for t in REGISTRY.values() if t.when and os_name in t.os
                        and re.match(t.when, request, re.IGNORECASE | re.DOTALL)))
