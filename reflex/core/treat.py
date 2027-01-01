"""
PC Doctor, the part that acts: ask, repair, look again (rules: docs/PC_DOCTOR.md).

A plan holds only the check (``pc.check``). After it, ``treat`` offers the repair for the cause
that was found and looks again. So only the check is learned, and the same sentence finds another
cause on another day.
"""

from __future__ import annotations

import time
from typing import Any

from reflex import checkup
from reflex.core.planner import only_asks
from reflex.core.schemas import EpisodeResult, Plan, Risk, Step
from reflex.safety.policy import Decision
from reflex.tools.registry import REGISTRY

MOST = 3  # repairs for one request
CONNECTS_S = 20.0  # after the Wi-Fi was turned on


def treat(router, result: EpisodeResult, episode_id: int, timer) -> EpisodeResult:
    """Carry on after a check: repair what the person agrees to, and say what was found."""
    check = next((r for r in result.steps if r.tool == "pc.check" and r.ok), None)
    if check is None or not result.success:
        return result
    area, facts = check.args["problem"], check.output["facts"]
    executor, journal, stop = router.executor, router.journal, router.killswitch
    was_there = checkup.symptom(area, facts)
    said: list[str] = []
    tried: set[str] = set()
    repaired = closed = False
    status = "done"

    def look(wait: float = 0.0) -> dict[str, Any]:
        end = time.perf_counter() + wait
        with timer.stage("verify"):
            while True:
                seen = router.ctx.adapter.facts(area)
                if (checkup.symptom(area, seen) is False or time.perf_counter() >= end
                        or stop.triggered):
                    return seen
                time.sleep(0.5)

    finding = checkup.find(area, facts)
    for number in range(1, MOST + 1):
        if not finding.tool or (closed and not finding.undo):
            break
        said.append(finding.says)
        step = Step(id=f"repair{number}", tool=finding.tool, args=dict(finding.args))
        asked = time.perf_counter()
        # a question ("why is it so slow?") did not ask for a change, so --yes does not answer
        yes = executor.confirm(step, Decision(
            Risk.CONFIRM, finding.says, finding.offer,
            person=not finding.undo or only_asks(result.request)))
        timer.add("confirm_wait", (time.perf_counter() - asked) * 1000)
        if stop.triggered:
            status = "stopped"
            said.append("Stopped by the kill switch.")
            break
        if not yes:
            status = "declined"
            said.append(f"You did not agree to this: {finding.offer}. It stays as it is.")
            break
        facts = look()
        now = checkup.find(area, facts, tried)
        if (now.id, now.args) != (finding.id, finding.args):
            said.append("That changed while I asked, so I left it alone.")
            finding = now
            continue

        router.on_event(f"repair: {finding.offer}")
        changes = len(journal.entries(episode_id))
        # the Shield closes only programs that a person named: the offer named it and got a yes
        out = executor.run(Plan(plan_id=f"{result.plan.plan_id}-{step.id}", rung=result.rung,
                                steps=[step]), f"{result.request}: {finding.offer}", episode_id,
                           approved=True)
        timer.add("act", out.act_ms)
        timer.add("verify", out.verify_ms)
        result.steps += out.records
        closed = closed or not finding.undo
        if out.status in ("blocked", "stopped"):
            status = out.status
            said.append(out.message)
            break
        helped = out.ok
        if out.ok:
            facts = look(CONNECTS_S if finding.id == "I1" else 0.0)
            helped = checkup.ROW_CHECK.get(finding.id, lambda _: True)(facts)
        if helped:
            said.append(finding.did)
            repaired = repaired or finding.repairs
            if not finding.repairs:  # the rest is up to the person
                status = "found"
                break
        else:
            said.append("That did not help." if out.ok else f"That did not work ({out.message}).")
            if finding.undo:
                tried.add(finding.id)
                changes = len(journal.entries(episode_id)) - changes
                if journal.undo_episode(episode_id, router.ctx, REGISTRY, last=changes):
                    said.append("I put it back.")
                facts = look()
        finding = checkup.find(area, facts, tried)

    if status == "done":
        if repaired and was_there and checkup.symptom(area, facts) is False:
            said.append("Fixed.")
        said.append(finding.says)
        if finding.tool:
            said.append("I close one program for one request at most." if not finding.undo else
                        f"I make {MOST} repairs for one request at most.")
        status = "done" if finding.id == "ok" else "found"
    result.status, result.success = status, status == "done"
    result.message = " ".join(said)
    return result
