"""Windows, Bluetooth, power, timers and screenshots, in the sandbox and with mocks."""

from __future__ import annotations

import json
import sys
import time

import pytest

from reflex import later
from reflex.cli.main import make_confirm
from reflex.core.planner import _wrong_time, cannot_do, drop_after_power
from reflex.core.schemas import Plan, Step
from reflex.core.validate import PlanError, validate_plan
from reflex.llm.client import LLMResponse
from reflex.tools.notify import clock_times
from reflex.tools.registry import REGISTRY

ON_WINDOWS = sys.platform == "win32"


def step(tool, args=None, sid="s1", after=()):
    return Step(id=sid, tool=tool, args=args or {}, after=list(after))


def run(agent, *steps, request="test"):
    plan = validate_plan(Plan(plan_id="p", steps=list(steps), rung="R1"), agent.ctx.os_name)
    return agent.executor.run(plan, request, agent.episodes.start(request, "test"))


def test_power_waits_for_every_other_step(home, agent):
    # as a model writes it: nothing waits for anything, and the shutdown comes first
    plan = Plan(plan_id="p", rung="R1", steps=[
        step("power.shut_down"), step("files.zip", {"sources": ["~/Documents"],
                                                    "dest": "~/Desktop/d.zip"}, "s2")])
    validate_plan(plan, "windows")
    assert plan.steps[0].after == ["s2"]


def test_a_failed_step_cancels_the_shutdown(home, agent):
    out = run(agent, step("power.shut_down"),
              step("files.read_text", {"path": "~/Documents/missing.txt"}, "s2"))
    assert not out.ok
    assert agent.ctx.adapter.state()["waiting"] == []


def test_steps_after_a_shutdown_are_cut():
    # what Qwen3 8B wrote for "Restart my PC"
    kept, dropped = drop_after_power([
        step("files.make_dir", {"path": "~/x"}), step("power.restart", sid="s2", after=["s1"]),
        step("apps.close", {"name": "chrome"}, "s3", ["s2"]),
        step("apps.close", {"name": "all"}, "s4", ["s3"])])
    assert [s.id for s in kept] == ["s1", "s2"]
    assert [s.id for s in dropped] == ["s3", "s4"]
    steps = [step("files.make_dir", {"path": "~/x"}),
             step("apps.close", {"name": "a"}, "s2", ["s1"])]
    assert drop_after_power(steps) == (steps, [])


@pytest.mark.parametrize("request_,tool", [
    ("Restart Chrome", "power.restart"), ("Restart Chrome on my laptop", "power.restart"),
    ("Copy a.txt to the Desktop and restart Chrome", "power.restart"),
    ("Shut down Spotify", "power.shut_down"), ("Turn off the screen", "power.sleep"),
    ("Turn off the computer screen", "power.sleep"), ("Restart the Windows firewall",
                                                      "power.restart"),
    ("Never let the PC go to sleep", "power.sleep"), ("Don\u2019t shut down", "power.shut_down"),
    ("Cancel the restart", "power.restart"), ("Close everything", "power.shut_down"),
    ("Make the computer sleep after 30 minutes", "power.sleep"),
    ("Shut down the PC in half an hour", "power.shut_down"),
    ("Shut down the PC at 2", "power.shut_down"),
    ("Restart the computer every night", "power.restart"),
    ("Shut down the PC in 30 minutes and remind me first", "power.shut_down"),
    ("Restart my PC", "power.shut_down"), ("Shut down the PC", "power.restart"),
    ("Put the PC to sleep", "power.shut_down"),
    ("Turn off Wi-Fi at 10 pm", "settings.set_wifi"),
    ("Mute for 10 minutes", "settings.set_mute"), ("Close Slack later", "apps.close")])
def test_refuses_what_was_not_asked_for_now(request_, tool):
    assert cannot_do(request_, [step(tool)])


@pytest.mark.parametrize("request_,tool", [
    ("Shut down", "power.shut_down"), ("Reboot now please", "power.restart"),
    ("Shut the laptop down", "power.shut_down"), ("Restart Windows", "power.restart"),
    ("Turn off my gaming PC", "power.shut_down"), ("Put the laptop to sleep", "power.sleep"),
    ("Zip the Documents folder and then shut down the PC", "power.shut_down"),
    ("Copy a.txt to the Desktop and restart the computer afterwards", "power.restart"),
    ("Set the volume at 50", "settings.set_volume"), ("Close every window", "apps.close"),
    ("Turn off Wi-Fi and remind me in 10 minutes", "settings.set_wifi"),
    ("Write 'meeting at 17:30' into a.txt", "files.write_text"),
    ("Find files from tomorrow.txt", "files.find")])
def test_allows_what_was_asked_for_now(request_, tool):
    assert cannot_do(request_, [step(tool)]) is None


def test_a_timer_is_not_a_scheduler():
    move = [step("files.move"), step("notify.timer", {"when": "20"}, "s2")]
    assert cannot_do("Move new downloads into Documents every Friday", move)
    assert cannot_do("Move the photos and remind me in 20 minutes", move) is None
    assert cannot_do("In 20 minutes I have to go", move[1:]) is None


@pytest.mark.parametrize("text,times", [
    ("7 am", {(7, 0)}), ("8:15 pm", {(20, 15)}), ("17:30", {(17, 30)}), ("12 am", {(0, 0)}),
    ("12:30 p.m.", {(12, 30)}), ("20 minutes", set()), ("1.5 hours", set()), ("25:00", set()),
    ("noon", {(12, 0)}), ("this afternoon", set())])
def test_clock_times(text, times):
    assert clock_times(text) == times


@pytest.mark.parametrize("request_,when,wrong", [
    # the first three are what Qwen3 8B wrote
    ("Set an alarm for 7 am", "420 minutes", True), ("Set an alarm for 8:15 pm", "18:15", True),
    ("Set an alarm for 8:15 pm", "8:15 pm", False), ("Alarm at noon", "300 minutes", True),
    ("Alarm at noon", "noon", False), ("Alarm at midnight", "noon", True),
    ("Remind me in 20 minutes", "14:20", True), ("Remind me in 20 minutes", "20 minutes", False),
    ("Dinner reminder at 6:30", "6:30 pm", False), ("Remind me at 17:30", "5:30 am", True),
    ("Remind me in 20 minutes about the 17:30 bus", "20 minutes", False)])
def test_a_timer_keeps_the_time_you_gave(request_, when, wrong):
    assert _wrong_time(request_, [step("notify.timer", {"when": when})]) is wrong


def test_a_timer_reaches_24_hours_only():
    def wrong(request_, when):
        return _wrong_time(request_, [step("notify.timer", {"when": when})])

    assert wrong("Remind me on Friday at 9 am", "9 am") and wrong("Wake me daily at 7 am", "7 am")
    assert wrong("Remind me tomorrow at 23:59", "23:59")  # would go off today
    past = time.strftime("%H:%M", time.localtime(time.time() - 60))
    if past != "23:59":  # just after midnight nothing is past yet
        assert not wrong(f"Wake me tomorrow at {past}", past)


def test_a_wait_is_converted_by_reflex(agent):
    for when, seconds in (("1.5 hours", 5400), ("90 seconds", 90), ("1 minute", 60)):
        assert run(agent, step("notify.timer", {"when": when})).ok
        assert abs(agent.ctx.adapter.state()["waiting"][-1]["due"] - time.time() - seconds) < 5


@pytest.mark.parametrize("request_,steps,needs,error", [
    # two power steps used to die on "only one"; the refusal comes first and leaves no steps
    ("Never let the PC sleep", [("power.sleep", {}), ("power.shut_down", {})], "unsupported", None),
    ("Restart my PC", [("power.restart", {})], None, None),
    ("Set an alarm for 7 am", [("notify.timer", {"when": "420 minutes"})], None,
     "the time you gave")])
def test_the_planner_refuses_before_validating(agent, monkeypatch, request_, steps, needs, error):
    reply = json.dumps({"steps": [{"id": f"s{n}", "tool": tool, "args": args, "after": []}
                                  for n, (tool, args) in enumerate(steps, 1)]})
    monkeypatch.setattr(agent.planner.client, "complete",
                        lambda *a, **k: LLMResponse(reply, "x", "x"))
    out = agent.planner.plan(request_, {})
    if error:
        assert out.plan is None and error in out.error
    else:
        assert out.plan.needs == needs and bool(out.plan.steps) == (needs is None)


def test_only_one_power_step():
    with pytest.raises(PlanError, match="only one"):
        validate_plan(Plan(plan_id="p", rung="R1", steps=[
            step("power.sleep"), step("power.restart", sid="s2")]), "windows")


def test_a_hidden_page_tool_in_a_plan_is_a_plan_error():
    with pytest.raises(PlanError, match="unknown tool"):
        validate_plan(Plan(plan_id="p", rung="R1", steps=[step("page.click")]), "windows")


@pytest.mark.parametrize("tool", ["power.sleep", "power.restart", "power.shut_down"])
def test_yes_flag_never_approves_power(agent, tool, monkeypatch):
    class UI:
        def print(self, *a): ...
        def c(self, text, *a): return text

    monkeypatch.setattr("sys.stdin", None)
    decision = agent.shield.check_step(tool, {}, "x")
    assert decision.tier.value == "confirm"
    assert make_confirm(UI(), auto_yes=True)(step(tool), decision) is False


@pytest.mark.parametrize("tool,action", [("power.shut_down", "shut_down"),
                                         ("power.restart", "restart")])
def test_shutdown_can_be_undone(agent, tool, action):
    assert run(agent, step(tool)).ok
    waiting = agent.ctx.adapter.state()["waiting"]
    assert [w["action"] for w in waiting] == [action]
    assert waiting[0]["due"] > time.time() + 20
    assert agent.handle("undo that").success
    assert agent.ctx.adapter.state()["waiting"] == []


def test_sleep_bluetooth_and_power_mode(agent):
    adapter = agent.ctx.adapter
    assert run(agent, step("power.sleep")).ok and adapter.state()["asleep"]
    assert run(agent, step("settings.set_bluetooth", {"enabled": True}),
               step("settings.set_power_mode", {"mode": "saver"}, "s2")).ok
    assert (adapter.get_bluetooth(), adapter.get_power_mode()) == (True, "saver")
    agent.handle("undo that")
    assert (adapter.get_bluetooth(), adapter.get_power_mode()) == (False, "balanced")


@pytest.mark.parametrize("args", [{}, {"when": "25:00"}, {"when": "20"}, {"when": "30 am"},
                                  {"when": "0 minutes"}, {"when": "25 hours"}])
def test_timer_refuses(args):
    with pytest.raises(PlanError):
        validate_plan(Plan(plan_id="p", rung="R1", steps=[step("notify.timer", args)]), "windows")


def test_timer_times(agent):
    assert run(agent, step("notify.timer", {"when": "20 minutes", "message": "tea"})).ok
    past = time.strftime("%H:%M", time.localtime(time.time() - 120))
    assert run(agent, step("notify.timer", {"when": past})).ok  # already gone today: tomorrow
    first, second = agent.ctx.adapter.state()["waiting"]
    assert first["text"] == "tea" and 1190 < first["due"] - time.time() <= 1200
    assert 23 * 3600 < second["due"] - time.time() < 25 * 3600


def test_screenshot_is_saved_and_undone(agent):
    out = run(agent, step("screen.capture"))
    assert out.ok, out.message
    (saved,) = (agent.ctx.home / "Pictures").glob("*.png")
    agent.handle("undo that")
    assert not saved.exists()


def test_screenshot_outside_home_is_blocked(agent):
    folder = "C:/Windows" if ON_WINDOWS else "/etc"
    assert run(agent, step("screen.capture", {"folder": folder})).status == "blocked"


def test_windows_tools(agent):
    agent.ctx.adapter.open_app("notepad")
    out = run(agent, step("apps.windows"))
    assert out.outputs["s1"]["windows"] == [{"title": "Notepad", "app": "notepad"}]
    agent.ctx.os_name = "windows"
    assert run(agent, step("apps.window", {"app": "notepad", "action": "left"})).ok
    assert agent.ctx.adapter.state()["window_actions"] == {"notepad": "left"}
    agent.handle("undo that")
    assert agent.ctx.adapter.state()["window_actions"] == {"notepad": None}
    assert not run(agent, step("apps.window", {"app": "spotify", "action": "minimize"})).ok


def test_window_tool_is_not_offered_on_linux():
    assert REGISTRY["apps.window"].os == {"windows"}


# -- the real waiting process; the action itself is never a real shutdown here -----------------
def test_a_real_wait_starts_and_is_cancelled():
    entry = later.start(time.time() + 300, "remind", "never shown")
    try:
        assert later.running(entry)
        assert not later.running({**entry, "started": entry["started"] - 50})  # a reused number
    finally:
        later.cancel(entry)
    assert not later.running(entry)
    with pytest.raises(RuntimeError, match="too late"):
        later.cancel(entry)


@pytest.mark.parametrize("late,action,expected", [
    (0, "remind", ["tea"]), (9999, "remind", ["tea"]),
    (0, "restart", [True]), (0, "shut_down", [False]),
    (9999, "shut_down", []),  # the PC slept through it
])
def test_what_runs_after_the_wait(monkeypatch, late, action, expected):
    done = []

    class Fake:
        def remind(self, text): done.append(text)
        def power_off(self, restart): done.append(restart)

    monkeypatch.setattr("reflex.adapters.get_adapter", lambda: Fake())
    later.main([str(time.time() - late), action, "tea"])
    assert done == expected


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows only")
def test_windows_shutdown_is_never_forced(monkeypatch):
    from reflex.adapters import windows

    calls = []
    monkeypatch.setattr(windows, "run_cmd", lambda args, **k: calls.append(args))
    windows.WindowsAdapter().power_off(restart=False)
    windows.WindowsAdapter().power_off(restart=True)
    # /t above 0 implies /f, which closes apps with unsaved work
    assert calls == [["shutdown", "/s", "/t", "0"], ["shutdown", "/r", "/t", "0"]]


@pytest.mark.skipif(ON_WINDOWS, reason="Linux only")
@pytest.mark.parametrize("gnome,expected", [
    (True, ["gnome-session-quit", "--power-off"]), (False, ["systemctl", "poweroff"])])
def test_linux_shutdown_command(monkeypatch, gnome, expected):
    from reflex.adapters import linux

    calls = []
    monkeypatch.setattr(linux, "has", lambda name: gnome)
    monkeypatch.setattr(linux, "run_cmd", lambda args, **k: calls.append(args))
    linux.LinuxAdapter().power_off(restart=False)
    assert calls == [expected]


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows only")
def test_a_window_name_is_never_guessed():
    from reflex.adapters.base import NotSupported
    from reflex.adapters.win32_windows import find

    windows = [{"title": "notes.txt - Notepad", "process": "notepad"},
               {"title": "How to use Spotify - Google Chrome", "process": "chrome"},
               {"title": "letter - Word", "process": "word"},
               {"title": "main.py - Visual Studio Code", "process": "code"}]
    assert find("Google Chrome", windows)["process"] == "chrome"
    assert find("vs code", windows)["process"] == "code"
    assert find("the Notepad window", windows)["process"] == "notepad"
    assert find("notes.txt", windows)["process"] == "notepad"
    for missing in ("excel", "note", ""):
        with pytest.raises(NotSupported):
            find(missing, windows)
