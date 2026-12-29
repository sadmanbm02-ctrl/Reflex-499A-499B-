"""B1, the screenshot-and-click baseline. Nothing here touches the real mouse or screen."""

import base64
import json
import sys
from contextlib import nullcontext
from types import ModuleType, SimpleNamespace

import pytest

from reflex.app import build_reflex
from reflex.baselines import vision_react
from reflex.config import Config, LLMConfig
from reflex.llm.client import LLMClient, LLMError, LLMResponse

DESK = SimpleNamespace(physical=nullcontext, picture=lambda: (b"png", (1280, 800)))


def test_never_runs_outside_the_test_account(tmp_path, monkeypatch):
    monkeypatch.setattr(vision_react.getpass, "getuser", lambda: "somebody")
    home = tmp_path / "bench"  # the right folder and marker, but not the right user
    home.mkdir()
    (home / vision_react.MARKER).touch()
    with pytest.raises(PermissionError, match="test account"):
        vision_react.require_test_account(home)
    agent = build_reflex(Config(), sandbox=tmp_path / "box")
    with pytest.raises(PermissionError):
        vision_react.VisionReActAgent(agent, "any-model")
    agent.close()


def run(tmp_path, monkeypatch, *replies, **limits):
    monkeypatch.setattr(vision_react, "require_test_account", lambda: None)
    agent = build_reflex(Config(), sandbox=tmp_path)
    agent.ctx.adapter.screen = lambda: DESK
    b1 = vision_react.VisionReActAgent(agent, "any-model", **limits)
    asked, left = [], list(replies)

    def complete(system, user, schema, image):
        asked.append(user)
        reply = left.pop(0) if len(left) > 1 else left[0]
        return LLMResponse(json.dumps({"thought": "t", **reply}), "ollama", "any-model", 10, 5)

    b1.llm.complete = complete
    result = b1.handle("Open the calculator")
    agent.close()
    return result, asked


def test_one_action_per_picture_until_done(tmp_path, monkeypatch):
    did = []
    monkeypatch.setattr(vision_react, "act", lambda desk, reply, size: did.append(reply["action"]))
    result, asked = run(tmp_path, monkeypatch, {"action": "click", "x": 5, "y": 5},
                        {"action": "type", "text": "calc\n"}, {"action": "done", "answer": "Open"})
    assert did == ["click", "type"]
    assert (result.status, result.model_calls, result.tokens_in) == ("done", 3, 30)
    assert result.message.endswith("Open")
    assert "none" in asked[0] and '"type"' in asked[2]  # it is told what it did
    assert asked[2].count("the screen did not change") == 2  # DESK always shows one picture


def test_it_ends_at_the_step_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(vision_react, "act", lambda *a: None)
    result, _ = run(tmp_path, monkeypatch, {"action": "wait"}, max_steps=3)
    assert (result.status, result.model_calls) == ("failed", 3)


def test_it_sends_the_last_three_steps_again_with_another_seed_each_time(tmp_path, monkeypatch):
    monkeypatch.setattr(vision_react, "require_test_account", lambda: None)
    monkeypatch.setattr(vision_react, "act", lambda *a: None)
    config, sent = Config(), []
    config.llm.provider = "ollama"
    agent = build_reflex(config, sandbox=tmp_path)
    agent.ctx.adapter.screen = lambda: DESK
    b1 = vision_react.VisionReActAgent(agent, "any-model", max_steps=5)
    b1.llm._post_with_fallback = lambda url, headers, body, name: (sent.append(body()) or {
        "done": True, "message": {"content": '{"thought": "t", "action": "wait"}'}})
    b1.handle("Open the calculator")
    agent.close()
    assert [sum("images" in m for m in s["messages"]) for s in sent] == [1, 2, 3, 4, 4]
    assert sent[4]["messages"][1]["content"] == "The screen before action 2:"
    assert sent[4]["messages"][-1]["content"].startswith("Request:")
    assert len({s["options"]["seed"] for s in sent}) == 5
    assert {s["options"]["temperature"] for s in sent} == {1.0}
    assert b1.taken[0] == f"seed {sent[0]['options']['seed'] - 1}"


@pytest.mark.parametrize("x11", [False, True])
def test_actions_reach_the_right_pixel_and_key(monkeypatch, x11):
    log = []
    places = {"+": [(21, 1)], "a": [(38, 0)], "|": [(51, 1), (94, 4)]}  # key and level
    board = SimpleNamespace(keysym_to_keycodes=lambda n: iter(places.get(chr(n % 0x1000000), [])))
    monkeypatch.setattr(vision_react, "_x11", lambda: board if x11 else None)
    mouse = SimpleNamespace(position=None, click=lambda b, n: log.append((mouse.position, b, n)))
    keys = SimpleNamespace(press=lambda k: log.append(("down", k)),
                           release=lambda k: log.append(("up", k)))

    class Key(dict):
        shift = ("SHIFT",)

        def __class_getitem__(cls, name):
            return {"ctrl": ("CTRL",), "enter": ("ENTER",)}[name]

    for name, content in (("pynput", {"__path__": []}),
                          ("pynput.mouse", {"Controller": lambda: mouse,
                                            "Button": SimpleNamespace(left="L", right="R")}),
                          ("pynput.keyboard", {"Controller": lambda: keys, "Key": Key,
                                               "KeyCode": SimpleNamespace(from_vk=chr)})):
        module = ModuleType(name)
        module.__dict__.update(content)
        monkeypatch.setitem(sys.modules, name, module)
    vision_react.act(DESK, {"action": "double_click", "x": 500, "y": 1000}, (1280, 800))
    assert log == [((640, 799), "L", 2)]

    def pressed(action, **what):
        log.clear()
        vision_react.act(DESK, {"action": action, **what}, (1280, 800))
        return [f"{way} {k if isinstance(k, str) else k[0]}" for way, k in log]

    shift = ["down SHIFT"] * x11, ["up SHIFT"] * x11  # a real key needs it, a message does not
    assert pressed("key", key="Control++") == [
        "down CTRL", *shift[0], "down +", "up +", *shift[1], "up CTRL"]
    assert pressed("type", text="a|\né") == [
        "down a", "up a", *shift[0], "down |", "up |", *shift[1], "down ENTER", "up ENTER",
        "down é", "up é"]
    with pytest.raises(ValueError, match="no key"):
        vision_react.act(DESK, {"action": "key", "key": "hyper"}, (1280, 800))


def test_a_picture_goes_only_to_the_local_model(monkeypatch):
    client = LLMClient(LLMConfig(provider="ollama"))
    sent = []
    monkeypatch.setattr(client, "_post_with_fallback", lambda url, headers, body, name: (
        sent.append(body()) or {"done": True, "message": {"content": "{}"}}))
    client.complete("s", "u", image=b"png")
    assert sent[0]["messages"][1]["images"] == [base64.b64encode(b"png").decode()]
    with pytest.raises(LLMError, match="local vision model"):
        LLMClient(LLMConfig(provider="offline")).complete("s", "u", image=b"png")
