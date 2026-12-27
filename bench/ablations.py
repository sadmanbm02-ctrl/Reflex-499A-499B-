"""
Reflex with one part switched off (proposal Section 6.2), to see what each part contributes.

    python -m bench.rounds OUT --agents reflex,no-batch,no-check,no-r2,no-skills

The parts are replaced on a finished agent, so the code of ``reflex/`` stays the evaluated one.
"Without speculative perception" is missing here: Reflex has no speculative perception.
"""

from __future__ import annotations

import time

from reflex.adapters.base import NotSupported
from reflex.baselines.tool_react import ToolReActAgent
from reflex.core.router import Router, StageTimer
from reflex.core.schemas import EpisodeResult, Plan, Step
from reflex.perception.pick import KNOWN_APPS, app_left_alone
from reflex.perception.screen import click_target


def switch_off(part: str, agent: Router) -> Router:
    {"no-batch": _batch, "no-check": _check, "no-r2": _r2, "no-skills": _skills}[part](agent)
    return agent


def _check(agent: Router) -> None:
    """No second model call that asks whether the plan does what was asked."""
    agent._vet = lambda *_: None


def _skills(agent: Router) -> None:
    """Nothing is learned or replayed, also not the skills that come with Reflex."""
    agent.skills.match = lambda *_, **__: (None, "skills are switched off")
    agent._learn = lambda result: None


def _batch(agent: Router) -> None:
    """One model call for every step, with the loop of B2, instead of one whole plan (so there is
    also no plan to check or to learn). R0, the safety rules and R2 stay."""
    loop = ToolReActAgent(agent)
    agent.warm_up = loop.warm_up

    def one_by_one(request: str, episode_id: int, timer: StageTimer, _warnings) -> EpisodeResult:
        result = loop.handle(request)
        for name, ms in result.stage_ms.items():
            timer.add(name, ms)
        steps = [Step(id=f"s{n}", tool=s.tool, args=s.args)
                 for n, s in enumerate(result.steps, start=1)]
        app = app_left_alone(request, steps, [*agent.ctx.adapter.app_names(), *KNOWN_APPS])
        if result.status not in ("done", "needs_escalation") or not (
                app or result.status == "needs_escalation"):
            return result
        used = {k: getattr(result, k) for k in ("model_calls", "tokens_in", "tokens_out",
                                                "cost_usd")}
        needs = Plan(plan_id=f"one_{episode_id}", steps=[], needs="in_app")
        if app:
            return agent._run_in_app(request, app, episode_id, needs, timer, used)
        return agent._run_r2(request, episode_id, needs, timer, used)

    agent._run_r1 = one_by_one


def _r2(agent: Router) -> None:
    """In-app steps are forced to R3, which looks for one named control on the screen."""

    def by_sight(request, episode_id, needs, timer, used, names=None, first=None,
                 opened=None) -> EpisodeResult:
        seen = agent._run_r3(request, episode_id, needs, timer, used,
                             first["handle"] if first else None) or EpisodeResult(
            request=request, rung="R3", status="needs_escalation",
            message="Rung R2 is switched off, and R3 can only click one named control.", **used)
        seen.steps = [*(opened or []), *seen.steps]
        return seen

    def page(request, url, episode_id, timer, used=None) -> EpisodeResult:
        used = used or {"model_calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
        plan = Plan(plan_id=f"web_{episode_id}",
                    steps=[Step(id="s1", tool="web.open_url", args={"url": url})])
        step = request.rsplit(" and ", 1)[-1]  # R3 gets only the click of "open X and click Y"
        if click_target(step) is None:
            return EpisodeResult(request=request, rung="R3", status="failed", plan=plan,
                                 message="Rung R2 is switched off.", **used)
        try:  # the page opens in the user's browser, which needs a moment to come to the front
            desk = agent.ctx.adapter.screen()
            before, until = desk.foreground(), time.monotonic() + 10
            out = agent._execute(plan, request, episode_id, timer)
            while desk.foreground() == before and time.monotonic() < until:
                time.sleep(0.1)
            time.sleep(1)
        except NotSupported as exc:
            return EpisodeResult(request=request, rung="R3", status="failed", plan=plan,
                                 message=str(exc), **used)
        return by_sight(step, episode_id, plan, timer, used, opened=out.records)

    agent._run_r2, agent._run_page = by_sight, page
