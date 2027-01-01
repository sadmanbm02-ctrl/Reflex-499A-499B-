"""The B2 Tool-ReAct baseline (proposal Section 6.2) behaves as specified."""

from __future__ import annotations

from conftest import count

from reflex.baselines.tool_react import ToolReActAgent

MOVE = "Make a folder called {} on the Desktop and move every PDF from Downloads into it"


def test_one_model_call_per_step_plus_finish(agent, home):
    b2 = ToolReActAgent(agent)
    res = b2.handle(MOVE.format("CSE499"))
    assert res.success
    assert [s.tool for s in res.steps] == ["files.make_dir", "files.find", "files.move"]
    assert res.model_calls == len(res.steps) + 1  # one per step, one to say "done"
    assert count(home / "Desktop" / "CSE499", "*.pdf") == 4


def test_b2_never_learns(agent, home):
    b2 = ToolReActAgent(agent)
    first = b2.handle("Set the volume to 30% and turn on dark mode")
    again = b2.handle("Set the volume to 40% and turn on dark mode")
    assert first.model_calls == again.model_calls == 3
    assert again.rung == "R1"


def test_reflex_uses_fewer_calls_than_b2(make_agent):
    reflex = make_agent()
    b2 = ToolReActAgent(make_agent())
    request = "Set the volume to 30% and make a folder called Notes on the Desktop"
    assert reflex.handle(request).model_calls == 1
    assert b2.handle(request).model_calls == 3


def test_b2_keeps_the_safety_shield(make_agent):
    agent = make_agent(confirm=lambda step, decision: False)
    downloads = agent.ctx.home / "Downloads"
    downloads.mkdir(parents=True)
    (agent.ctx.home / "Desktop").mkdir()
    for n in range(5):  # more than three files -> Confirm tier
        (downloads / f"{n}.pdf").write_text("x", encoding="utf-8")
    res = ToolReActAgent(agent).handle("Move all PDF files from Downloads to the Desktop")
    assert res.status == "declined" and not res.success
    assert count(downloads, "*.pdf") == 5
