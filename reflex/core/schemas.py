"""
Core data contracts shared by every part of Reflex (proposal Appendix A.2).

Everything that moves between components is one of these types:

* ``Risk``        - the three Safety Shield tiers (SAFE / CONFIRM / BLOCKED).
* ``Step``        - one tool call inside a plan.
* ``Plan``        - a small dependency graph of steps produced by a rung.
* ``ToolResult``  - what a tool returns after it runs.
* ``StepRecord``  - what the executor remembers about one executed step.
* ``EpisodeResult`` - the final answer for one user request (shown by the CLI).

Pydantic is used so that anything coming from a language model is validated
*before* it can reach the operating system.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

# The four rungs of the Reflex Ladder (Figure 3 in the proposal).
#   R0 Reflex - replay a learned/built-in skill, zero model calls
#   R1 Plan   - one planning call over native OS tools
#   R2 Ground - accessibility tree inside an app      (CSE499B)
#   R3 See    - screenshot with numbered marks         (CSE499B)
Rung = Literal["R0", "R1", "R2", "R3"]


class Risk(StrEnum):
    """Risk tiers used by the Safety Shield (proposal Table 6)."""

    SAFE = "safe"  # runs immediately and is logged
    CONFIRM = "confirm"  # shows the exact effect and waits for the user
    BLOCKED = "blocked"  # refused with a reason

    @property
    def level(self) -> int:
        """Numeric level so tiers can be compared (higher = riskier)."""
        return {"safe": 0, "confirm": 1, "blocked": 2}[self.value]

    @staticmethod
    def max(a: Risk, b: Risk) -> Risk:
        """Return the riskier of two tiers."""
        return a if a.level >= b.level else b


class Step(BaseModel):
    """One tool call in a plan.

    ``args`` may contain *references* to the output of earlier steps, written
    as ``"$s2.paths"`` (field ``paths`` of step ``s2``) or ``"$s2.paths.0"``
    (first element). The executor resolves them right before the step runs.
    ``after`` lists the step ids that must finish first; steps without
    dependencies run in parallel (plan-once batching, like LLMCompiler).
    """

    id: str
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    after: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    """A whole plan for one request, produced by a rung of the ladder."""

    plan_id: str
    steps: list[Step]
    rung: Rung = "R1"
    # Set by the planner when it cannot finish the job with native tools:
    #   "in_app"      -> needs R2 (accessibility tree)
    #   "vision"      -> needs R3 (screenshot)
    #   "unsupported" -> nothing in the catalogue can do it
    needs: str | None = None
    reason: str | None = None


class ToolResult(BaseModel):
    """Returned by every tool's ``run`` function.

    ``inverse`` is the information needed to undo the change (e.g. where a
    file came from, or the previous volume). The executor writes it to the
    undo journal *before* moving on.
    """

    ok: bool = True
    output: dict[str, Any] = Field(default_factory=dict)
    message: str = ""
    inverse: dict[str, Any] | None = None


class StepRecord(BaseModel):
    """Everything the executor remembers about one executed step."""

    step_id: str
    tool: str
    args: dict[str, Any]
    rung: Rung
    risk: Risk = Risk.SAFE
    ok: bool = False
    verified: bool = False
    message: str = ""
    output: dict[str, Any] = Field(default_factory=dict)
    # Per-stage timing in milliseconds: "act" and "verify" for each step.
    stage_ms: dict[str, float] = Field(default_factory=dict)


class EpisodeResult(BaseModel):
    """The final result of handling one user request.

    The CLI prints this, the episode log stores it, and the benchmark harness
    reads it to compute latency, model calls and success.
    """

    episode_id: int | None = None
    request: str
    rung: Rung = "R0"
    success: bool = False
    status: Literal[
        "done", "failed", "blocked", "declined", "asked", "needs_escalation", "undone", "stopped",
        "found",  # the PC Doctor knows the cause, and a person has to act
    ] = "failed"
    message: str = ""
    steps: list[StepRecord] = Field(default_factory=list)
    total_ms: float = 0.0
    # Episode-level per-stage timing: match, plan, perceive, act, verify, network.
    stage_ms: dict[str, float] = Field(default_factory=dict)
    model_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    skill_used: str | None = None  # name of the skill replayed at R0
    skill_compiled: str | None = None  # name of the skill learned from this run
    warnings: list[str] = Field(default_factory=list)
    plan: Plan | None = None

    @property
    def saved(self) -> str:
        """What a repeat of this request does without; these two tools ask the model themselves."""
        asks = any(s.tool in ("ai.ask", "files.to_table") for s in self.steps)
        return "no planning" if asks else "no model call"
