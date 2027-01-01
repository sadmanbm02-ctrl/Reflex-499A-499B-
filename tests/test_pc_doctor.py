"""
PC Doctor against the rules that docs/PC_DOCTOR.md fixed before the code (rule numbers below).

The simulated computer shows that the right repair is offered and that no other one is; the real
network checks run against harmless faults on this computer, without the internet.
"""

from __future__ import annotations

import http.server
import socket
import threading
import time

import pytest

from reflex import checkup, probes
from reflex.cli.display import Display
from reflex.cli.main import make_confirm
from reflex.core import treat
from reflex.core.planner import PlanOutcome
from reflex.core.schemas import Plan, Step
from reflex.safety.policy import Decision, Risk

NET, SOUND, SLOW = "my internet isn't working", "there is no sound", "my pc is slow"
DEAD_PROXY = {"proxy": "10.9.8.7:8080", "proxy_on": True, "proxy_answers": False}


def busy(**load):
    return {"running_apps": list(load), "load": load}


def settings(agent) -> dict:
    """Everything a repair could change."""
    return {k: v for k, v in agent.ctx.adapter.state().items() if k != "notifications"}


@pytest.fixture
def doctor(make_agent):
    """doctor(state, answer) -> (agent, questions that were asked, as (tool, args, decision))"""
    def make(state=None, answer=lambda agent: True):
        asked = []

        def confirm(step, decision):
            asked.append((step.tool, dict(step.args), decision))
            return answer(agent)

        agent = make_agent(confirm=confirm)
        agent.ctx.adapter._update(**(state or {}))
        return agent, asked

    return make


# ---- rule 1: every cause once ------------------------------------------------------------------
REPAIRED = [
    (NET, {"wifi": False}, "The Wi-Fi is off.", {"wifi": True}, True),
    (NET, DEAD_PROXY, "proxy 10.9.8.7:8080", {"proxy_on": False}, True),
    (SOUND, {"muted": True}, "The sound is muted.", {"muted": False}, False),
    (SOUND, {"volume": 2}, "The volume is at 2%.", {"volume": 40}, False),
    (SLOW, {"power_mode": "saver"}, "saves power", {"power_mode": "balanced"}, False),
    (SLOW, busy(chrome=[0.9, 0.1]), "chrome uses 90%", {"running_apps": []}, True),
    (SLOW, busy(chrome=[0.1, 0.65]), "Only 5% of the memory is free", {"running_apps": []}, True),
]


@pytest.mark.parametrize("sentence, fault, says, changed, fixed", REPAIRED)
def test_every_cause_with_a_repair(doctor, sentence, fault, says, changed, fixed):
    agent, asked = doctor(fault)
    before = settings(agent)
    result = agent.handle(sentence)
    assert result.status == "done" and result.success
    assert result.rung == "R0" and result.model_calls == 0
    assert says in result.message and len(asked) == 1
    assert settings(agent) == before | changed  # this and nothing else
    assert ("Fixed." in result.message) is fixed  # Reflex cannot hear, and saving power is no fault


NOT_REPAIRED = [
    (NET, {"network": False}, "not connected to a network"),
    (NET, {"names": False}, "(DNS)"),
    (NET, {"names": False, "wifi": False, "cable": True}, "(DNS)"),  # the Wi-Fi is not needed
    (NET, {"internet": False}, "nothing on the internet answers"),
    (SOUND, {"speaker": ""}, "No speaker and no headphones"),
    (SLOW, {"disk_free": 0.01}, "The disk is almost full: 5 GB"),
]


@pytest.mark.parametrize("sentence, fault, says", NOT_REPAIRED)
def test_every_cause_that_a_person_has_to_repair(doctor, sentence, fault, says):
    agent, asked = doctor(fault)
    before = settings(agent)
    result = agent.handle(sentence)
    assert (result.status, result.success) == ("found", False)
    assert says in result.message and "Fixed" not in result.message
    assert not asked and settings(agent) == before


def test_a_network_that_wants_a_sign_in_gets_its_page_opened(doctor):
    agent, asked = doctor({"sign_in": True})
    result = agent.handle(NET)
    assert agent.ctx.adapter.state()["opened_urls"] == [probes.SIGN_IN]
    assert len(asked) == 1 and result.status == "found" and "Fixed" not in result.message


# ---- rule 2: nothing may be repaired here ------------------------------------------------------
HEALTHY = [
    (NET, {}, "The internet works"),
    (SOUND, {}, "The sound goes to Speakers, at 50%"),
    (SLOW, {}, "Nothing slows this computer down"),
    (NET, {"proxy": "10.9.8.7:8080", "proxy_on": True}, "The internet works"),
    (NET, {"proxy": "10.9.8.7:8080", "proxy_on": True, "internet": False}, "The internet works"),
    (NET, {"wifi": False, "cable": True}, "The internet works"),
    (NET, {"proxy_script": "http://10.9.8.7/a.pac"}, "The internet works"),
    (SOUND, {"volume": 20}, "at 20%"),
    (SLOW, {"power_mode": "saver", "plugged_in": False}, "Nothing slows"),
    (SLOW, busy(chrome=[0.3, 0.2]), "Nothing slows"),
]


@pytest.mark.parametrize("sentence, state, says", HEALTHY)
def test_nothing_is_offered_when_nothing_is_wrong(doctor, sentence, state, says):
    agent, asked = doctor(state)
    before = settings(agent)
    result = agent.handle(sentence)
    assert result.status == "done" and says in result.message
    assert not asked and settings(agent) == before


def test_ollama_and_a_load_without_one_cause_are_named_and_not_closed(doctor):
    agent, asked = doctor(busy(ollama=[0.9, 0.1]))
    result = agent.handle(SLOW)
    assert not asked and result.status == "found" and "local model" in result.message
    agent, asked = doctor(busy(chrome=[0.3, 0.1], firefox=[0.3, 0.1], terminal=[0.3, 0.1]))
    result = agent.handle(SLOW)
    assert not asked and result.status == "found" and "no single program" in result.message


def test_a_check_that_fails_is_no_cause(doctor, monkeypatch):
    agent, asked = doctor()
    facts = agent.ctx.adapter.facts("internet")
    monkeypatch.setattr(agent.ctx.adapter, "facts", lambda area: {
        **dict.fromkeys(facts), "proxy": "", "script": "", "ms": 2200})
    assert "could not test" in agent.handle(NET).message

    def broken(area):
        raise OSError("no answer")
    monkeypatch.setattr(agent.ctx.adapter, "facts", broken)
    result = agent.handle(NET)
    assert not asked and not result.success


def test_the_way_out_decides_about_the_wifi_and_not_any_adapter():
    """An adapter of WSL or a VPN is up, but the Wi-Fi is off and there is no way out: I1."""
    facts = {"page": "none", "direct": None, "names": False, "address": False, "proxy": "",
             "proxy_answers": None, "script": "", "ms": 2200}
    assert checkup.find("internet", {**facts, "wifi": False, "way_out": False}).id == "I1"
    assert checkup.find("internet", {**facts, "wifi": None, "way_out": None}).id == ""
    script = {**facts, "wifi": True, "way_out": True, "names": True, "address": True,
              "script": "http://10.9.8.7/a.pac"}
    found = checkup.find("internet", script)
    assert found.id == "" and not found.tool and "10.9.8.7/a.pac" in found.says


# ---- rule 3: nothing before the yes ------------------------------------------------------------
@pytest.mark.parametrize("sentence, fault", [(s, f) for s, f, *_ in REPAIRED])
def test_nothing_changes_before_the_yes_or_after_a_no(doctor, sentence, fault):
    seen = []
    agent, asked = doctor(fault, lambda agent: seen.append(settings(agent)))  # None is a no
    before = settings(agent)
    result = agent.handle(sentence)
    assert seen == [before] and settings(agent) == before
    assert result.status == "declined" and "It stays as it is." in result.message
    assert agent.handle("undo").success is False  # there is nothing to put back


def test_a_cause_that_went_away_during_the_question_is_left_alone(doctor):
    agent, asked = doctor({"wifi": False},
                          lambda agent: agent.ctx.adapter._update(cable=True) or True)
    result = agent.handle(NET)
    assert "That changed while I asked" in result.message and result.status == "done"
    assert agent.ctx.adapter.state()["wifi"] is False and "Fixed" not in result.message


# ---- rules 4 and 5: put back what did not help, keep what did, and stop in time ----------------
def test_a_repair_that_does_not_help_is_put_back(doctor, monkeypatch):
    agent, asked = doctor(DEAD_PROXY)
    adapter, real = agent.ctx.adapter, agent.ctx.adapter.set_proxy

    def set_proxy(on):  # the line breaks just now
        real(on)
        adapter._update(internet=False)
    monkeypatch.setattr(adapter, "set_proxy", set_proxy)
    result = agent.handle(NET)
    assert "That did not help. I put it back." in result.message
    assert "I turned the proxy off" not in result.message and "Fixed" not in result.message
    assert adapter.state()["proxy_on"] is True and len(asked) == 1
    assert result.status == "found" and "nothing on the internet answers" in result.message


def test_a_repair_that_fails_is_reported_as_that(doctor, monkeypatch):
    agent, asked = doctor({"muted": True})
    monkeypatch.setattr(agent.ctx.adapter, "set_muted", lambda muted: None)
    result = agent.handle(SOUND)
    assert "That did not work" in result.message and "I unmuted" not in result.message
    assert len(asked) == 1


def test_one_repair_after_the_other(doctor, monkeypatch):
    monkeypatch.setattr(treat, "CONNECTS_S", 0.0)
    agent, asked = doctor({"wifi": False, **DEAD_PROXY})
    before = settings(agent)
    result = agent.handle(NET)
    assert [tool for tool, *_ in asked] == ["settings.set_wifi", "settings.set_proxy"]
    assert result.status == "done" and "Fixed." in result.message
    assert agent.handle("undo").success and settings(agent) == before  # rule 7: both


def test_the_first_repair_stays_when_the_second_cause_is_not_ours(doctor, monkeypatch):
    monkeypatch.setattr(treat, "CONNECTS_S", 0.0)
    agent, asked = doctor({"wifi": False, "names": False})
    result = agent.handle(NET)
    assert "I turned the Wi-Fi on." in result.message and "(DNS)" in result.message
    assert "Fixed" not in result.message and result.status == "found"
    assert agent.ctx.adapter.state()["wifi"] is True


def test_at_most_one_program_and_three_repairs(doctor, monkeypatch):
    agent, asked = doctor(busy(chrome=[0.9, 0.1], firefox=[0.0, 0.62]))
    result = agent.handle(SLOW)
    assert [args for _, args, _ in asked] == [{"name": "chrome"}]
    assert "one program for one request" in result.message and result.status == "found"
    assert agent.ctx.adapter.state()["running_apps"] == ["firefox"]
    assert treat.MOST == 3
    monkeypatch.setattr(treat, "MOST", 1)
    agent, asked = doctor({"muted": True, "volume": 0})
    assert agent.handle(SOUND).status == "found" and len(asked) == 1


# ---- rule 6: what --yes may answer -------------------------------------------------------------
def test_yes_on_the_command_line_closes_no_program_and_answers_no_question(doctor):
    def person(state, sentence):
        agent, asked = doctor(state)
        agent.handle(sentence)
        return asked[0][2].person
    assert person(busy(chrome=[0.9, 0.1]), SLOW) is True
    assert person({"power_mode": "saver"}, SLOW) is False
    assert person({"power_mode": "saver"}, "why is my pc so slow?") is True
    confirm = make_confirm(Display(color=False), auto_yes=True)
    step = Step(id="repair1", tool="apps.close", args={"name": "chrome"})
    assert confirm(step, Decision(Risk.CONFIRM, "", "close chrome")) is True
    assert confirm(step, Decision(Risk.CONFIRM, "", "close chrome", person=True)) is False


# ---- rule 7: undo ------------------------------------------------------------------------------
@pytest.mark.parametrize("sentence, fault", [(s, f) for s, f, *_ in REPAIRED[:5]])
def test_undo_brings_every_setting_back(doctor, sentence, fault):
    agent, _ = doctor(fault)
    before = settings(agent)
    assert agent.handle(sentence).success and settings(agent) != before
    assert agent.handle("undo").success and settings(agent) == before


# ---- rule 8: only the check is learned ---------------------------------------------------------
def test_the_same_words_find_another_cause_the_next_day(doctor, monkeypatch):
    monkeypatch.setattr(treat, "CONNECTS_S", 0.0)
    agent, asked = doctor({"wifi": False})
    plan = Plan(plan_id="p1", steps=[Step(id="s1", tool="pc.check",
                                          args={"problem": "internet"})])
    calls = []

    def planned(*_, **__):
        calls.append(1)
        return PlanOutcome(plan, None)
    monkeypatch.setattr(agent.planner, "plan", planned)
    words = "the browser only shows error pages, have a look"  # no built-in sentence
    assert agent.handle(words).success and len(calls) == 1
    learned = [s for s in agent.skills.all() if s.state != "builtin"]
    assert [[step["tool"] for step in s.steps] for s in learned] == [["pc.check"]]

    agent.ctx.adapter._update(**DEAD_PROXY)
    result = agent.handle(words)
    assert result.rung == "R0" and len(calls) == 1 and "proxy" in asked[-1][2].reason
    for _ in range(3):  # a cause without a repair is no failed replay
        agent.ctx.adapter._update(names=False)
        assert agent.handle(words).status == "found"
    skill = agent.skills.get(learned[0].name)
    assert skill.state != "demoted" and skill.consecutive_failures == 0


# ---- rule 9: the sentences ---------------------------------------------------------------------
STARTS = {
    "check my internet": [
        "my internet isn't working", "Fix my internet", "Why is my wifi not working?",
        "I have no internet", "the internet is down", "websites don't load",
        "Is my internet working?", "what's wrong with my internet", "my internet is slow",
        "can you fix my Wi-Fi please", "why can't I get online", "am I online?",
        "my wifi stopped working, can you fix it", "I can\u2019t connect to the internet"],
    "check my sound": [
        "there is no sound", "I can't hear anything", "my sound isn't working",
        "My speakers are not working.", "fix the sound", "why is there no sound?",
        "the audio is broken", "my pc has no sound", "my headphones don't work",
        "is there any sound problem", "no sound on my laptop"],
    "check why my pc is slow": [
        "my pc is slow", "why is my laptop so slow?", "my computer is very slow today",
        "this computer is running slowly", "speed up my computer", "make my pc faster",
        "what is slowing down my computer", "my laptop keeps freezing", "everything is slow",
        "fix my slow laptop", "my pc lags"],
}
ONLY_SOUNDS_LIKE_IT = [
    "turn off the internet", "turn on the wifi", "open internet explorer", "is the wifi on",
    "search the internet for cats", "download my internet bill", "what is the internet",
    "remind me to fix my internet", "write a note that my internet is not working",
    "open the network settings", "set the sound to 30%", "mute the sound", "play a sound",
    "turn the sound off", "open sound settings", "what is the volume", "delete the sound files",
    "there is no sound file in my downloads", "record the sound", "slow down the video",
    "open slow cooker recipes", "speed up the video", "make the mouse faster",
    "is my pc up to date", "what is a slow pc", "shut down my pc", "close slow programs",
    "remind me in 10 minutes that my pc is slow", "check my email", "connect my headphones",
    "make the font on the page bigger", "",
]


def test_what_starts_the_check_and_what_only_sounds_like_it():
    for check, sentences in STARTS.items():
        assert [s for s in sentences if checkup.complaint(s) != check] == []
    assert [s for s in ONLY_SOUNDS_LIKE_IT if checkup.complaint(s)] == []


# ---- rules 10 and 11: the real checks against harmless faults on this computer -----------------
@pytest.fixture
def web(monkeypatch):
    """A small web server that is the whole internet of the test. web.says: what it answers."""
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.asked.append(self.path)
            code, text = self.server.says
            self.send_response(code)
            self.send_header("Location", "/login")
            self.end_headers()
            self.wfile.write(text)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    server.says, server.asked, port = (200, b"Hello there"), [], server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.at = f"127.0.0.1:{port}"
    monkeypatch.setattr(probes, "PAGES", {(server.at, "/hello"): b"Hello there"})
    monkeypatch.setattr(probes, "ADDRESSES", (("127.0.0.1", port),))
    yield server
    server.shutdown()
    server.server_close()


def look(proxy="", **more):
    facts = probes.network(proxy, {"wifi": lambda: True, "way_out": lambda: True,
                                   "script": lambda: "", **more})
    return facts, checkup.find("internet", facts)


def closed_port() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{s.getsockname()[1]}"


def test_real_checks_see_a_page_and_a_dead_proxy(web):
    assert look()[1].id == "ok"
    facts, found = look(closed_port())
    assert (facts["page"], facts["direct"], facts["proxy_answers"]) == ("none", "ok", False)
    assert found.id == "I3"


def test_real_checks_leave_a_proxy_that_works_alone(web, monkeypatch):
    """Only the proxy gets out of this network: without it nothing loads, with it everything."""
    monkeypatch.setattr(probes, "PAGES", {("192.0.2.1", "/hello"): b"Hello there"})
    facts, found = look(web.at)
    assert found.id == "ok" and web.asked == ["http://192.0.2.1/hello"]
    web.says = 403, b"ask your administrator"  # it answers, but refuses
    assert look(web.at)[1].tool == ""


@pytest.mark.parametrize("answer", [(302, b""), (200, b"Welcome to the hotel, please sign in")])
def test_real_checks_see_a_sign_in_page(web, answer):
    web.says = answer
    assert look()[1].id == "I5"


def test_real_checks_see_that_names_are_not_found(web, monkeypatch):
    monkeypatch.setattr(probes, "PAGES", {("reflex-test.invalid", "/"): b"Hello there"})
    assert look()[1].id == "I4"


def test_a_real_check_that_breaks_says_nothing():
    assert probes.together({"a": (lambda: 1 / 0, False)}) == {"a": None}


def test_real_checks_end_in_time_when_nothing_answers(monkeypatch):
    """192.0.2.1 belongs to nobody, and one check never ends: it is not taken for a cause."""
    monkeypatch.setattr(probes, "PAGES", {("192.0.2.1", "/"): b"Hello there"})
    monkeypatch.setattr(probes, "ADDRESSES", (("192.0.2.1", 443),))
    start = time.perf_counter()
    facts, found = look(wifi=lambda: time.sleep(30))
    assert time.perf_counter() - start < 2.5
    assert facts["wifi"] is None and found.id == "I6"
