"""Each ablation takes away its own part of Reflex, and only that."""

from types import SimpleNamespace

import pytest

from bench.ablations import switch_off
from bench.analyze import summarize
from bench.run import run_task
from reflex.app import build_reflex
from reflex.config import Config
from reflex.core.router import StageTimer
from reflex.core.schemas import EpisodeResult, Plan, Step, StepRecord
from reflex.perception import screen

TASK = {"id": "x", "category": "c", "request": "create a folder called a1 on the Desktop",
        "repeat_request": "create a folder called b2 on the Desktop",
        "check": [{"type": "status", "equals": "done"}]}


@pytest.fixture
def agent(tmp_path):
    config = Config()
    config.data_dir = tmp_path
    made = build_reflex(config, sandbox=tmp_path)
    yield made
    made.close()


def test_skills_and_batching(monkeypatch):
    rungs = {c: [(r["rung"], r["model_calls"], r["success"]) for r in run_task(TASK, c, 1, Config(),
                                                                               True)]
             for c in ("reflex", "no-skills", "no-batch")}
    first, repeat = rungs["reflex"]
    assert first[0] == "R1" and repeat == ("R0", 0, True)
    assert rungs["no-skills"] == [first, first]
    # one call for the step and one to say that it is done; a run without a plan teaches nothing
    assert rungs["no-batch"] == [("R1", 2, True), ("R1", 2, True)]


def test_without_the_check_no_plan_is_questioned(agent):
    agent.llm.provider = "ollama"
    agent.planner.check = lambda *_: pytest.fail("the model was asked")
    plan = Plan(plan_id="p", steps=[Step(id="s1", tool="audio.mute", args={})])
    assert switch_off("no-check", agent)._vet("mute", plan, None, {}, False) is None


def test_one_by_one_still_reaches_the_app(agent, monkeypatch):
    switch_off("no-batch", agent)
    monkeypatch.setattr(agent, "_run_in_app", lambda request, app, *_: app)
    monkeypatch.setattr(agent, "_run_r2", lambda *_: "the window in front")
    opened = StepRecord(step_id="a1", tool="apps.open", args={"name": "notepad"},
                        rung="R1", ok=True)
    for request, status, steps, expected in (
            ("open notepad and type hello", "done", [opened], "notepad"),
            ("type hello", "needs_escalation", [], "the window in front")):
        monkeypatch.setattr("bench.ablations.ToolReActAgent.handle", lambda *_, s=status, r=steps:
                            EpisodeResult(request="", rung="R1", status=s, steps=r))
        assert agent._run_r1(request, 1, StageTimer(), []) == expected


def test_without_r2_a_click_is_looked_for_on_the_screen(agent, monkeypatch):
    switch_off("no-r2", agent)
    used = {"model_calls": 1, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0}
    needs = Plan(plan_id="p", steps=[], needs="in_app")
    typed = agent._run_r2("type hello into the text editor", 1, needs, None, used)
    assert (typed.rung, typed.status, typed.model_calls) == ("R3", "needs_escalation", 1)
    seen = []
    monkeypatch.setattr(agent, "_run_r3", lambda request, *_: seen.append(request))
    agent._run_r2("click Export", 1, needs, None, used)
    assert seen == ["click Export"] and screen.click_target("click Export")


def test_without_r2_the_click_on_a_page_goes_to_the_screen(agent, monkeypatch):
    switch_off("no-r2", agent)
    desk = SimpleNamespace(foreground=iter(range(9)).__next__)
    monkeypatch.setattr(agent.ctx.adapter, "screen", lambda: desk)
    monkeypatch.setattr("bench.ablations.time.sleep", lambda _: None)
    seen = []
    monkeypatch.setattr(agent, "_run_r3", lambda request, *_: seen.append(request))
    page = ("http://127.0.0.1:1/x.html", 1, StageTimer())
    opened = agent._run_page("Open 127.0.0.1:1/x.html and click Week 5", *page)
    assert seen == ["click Week 5"] and [s.tool for s in opened.steps] == ["web.open_url"]
    assert agent._run_page("Search for x on 127.0.0.1:1/x.html", *page).steps == []


def test_the_analysis_compares_each_part_with_reflex():
    rows = [{"task": "a", "condition": c, "agent": c[:-5], "rep": 1, "success": True, "rung": "R1",
             "status": "done", "total_ms": ms, "model_calls": 1, "cost_usd": 0.0}
            for c, ms in (("reflex_cold", 100), ("no-check_cold", 50))]
    assert summarize(rows)["paired"]["reflex_cold vs no-check_cold"]["median_ms"] == (100, 50)
