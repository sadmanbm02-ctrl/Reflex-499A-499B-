"""Windows, Bluetooth, power, timers and screenshots, in the sandbox and with mocks."""

from __future__ import annotations

import datetime
import itertools
import json
import sys
import time

import pytest

from bench import plan_validity as bench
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
    ("Restart the PC unless a download is running", "power.restart"),
    ("Shut down the PC when the download finishes", "power.shut_down"),
    ("Shut down my laptop if the battery is low", "power.shut_down"),
    ("Turn off Wi-Fi at 10 pm", "settings.set_wifi"),
    ("Turn off Wi-Fi when the download finishes", "settings.set_wifi"),
    ("Turn off Wi-Fi on Friday", "settings.set_wifi"),
    ("Turn on dark mode at 8", "settings.set_dark_mode"),
    ("Turn on dark mode at night", "settings.set_dark_mode"),
    ("Mute for 10 minutes", "settings.mute"), ("Mute until the meeting ends", "settings.mute"),
    ("Close Slack later", "apps.close"), ("Open Spotify at 7 pm", "apps.open"),
    ("Take a screenshot in forty-five seconds", "screen.capture"),
    ("Lock the screen when I leave", "power.lock"), ("Don\u2019t lock the screen", "power.lock"),
    ("Please do not mute the speakers", "settings.mute")])
def test_refuses_what_was_not_asked_for_now(request_, tool):
    assert cannot_do(request_, [step(tool)])


@pytest.mark.parametrize("request_,tool", [
    ("Shut down", "power.shut_down"), ("Reboot now please", "power.restart"),
    ("Shut the laptop down", "power.shut_down"), ("Restart Windows", "power.restart"),
    ("Turn off my gaming PC", "power.shut_down"), ("Put the laptop to sleep", "power.sleep"),
    ("Zip the Documents folder and then shut down the PC", "power.shut_down"),
    ("Copy a.txt to the Desktop and restart the computer afterwards", "power.restart"),
    ("Set the volume at 50", "settings.set_volume"), ("Close every window", "apps.close"),
    ("Restart the PC as soon as possible", "power.restart"),
    ("Restart Windows 11", "power.restart"), ("Put the PC in sleep mode", "power.sleep"),
    ("Shut down my computer for the night", "power.shut_down"),
    ("Open After Effects", "apps.open"), ("Lock the screen now", "power.lock"),
    ("How much battery will I have in an hour?", "power.battery"),
    ("Write 'meeting at 17:30' into a.txt", "files.write_text"),
    ("Find files from tomorrow.txt", "files.find")])
def test_allows_what_was_asked_for_now(request_, tool):
    assert cannot_do(request_, [step(tool)]) is None


@pytest.mark.parametrize("request_,tool,when,refused", [
    ("Move new downloads into Documents every Friday", "files.move", "20 minutes", True),
    ("Move the photos and remind me in 20 minutes", "files.move", "20 minutes", False),
    # the time belongs to the setting, not to the reminder: these switched it off at once
    ("Turn off Wi-Fi in 10 minutes and let me know", "settings.set_wifi", "10 minutes", True),
    ("Turn off Wi-Fi in 10 minutes and remind me", "settings.set_wifi", "10 minutes", True),
    ("Turn off Wi-Fi in 10 minutes with a reminder", "settings.set_wifi", "10 minutes", True),
    ("Mute for 10 minutes and tell me when it's done", "settings.mute", "10 minutes", True),
    ("Remind me in 10 minutes, turn off Wi-Fi at 8", "settings.set_wifi", "10 minutes", True),
    ("Turn off Wi-Fi and remind me in 10 minutes", "settings.set_wifi", "10 minutes", False),
    ("Mute, and at 5 p.m. remind me to unmute", "settings.mute", "5 pm", False),
    ("Remind me at 5 to call home and open Spotify", "apps.open", "5 pm", False)])
def test_a_timer_is_not_a_scheduler(request_, tool, when, refused):
    steps = [step(tool), step("notify.timer", {"when": when}, "s2")]
    assert bool(cannot_do(request_, steps)) is refused


@pytest.mark.parametrize("request_,tools,refused", [
    ("Zip the Documents folder and shut down the PC when it's done",
     ["files.zip", "power.shut_down"], False),
    ("When the battery reaches 10 percent, put the laptop to sleep",
     ["power.battery", "power.sleep"], True),  # a plan reads the battery and goes on
    ("Close Chrome and Slack when the video ends", ["apps.close", "apps.close"], True),
    ("Mute the PC when you are done zipping Documents", ["files.zip", "settings.mute"], False),
    ("Set the volume at 20 and shut down the PC", ["settings.set_volume", "power.shut_down"],
     False),
    ("Turn on dark mode and tell me when it's done", ["settings.set_dark_mode", "notify.send"],
     False),
    ("Shut down the PC when the download finishes and tell me", ["power.shut_down", "notify.send"],
     True)])
def test_when_needs_a_step_to_wait_for(request_, tools, refused):
    steps = [step(tool, sid=f"s{n}") for n, tool in enumerate(tools)]
    assert bool(cannot_do(request_, steps)) is refused


def test_the_rules_let_every_possible_benchmark_request_through():
    sets = (bench.EXTRA, bench.WEB, bench.CANNOT, bench.HELDOUT, bench.EXTRAS, bench.TOOLS,
            bench.EXTRAS_HELDOUT, bench.TOOLS_HELDOUT, bench.LATER_HELDOUT, bench.TIMES_HELDOUT)
    checked, refused = 0, []
    for request_, expected in itertools.chain(*sets):
        if expected == "unsupported":
            continue
        args = expected if isinstance(expected, dict) else {}
        whens = {tool: {"when": args[tool]["when"][-1]} for tool in args if "when" in args[tool]}
        if "notify.timer" in set(expected) - set(whens):
            continue  # the set does not say which time is right
        checked += 1
        if cannot_do(request_, [step(tool, whens.get(tool), sid=tool) for tool in expected]):
            refused.append(request_)
    assert checked > 90 and refused == []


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


@pytest.mark.parametrize("request_,when,message,wrong", [
    # messages as Qwen3 8B wrote them
    ("Remind me in 20 minutes that my exam is tomorrow", "20 minutes", "Your exam is tomorrow",
     False),
    ("Remind me in 20 minutes that the exam is tomorrow at 9 am", "20 minutes",
     "The exam is tomorrow at 9 am", False),
    ("Remind me at 6 pm to pack for Monday", "6 pm", "Pack for Monday", False),
    ("Remind me at 17:30 to submit the daily report", "17:30", "Submit the daily report", False),
    ("Remind me in 15 minutes to email each student", "15 minutes", "Email each student", False),
    ("Remind me at 5 about Friday's match", "5 pm", "Friday's match", False),
    ("Remind me on Friday at 9 am to call mom", "9 am", "Call mom on Friday", True),
    ("Remind me on Friday to call mom at 9 am", "9 am", "Call mom on Friday", True),
    ("On Friday remind me to call mom at 9 am", "9 am", "Call mom on Friday", True),
    ("Remind me to submit the report on Friday at 9 am", "9 am",
     "Submit the report on Friday", True),
    ("Remind me at 9 am on Friday to call mom", "9 am", "Call mom on Friday", True),
    ("Remind me at 9 am to call mom on Friday", "9 am", "Call mom", True),  # the day got lost
    ("Remind me to call mom on Friday", "9 am", "Call mom on Friday", True),  # no time given
    ("Remind me to drink water every 20 minutes", "20 minutes", "Drink water every 20 minutes",
     True),
    ("Set a daily alarm for 7 am", "7 am", "Daily alarm", True),
    ("Remind me on Friday at 9 am", "Friday at 9 am", "", True)])
def test_the_day_of_a_reminder_or_of_its_message(request_, when, message, wrong):
    timer = step("notify.timer", {"when": when, "message": message})
    assert _wrong_time(request_, [timer]) is wrong


def test_a_timer_reaches_24_hours_only():
    def wrong(request_, when):
        return _wrong_time(request_, [step("notify.timer", {"when": when})])

    assert wrong("Remind me on Friday at 9 am", "9 am") and wrong("Wake me daily at 7 am", "7 am")
    assert wrong("Remind me tomorrow at 23:59", "23:59")  # would go off today
    past = time.strftime("%H:%M", time.localtime(time.time() - 60))
    if past != "23:59":  # just after midnight nothing is past yet
        assert not wrong(f"Wake me tomorrow at {past}", past)


def test_a_wait_is_converted_by_reflex(agent):
    for when, seconds in (("1.5 hours", 5400), ("90 seconds", 90), ("1 minute", 60),
                          ("10 min", 600), ("30 Mins", 1800), ("1hr", 3600)):
        assert run(agent, step("notify.timer", {"when": when})).ok
        assert abs(agent.ctx.adapter.state()["waiting"][-1]["due"] - time.time() - seconds) < 5


@pytest.mark.parametrize("request_,steps,needs,error", [
    # two power steps used to die on "only one"; the refusal comes first and leaves no steps
    ("Never let the PC sleep", [("power.sleep", {}), ("power.shut_down", {})], "unsupported", None),
    ("Restart my PC", [("power.restart", {})], None, None),
    ("Set an alarm for 7 am", [("notify.timer", {"when": "420 minutes"})], "unsupported", None),
    ("Restart my PC", [("power.restart", {"now": True})], None, "unknown argument")])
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
        assert out.refused == (needs is not None)


def answer(agent, monkeypatch, request_, tool, args):
    """One request, with this step as the model's plan and yes to every question."""
    reply = json.dumps({"steps": [{"id": "s1", "tool": tool, "args": args, "after": []}]})
    monkeypatch.setattr(agent.planner.client, "complete",
                        lambda *a, **k: LLMResponse(reply, "x", "x"))
    monkeypatch.setattr(agent.executor, "confirm", lambda *a: True)
    result = agent.handle(request_)
    agent.wait_background()
    return result


def test_a_replay_follows_the_same_rules(agent, monkeypatch):
    waiting = lambda: agent.ctx.adapter.state()["waiting"]  # noqa: E731
    assert answer(agent, monkeypatch, "Shut down the PC", "power.shut_down", {}).success
    agent.handle("undo that")
    for request_ in ("Don't shut down the PC", "Shut down the PC at 2", "Shut down the PC later"):
        out = answer(agent, monkeypatch, request_, "power.shut_down", {})
        assert (out.rung, out.success) == ("R1", False) and "forge" not in out.message
        assert waiting() == []
    assert answer(agent, monkeypatch, "shut the PC down", "power.lock", {}).rung == "R0"
    # this one is a setting, and Tool Forge can write a tool for it
    setting = "turn the screen off after 7 minutes when plugged in"
    assert "reflex forge" in answer(agent, monkeypatch, setting, "power.lock", {}).message

    timer = {"when": "5 minutes"}
    assert answer(agent, monkeypatch, "Set a timer for 5 minutes", "notify.timer", timer).success
    assert answer(agent, monkeypatch, "Set a timer for 10 minutes", "notify.timer", {}).rung == "R0"
    assert abs(waiting()[-1]["due"] - time.time() - 600) < 5


def test_tomorrow_is_checked_again_at_every_replay(agent, monkeypatch):
    class Midnight(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 25)

    past = time.strftime("%H:%M", time.localtime(time.time() - 120))
    if not "00:00" < past < time.strftime("%H:%M"):
        pytest.skip("just after midnight nothing is past yet")
    request_, args = f"Wake me tomorrow at {past}", {"when": past}
    assert answer(agent, monkeypatch, request_, "notify.timer", args).success
    assert answer(agent, monkeypatch, request_, "notify.timer", args).rung == "R0"
    # said again early the next day, the same words would ring today
    monkeypatch.setattr("reflex.core.planner.datetime.datetime", Midnight)
    out = answer(agent, monkeypatch, request_, "notify.timer", args)
    assert (out.rung, out.success) == ("R1", False)


@pytest.mark.parametrize("request_", ["Don't lock the screen", "Lock the screen at 5",
                                      "Lock the screen later", "Unlock the screen",
                                      "Don't mute the speakers", "Turn on dark mode at 8"])
def test_a_similar_sentence_changes_nothing(agent, request_):
    # built-in skills run unasked; all of these scored above the threshold until 24 December
    assert agent.skills.match(request_, agent.ctx.os_name)[0] is None


def test_the_same_words_or_a_question_still_match(agent):
    for request_ in ("turn dark mode on", "Lock the screen!", "whats using my ram"):
        assert agent.skills.match(request_, agent.ctx.os_name)[0] is not None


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
                                  {"when": "0 minutes"}, {"when": "25 hours"},
                                  {"when": "Friday 9 am"}])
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
