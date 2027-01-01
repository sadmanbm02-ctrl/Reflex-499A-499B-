"""
Executor - runs a plan through the OS adapter (Section 4.2, step 4 "Act").

For every step, in this order:

1. stop if the kill switch was pressed
2. resolve references ("$s2.paths") from earlier outputs
3. validate the arguments with the tool's Pydantic schema
4. ask the Safety Shield: BLOCKED -> stop; CONFIRM -> ask the user
5. run the tool
6. write its inverse to the undo journal (before anything else happens)
7. verify the effect by reading the state back

Independent steps (same "wave") run in parallel threads. If any step fails,
the executor finishes the current wave and stops; the router then decides
whether to repair, escalate or undo.
"""

from __future__ import annotations

import functools
import itertools
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from reflex.adapters.base import NotSupported
from reflex.core import verifier
from reflex.core.context import Cancelled
from reflex.core.schemas import Plan, Risk, Step, StepRecord
from reflex.core.validate import PlanError, resolve_refs, waves
from reflex.memory.undo import UndoJournal
from reflex.safety.killswitch import KillSwitch
from reflex.safety.policy import Decision, SafetyShield, describe_effect
from reflex.tools.registry import REGISTRY

# Called for Confirm-tier steps; returns True if the user approves.
ConfirmFn = Callable[[Step, Decision], bool]

# Worse statuses win when several steps of one wave fail.
_STATUS_ORDER = {"blocked": 3, "stopped": 2, "declined": 1, "failed": 0}


@dataclass
class ExecOutcome:
    ok: bool
    status: str  # done / failed / blocked / declined / stopped
    message: str
    records: list[StepRecord] = field(default_factory=list)
    outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    act_ms: float = 0.0
    wait_ms: float = 0.0  # spent waiting for the user's yes/no, not part of act
    verify_ms: float = 0.0


class _StepFailure(Exception):
    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


class Executor:
    def __init__(self, ctx, shield: SafetyShield, journal: UndoJournal,
                 killswitch: KillSwitch, confirm: ConfirmFn):
        self.ctx = ctx
        self.shield = shield
        self.journal = journal
        self.killswitch = killswitch
        self.confirm = confirm
        self._confirm_lock = threading.Lock()  # one confirmation prompt at a time

    @functools.cached_property
    def _pool(self):
        """One pool for the agent's lifetime: starting threads for every wave would add
        avoidable time to each parallel step. Single steps never load it (15 ms)."""
        from concurrent.futures import ThreadPoolExecutor

        return ThreadPoolExecutor(max_workers=8, thread_name_prefix="step")

    def close(self) -> None:
        if "_pool" in self.__dict__:
            self._pool.shutdown(wait=True)

    def run(self, plan: Plan, request: str, episode_id: int,
            approved: bool = False) -> ExecOutcome:
        """``approved``: the caller has asked already (the PC Doctor asks with the cause)."""
        self._approved = approved
        outputs: dict[str, dict[str, Any]] = {}
        records: list[StepRecord] = []
        seq = itertools.count(1)
        seq_lock = threading.Lock()
        start = time.perf_counter()
        self._waited_ms = 0.0

        def next_seq() -> int:
            with seq_lock:
                return next(seq)

        for wave in waves(plan):
            if self.killswitch.triggered:
                return self._finish(False, "stopped", "Stopped by the kill switch.",
                                    records, outputs, start)
            results = self._run_wave(wave, plan, request, episode_id, outputs, next_seq)
            failures = []
            for record, failure in results:
                records.append(record)
                if failure is None:
                    outputs[record.step_id] = record.output
                else:
                    failures.append(failure)
            if failures:
                worst = max(failures, key=lambda f: _STATUS_ORDER.get(f.status, 0))
                return self._finish(False, worst.status, str(worst), records, outputs, start)
        return self._finish(True, "done", "", records, outputs, start)

    def _with_rest(self, decision: Decision, step: Step, plan: Plan,
                   outputs: dict[str, dict[str, Any]]) -> Decision:
        """Name the plan's steps still to come in the question: safe ones are never asked about."""
        rest = [" ".join(describe_effect(s.tool, s.args, self.ctx).split())[:120]  # one line each
                for s in plan.steps if s.id != step.id and s.id not in outputs]
        if not rest:
            return decision
        more = "\n          if you approve, this plan will also: " + "; ".join(rest)
        return replace(decision, effect=decision.effect + more)

    def _run_wave(self, wave: list[Step], plan: Plan, request: str, episode_id: int,
                  outputs: dict[str, dict[str, Any]], next_seq
                  ) -> list[tuple[StepRecord, _StepFailure | None]]:
        def run(step: Step):
            return self._run_step(step, plan, request, episode_id, outputs, next_seq)

        # Steps that ask go first and alone: a "no" must stop the others before they act.
        asking = [s for s in wave if len(wave) > 1 and self._asks(s, request, outputs)]
        done = {}
        for step in asking:
            record, failure = done[step.id] = run(step)
            if failure is not None:
                break
            outputs[record.step_id] = record.output
        else:
            # What may change a file runs alone, after the steps before it: next to a rename of
            # that file the Shield saw no file yet, and nobody was asked.
            groups: list[list[Step]] = [[]]
            for step in [s for s in wave if s.id not in done]:
                if step.args.get("overwrite") or step.args.get("keep"):
                    groups += [[step], []]
                else:
                    groups[-1].append(step)
            for steps in groups:
                ran = list(self._pool.map(run, steps) if len(steps) > 1 else map(run, steps))
                done.update(zip((s.id for s in steps), ran, strict=True))
                if any(failure for _, failure in ran):
                    break
                outputs.update((record.step_id, record.output) for record, _ in ran)
        return [done[s.id] for s in wave if s.id in done]  # in plan order

    def _asks(self, step: Step, request: str, outputs: dict[str, dict[str, Any]]) -> bool:
        try:
            args = resolve_refs(step.args, outputs)
            REGISTRY[step.tool].args.model_validate(args)
        except (PlanError, ValidationError):
            return False  # _run_step reports it
        return self.shield.check_step(step.tool, args, request).tier is Risk.CONFIRM

    # ------------------------------------------------------------------ #
    def _run_step(self, step: Step, plan: Plan, request: str, episode_id: int,
                  outputs: dict[str, dict[str, Any]], next_seq
                  ) -> tuple[StepRecord, _StepFailure | None]:
        record = StepRecord(step_id=step.id, tool=step.tool, args=step.args, rung=plan.rung)
        try:
            if self.killswitch.triggered:
                raise _StepFailure("stopped", "Stopped by the kill switch.")
            tool = REGISTRY[step.tool]

            # 2) references -> real values
            try:
                args = resolve_refs(step.args, outputs)
            except PlanError as exc:
                raise _StepFailure("failed", f"{step.id}: {exc}") from None
            record.args = args
            for key, value in args.items():
                if value == [] and step.args[key] != []:  # doing nothing is not success
                    raise _StepFailure("failed", f"{step.tool}: nothing matched, so there was "
                                                 "nothing to do")

            # 3) schema check
            try:
                parsed = tool.args.model_validate(args)
            except ValidationError as exc:
                first = exc.errors()[0]["msg"]
                raise _StepFailure("failed", f"{step.id}: invalid arguments ({first})") from None

            # 4) Safety Shield, now with the real values
            decision = self.shield.check_step(step.tool, args, request)
            record.risk = decision.tier
            if decision.tier is Risk.BLOCKED:
                raise _StepFailure("blocked", f"Blocked: {decision.reason}")
            if tool.cannot and (why := tool.cannot(parsed, self.ctx)):
                raise _StepFailure("failed", f"{step.tool}: {why}")
            if decision.tier is Risk.CONFIRM and not self._approved:
                with self._confirm_lock:
                    asked = time.perf_counter()
                    approved = self.confirm(step, self._with_rest(decision, step, plan, outputs))
                    self._waited_ms += (time.perf_counter() - asked) * 1000
                if self.killswitch.triggered:  # Stop pressed while the question was open
                    raise _StepFailure("stopped", "Stopped by the kill switch.")
                if not approved:
                    raise _StepFailure("declined", f"You declined: {decision.effect}")

            # 5) act
            t0 = time.perf_counter()
            try:
                result = tool.run(parsed, self.ctx)
            except Cancelled:
                raise _StepFailure("stopped", f"Stopped during {step.tool}.") from None
            except NotSupported as exc:
                raise _StepFailure("failed", f"{step.tool}: {exc}") from None
            except Exception as exc:
                raise _StepFailure("failed", f"{step.tool} error: {exc}") from None
            finally:
                record.stage_ms["act"] = round((time.perf_counter() - t0) * 1000, 2)

            # 6) journal the inverse straight away (even for a partial failure)
            if result.inverse is not None:
                self.journal.record(episode_id, next_seq(), step.tool, result.inverse)

            record.output = result.output
            record.message = result.message
            if not result.ok:
                raise _StepFailure("failed", f"{step.tool}: {result.message}")

            # 7) verify by reading the state back
            passed, ms, note = verifier.verify(tool, parsed, result, self.ctx)
            record.stage_ms["verify"] = round(ms, 2)
            record.verified = passed and not result.output.get("unchecked")
            if not passed:
                raise _StepFailure("failed", f"{step.tool}: {note}")
            # "report.zip" was taken, so this is "report (1).zip": later steps that name the first
            # mean the new file. Without this they worked on the old one.
            asked, made = args.get("dest"), result.output.get("paths", [result.output.get("path")])
            if asked and len(made) == 1 and made[0] and (old := self.ctx.resolve(asked)).is_file() \
                    and old != Path(made[0]):
                record.output |= {"instead_of": asked, "path": made[0]}
            record.ok = True
            return record, None
        except _StepFailure as failure:
            if not record.message:
                record.message = str(failure)
            return record, failure

    def _finish(self, ok: bool, status: str, message: str, records: list[StepRecord],
                outputs: dict, start: float) -> ExecOutcome:
        verify_ms = sum(r.stage_ms.get("verify", 0.0) for r in records)
        total = (time.perf_counter() - start) * 1000
        return ExecOutcome(ok, status, message, records, outputs,
                           wait_ms=round(self._waited_ms, 2),
                           act_ms=round(max(total - verify_ms - self._waited_ms, 0.0), 2),
                           verify_ms=round(verify_ms, 2))
