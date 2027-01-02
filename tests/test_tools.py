"""
Acceptance test A.5-1: "Each of the built-in tools passes its verify()".

Every tool in the catalogue is run once in the sandbox with sample arguments,
and its verify() post-condition must pass. A new tool without an entry in
SAMPLE_ARGS makes this test fail, which reminds us to test it.
"""

from __future__ import annotations

import pytest

import reflex.tools  # noqa: F401
from reflex.core.schemas import Risk
from reflex.tools.registry import REGISTRY


def _prepare(home):
    (home / "Downloads").mkdir(parents=True, exist_ok=True)
    (home / "Desktop").mkdir(parents=True, exist_ok=True)
    for name in ("a.pdf", "b.pdf", "c.txt"):
        (home / "Downloads" / name).write_text("hello", encoding="utf-8")
    (home / "Desktop" / "note.txt").write_text("hello", encoding="utf-8")


# tool name -> (args, setup function or None)
SAMPLE_ARGS = {
    "apps.open": {"name": "calculator"},
    "apps.close": {"name": "calculator"},
    "apps.list": {},
    "clipboard.copy": {"text": "hello"},
    "clipboard.paste": {},
    "files.find": {"root": "~/Downloads", "pattern": "*.pdf"},
    "files.make_dir": {"path": "~/Desktop/New"},
    "files.move": {"sources": ["~/Downloads/a.pdf"], "dest": "~/Desktop"},
    "files.copy": {"sources": ["~/Downloads/b.pdf"], "dest": "~/Desktop"},
    "files.rename": {"path": "~/Downloads/c.txt", "new_name": "d.txt"},
    "files.trash": {"paths": ["~/Desktop/note.txt"]},
    "files.zip": {"sources": ["~/Downloads"], "dest": "~/Desktop/dl.zip"},
    "files.unzip": {"archive": "~/Desktop/dl.zip", "dest": "~/Desktop/out"},
    "files.read_text": {"path": "~/Downloads/a.pdf"},
    "files.write_text": {"path": "~/Desktop/new.txt", "text": "hi"},
    "files.open": {"path": "~/Downloads"},
    "files.organize_by_type": {"folder": "~/Downloads"},
    "info.system": {},
    "info.top_processes": {"sort": "memory", "n": 3},
    "info.ip_address": {},
    "power.lock": {},
    "pc.check": {"problem": "sound"},
    "power.battery": {},
    "settings.get_volume": {},
    "settings.read": {"setting": "dark_mode"},
    "settings.set_volume": {"level": 30},
    "settings.mute": {"muted": True},
    "settings.set_brightness": {"level": 40},
    "settings.set_dark_mode": {"enabled": True},
    "settings.set_proxy": {"enabled": False},
    "settings.set_wifi": {"enabled": False},
    "web.open_url": {"url": "https://example.com"},
    "web.search": {"query": "north south university"},
    "notify.send": {"title": "Reflex", "message": "test"},
    "notify.timer": {"when": "5 minutes", "message": "test"},
    "apps.windows": {},
    "apps.window": {"app": "calculator", "action": "minimize"},
    "power.sleep": {},
    "power.restart": {},
    "power.shut_down": {},
    "screen.capture": {},
    "settings.set_bluetooth": {"enabled": True},
    "settings.set_power_mode": {"mode": "saver"},
}

# Tools that need another tool to have run first.
NEEDS = {"apps.close": "apps.open", "apps.window": "apps.open", "files.unzip": "files.zip"}

# blocked tool, would kill a real process, or needs the network / a model
# (the web.* and data.* file tools are covered by test_web_data.py, to_table by test_papers.py,
# the PDF and photo tools by test_workshop.py)
SKIP = {"files.delete", "info.end_process", "web.read", "web.download", "ai.ask", "files.to_table",
        "data.fetch", "data.info", "data.split", "data.train", "data.predict",
        "photos.change", "files.shrink", "pdf.join", "pdf.pages", "pdf.count"}


def test_catalogue_has_at_least_25_tools():
    assert len(REGISTRY) >= 25


def test_every_tool_has_sample_args():
    hidden = {n for n, t in REGISTRY.items() if t.hidden}  # tests/test_ui.py
    missing = set(REGISTRY) - set(SAMPLE_ARGS) - SKIP - hidden
    assert not missing, f"add sample args for: {sorted(missing)}"


@pytest.mark.parametrize("name", sorted(set(SAMPLE_ARGS)))
def test_tool_runs_and_verifies(agent, name):
    ctx = agent.ctx
    _prepare(ctx.home)
    if name in NEEDS:
        pre = REGISTRY[NEEDS[name]]
        pre.run(pre.args.model_validate(SAMPLE_ARGS[NEEDS[name]]), ctx)
    tool = REGISTRY[name]
    args = tool.args.model_validate(SAMPLE_ARGS[name])
    result = tool.run(args, ctx)
    assert result.ok, result.message
    assert tool.verify(args, result, ctx), f"{name}.verify() failed"


@pytest.mark.parametrize("name", sorted(n for n in SAMPLE_ARGS if REGISTRY[n].undo))
def test_undo_restores_state(agent, name):
    """Running a tool and then its undo() leaves the sandbox as it was."""
    ctx = agent.ctx
    _prepare(ctx.home)
    if name in NEEDS:
        pre = REGISTRY[NEEDS[name]]
        pre.run(pre.args.model_validate(SAMPLE_ARGS[NEEDS[name]]), ctx)
    before_files = sorted(p.relative_to(ctx.home) for p in ctx.home.rglob("*"))
    before_state = ctx.adapter.state()
    tool = REGISTRY[name]
    result = tool.run(tool.args.model_validate(SAMPLE_ARGS[name]), ctx)
    if result.inverse is None:
        pytest.skip("nothing to undo for this input")
    tool.undo(result.inverse, ctx)
    after_files = sorted(p.relative_to(ctx.home) for p in ctx.home.rglob("*"))
    after_state = ctx.adapter.state()
    for key in ("volume", "muted", "brightness", "dark_mode", "wifi", "clipboard"):
        assert after_state[key] == before_state[key], key
    assert after_files == before_files


def test_delete_is_blocked_tier_and_does_nothing(agent):
    ctx = agent.ctx
    _prepare(ctx.home)
    tool = REGISTRY["files.delete"]
    assert tool.risk is Risk.BLOCKED
    result = tool.run(tool.args.model_validate({"paths": ["~/Downloads/a.pdf"]}), ctx)
    assert not result.ok
    assert (ctx.home / "Downloads" / "a.pdf").exists()


def test_invalid_argument_rejected_by_schema():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        REGISTRY["settings.set_volume"].args.model_validate({"level": 150})
