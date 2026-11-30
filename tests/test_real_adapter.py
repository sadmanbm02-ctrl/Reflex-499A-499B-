"""
Acceptance test A.5-1 on the *real* operating system.

The other tests use the simulated sandbox. These run the same tools through
the real Windows or Linux adapter, which is what CI does on its Windows and
Ubuntu machines. To stay safe on any computer:

* "~" is a temporary folder, so file tools never see the user's files;
* only tools without side effects outside that folder are run (no volume,
  Wi-Fi, apps, clipboard, notifications or screen lock: CI machines have no
  sound card or desktop, and a developer's laptop should not change state).

Settings are covered by the sandbox tests and by the live demo checklist
(docs/DEMO.md, Option B).
"""

from __future__ import annotations

import pytest

import reflex.tools  # noqa: F401
from reflex.app import build_reflex
from reflex.config import Config
from reflex.tools.registry import REGISTRY

# Tools that only touch "~" or only read information.
SAFE_REAL = {
    "files.find": {"root": "~/Downloads", "pattern": "*.pdf"},
    "files.make_dir": {"path": "~/Desktop/New"},
    "files.move": {"sources": ["~/Downloads/a.pdf"], "dest": "~/Desktop"},
    "files.copy": {"sources": ["~/Downloads/b.pdf"], "dest": "~/Desktop"},
    "files.rename": {"path": "~/Downloads/c.txt", "new_name": "d.txt"},
    "files.trash": {"paths": ["~/Desktop/note.txt"]},
    "files.zip": {"sources": ["~/Downloads"], "dest": "~/Desktop/dl.zip"},
    "files.read_text": {"path": "~/Desktop/note.txt"},
    "files.write_text": {"path": "~/Desktop/new.txt", "text": "hi"},
    "files.organize_by_type": {"folder": "~/Downloads"},
    "info.system": {},
    "info.top_processes": {"sort": "memory", "n": 3},
    "info.ip_address": {},
    "apps.list": {},
    "power.battery": {},
}


@pytest.fixture
def real_agent(tmp_path):
    config = Config()
    config.data_dir = tmp_path / "data"
    config.compile_in_background = False
    agent = build_reflex(config, home=tmp_path / "home", confirm=lambda step, decision: True)
    home = agent.ctx.home
    for folder in ("Downloads", "Desktop"):
        (home / folder).mkdir(parents=True, exist_ok=True)
    for name in ("a.pdf", "b.pdf", "c.txt", "l1.pdf", "l2.pdf"):
        (home / "Downloads" / name).write_text("hello", encoding="utf-8")
    (home / "Desktop" / "note.txt").write_text("hello", encoding="utf-8")
    yield agent
    agent.close()


def test_real_adapter_is_used(real_agent):
    assert not real_agent.ctx.sandbox
    assert real_agent.ctx.adapter.name in ("windows", "linux")


@pytest.mark.parametrize("name", sorted(SAFE_REAL))
def test_tool_verifies_on_the_real_os(real_agent, name):
    ctx = real_agent.ctx
    tool = REGISTRY[name]
    args = tool.args.model_validate(SAFE_REAL[name])
    result = tool.run(args, ctx)
    assert result.ok, result.message
    assert tool.verify(args, result, ctx), f"{name}.verify() failed on {ctx.os_name}"
    if tool.undo and result.inverse is not None:
        tool.undo(result.inverse, ctx)


def test_r1_then_r0_and_undo_on_the_real_disk(real_agent):
    """The demo's file task end to end, through the real adapter."""
    home = real_agent.ctx.home
    first = real_agent.handle(
        "Make a folder called CSE499 on the Desktop and move every PDF from Downloads into it")
    assert first.success and first.rung == "R1" and first.model_calls == 1
    assert len(list((home / "Desktop" / "CSE499").glob("*.pdf"))) == 4

    undo = real_agent.handle("undo that")
    assert undo.success
    assert len(list((home / "Downloads").glob("*.pdf"))) == 4
    assert not (home / "Desktop" / "CSE499").exists()

    again = real_agent.handle(
        "Make a folder called Lab5 on the Desktop and move every PDF from Downloads into it")
    assert again.success and again.rung == "R0" and again.model_calls == 0
    assert len(list((home / "Desktop" / "Lab5").glob("*.pdf"))) == 4
