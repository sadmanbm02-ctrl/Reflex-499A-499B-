"""Rung R2: in-app actions, on the sandbox's simulated text editor."""

from reflex.app import build_reflex
from reflex.config import Config
from reflex.core.schemas import Plan, Step
from reflex.core.validate import PlanError, validate_plan
from reflex.tools.registry import catalogue

BOLD = "Make the first line of the open document bold"


def test_bold_runs_at_r2_and_undo_takes_it_back(tmp_path):
    agent = build_reflex(Config(), sandbox=tmp_path)
    result = agent.handle(BOLD)
    assert (result.rung, result.status, result.model_calls) == ("R2", "done", 2)
    assert agent.ctx.adapter.state()["document_first_line_bold"] is True
    agent.wait_background()
    assert result.skill_compiled is None  # element ids must not be replayed
    agent.handle("undo that")
    assert agent.ctx.adapter.state()["document_first_line_bold"] is False
    agent.close()


def test_a_risky_click_asks_and_no_means_no(tmp_path):
    asked = []
    agent = build_reflex(Config(), sandbox=tmp_path,
                         confirm=lambda step, decision: asked.append(decision) or False)
    agent.ctx.ui_snapshot = agent.ctx.adapter.a11y_tree("x")
    step = Step(id="s1", tool="ui.click", args={"element": "e3", "control": "Delete all"})
    out = agent.executor.run(Plan(plan_id="p", steps=[step], rung="R2"), BOLD, 1)
    assert out.status == "declined" and "Delete all" in asked[0].effect
    assert agent.ctx.adapter.state()["document_lines"]
    agent.close()


def test_the_r1_planner_cannot_use_in_app_tools():
    assert not any(tool.name.startswith("ui.") for tool in catalogue())
    plan = Plan(plan_id="p", steps=[Step(id="s1", tool="ui.click", args={"element": "e1"})])
    try:
        validate_plan(plan, "windows")
    except PlanError:
        return
    raise AssertionError("an R1 plan used a hidden tool")
