"""The Reflex Ladder: routing, escalation, learning, demotion."""

from __future__ import annotations

import json

import pytest
from conftest import count

from reflex.cli.display import Display
from reflex.cli.main import make_confirm
from reflex.core.context import Cancelled
from reflex.core.schemas import Plan, Risk, Step
from reflex.llm.client import LLMError, LLMResponse
from reflex.safety.policy import Decision


def test_builtin_skill_runs_at_r0(agent):
    res = agent.handle("What is using my RAM?")
    assert res.rung == "R0" and res.model_calls == 0 and res.success
    assert res.skill_used == "ram_usage"


def test_builtin_skill_with_int_slot(agent):
    res = agent.handle("set the volume to 25%")
    assert res.rung == "R0" and agent.ctx.adapter.state()["volume"] == 25


def test_in_app_request_without_a_matching_control_fails_at_r2(agent):
    res = agent.handle("Make the selected text in Writer bold and centered")
    assert res.rung == "R2" and res.status == "failed"
    assert "could not find a control" in res.message


def test_unknown_request_fails_cleanly(agent):
    res = agent.handle("frobnicate the gizmo")
    assert not res.success and res.status == "failed"
    assert "offline planner" in res.message


def test_candidate_becomes_active_after_second_success(agent, home, monkeypatch):
    monkeypatch.setattr("reflex.core.router.everyday", lambda *_: None)  # it needs no learning
    agent.handle("Move all PDF files from Downloads to the Desktop")
    skill = agent.skills.get("find_move")
    assert skill is not None and skill.state == "candidate"
    for f in ("x.pdf", "y.pdf"):
        (home / "Downloads" / f).write_text("x", encoding="utf-8")
    res = agent.handle("Move all PDF files from Downloads to the Documents")
    assert res.rung == "R0" and res.success
    assert agent.skills.get("find_move").state == "active"


def test_precondition_failure_escalates_to_r1(agent, home, monkeypatch):
    monkeypatch.setattr("reflex.core.router.everyday", lambda *_: None)  # it needs no learning
    agent.handle("Move all PDF files from Downloads to the Desktop")
    # "Music" does not exist -> the skill's pre-condition fails -> R1 plans instead
    res = agent.handle("Move all PDF files from Music to the Desktop")
    assert res.rung == "R1"
    assert any("pre-condition" in w for w in res.warnings)


def test_demotion_after_two_failed_replays_then_recompiled(agent, home, monkeypatch):
    monkeypatch.setattr("reflex.core.router.everyday", lambda *_: None)  # it needs no learning
    agent.handle("Move all PDF files from Downloads to the Desktop")
    skill = agent.skills.get("find_move")
    # Break the skill on purpose (as if an app update changed something): the
    # move step now refers to an output that does not exist, so the replay fails.
    skill.steps[1]["args"]["dest"] = "$s1.missing_output"
    agent.skills.save(skill)
    rungs, states = [], []
    for _ in range(3):
        (home / "Downloads" / "z.pdf").write_text("x", encoding="utf-8")
        res = agent.handle("Move all PDF files from Downloads to the Documents")
        assert res.success  # R1 takes over, so the user still gets the result
        rungs.append(res.rung)
        states.append(agent.skills.get("find_move").consecutive_failures)
    # 1st replay fails -> R1. 2nd replay fails -> demoted, R1 recompiles a fresh
    # skill in the same request. 3rd request -> the recompiled skill works at R0.
    assert rungs == ["R1", "R1", "R0"]
    assert states[0] == 1
    fixed = agent.skills.get("find_move")
    assert fixed.state == "active" and fixed.steps[1]["args"]["dest"] != "$s1.missing_output"


def test_learned_url_skill_does_not_swallow_app_names(agent, monkeypatch):
    monkeypatch.setattr("reflex.core.router.everyday", lambda *_: None)  # it needs no learning
    agent.handle("Open github.com")
    res = agent.handle("Open calculator")
    assert res.rung == "R1"  # not matched by the learned "Open {url}" skill
    assert "calculator" in agent.ctx.adapter.state()["running_apps"]


def test_parallel_wave_and_dependency(agent, home):
    res = agent.handle("Make a folder called CSE499 on the Desktop and move every PDF from "
                       "Downloads into it")
    by_id = {s.id: s for s in res.plan.steps}
    assert set(by_id["s3"].after) == {"s1", "s2"}
    assert count(home / "Desktop" / "CSE499", "*.pdf") == 4


def test_parallel_steps_never_see_a_half_written_state(make_agent):
    """Regression: two parallel settings steps once raced on the sandbox state file."""
    for _ in range(25):
        res = make_agent().handle("Set the volume to 30% and turn on dark mode")
        assert res.success, res.message


def _scripted(agent, *replies):
    """Make the agent think it has a local model that gives these replies in turn."""
    queue = list(replies)

    def complete(*args, **kwargs):
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return LLMResponse(reply, "ollama", "test", 1, 1, 0.0)

    agent.llm.provider, agent.llm.complete = "ollama", complete
    return queue


def test_closing_an_app_asks_the_user_but_no_model(make_agent):
    asked = []
    agent = make_agent(confirm=lambda step, d: asked.append(step.tool) or True)
    agent.ctx.adapter.open_app("terminal")
    _scripted(agent)  # a local model without a single reply
    res = agent.handle("Shut the terminal, please")
    assert res.success and res.model_calls == 0 and asked == ["apps.close"]
    assert "terminal" not in agent.ctx.adapter.state()["running_apps"]


def test_stop_while_the_model_thinks(make_agent, monkeypatch):
    agent = make_agent()
    _scripted(agent, Cancelled())
    res = agent.handle("make my computer ready for the lecture")
    assert res.status == "stopped" and not res.steps and res.model_calls == 1

    # one step worked, the next failed: the first is taken back before the model looks for
    # another way, and Stop comes then
    was = agent.ctx.adapter.get_volume()
    steps = [{"tool": "settings.set_volume", "args": {"level": 20}},
             {"tool": "apps.open", "args": {"name": "no such app"}}]
    _scripted(agent, json.dumps({"steps": steps}), '{"same":true}', Cancelled())
    res = agent.handle("make my computer quiet for the lecture and open no such app")
    assert res.status == "stopped" and not res.steps and agent.ctx.adapter.get_volume() == was

    # between two looks at a window: what the first look did stays in the list, and undo knows it
    def two_looks(request, episode_id, timer):
        step = Step(id="s1", tool="settings.set_volume", args={"level": 20})
        agent._execute(Plan(plan_id="p", steps=[step], rung="R2"), request, episode_id, timer)
        raise Cancelled

    with monkeypatch.context() as patched:
        patched.setattr(agent, "_climb_ladder", two_looks)
        assert [r.ok for r in agent.handle("click something twice").steps] == [True]
    assert agent.handle("undo").success and agent.ctx.adapter.get_volume() == was


_LOCK = '{"steps":[{"tool":"power.lock","args":{}}]}'
_ASK = "turn the screen off"


@pytest.mark.parametrize("verdict", ['{"same":false}', "no idea", LLMError("timed out")])
def test_a_plan_that_does_something_else_runs_only_if_the_user_says_so(make_agent, verdict):
    asked = []
    agent = make_agent(confirm=lambda step, d: asked.append((step.tool, d.effect)) or False)
    _scripted(agent, _LOCK, verdict)
    res = agent.handle(_ASK)
    assert asked == [("plan.check", "run: power.lock()")]
    assert res.status == "declined" and not res.success and "reflex forge" in res.message
    assert res.model_calls == 2  # a failed check still counts as a call
    assert not agent.ctx.adapter.state().get("locked")


def test_an_approved_doubtful_plan_runs_but_is_not_learned(agent):
    _scripted(agent, _LOCK, '{"same":false}')
    res = agent.handle(_ASK)
    assert res.success and res.model_calls == 2
    assert res.skill_compiled is None


def test_a_confirmed_plan_is_not_asked_about(make_agent):
    asked = []
    agent = make_agent(confirm=lambda step, d: asked.append(step.tool) or False)
    left = _scripted(agent, _LOCK, '{"same":true}')
    res = agent.handle("lock it up for me please now")
    assert res.success and not asked and not left


def test_a_plan_that_only_reads_needs_no_second_question(agent):
    left = _scripted(agent, '{"steps":[{"tool":"info.system","args":{}}]}', '{"same":false}')
    res = agent.handle("how roomy is this machine")
    assert res.success and res.model_calls == 1 and left == ['{"same":false}']


_BATTERY_NOTE = ('{"steps":[{"tool":"power.battery","args":{}},'
                 '{"tool":"notify.send","args":{"title":"a","message":"b"}}]}')


def test_a_dropped_step_does_not_run_and_the_rest_is_still_checked(make_agent):
    asked = []
    agent = make_agent(confirm=lambda step, d: asked.append((step.tool, d.effect)) or False)
    left = _scripted(agent, _BATTERY_NOTE, '{"same":false}')
    res = agent.handle("show the battery level in the top bar")
    assert asked == [("plan.check", "run: power.battery()")] and not left
    assert res.status == "declined"
    assert [w for w in res.warnings if w.startswith("left out a step")]


def test_a_trimmed_plan_runs_without_the_step_and_is_not_learned(agent):
    _scripted(agent, _BATTERY_NOTE, '{"same":true}')
    res = agent.handle("what charge is remaining")
    assert res.success and [s.tool for s in res.steps] == ["power.battery"]
    agent.wait_background()
    assert res.skill_compiled is None


def test_yes_flag_does_not_approve_a_doubtful_plan(monkeypatch):
    monkeypatch.setattr("sys.stdin", None)
    confirm = make_confirm(Display(color=False), auto_yes=True)
    step = Step(id="check", tool="plan.check", args={})
    assert confirm(step, Decision(Risk.CONFIRM, "", "run: power.lock()")) is False
