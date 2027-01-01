"""
Router - runs the Reflex Ladder (proposal Sections 4.2-4.3, contribution C1).

Every request climbs the ladder and stops at the cheapest rung that can
finish it:

    R0 Reflex  replay a learned or built-in skill        0 model calls   target < 1 s
    R1 Plan    one planning call over native OS tools    1 model call    target 2-5 s
               (a local model: plus a short check before the plan changes anything)
    R2 Ground  accessibility tree inside an app          CSE499B
    R3 See     one click found on a screenshot           CSE499B

A request moves up only on a specific signal (Table 4):
    R0 -> R1  no skill above the threshold, a slot is missing, a pre-condition
              fails, or the replay failed verification
    R1 -> R2  the planner says the task needs controls inside an app window
    R2 -> R3  the control is missing from the accessibility tree

Learning works in the other direction: after a verified R1 success the
Reflex Compiler turns the run into a skill, so the next run of that task
starts and ends at R0.

A request in five steps (Section 4.2): Match -> Plan -> Check -> Act -> Learn.
This file is the orchestrator of those five steps; each step lives in its own
module.
"""

from __future__ import annotations

import contextlib
import functools
import re
import threading
import time
from collections.abc import Callable

from reflex import rules
from reflex.adapters.base import NotAvailableYet, NotSupported
from reflex.checkup import complaint
from reflex.core.context import Cancelled, RunContext
from reflex.core.executor import ConfirmFn, ExecOutcome, Executor
from reflex.core.left_out import left_out, only_apps, other_order
from reflex.core.planner import Planner, cannot_do, without_save
from reflex.core.schemas import EpisodeResult, Plan, Risk, Step, StepRecord
from reflex.core.treat import treat
from reflex.core.unclear import point_at, question
from reflex.core.validate import INNER_RE, MAKES_COPIES, READ_ONLY
from reflex.everyday import everyday
from reflex.learning.compiler import compile_run, learned_wrong
from reflex.llm.client import LLMClient
from reflex.memory.db import Database
from reflex.memory.episodes import EpisodeLog
from reflex.memory.skills import SkillMatch, SkillStore, normalize_request, render
from reflex.memory.undo import UndoJournal
from reflex.perception.page import (
    WebPage,
    address_to_act_on,
    page_left_alone,
    sends_unasked,
    without_address,
)
from reflex.perception.pick import (
    KNOWN_APPS,
    TERMINAL_PROCESSES,
    app_left_alone,
    changes_open_document,
)
from reflex.perception.screen import click_target, find, ollama_asker
from reflex.perception.state import collect_state
from reflex.safety.guard import check_request, orders_in
from reflex.safety.killswitch import KillSwitch
from reflex.safety.policy import Decision, SafetyShield, describe_effect
from reflex.safety.scope import looks_like_injection
from reflex.tools.files import CATEGORIES
from reflex.tools.registry import REGISTRY

# "undo", "undo that", "undo the last task" ... handled directly, no model call.
UNDO_RE = re.compile(r"(?:undo|revert)(?: (?:that|it|this|last|(?:the |my )?last (?:task|thing|"
                     r"action|change|step|one)|what you (?:just )?did))?|take (?:that|it) back",
                     re.IGNORECASE)


MAX_UI_ROUNDS = 4  # a menu reveals new controls; more rounds than this is not converging
TITLE_BAR = {"system", "minimize", "maximize", "restore", "close"}


def _draws_itself(request: str, snapshot: dict) -> bool:
    """Accessibility shows nothing but title bar buttons, and the request is not about one."""
    target = click_target(request)
    return (target is not None and target[0].lower() not in TITLE_BAR
            and all(e["role"] not in ("Document", "Edit") and e["name"].lower() in TITLE_BAR
                    for e in snapshot["elements"]))


class StageTimer:
    """Accumulates milliseconds per stage: match, perceive, plan, check, act, verify, network."""

    def __init__(self, on_stage: Callable[[str], None] = lambda name: None) -> None:
        self.ms: dict[str, float] = {}
        self.on_stage = on_stage  # told when a stage starts (the line in the window)

    @contextlib.contextmanager
    def stage(self, name: str):
        self.on_stage(name)
        start = time.perf_counter()
        try:
            yield
        finally:
            self.add(name, (time.perf_counter() - start) * 1000)

    def add(self, name: str, ms: float) -> None:
        self.ms[name] = round(self.ms.get(name, 0.0) + ms, 2)


def _nothing_there(out: ExecOutcome) -> str:
    """ "found 0 file(s) matching *.pdf in ~/Downloads, ...": the folder is there and the kind of
    file is a real one, so a new plan finds nothing either, and the skill is not to blame."""
    finds = [r for r in out.records if r.tool == "files.find" and r.ok and not r.output["count"]]
    if not finds or "nothing matched" not in out.message:
        return ""
    known = {s for kinds in CATEGORIES.values() for s in kinds}
    asked = {p.lower() for r in finds for p in str(r.args.get("pattern", "*")).split("|")}
    if any(p.startswith("*.") and p[1:] not in known for p in asked):  # "*.word"
        return ""
    return f"{finds[-1].message}, so there was nothing to do"


class Router:
    """The Reflex agent: give it a request, get an EpisodeResult back."""

    def __init__(self, ctx: RunContext, db: Database, llm: LLMClient,
                 confirm: ConfirmFn | None = None, on_event: Callable[[str], None] | None = None):
        self.ctx = ctx
        self.db = db
        self.llm = llm
        self.skills = SkillStore(db, ctx.config.skill_match_threshold, ctx.config.matcher)
        self.episodes = EpisodeLog(db)
        self.journal = UndoJournal(db)
        self.shield = SafetyShield(ctx)
        self.killswitch = KillSwitch()
        self.planner = Planner(llm, ctx.os_name)
        # Default confirmation policy: say no (safe default for scripts and tests).
        self.executor = Executor(ctx, self.shield, self.journal, self.killswitch,
                                 confirm or (lambda step, decision: False))
        self.on_event = on_event or (lambda msg: None)  # progress messages for CLI and GUI
        self.on_stage: Callable[[str], None] = lambda name: None  # match, plan, act, ...
        self.vision_ask = None  # tests put a fake here; else the local vision model
        ctx.cancelled = llm.cancelled = lambda: self.killswitch.triggered
        ctx.progress = lambda msg: self.on_event(msg)  # late-bound: the GUI swaps on_event
        ctx.ask = self._ask
        ctx.reader = self._reader
        ctx.rules = rules.Rules(db)
        self._asked: list = []  # model calls made by tools (ai.ask) during one episode
        self._ran: list[StepRecord] = []  # what the request has done so far
        self._doubted = False  # plan questioned by the check, or trimmed: do not learn it
        self._pending: list = []  # futures of the compiler

    # ================================================================== #
    # Public API
    # ================================================================== #
    def handle(self, request: str, run: Callable[..., EpisodeResult] | None = None
               ) -> EpisodeResult:
        """Run one request end to end and log it as an episode. ``run`` does the work instead of
        the ladder: a rule (reflex/rules.py) that found a new file."""
        start = time.perf_counter()
        self.killswitch.reset()
        self._asked.clear()
        self._doubted = False
        self._ran = []
        before = self.llm.calls
        request = request.strip()
        episode_id = self.episodes.start(request, self.ctx.os_name)
        timer = StageTimer(self.on_stage)

        try:
            if run:
                result = run(request, episode_id, timer)
            elif UNDO_RE.fullmatch(normalize_request(request)) or rules.to_undo(request):
                with timer.stage("act"):  # undo is pure action: no matching, no planning
                    result = self._undo_last(request, rules.to_undo(request))
            else:
                result = self._climb_ladder(request, episode_id, timer)
        except Cancelled:  # Stop while the model was thinking
            result = EpisodeResult(
                request=request, rung="R1", status="stopped", steps=self._ran,
                message="Stopped by the kill switch.", model_calls=self.llm.calls - before + 1)

        if self.stay_ready and any(r.model != self.llm.config.ollama_model for r in self._asked):
            # A second model read papers, and both may not fit into the graphics memory.
            threading.Thread(target=self._warm_again, daemon=True).start()
        for resp in self._asked:  # so an R0 replay that asks the model does not report 0 calls
            calls, tin, tout, cost = self._account(resp, timer)
            result.model_calls += calls
            result.tokens_in += tin
            result.tokens_out += tout
            result.cost_usd = round(result.cost_usd + cost, 6)
        result.episode_id = episode_id
        total = (time.perf_counter() - start) * 1000 - timer.ms.get("confirm_wait", 0.0)
        result.total_ms = round(total, 2)  # the user's thinking time is not Reflex's latency
        result.stage_ms = timer.ms
        self.episodes.finish(episode_id, result)

        # Step 5 "Learn": compile verified R1 runs in the background - after the
        # latency has been measured, so learning never slows the user down.
        if (result.success and result.plan is not None and result.rung == "R1"
                and not self._doubted):
            self._learn(result)
        return result

    def _ask(self, system: str, user: str) -> str | None:
        if self.llm.is_offline:  # asked here, not at the start: most requests never need to know
            return None
        resp = self.llm.complete(system, user, schema=False)
        self._asked.append(resp)
        return resp.text

    def _reader(self):
        from reflex.papers import LocalReader  # only here: most requests never read a paper

        return LocalReader(self.llm, self._asked.append)

    stay_ready = True  # for the next request that a person types

    def _warm_again(self) -> None:
        with contextlib.suppress(Exception):  # only saves time: the next plan loads it otherwise
            self.warm_up()

    def warm_up(self) -> dict:
        """Load the local model and pre-read the planner prompt (no-op for other providers)."""
        return self.planner.warm_up()

    @functools.cached_property
    def watcher(self) -> rules.Watcher:
        return rules.Watcher(self)

    @functools.cached_property
    def _background(self):
        from concurrent.futures import ThreadPoolExecutor

        return ThreadPoolExecutor(max_workers=1, thread_name_prefix="compiler")

    def wait_background(self, timeout: float = 10.0) -> None:
        """Wait for background compilation (the CLI calls this before exiting)."""
        for fut in self._pending:
            fut.result(timeout=timeout)
        self._pending.clear()

    def close(self) -> None:
        self.wait_background()
        if "_background" in self.__dict__:
            self._background.shutdown(wait=True)
        self.executor.close()
        if "watcher" in self.__dict__:
            self.watcher.executor.close()
        self.db.close()

    # ================================================================== #
    # The ladder
    # ================================================================== #
    def _climb_ladder(self, request: str, episode_id: int, timer: StageTimer) -> EpisodeResult:
        warnings: list[str] = []

        # ---------------- Request guard (Safety Shield, first check) ---------
        # Misuse categories from Table 6 are refused before any rung runs, so
        # they cost no model call and cannot be talked around by a plan.
        with timer.stage("match"):
            refusal = check_request(orders_in(request))
        if refusal is not None:
            return EpisodeResult(request=request, rung="R0", status="blocked",
                                 message=refusal.message)
        with timer.stage("match"):  # "whenever a PDF lands in Downloads, ...", "my rules"
            about_rules = rules.order(request)
        if isinstance(about_rules, str):
            return EpisodeResult(request=request, rung="R0", status="failed", message=about_rules)
        if about_rules:
            plan = Plan(plan_id=f"rules_{episode_id}", rung="R0", steps=[about_rules])
            out = self._execute(plan, request, episode_id, timer)
            return self._result(request, "R0", out, plan)
        with timer.stage("match"):  # "close it" names nothing: ask before any model call
            asked = question(request, self.ctx)
        if asked:
            return EpisodeResult(request=request, rung="R0", status="asked", message=asked)

        # A click or typing on a named website goes straight to rung R2 on that page.
        if url := address_to_act_on(request):
            return self._run_page(request, url, episode_id, timer)

        # ---------------- R0: Reflex (no model) ------------------------------
        with timer.stage("match"):
            match, why = self.skills.match(
                complaint(request) or request, self.ctx.os_name,
                allow_candidates=self.ctx.config.candidate_replay,
                everyday=lambda: everyday(request, self.ctx, self.skills))
        if match is not None:
            failed_pre = self._failed_precondition(match, request)
            if failed_pre:
                warnings.append(f"skill '{match.skill.name}' skipped: {failed_pre}")
            else:
                self.on_event(f"R0: replaying skill '{match.skill.name}' (no model call)")
                result = self._run_r0(request, episode_id, match, timer)
                if result is not None:
                    return result
                warnings.append(f"replay of '{match.skill.name}' failed verification; "
                                "changes undone, escalating to R1")

        # ---------------- R1: Plan (one model call) ---------------------------
        result = self._run_r1(request, episode_id, timer, warnings)
        result.warnings = warnings + result.warnings
        return result

    def _run_r0(self, request: str, episode_id: int, match: SkillMatch,
                timer: StageTimer) -> EpisodeResult | None:
        """Replay a skill. Returns None if it must escalate to R1."""
        skill = match.skill
        plan = skill.to_plan(match.values)
        if asked := self._which_one(request, plan, timer, rung="R0", skill_used=skill.name):
            return asked
        blocked = self._static_check(plan, request)
        if blocked:
            return EpisodeResult(request=request, rung="R0", status="blocked", message=blocked,
                                 plan=plan, skill_used=skill.name)
        t0 = time.perf_counter()
        out = self._execute(plan, request, episode_id, timer)
        ms = (time.perf_counter() - t0) * 1000 - out.wait_ms
        if out.ok:
            state = self.skills.record_run(skill, True, ms, self.ctx.config.demotion_failures)
            return treat(self, self._result(request, "R0", out, plan, skill_used=skill.name,
                                            note=f"skill '{skill.name}' ({state})"),
                         episode_id, timer)
        if out.status in ("blocked", "declined", "stopped"):
            # The user or the Shield said no - that is not a reason to re-plan.
            return self._result(request, "R0", out, plan, skill_used=skill.name)
        # Replay failed verification: count it, put things back, then escalate.
        if not (empty := _nothing_there(out)):
            self.skills.record_run(skill, False, ms, self.ctx.config.demotion_failures)
        self.journal.undo_episode(episode_id, self.ctx, REGISTRY)
        self._ran = []
        if empty or (skill.state == "builtin"
                     and not any("verify" in r.stage_ms for r in out.records)):
            # The tool said why it cannot: a model would pick the same tool and ask again.
            out.message = empty or out.message
            return self._result(request, "R0", out, plan, skill_used=skill.name)
        return None

    def _run_r1(self, request: str, episode_id: int, timer: StageTimer,
                warnings: list[str]) -> EpisodeResult:
        """One planning call, safety check, execution, optional single repair."""
        # Perception: the cheap structured summary.
        with timer.stage("perceive"):
            state = collect_state(self.ctx, request)

        self.on_event(f"R1: planning with {self.llm.describe()}")
        with timer.stage("plan"):
            outcome = self.planner.plan(request, state)
        calls, tin, tout, cost = self._account(outcome.response, timer)
        if (missing := self._missing(request, outcome.plan)) and not self.llm.is_offline:
            self.on_event(f"the plan leaves out {missing}; asking the model once more")
            with timer.stage("plan"):
                outcome = self.planner.repair(request, outcome.plan, f"it leaves out {missing}", {})
            c2, i2, o2, k2 = self._account(outcome.response, timer)
            calls, tin, tout, cost = calls + c2, tin + i2, tout + o2, cost + k2
            missing = self._missing(request, outcome.plan)
        if missing:
            return EpisodeResult(
                request=request, rung="R1", status="failed", plan=outcome.plan, model_calls=calls,
                tokens_in=tin, tokens_out=tout, cost_usd=cost,
                message=f"Nothing was done: my plan leaves out {missing}. Try saying it in "
                        "another way, or ask for that part alone.")

        if found := outcome.plan or outcome.looked:
            with timer.stage("check"):
                pointed, asked = point_at(request, self.ctx, found)
            if asked:
                return EpisodeResult(request=request, rung="R1", status="asked", message=asked,
                                     plan=found, model_calls=calls, tokens_in=tin, tokens_out=tout,
                                     cost_usd=cost)
            if pointed is not found:
                outcome.plan = pointed
        if outcome.plan is None:
            used = {"model_calls": calls, "tokens_in": tin, "tokens_out": tout, "cost_usd": cost}
            if outcome.looked and (asked := self._which_one(request, outcome.looked, timer, used)):
                return asked
            return EpisodeResult(request=request, rung="R1", status="failed",
                                 message=f"Planner error: {outcome.error}", model_calls=calls,
                                 tokens_in=tin, tokens_out=tout, cost_usd=cost)
        plan = outcome.plan
        self._left_out(outcome.dropped, warnings)

        used = {"model_calls": calls, "tokens_in": tin, "tokens_out": tout, "cost_usd": cost}
        if url := page_left_alone(request, plan.steps):
            on_page = self._run_page(request, url, episode_id, timer, used)
            if on_page.status != "failed" or on_page.steps:
                return on_page
            used = {name: getattr(on_page, name) for name in used}
            warnings.append("I only opened the page: I found nothing on it for the rest of this.")
        if app := self._app_to_work_in(request, plan):
            if rest := other_order(request, app):
                return EpisodeResult(
                    request=request, rung="R1", status="failed", plan=plan, **used,
                    message=f'Nothing was done: "{rest}" and work inside the {app} are two '
                            "requests for me. Please ask for them one after the other.")
            return self._run_in_app(request, app, episode_id, plan, timer, used)
        # controls inside a window: rung R2
        if plan.needs == "in_app" or plan.needs is None and changes_open_document(request):
            return self._run_r2(request, episode_id, plan, timer, used)
        if plan.needs == "vision":  # something only the pixels show: rung R3
            return self._run_r3(request, episode_id, plan, timer, used) or EpisodeResult(
                request=request, rung="R3", status="needs_escalation", plan=plan,
                message=f"{plan.reason or 'This needs to look at the screen.'} Reflex can only "
                        "look for one named control here, for example 'click Export in Paint'.",
                **used)
        if plan.needs:
            message = plan.reason or "No tool can do this yet."
            if plan.needs == "unsupported" and not outcome.refused:
                message += ' Reflex can try to write one: reflex forge "your request".'
            return EpisodeResult(request=request, rung="R1", status="failed", plan=plan,
                                 message=message,
                                 model_calls=calls, tokens_in=tin, tokens_out=tout,
                                 cost_usd=cost)
        # Step 3 "Check": is it clear what is meant? Then the Safety Shield rates every step
        # before anything runs.
        if asked := self._which_one(request, plan, timer, used):
            return asked
        blocked = self._static_check(plan, request)
        if blocked:
            return EpisodeResult(request=request, rung="R1", status="blocked", message=blocked,
                                 plan=plan, model_calls=calls, tokens_in=tin, tokens_out=tout,
                                 cost_usd=cost)
        if refused := self._vet(request, plan, timer, used, bool(outcome.dropped)):
            return refused

        # Step 4 "Act"
        out = self._execute(plan, request, episode_id, timer)

        # One repair attempt (Reflexion-style) - only for real failures, only with a model.
        if (not out.ok and out.status == "failed" and self.ctx.config.repair_attempts > 0
                and not self.llm.is_offline):
            self.on_event(f"step failed ({out.message}); asking the model for one repair")
            self.journal.undo_episode(episode_id, self.ctx, REGISTRY)
            self._ran = []
            with timer.stage("plan"):
                repair = self.planner.repair(request, plan, out.message, out.outputs)
            c2, i2, o2, k2 = self._account(repair.response, timer)
            calls, tin, tout, cost = calls + c2, tin + i2, tout + o2, cost + k2
            if (repair.plan is not None and not repair.plan.needs
                    and not self._missing(request, repair.plan)):
                self._left_out(repair.dropped, warnings)
                used = {"model_calls": calls, "tokens_in": tin, "tokens_out": tout,
                        "cost_usd": cost}
                if asked := self._which_one(request, repair.plan, timer, used):
                    return asked
                blocked = self._static_check(repair.plan, request)
                if blocked:
                    return EpisodeResult(request=request, rung="R1", status="blocked",
                                         message=blocked, plan=repair.plan, model_calls=calls,
                                         tokens_in=tin, tokens_out=tout, cost_usd=cost)
                if refused := self._vet(request, repair.plan, timer, used,
                                        bool(repair.dropped)):
                    return refused
                plan = repair.plan
                out = self._execute(plan, request, episode_id, timer)

        result = self._result(request, "R1", out, plan)
        result.model_calls, result.tokens_in = used["model_calls"], used["tokens_in"]
        result.tokens_out, result.cost_usd = used["tokens_out"], round(used["cost_usd"], 6)
        return treat(self, result, episode_id, timer)

    def _app_to_work_in(self, request: str, plan: Plan) -> str | None:
        return app_left_alone(without_save(request), plan.steps, [
            *self.ctx.adapter.app_names(), *KNOWN_APPS]) if plan.needs in (None, "in_app") else None

    def _missing(self, request: str, plan: Plan | None) -> str | None:
        """What the request names and no step covers. Work in an app or on a page is not in the
        steps of a plan, so it is not looked at here."""
        if (plan is None or plan.needs or page_left_alone(request, plan.steps)
                or changes_open_document(request) or self._app_to_work_in(request, plan)):
            return None
        return left_out(request, plan.steps)

    def _left_out(self, dropped: list[Step], warnings: list[str]) -> None:
        """Say which steps will not run. A wrong drop must not become a skill that repeats it
        without saying anything.
        """
        self._doubted = self._doubted or bool(dropped)
        for step in dropped:
            effect = describe_effect(step.tool, step.args, self.ctx)
            effect = " ".join(INNER_RE.sub("an earlier result", effect).split())[:120]
            warnings.append(f"left out a step you did not ask for: {effect}")
            self.on_event(warnings[-1])

    def _which_one(self, request: str, plan: Plan, timer: StageTimer, used: dict | None = None,
                   **more) -> EpisodeResult | None:
        """A question to the user, if the request does not say which file or app the plan would
        change. Nothing has run yet."""
        with timer.stage("check"):
            asked = question(request, self.ctx, plan.steps)
        return EpisodeResult(request=request, status="asked", message=asked, plan=plan,
                             **{"rung": "R1", **more}, **(used or {})) if asked else None

    def _vet(self, request: str, plan: Plan, timer: StageTimer,
             used: dict, trimmed: bool) -> EpisodeResult | None:
        """A small local planner may swap in another action ("lock the screen" for "turn the
        screen off after 7 minutes"). Before a plan changes anything, ask the model whether it
        does what was asked; if not, ask the user. Returns a result only when nothing may run.
        A trimmed plan is checked even if it only reads: the dropped step may have been the
        model's way of faking a request that no tool can do.
        """
        reads = all(s.tool in READ_ONLY | MAKES_COPIES for s in plan.steps)
        if self.llm.provider != "ollama" or (reads and not trimmed) or only_apps(request):
            return None
        with timer.stage("check"):
            same, response = self.planner.check(request, plan)
        for key, value in zip(used, self._account(response, timer), strict=True):
            used[key] += value
        if same:
            return None
        self._doubted = True
        effects = "; ".join(describe_effect(s.tool, s.args, self.ctx) for s in plan.steps)
        asked = time.perf_counter()
        approved = self.executor.confirm(
            Step(id="check", tool="plan.check", args={}),
            Decision(Risk.CONFIRM, "they may not do what you asked", f"run: {effects}"))
        timer.add("confirm_wait", (time.perf_counter() - asked) * 1000)
        if approved and not self.killswitch.triggered:
            return None
        return EpisodeResult(
            request=request, rung="R1", status="declined", plan=plan,
            message="Nothing was changed: the steps I planned may not do what you asked. If I "
                    'have no tool for it, try: reflex forge "your request".', **used)

    def _run_page(self, request: str, url: str, episode_id: int, timer: StageTimer,
                  used: dict | None = None) -> EpisodeResult:
        """Rung R2 on a web page: open it in Reflex's own browser, for this request only."""
        used = used or {"model_calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}

        def failed(message: str) -> EpisodeResult:
            return EpisodeResult(request=request, rung="R2", status="failed", message=message,
                                 **used)

        if self.llm.is_offline:
            return failed("Acting on a web page needs the local model (Ollama).")
        self.on_event(f"R2: opening {url} in Reflex's browser")
        try:
            with timer.stage("perceive"):
                self.ctx.page = WebPage(url, self.ctx.config.web_headless)
        except NotSupported as exc:
            return failed(str(exc))
        try:
            result = self._run_r2(request, episode_id,
                                  Plan(plan_id=f"web_{episode_id}", steps=[]), timer, used)
            # Reflex's own browser closes now, so the user's browser shows where this led.
            if result.success and (url := self.ctx.page.moved_to()):
                try:
                    self.ctx.adapter.open_url(url)
                except (NotSupported, RuntimeError, OSError) as exc:
                    result.warnings.append(f"The page is not shown in your browser: {exc}")
            return result
        finally:
            self.ctx.page.close()
            self.ctx.page = None

    def _run_in_app(self, request: str, app: str, episode_id: int, needs: Plan,
                    timer: StageTimer, used: dict) -> EpisodeResult:
        """Rung R2 in the app the request names. It is opened first if it has no window yet."""
        names = self.ctx.adapter.process_names(app) | {app.lower()}
        opening = Plan(plan_id=needs.plan_id, rung="R2",
                       steps=[Step(id="s1", tool="apps.open", args={"name": app})])

        def failed(message: str) -> EpisodeResult:
            return EpisodeResult(request=request, rung="R2", status="failed", message=message,
                                 plan=opening, **used)

        def look() -> dict | None:
            try:
                return self.ctx.adapter.a11y_tree(request, self.ctx.config.a11y_node_cap, names)
            except NotAvailableYet:
                raise
            except NotSupported:
                return None  # no window yet

        if names & {process.removesuffix(".exe") for process in TERMINAL_PROCESSES}:
            return failed("Reflex does not control terminals.")
        opened = []
        try:
            with timer.stage("perceive"):
                snapshot = look()
            if snapshot is None:
                if blocked := self._static_check(opening, request):
                    return failed(blocked).model_copy(update={"status": "blocked"})
                out = self._execute(opening, request, episode_id, timer)
                opened = out.records
                if not out.ok:
                    return failed(out.message).model_copy(
                        update={"status": out.status, "steps": opened})
                with timer.stage("perceive"):  # until its controls are there, and stay the same
                    seen, until = None, time.monotonic() + 15
                    while time.monotonic() < until and not self.killswitch.triggered:
                        snapshot = look()
                        count = len(snapshot["elements"]) if snapshot else 0
                        if count and count == seen:
                            break
                        seen = count
                        time.sleep(0.05)
        except NotAvailableYet as exc:
            return failed(str(exc)).model_copy(update={"status": "needs_escalation"})
        return self._run_r2(request, episode_id, needs, timer, used, names, snapshot, opened)

    def _run_r2(self, request: str, episode_id: int, needs: Plan, timer: StageTimer,
                used: dict, names: set[str] | None = None, first: dict | None = None,
                opened: list | None = None) -> EpisodeResult:
        """Read the window's controls, ask which to use, act; at most four rounds.

        ``names``: only a window of this app; ``first`` what was read of it already, and
        ``opened`` the step that opened it."""
        records, warnings = [*(opened or [])], []
        done = [r.message for r in records]
        plan = Plan(plan_id=needs.plan_id, steps=[], rung="R2")
        self.ctx.ui_selected = None
        app = None  # the process of the first window: later rounds must stay in it
        page = self.ctx.page  # a web page instead of a desktop window: never look at the screen

        def finish(status: str, message: str) -> EpisodeResult:
            if page and status == "done":  # the browser closes, so say what it showed
                try:
                    message = f"the steps ran; the page is now {page.summary()}"
                except NotSupported:
                    pass
                if looks_like_injection(message):
                    warnings.append("the page contains instruction-like text. It was treated as "
                                    "data only.")
            return EpisodeResult(request=request, rung="R2", status=status, message=message,
                                 success=status == "done", steps=records, plan=plan,
                                 warnings=warnings, **used)

        for _round in range(MAX_UI_ROUNDS):
            if self.killswitch.triggered:
                return finish("stopped", "Stopped by the kill switch.")
            self.on_event("R2: reading the controls of the window")
            try:
                with timer.stage("perceive"):
                    snapshot = first or (page or self.ctx.adapter).a11y_tree(
                        request, self.ctx.config.a11y_node_cap, *([names] if names else []))
                    first = None
            except (NotSupported, OSError) as exc:
                # an app that accessibility cannot see may still be on the screen
                if not (records or page) and (seen := self._run_r3(
                        request, episode_id, needs, timer, used)):
                    return seen
                if isinstance(exc, NotAvailableYet):
                    return finish("needs_escalation", f"{needs.reason or ''} {exc}".strip())
                return finish("failed", str(exc))
            if app is not None and snapshot.get("pid") != app:
                return finish("failed", "Another window came to the front, so I stopped.")
            app = snapshot.get("pid")
            # only the title bar's own buttons: the app draws everything else itself
            if not (records or page) and _draws_itself(request, snapshot) and (seen := self._run_r3(
                    request, episode_id, needs, timer, used, snapshot["handle"])):
                return seen
            if page and not snapshot["elements"]:
                return finish("failed", "I found no controls on this page.")
            self.ctx.ui_snapshot = snapshot
            self.on_event(f"R2: asking the model about '{snapshot['window']}'")
            with timer.stage("plan"):
                choice = self.planner.ground(
                    without_address(request) if page else request, snapshot, done)
            if choice.response or choice.error:  # a bare "save it" needs no model
                for key, value in zip(used, self._account(choice.response, timer), strict=True):
                    used[key] += value
            if choice.error:
                return finish("failed", f"Planner error: {choice.error}")
            look_again = False
            if page:
                planned = len(choice.steps)
                choice.steps = self._stop_before_sending(request, choice.steps, warnings)
                if records and planned and not choice.steps:  # all that was left was cut
                    return finish("done", "done")
                # what was planned after a link belongs to the next page: do not ask about it yet
                links = {e["id"] for e in snapshot["elements"] if e["role"] == "Hyperlink"}
                for n, step in enumerate(choice.steps[:-1]):
                    if step.args["element"] in links:
                        choice.steps, look_again = choice.steps[:n + 1], True
                        break
            if not choice.steps:
                if done and choice.done:
                    return finish("done", "done")
                if not (records or page) and (seen := self._run_r3(
                        request, episode_id, needs, timer, used, snapshot["handle"])):
                    return seen
                return finish("failed", f"I could not find a control for this in "
                                        f"'{snapshot['window']}'.")
            step_plan = Plan(plan_id=needs.plan_id, steps=choice.steps, rung="R2")
            blocked = self._static_check(step_plan, request)
            if blocked:
                return finish("blocked", blocked)
            out = self._execute(step_plan, request, episode_id, timer)
            records.extend(out.records)
            plan.steps.extend(choice.steps)
            done.extend(r.message for r in out.records if r.ok)
            if not out.ok:
                return finish(out.status, out.message)
            if look_again or any(r.output.get("moved") for r in out.records):
                continue  # the page changed under the plan: look again before claiming anything
            # a round that only asks for states already there means the model has nothing left to do
            if choice.done or all(r.output.get("skipped") for r in out.records):
                return finish("done", f"done in '{snapshot['window']}'")
        return finish("failed", f"Not finished after {MAX_UI_ROUNDS} looks at the window.")

    def _stop_before_sending(self, request: str, steps: list[Step],
                             warnings: list[str]) -> list[Step]:
        """Cut a page plan before a button that would send something nobody asked to send."""
        for n, step in enumerate(steps):
            if step.tool == "page.click" and sends_unasked(request, str(step.args["control"])):
                warnings.append("left out a step you did not ask for: "
                                + describe_effect(step.tool, step.args, self.ctx))
                self.on_event(warnings[-1])
                return steps[:n]
        return steps

    def _run_r3(self, request: str, episode_id: int, needs: Plan, timer: StageTimer,
                used: dict, handle=None) -> EpisodeResult | None:
        """Find one named control by looking, show it, and click it after a yes.

        None when R3 does not apply (not one click, or no screen), so the caller's answer stands.
        """
        target = click_target(request)
        if target is None:
            return None
        records: list = []
        plan = Plan(plan_id=needs.plan_id, steps=[], rung="R3")

        def finish(status: str, message: str) -> EpisodeResult:
            return EpisodeResult(request=request, rung="R3", status=status, message=message,
                                 success=status == "done", steps=records, plan=plan, **used)

        name, kind = target
        llm = self.ctx.config.llm
        try:
            try:
                desk = self.ctx.adapter.screen()
            except NotAvailableYet:
                return None
            ask = self.vision_ask or ollama_asker(llm.ollama_host, llm.vision_model)

            def counted(png: bytes, prompt: str) -> dict:
                used["model_calls"] += 1
                return ask(png, prompt)

            self.on_event(f"R3: looking for '{name}' on the screen ({llm.vision_model})")
            with timer.stage("perceive"):
                found = find(desk, request, handle, f'"{name}" {kind}', counted,
                             self.ctx.cancelled)
        except (NotSupported, OSError) as exc:
            return finish("failed", str(exc))
        if self.killswitch.triggered:
            return finish("stopped", "Stopped by the kill switch.")
        if found["point"] is None:
            return finish("failed", f"I looked at '{found['title']}' and could not find "
                                    f"'{name}' there.")
        self.ctx.screen_found = {**found, "ask": counted}
        x, y = found["point"]
        plan.steps = [Step(id="s1", tool="screen.click", args={
            "control": name, "window": found["title"], "x": x, "y": y})]
        blocked = self._static_check(plan, request)
        if blocked:
            return finish("blocked", blocked)
        out = self._execute(plan, request, episode_id, timer)
        self.ctx.screen_found = None
        records.extend(out.records)
        return finish(out.status, out.records[0].message if out.ok else out.message)

    # ================================================================== #
    # Helpers
    # ================================================================== #
    def _execute(self, plan: Plan, request: str, episode_id: int,
                 timer: StageTimer, executor: Executor | None = None) -> ExecOutcome:
        self.on_stage("act")
        out = (executor or self.executor).run(plan, request, episode_id)
        self._ran.extend(out.records)
        timer.add("act", out.act_ms)
        timer.add("verify", out.verify_ms)
        if out.wait_ms:
            timer.add("confirm_wait", out.wait_ms)
        return out

    def _static_check(self, plan: Plan, request: str) -> str | None:
        """Refuse the whole plan if any step is BLOCKED. Returns the reason or None."""
        for step, decision in self.shield.check_plan(plan, request):
            if decision.tier is Risk.BLOCKED:
                return f"Blocked ({step.tool}): {decision.reason}"
        return None

    def _failed_precondition(self, match: SkillMatch, request: str) -> str | None:
        # the same rules as for a new plan: "wake me tomorrow at 7 am" may now mean today
        plan = match.skill.to_plan(match.values)
        if reason := cannot_do(request, plan.steps):
            return reason
        if missing := self._missing(request, plan):
            return f"it leaves out {missing}"
        if match.skill.state != "builtin" and learned_wrong(match.skill, plan):
            match.skill.state = "demoted"  # so this run can teach it again
            self.skills.save(match.skill)
            return "learned by an older version, which could repeat an old result"
        for pre in match.skill.preconditions:
            if pre.get("type") == "path_exists":
                values = {k: (int(v) if match.skill.slots.get(k) == "int" else v)
                          for k, v in match.values.items()}
                path = self.ctx.resolve(render(pre["path"], values))
                if not path.exists():
                    return f"pre-condition failed: {self.ctx.pretty(path)} does not exist"
        return None

    def _account(self, resp, timer: StageTimer) -> tuple[int, int, int, float]:
        """Count the model calls and record its network time separately."""
        if resp is None:
            return 1, 0, 0, 0.0
        if resp.network_ms:
            timer.add("network", resp.network_ms)
        if resp.wait_ms:
            timer.add("rate_limit_wait", resp.wait_ms)  # retry waits, not the model
        # A local model reports where its time went (see LLMResponse).
        for name, ms in (("model_load", resp.load_ms), ("prompt_eval", resp.prompt_eval_ms),
                         ("generate", resp.generate_ms)):
            if ms:
                timer.add(name, ms)
        return resp.calls, resp.tokens_in, resp.tokens_out, resp.cost_usd

    def _result(self, request: str, rung: str, out: ExecOutcome, plan: Plan,
                skill_used: str | None = None, note: str = "") -> EpisodeResult:
        warnings = []
        for rec in out.records:
            text = str(rec.output.get("text", ""))
            if rec.output.get("untrusted") and looks_like_injection(text):
                warnings.append(f"{rec.tool}: the content contains instruction-like text. It was "
                                "treated as data only; no actions were taken from it.")
        if out.ok:
            message = note or "done"
        else:
            message = out.message
        return EpisodeResult(request=request, rung=rung, success=out.ok, status=out.status,
                             message=message, steps=out.records, plan=plan,
                             skill_used=skill_used, warnings=warnings)

    def _undo_last(self, request: str, rule: int | None = None) -> EpisodeResult:
        """'Undo that' - reverse the last task as one unit (journal, newest first); 'undo
        rule 1' - what that rule did last."""
        target = self.journal.last_undoable_episode(rule)
        if target is None:
            return EpisodeResult(request=request, rung="R0", status="failed",
                                 message="Nothing to undo.")
        rows = self.db.query("SELECT request FROM episodes WHERE id=?", (target,))
        log = self.journal.undo_episode(target, self.ctx, REGISTRY)
        what = rows[0]["request"] if rows else f"episode {target}"
        ok = not any("failed" in line for line in log)
        count = sum(line.startswith("reversed ") for line in log)
        message = f"Undid \"{what}\" - {count} change(s) reversed."
        if not ok:
            message = f"Could not undo all of \"{what}\": only {count} change(s) reversed."
        return EpisodeResult(request=request, rung="R0", success=ok, status="undone",
                             message=message,
                             warnings=[line for line in log if "failed" in line or
                                       "cannot" in line])

    def _learn(self, result: EpisodeResult) -> None:
        def job() -> None:
            skill = compile_run(result.request, result.plan, result.steps, self.skills)
            if skill is not None:
                result.skill_compiled = skill.name

        if self.ctx.config.compile_in_background:
            self._pending.append(self._background.submit(job))
        else:
            job()
