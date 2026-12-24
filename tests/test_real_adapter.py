"""
Acceptance test A.5-1 on the *real* operating system.

The other tests use the simulated sandbox. These run the same tools through
the real Windows or Linux adapter, which is what CI does on its Windows and
Ubuntu machines. To stay safe on any computer:

* "~" is a temporary folder, so file tools never see the user's files;
* by default only tools without side effects outside that folder are run (CI
  machines have no sound card or desktop, and a developer's laptop should not
  change state).

The rest need a real desktop and run only when asked (docs/SETUP.md):

    REFLEX_REAL_DESKTOP=1   settings, clipboard, notification, web, apps
    REFLEX_REAL_LOCK=1      also lock the screen (you must unlock it again)

Every setting they change is put back. A control the computer does not have
(for example brightness in a virtual machine) is reported as skipped.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

import reflex.tools  # noqa: F401
from reflex.adapters import NotSupported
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

# Arguments are worked out from the current state, so that each setter really changes
# something (Wi-Fi is set to what it already is: a test must not cut the network).
DESKTOP_REAL = {
    "settings.get_volume": lambda a: {},
    "settings.read": lambda a: {"setting": "dark_mode"},
    "settings.set_volume": lambda a: {"level": 30 if a.get_volume() != 30 else 40},
    "settings.mute": lambda a: {"muted": not a.get_muted()},
    "settings.set_brightness": lambda a: {"level": 60 if a.get_brightness() != 60 else 70},
    "settings.set_dark_mode": lambda a: {"enabled": not a.get_dark_mode()},
    "settings.set_wifi": lambda a: {"enabled": a.get_wifi()},
    "clipboard.copy": lambda a: {"text": "reflex tool check"},
    "clipboard.paste": lambda a: {},
    "notify.send": lambda a: {"title": "Reflex", "message": "tool check"},
    "web.open_url": lambda a: {"url": "https://example.com"},
    "web.search": lambda a: {"query": "reflex tool check"},
    "files.open": lambda a: {"path": "~/Desktop"},
}

desktop_only = pytest.mark.skipif(not os.environ.get("REFLEX_REAL_DESKTOP"),
                                  reason="needs a desktop: set REFLEX_REAL_DESKTOP=1")


def _check(ctx, name, raw_args):
    """Run one tool, require its verify(), and always put back what it changed."""
    tool = REGISTRY[name]
    args = tool.args.model_validate(raw_args)
    result = tool.run(args, ctx)
    try:
        assert result.ok, result.message
        assert tool.verify(args, result, ctx), f"{name}.verify() failed on {ctx.os_name}"
    finally:
        if tool.undo and result.inverse is not None:
            tool.undo(result.inverse, ctx)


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
    _check(real_agent.ctx, name, SAFE_REAL[name])


def test_unzip_verifies_on_the_real_os(real_agent):
    with zipfile.ZipFile(real_agent.ctx.home / "Desktop" / "in.zip", "w") as zf:
        zf.writestr("inside.txt", "hello")
    _check(real_agent.ctx, "files.unzip", {"archive": "~/Desktop/in.zip", "dest": "~/Desktop/out"})


def test_end_process_verifies_on_the_real_os(real_agent):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        _check(real_agent.ctx, "info.end_process", {"name": str(child.pid)})
    finally:
        child.kill()
        child.wait()


def test_permanent_delete_refuses_on_the_real_os(real_agent):
    """files.delete is Blocked tier: even called directly it must delete nothing."""
    tool = REGISTRY["files.delete"]
    result = tool.run(tool.args.model_validate({"paths": ["~/Desktop/note.txt"]}), real_agent.ctx)
    assert not result.ok
    assert (real_agent.ctx.home / "Desktop" / "note.txt").exists()


@desktop_only
@pytest.mark.parametrize("name", sorted(DESKTOP_REAL))
def test_desktop_tool_verifies_on_the_real_os(real_agent, name):
    ctx = real_agent.ctx
    try:
        _check(ctx, name, DESKTOP_REAL[name](ctx.adapter))
    except NotSupported as exc:
        pytest.skip(f"not on this computer: {exc}")


@desktop_only
def test_open_and_close_an_app_on_the_real_desktop(real_agent):
    ctx = real_agent.ctx
    if ctx.adapter.is_app_running("calculator"):
        pytest.skip("Calculator is already open; not closing your window")
    try:
        tool = REGISTRY["apps.open"]
        args = tool.args.model_validate({"name": "calculator"})
        try:
            opened = tool.run(args, ctx)
        except NotSupported as exc:  # e.g. a WSL without a calculator
            pytest.skip(f"not on this computer: {exc}")
        assert opened.ok and tool.verify(args, opened, ctx), opened.message
        for _ in range(20):  # verify() is lenient on Linux, so look for the process too
            if ctx.adapter.is_app_running("calculator"):
                break
            time.sleep(0.3)
        assert ctx.adapter.is_app_running("calculator"), "Calculator did not start"
        time.sleep(1)
        _check(ctx, "apps.close", {"name": "calculator"})
    finally:
        ctx.adapter.close_app("calculator")


@desktop_only
@pytest.mark.skipif(not os.environ.get("REFLEX_REAL_LOCK"), reason="set REFLEX_REAL_LOCK=1")
def test_lock_verifies_on_the_real_os(real_agent):
    _check(real_agent.ctx, "power.lock", {})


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


@desktop_only
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="AT-SPI is Linux only")
def test_linux_bold_and_undo_in_a_real_window(tmp_path):
    """Rung R2 through AT-SPI on a small GTK editor (needs a display and an accessibility bus)."""
    state = tmp_path / "state.json"
    app = subprocess.Popen([sys.executable, str(Path(__file__).with_name("linux_textapp.py")),
                            str(state)])
    config = Config()
    config.data_dir = tmp_path / "data"
    agent = build_reflex(config)
    try:
        for _ in range(50):
            if state.exists():
                break
            time.sleep(0.2)
        time.sleep(1)  # the window registers with the accessibility bus
        result = agent.handle("Make the first line bold in reflextest")
        assert (result.rung, result.status) == ("R2", "done"), result.message
        time.sleep(0.3)
        assert json.loads(state.read_text())["bold_lines"] == [1]
        agent.handle("undo that")
        time.sleep(0.3)
        assert json.loads(state.read_text())["bold_lines"] == []
    finally:
        agent.close()
        app.kill()


@desktop_only
def test_r3_clicks_a_drawn_button(tmp_path):
    """R3 on a window that accessibility cannot see into. Needs lfm3-vl:2b in Ollama and a desktop
    nobody else is using: it moves the real mouse."""
    pytest.importorskip("mss")
    pytest.importorskip("pynput")
    log = tmp_path / "clicks.txt"
    canvas = str(Path(__file__).with_name("canvas_app.py"))
    # keeps lifting itself: a bare X server has no window manager to honour "topmost"
    cover = ("import tkinter as tk; r = tk.Tk(); r.geometry('640x360+120+120'); "
             "r.attributes('-topmost', True); up = lambda: (r.lift(), r.after(20, up)); up(); "
             "r.mainloop()")
    apps = [subprocess.Popen([sys.executable, canvas, str(log)])]
    meanwhile, answer = [lambda: None], [True]

    def confirm(step, decision):
        meanwhile[0]()
        return answer[0]

    def clicked():
        time.sleep(0.5)
        return log.read_text(encoding="utf-8").split("\n")[:-1] if log.exists() else []

    config = Config()
    config.llm.provider = "offline"  # the planner is not under test; the vision model is
    config.llm.ollama_host = os.environ.get("REFLEX_OLLAMA_HOST", config.llm.ollama_host)
    config.compile_in_background = False
    agent = build_reflex(config, sandbox=None, home=tmp_path, confirm=confirm)
    try:
        time.sleep(2)
        result = agent.handle("click Export in the drawing board")
        assert (result.rung, result.status) == ("R3", "done"), result.message
        assert clicked() == ["Export"]

        answer[0] = False
        assert agent.handle("click Delete in the drawing board").status == "declined"
        answer[0] = True

        meanwhile[0] = lambda: (apps.append(subprocess.Popen([sys.executable, "-c", cover])),
                                time.sleep(2))
        result = agent.handle("click Export in the drawing board")
        assert "did not click" in result.message, result.message
        apps.pop().terminate()
        meanwhile[0] = lambda: None
        time.sleep(1)

        result = agent.handle("click Import in the drawing board")
        assert "could not find" in result.message, result.message
        assert clicked() == ["Export"]
    finally:
        agent.close()
        for app in apps:
            app.terminate()
