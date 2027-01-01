"""
B2 Tool-ReAct baseline (proposal Section 6.2).

"Reflex's own tools, but one model call per step as in ReAct, with no ladder,
batching or skills. Separates the gain from good tools from the gain from the
ladder." Hypothesis H2 compares Reflex with this agent.

How it differs from Reflex, and nothing else:

* no R0: no skills are matched or learned, so a repeated task is planned again;
* no plan-once batching: the model is called before every step, plus one last
  call to decide that the task is finished;
* no parallel waves: steps run one after another.

What stays the same, so the comparison is fair: the tool catalogue, the
structured state, the executor (Pydantic validation, Safety Shield at run
time, confirmations, undo journal, verify) and the model client.

With a real provider, the model is asked for one step at a time
(``prompts/react.md``). With the offline provider, ``OfflineReAct`` emulates a
step-by-step model: it plans with the same rules as Reflex's offline planner,
then hands out one step per call. That makes the emulation an *optimistic*
B2: a real ReAct model never takes a wrong step, so its call count here is a
lower bound.
"""

from __future__ import annotations

import json
import time
from typing import Any

from reflex.core.context import Cancelled
from reflex.core.planner import build_system_prompt, first_json_object
from reflex.core.router import Router, StageTimer
from reflex.core.schemas import EpisodeResult, Plan, Step
from reflex.core.validate import PlanError, resolve_refs, waves
from reflex.llm.client import LLMError, LLMResponse
from reflex.llm.grammar import react_schema
from reflex.llm.offline import extract_request, plan_request
from reflex.perception.state import collect_state
from reflex.safety.scope import UNTRUSTED_CLOSE, UNTRUSTED_OPEN, quote_untrusted
from reflex.tools.registry import catalogue

HISTORY_MARK = "History of steps taken so far (JSON):"


class ToolReActAgent:
    """One model call per step. Built on an existing Reflex agent's parts."""

    def __init__(self, agent: Router, max_steps: int = 12):
        self.agent = agent
        self.ctx = agent.ctx
        self.llm = agent.llm
        self.max_steps = max_steps
        self.system = build_system_prompt("prompts/react.md", self.ctx.os_name)
        # B2 gets the same help as Reflex: a grammar for its one-step replies.
        self.schema = react_schema(self.ctx.os_name) if self.llm.provider == "ollama" else None
        self.tool_names = {t.name for t in catalogue(self.ctx.os_name)}

    def warm_up(self) -> dict:
        """Load the local model and pre-read B2's own system prompt (no-op otherwise)."""
        try:
            return self.llm.warm_up(self.system)
        except (LLMError, OSError, ValueError) as exc:
            return {"error": str(exc)}

    def handle(self, request: str) -> EpisodeResult:
        start = time.perf_counter()
        self.agent.killswitch.reset()
        episode_id = self.agent.episodes.start(request, self.ctx.os_name)
        timer = StageTimer()
        with timer.stage("perceive"):
            state = collect_state(self.ctx)

        history: list[dict[str, Any]] = []
        records = []
        calls = tin = tout = 0
        cost = 0.0
        status, message = "failed", "step limit reached"
        for n in range(1, self.max_steps + 2):
            user = (f"Request: {json.dumps(request)}\n\n"
                    f"Current state (structured summary):\n{json.dumps(state, default=str)}\n\n"
                    f"{HISTORY_MARK}\n{quote_untrusted(json.dumps(history, default=str))}")
            with timer.stage("plan"):
                try:
                    resp = self.llm.complete(self.system, user, offline=OfflineReAct().complete,
                                             schema=self.schema)
                except LLMError as exc:
                    status, message = "failed", f"model error: {exc}"
                    calls += 1
                    break
                except Cancelled:
                    status, message = "stopped", "stopped by the user"
                    calls += 1
                    break
            calls += 1
            tin, tout, cost = tin + resp.tokens_in, tout + resp.tokens_out, cost + resp.cost_usd
            if resp.network_ms:
                timer.add("network", resp.network_ms)
            if resp.wait_ms:
                timer.add("rate_limit_wait", resp.wait_ms)
            for name, ms in (("model_load", resp.load_ms), ("prompt_eval", resp.prompt_eval_ms),
                             ("generate", resp.generate_ms)):
                if ms:
                    timer.add(name, ms)
            try:
                reply = _parse_reply(resp.text)
            except ValueError as exc:
                status, message = "failed", f"invalid reply from the model: {exc}"
                break
            if reply.get("done"):
                ok = all(r.ok for r in records)
                status = "done" if ok else "failed"
                message = reply.get("message") or ("done" if ok else "a step failed")
                break
            if reply.get("needs"):
                status = "needs_escalation" if reply["needs"] in ("in_app", "vision") \
                    else "failed"
                message = reply.get("reason") or "no tool can do this"
                break
            if n > self.max_steps:
                break
            step = Step(id=f"a{n}", tool=reply["step"]["tool"],
                        args=reply["step"].get("args", {}))
            if step.tool not in self.tool_names:
                history.append({"tool": step.tool, "error": "unknown tool"})
                continue
            out = self.agent._execute(Plan(plan_id=f"b2_{n}", steps=[step], rung="R1"),
                                      request, episode_id, timer)
            records.extend(out.records)
            rec = out.records[-1] if out.records else None
            history.append({"tool": step.tool, "args": step.args, "ok": out.ok,
                            "output": rec.output if rec else {}, "error": out.message or None})
            if out.status in ("blocked", "declined", "stopped"):
                status, message = out.status, out.message
                break

        result = EpisodeResult(request=request, rung="R1", success=status == "done",
                               status=status, message=f"[B2 Tool-ReAct] {message}",
                               steps=records, model_calls=calls, tokens_in=tin, tokens_out=tout,
                               cost_usd=round(cost, 6))
        result.episode_id = episode_id
        result.total_ms = round((time.perf_counter() - start) * 1000, 2)
        result.stage_ms = timer.ms
        self.agent.episodes.finish(episode_id, result)
        return result


def _parse_reply(text: str) -> dict[str, Any]:
    # A model sometimes sends several steps at once; ReAct takes the first one.
    data = first_json_object(text)
    if not (data.get("done") or data.get("needs") or isinstance(data.get("step"), dict)):
        raise ValueError("reply has no step, done or needs")
    return data


class OfflineReAct:
    """Offline stand-in for a step-by-step model (see the module docstring).

    It re-plans the request with the offline rules on every call (as a ReAct
    model re-reads the task), counts how many steps the history already holds,
    and returns the next one with references filled in from earlier results.
    """

    def complete(self, system: str, user: str) -> LLMResponse:
        request = extract_request(user)
        history = _history_from(user)
        plan_dict = plan_request(request)
        if plan_dict.get("needs"):
            reply: dict[str, Any] = {"needs": plan_dict["needs"],
                                     "reason": plan_dict.get("reason")}
        elif history and not history[-1].get("ok", False):
            reply = {"done": True, "message": "a step failed, stopping"}
        else:
            plan = Plan(plan_id="offline", steps=[Step(**s) for s in plan_dict["steps"]])
            ordered = [s for wave in waves(plan) for s in wave]  # one at a time
            if len(history) >= len(ordered):
                reply = {"done": True, "message": "done"}
            else:
                outputs = {ordered[i].id: h.get("output", {}) for i, h in enumerate(history)}
                step = ordered[len(history)]
                try:
                    args = resolve_refs(step.args, outputs)
                except PlanError:
                    args = step.args
                reply = {"step": {"tool": step.tool, "args": args}}
        return LLMResponse(text=json.dumps(reply, default=str), provider="offline",
                           model="rules-v1-react")


def _history_from(user: str) -> list[dict[str, Any]]:
    """Read the JSON history back out of the user message."""
    after = user.split(HISTORY_MARK, 1)[-1]
    inner = after.split(UNTRUSTED_OPEN, 1)[-1].split(UNTRUSTED_CLOSE, 1)[0].strip()
    try:
        return json.loads(inner) if inner else []
    except json.JSONDecodeError:
        return []
