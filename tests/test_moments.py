"""Rules that start by time, by the battery or by the charger (reflex/moments.py)."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from reflex.moments import Moment, understand

MONDAY = datetime(2027, 1, 4, 8, 0)  # a Monday


pc_ = SimpleNamespace()  # what the test sets: the clock, the battery; and what was asked


@pytest.fixture
def pc(make_agent, monkeypatch):
    agent = make_agent(confirm=lambda step, decision: pc_.asked.append(decision.effect) or True)
    pc_.asked, pc_.now, pc_.battery = [], MONDAY, {"percent": 60, "plugged_in": False}
    agent.watcher.clock = lambda: pc_.now
    monkeypatch.setattr(agent.ctx.adapter, "battery", lambda: pc_.battery)
    return agent


def runs(agent) -> list[str]:
    """What the watcher finds to do now."""
    done = []
    while found := agent.watcher.look():
        result = agent.watcher.run(*found)
        assert result.success, result.message
        done.append(result.request)
    return done


@pytest.mark.parametrize("request_, when, then", [
    ("Every weekday at 9 open calculator and my downloads folder", "every weekday at 09:00",
     "open calculator and my downloads folder"),
    ("open example.com at 8 am every monday and friday", "every Monday and Friday at 08:00",
     "open example.com"),
    ("every evening at 8 set the brightness to 40%.", "every day at 20:00",
     "set the brightness to 40%"),
    ("remind me every day at 5 pm to drink water", "every day at 17:00",
     'tell you "Drink water"'),
    ("remind me to stretch every half hour", "every 30 minutes", 'tell you "Stretch"'),
    ("when the battery is low, turn on battery saver and tell me to plug in the charger",
     "when the battery is below 20%", 'turn on battery saver and tell you "Plug in the charger"'),
    ("if my battery is fully charged tell me to unplug it", "when the battery is full",
     'tell you "Unplug it"'),
    ("set balanced mode when I plug in the charger", "when the charger is plugged in",
     "set balanced mode"),
])
def test_sentences(request_, when, then):
    rule = understand(request_)
    assert isinstance(rule, Moment) and (rule.when(), rule.then()) == (when, then)


@pytest.mark.parametrize("request_, part", [
    ("every day at 5 mute the sound", "5 pm"),  # which five?
    ("every morning open calculator", "Say the time"),
    ("every 2 minutes mute the sound", "every 5 minutes at most"),
    ("every day at 13 pm mute the sound", "do not know the time"),
    ("every day is a gift", None), ("rename every file in Downloads", None),
    ("move every PDF from Downloads to Documents", None), ("open calculator at 9", None),
])
def test_what_is_not_clear_is_asked_and_other_sentences_are_left_alone(request_, part):
    found = understand(request_)
    assert found is None if part is None else part in found


def test_a_rule_by_time_is_approved_once_and_runs_on_time(pc):
    made = pc.handle("every weekday at 9 mute the sound and open calculator and notepad")
    assert made.success and made.model_calls == 0 and len(pc_.asked) == 1, made.message
    assert "every weekday at 09:00: mute the sound and open calculator and notepad" in \
        pc_.asked[0]
    assert runs(pc) == []
    pc_.now = MONDAY.replace(hour=9)
    assert runs(pc) == ["rule 1: every weekday at 09:00"] and runs(pc) == []
    assert pc.ctx.adapter.state()["muted"] and len(pc_.asked) == 1  # nobody was asked again
    assert pc.handle("undo rule 1").success and not pc.ctx.adapter.state()["muted"]
    pc_.now = MONDAY + timedelta(days=5)  # Saturday
    assert runs(pc) == []


def test_a_missed_time_is_made_up_for_within_the_hour_and_only_once(pc):
    pc.handle("every day at 9 mute the sound")
    runs(pc)
    pc_.now = MONDAY.replace(hour=9, minute=40)  # the computer was asleep
    assert len(runs(pc)) == 1
    pc_.now = MONDAY + timedelta(days=3, hours=12)  # three times were missed, too long ago
    assert runs(pc) == []
    pc_.now = MONDAY + timedelta(days=4, hours=1)
    assert len(runs(pc)) == 1


def test_two_open_windows_run_it_once(pc):
    from reflex.rules import Watcher

    other = Watcher(pc)
    other.clock = lambda: pc_.now
    pc.handle("every hour mute the sound")
    assert other.look() is None
    pc_.now += timedelta(hours=1)
    assert pc.watcher.look() and other.look() is None


def test_a_low_battery_counts_again_only_after_it_recovered(pc):
    assert pc.handle("when the battery is below 20%, turn on battery saver").success
    seen = []
    for percent, plugged in ((21, False), (19, False), (18, False), (21, False), (19, False),
                             (19, True), (30, True), (19, False)):
        pc_.battery = {"percent": percent, "plugged_in": plugged}
        seen.append(len(runs(pc)))
    assert seen == [0, 1, 0, 0, 0, 0, 0, 1]


def test_the_charger_counts_when_it_changes_not_when_the_rule_is_made(pc):
    pc_.battery = {"percent": 50, "plugged_in": True}
    pc.handle("when I plug in the charger, set balanced mode")
    assert runs(pc) == []
    for plugged, count in ((False, 0), (True, 1), (True, 0)):
        pc_.battery = {"percent": 50, "plugged_in": plugged}
        assert len(runs(pc)) == count


def test_a_paused_rule_starts_with_the_next_time(pc):
    pc.handle("every day at 9 mute the sound")
    pc.handle("pause rule 1")
    pc_.now = MONDAY.replace(hour=9, minute=5)
    assert runs(pc) == [] and pc.handle("resume rule 1").success and runs(pc) == []
    assert "every day at 09:00, mute the sound. 0 runs so far" in str(
        pc.handle("show my rules").steps[0].output["text"])


@pytest.mark.parametrize("request_, why", [
    ("every night at 11 turn off the wifi", "always ask about"),
    ("every night at 11 shut down the computer", "always ask about"),
    ("every friday at 4 pm zip my Documents folder", "cannot do this by itself"),
    ("every day at 9 open nosuchprogram", "cannot do this by itself"),
])
def test_what_needs_a_question_or_the_model_is_no_rule(pc, request_, why):
    result = pc.handle(request_)
    assert not result.success and why in result.message and not pc.ctx.rules.all()


def test_without_a_battery_there_is_no_battery_rule(pc):
    pc_.battery = None
    assert "no battery" in pc.handle("when the battery is low, mute the sound").message


def test_opening_what_the_person_named_asks_nothing(pc):
    assert pc.handle("open calculator and notepad").success and not pc_.asked
