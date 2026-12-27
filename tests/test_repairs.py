"""One test for each fault that the first comparison (branch 499B, December 2026) showed."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import reflex.tools  # noqa: F401
from reflex.core.planner import Planner, answer_it, is_question, rename_the_copy
from reflex.core.schemas import Plan, Step
from reflex.core.unclear import question
from reflex.perception.page import without_address
from reflex.safety.policy import Risk
from reflex.tools.registry import REGISTRY


def _put(agent, *names):
    for name in names:
        (agent.ctx.home / name).parent.mkdir(parents=True, exist_ok=True)
        (agent.ctx.home / name).write_text("x", encoding="utf-8")


def _find(ctx, **args):
    tool = REGISTRY["files.find"]
    return tool.run(tool.args.model_validate(args), ctx)


def _plan(monkeypatch, agent, *steps):
    plan = Plan(plan_id="p", goal="g", steps=list(steps))
    monkeypatch.setattr(agent.planner, "plan", lambda request, state: SimpleNamespace(
        plan=plan.model_copy(deep=True), response=None, dropped=[], refused=False, error=""))


def test_find_looks_in_sub_folders_for_a_full_name_only(agent):
    _put(agent, "Documents/lab/ohm.txt", "Documents/.git/ohm.txt")
    found = _find(agent.ctx, root="~/Documents", pattern="ohm.txt")
    assert found.output["count"] == 1 and "lab/ohm.txt" in found.message.replace("\\", "/")
    assert _find(agent.ctx, root="~/Documents", pattern="*.txt").output["count"] == 0


def test_doing_nothing_is_not_success(agent, monkeypatch):
    _put(agent, "Documents/a.txt")
    _plan(monkeypatch, agent,
          Step(id="s1", tool="files.find", args={"root": "~/Documents", "pattern": "*.csv"}),
          Step(id="s2", tool="files.move", after=["s1"],
               args={"sources": "$s1.paths", "dest": "~/Desktop"}))
    result = agent.handle("Move the csv files in Documents to the Desktop")
    assert not result.success and "nothing matched" in result.message


@pytest.mark.parametrize("app, request_, blocked", [
    ("chrome", "Close the browser", False),
    ("calculator", "Close the browser", True),
    ("chrome", "Close the calculator", True)])
def test_the_browser_may_be_called_browser(agent, app, request_, blocked):
    decision = agent.shield.check_step("apps.close", {"name": app}, request_)
    assert (decision.tier is Risk.BLOCKED) == blocked


def test_a_guessed_name_is_asked_about(agent):
    _put(agent, "Documents/report-may.docx", "Documents/report-june.docx")
    trash = Step(id="s1", tool="files.trash", args={"paths": ["~/Documents/report"]})
    assert "report-may" in question("Delete the report", agent.ctx, Plan(
        plan_id="p", goal="g", steps=[trash]).steps)


def test_two_files_with_the_same_name_are_asked_about(agent):
    _put(agent, "Documents/a/plan.txt", "Documents/b/plan.txt")
    steps = [Step(id="s1", tool="files.find", args={"root": "~/Documents", "pattern": "plan.txt"}),
             Step(id="s2", tool="files.trash", args={"paths": "$s1.paths"}, after=["s1"])]
    asked = question("Delete plan.txt in Documents", agent.ctx, steps)
    assert asked and "plan.txt" in asked


def test_text_in_the_middle_of_a_request_is_one_slot(agent, monkeypatch):
    _plan(monkeypatch, agent,
          Step(id="s1", tool="clipboard.copy", args={"text": "See you at 5"}))
    assert agent.handle("Copy the text See you at 5 to the clipboard").success
    again = agent.handle("Copy the text bring the blue folder to the clipboard")
    assert again.rung == "R0" and again.success
    assert agent.ctx.adapter.clipboard_get() == "bring the blue folder"


READ = Step(id="s1", tool="files.read_text", args={"path": "~/a.txt"})
OPEN = Step(id="s1", tool="web.open_url", args={"url": "https://example.org"})


@pytest.mark.parametrize("request_, step, tools", [
    ("When is the exam in a.txt?", READ, ["files.read_text", "ai.ask"]),
    ("What does https://example.org say about prices?", OPEN, ["web.read", "ai.ask"]),
    ("Read a.txt", READ, ["files.read_text"]),
    ("Could you open https://example.org?", OPEN, ["web.open_url"])])
def test_a_question_gets_an_answer(request_, step, tools):
    assert [s.tool for s in answer_it(request_, [step.model_copy(deep=True)])] == tools
    assert is_question(request_) == (len(tools) == 2)


def test_the_copy_is_renamed_not_the_original():
    steps = rename_the_copy([
        Step(id="s1", tool="files.copy", args={"sources": ["~/a.txt"], "dest": "~/Desktop"}),
        Step(id="s2", tool="files.rename", args={"path": "~/a.txt", "new_name": "b.txt"})])
    assert (steps[1].args["path"], steps[1].after) == ("$s1.paths.0", ["s1"])


def test_the_address_is_not_part_of_what_to_do_on_the_page():
    assert without_address("On https://example.org/x click Next") == "On this page click Next"


def test_open_the_settings_is_planned_once_more():
    plans = [{"steps": [{"id": "s1", "tool": "settings.read", "args": {"setting": "other"},
                         "after": []}]},
             {"steps": [{"id": "s1", "tool": "apps.open", "args": {"name": "settings"},
                         "after": []}]}]
    calls = []

    def complete(system, user, schema=None, **_):
        calls.append(user)
        return SimpleNamespace(text=json.dumps(plans[len(calls) - 1]), model="m", ms=1.0,
                               input_tokens=0, output_tokens=0, prompt_ms=0.0)

    planner = Planner(SimpleNamespace(provider="fake", complete=complete), "linux")
    outcome = planner.plan("Open the settings", {})
    assert [s.tool for s in outcome.plan.steps] == ["apps.open"] and len(calls) == 2
