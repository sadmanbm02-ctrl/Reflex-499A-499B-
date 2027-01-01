"""
The local-model provider (Ollama's native API) and other OpenAI-compatible servers.

No network and no model: the opener of urllib is replaced by a fake server.
"""

from __future__ import annotations

import http.client
import io
import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

from reflex.config import LLMConfig
from reflex.core.context import Cancelled
from reflex.llm import client as client_mod
from reflex.llm.client import LLMClient, LLMError

OK_REPLY = {"choices": [{"message": {"content": '{"steps": []}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 40}}

OLLAMA_OK = {"model": "qwen3:test", "message": {"role": "assistant", "content": '{"steps": []}'},
             "done": True, "done_reason": "stop", "prompt_eval_count": 4100, "eval_count": 38,
             "load_duration": 2_500_000_000, "prompt_eval_duration": 300_000_000,
             "eval_duration": 450_000_000}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _answer_with(monkeypatch, urlopen):
    """For servers on this computer and for those elsewhere."""
    monkeypatch.setattr(urllib.request.OpenerDirector, "open",
                        lambda self, req, data=None, timeout=None: urlopen(req, timeout))


def _server(monkeypatch, answers):
    """Fake urlopen: each item of ``answers`` is a dict (200) or an HTTP status code."""
    sent: list[dict] = []

    def urlopen(req, timeout=None):
        body = json.loads(req.data) if req.data else None
        sent.append({"url": req.full_url, "headers": dict(req.header_items()), "body": body,
                     "timeout": timeout})
        answer = answers.pop(0)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(req.full_url, answer, "error", {"Retry-After": "0"},
                                         io.BytesIO(b'{"error": "x"}'))
        if isinstance(answer, Exception):
            raise answer
        return _Resp(json.dumps(answer).encode())

    _answer_with(monkeypatch, urlopen)
    monkeypatch.setattr(client_mod.time, "sleep", lambda s: None)
    return sent


@pytest.fixture
def ollama():
    return LLMClient(LLMConfig(provider="ollama", ollama_model="qwen3:test"))


SCHEMA = {"type": "object", "properties": {"steps": {"type": "array"}}}


def test_ollama_native_request(monkeypatch, ollama):
    sent = _server(monkeypatch, [dict(OLLAMA_OK)])
    resp = ollama.complete("system", 'Request: "x"', schema=SCHEMA)
    req = sent[0]
    # 127.0.0.1, not "localhost": on Windows "localhost" tries IPv6 first and costs ~2 s per call
    assert req["url"] == "http://127.0.0.1:11434/api/chat"
    body = req["body"]
    assert body["model"] == "qwen3:test" and body["stream"] is False
    assert body["think"] is False  # Qwen3 thinking off
    assert body["format"] == SCHEMA  # schema-constrained decoding
    assert body["options"]["temperature"] == 0 and body["options"]["seed"] == 7
    assert body["options"]["num_ctx"] == 8192
    assert body["keep_alive"] == "30m"
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "Authorization" not in req["headers"]  # a local model needs no key
    assert resp.text == '{"steps": []}'
    assert resp.tokens_in == 4100 and resp.tokens_out == 38
    assert resp.cost_usd == 0.0 and resp.network_ms == 0.0  # local: free, no network
    assert (resp.load_ms, resp.prompt_eval_ms, resp.generate_ms) == (2500.0, 300.0, 450.0)
    assert ollama.describe() == "ollama:qwen3:test (local)"


def test_unconstrained_mode_requests_no_format_at_all(monkeypatch):
    sent = _server(monkeypatch, [dict(OLLAMA_OK)])
    client = LLMClient(LLMConfig(provider="ollama", ollama_constrain=False))
    client.complete("s", "u", schema=SCHEMA)
    assert "format" not in sent[0]["body"]


def test_without_a_schema_json_mode_is_used(monkeypatch, ollama):
    sent = _server(monkeypatch, [dict(OLLAMA_OK)])
    ollama.complete("s", "u")
    assert sent[0]["body"]["format"] == "json"


def test_ollama_think_block_is_ignored(monkeypatch, ollama):
    reply = dict(OLLAMA_OK, message={"content": '<think>{"a": 1}</think>\n{"steps": []}'})
    _server(monkeypatch, [reply])
    assert ollama.complete("s", "u").text.strip() == '{"steps": []}'


def test_ollama_optional_fields_dropped_after_a_400(monkeypatch, ollama):
    sent = _server(monkeypatch, [400, dict(OLLAMA_OK)])
    ollama.complete("s", "u", schema=SCHEMA)
    assert "format" not in sent[1]["body"] and "think" not in sent[1]["body"]
    assert "plain mode" in ollama.note  # the user is told the grammar was not used


def test_ollama_cut_off_and_empty_replies_raise(monkeypatch, ollama):
    _server(monkeypatch, [dict(OLLAMA_OK, done_reason="length")])
    with pytest.raises(LLMError, match="cut off"):
        ollama.complete("s", "u")
    _server(monkeypatch, [dict(OLLAMA_OK, message={"content": "  "})])
    with pytest.raises(LLMError, match="empty"):
        ollama.complete("s", "u")


def test_ollama_not_running_is_explained(monkeypatch, ollama):
    _server(monkeypatch, [urllib.error.URLError("refused")])
    with pytest.raises(LLMError, match="Could not reach"):
        ollama.complete("s", "u")


def test_ollama_status(monkeypatch, ollama):
    _server(monkeypatch, [{"models": [{"name": "qwen3:test"}]}])
    assert ollama.ollama_status() == (True, "qwen3:test is ready")
    _server(monkeypatch, [{"models": [{"name": "other:1b"}]}])
    ok, why = ollama.ollama_status()
    assert not ok and "ollama pull qwen3:test" in why
    _server(monkeypatch, [urllib.error.URLError("refused")])
    ok, why = ollama.ollama_status()
    assert not ok and "not running" in why


def test_auto_uses_ollama_when_ready_else_offline(monkeypatch):
    cfg = LLMConfig(provider="auto", ollama_model="qwen3:test")
    _server(monkeypatch, [{"models": [{"name": "qwen3:test"}]}])
    assert LLMClient(cfg).provider == "ollama"
    _server(monkeypatch, [urllib.error.URLError("refused")])
    client = LLMClient(cfg)
    assert client.provider == "offline" and "offline planner" in client.note


@pytest.mark.parametrize("provider, there, used", [
    ("auto", ["qwen3:4b", "qwen3:8b"], "qwen3:8b"),  # the better one that is there
    ("auto", ["llama3:8b"], "qwen3.5:9b"),  # not tried with Reflex: offline, and it says why
    ("ollama", ["qwen3:8b"], "qwen3.5:9b"),  # asked for by name: an error, no other model
])
def test_auto_takes_another_known_model_when_the_configured_one_is_missing(
        monkeypatch, provider, there, used):
    _server(monkeypatch, [{"models": [{"name": name} for name in there]}])
    client = LLMClient(LLMConfig(provider=provider, ollama_model="qwen3.5:9b"))
    assert client.ollama_status()[0] is (used in there)
    assert client.config.ollama_model == used


def test_warm_up_loads_the_model_without_counting_a_call(monkeypatch, ollama):
    sent = _server(monkeypatch, [dict(OLLAMA_OK)])
    info = ollama.warm_up("the long system prompt")
    body = sent[0]["body"]
    assert body["options"]["num_predict"] == 1
    # nothing after the system prompt, so that every request can go on from its end
    assert body["messages"] == [{"role": "system", "content": "the long system prompt"}]
    assert body["think"] is True and "format" not in body
    assert info["load_ms"] == 2500.0 and info["prompt_tokens"] == 4100
    assert ollama.calls == 0
    assert sent[0]["timeout"] >= 180  # loading weights can take a while


@pytest.mark.parametrize("refusal", [400, 500])  # cannot think; needs a user message
def test_warm_up_works_with_a_model_that_refuses_the_short_way(monkeypatch, ollama, refusal):
    sent = _server(monkeypatch, [refusal, dict(OLLAMA_OK), dict(OLLAMA_OK)])
    assert ollama.warm_up("system")["load_ms"] == 2500.0
    assert len(sent[1]["body"]["messages"]) == 2 and sent[1]["body"]["think"] is False
    ollama.complete("system", "user", schema=SCHEMA)
    assert sent[2]["body"]["format"] == SCHEMA  # plans keep their grammar


def test_warm_up_is_a_no_op_for_other_providers():
    assert LLMClient(LLMConfig(provider="offline")).warm_up("s") == {}


def test_list_models_ollama(monkeypatch, ollama):
    _server(monkeypatch, [{"models": [{"name": "qwen3:8b"}, {"name": "qwen3:4b"}]}])
    assert ollama.list_models() == ["qwen3:4b", "qwen3:8b"]


def test_list_models_openai_compat(monkeypatch):
    _server(monkeypatch, [{"data": [{"id": "qwen"}, {"id": "llama"}]}])
    assert LLMClient(LLMConfig(provider="openai_compat")).list_models() == ["llama", "qwen"]


def test_openai_compat_defaults_to_a_local_server(monkeypatch):
    sent = _server(monkeypatch, [dict(OK_REPLY)])
    LLMClient(LLMConfig(provider="openai_compat", model="qwen2.5:7b")).complete("s", "u")
    assert sent[0]["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert "reasoning_effort" not in sent[0]["body"]


def test_null_usage_is_tolerated(monkeypatch):
    sent = _server(monkeypatch, [{"choices": [{"message": {"content": "{}"}}], "usage": None}])
    resp = LLMClient(LLMConfig(provider="openai_compat", model="m")).complete("s", "u")
    assert resp.tokens_in == 0 and resp.tokens_out == 0 and len(sent) == 1


def test_anthropic_key_never_sent_to_other_servers(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "claude-key-not-real")
    monkeypatch.delenv("OPENAI_COMPAT_API_KEY", raising=False)
    sent = _server(monkeypatch, [dict(OK_REPLY)])
    LLMClient(LLMConfig(provider="openai_compat", model="m")).complete("s", "u")
    assert "Authorization" not in sent[0]["headers"]


def test_busy_server_is_retried_and_the_wait_reported(monkeypatch, ollama):
    sent = _server(monkeypatch, [503, dict(OLLAMA_OK)])
    monkeypatch.setattr(client_mod, "_retry_after", lambda exc: 1.5)
    resp = ollama.complete("s", "u")
    assert len(sent) == 2 and resp.wait_ms == 1500.0


def test_retries_give_up(monkeypatch, ollama):
    _server(monkeypatch, [503, 503, 503, 503])
    with pytest.raises(LLMError, match="503"):
        ollama.complete("s", "u")


def _lines(monkeypatch, *lines):
    _answer_with(monkeypatch, lambda req, timeout=None: _Resp(
        b"".join(json.dumps(x).encode() + b"\n" for x in lines)))


def test_an_answer_is_put_together_from_its_lines(monkeypatch, ollama):
    """A long answer used to hit the 30 s limit, four times in a row."""
    _lines(monkeypatch, {"message": {"content": '{"steps"'}, "done": False},
           {"message": {"content": ": []}"}, "done": False},
           {**OLLAMA_OK, "message": {"content": ""}})
    resp = ollama.complete("s", "u", schema=False)
    assert resp.text == '{"steps": []}' and resp.tokens_out == 38 and resp.load_ms == 2500.0


def test_stop_ends_a_long_answer(monkeypatch, ollama):
    _lines(monkeypatch, {"message": {"content": "a"}, "done": False},
           {**OLLAMA_OK, "message": {"content": "b"}})
    pressed = iter([False, True])
    ollama.cancelled = lambda: next(pressed)
    with pytest.raises(Cancelled):
        ollama.complete("s", "u", schema=False)


def test_stop_does_not_wait_for_the_plan(monkeypatch):
    """A plan comes in one piece, 1 to 2 s after the question, and Stop used to wait for it.
    The proxy is a second check: nobody listens there, so the request must not go to it."""
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    hung_up = threading.Event()

    def think():
        line, _ = server.accept()
        try:
            while line.recv(65536):  # the request, then nothing until the client hangs up
                pass
        except ConnectionError:
            pass
        hung_up.set()

    with socket.create_server(("127.0.0.1", 0)) as server:
        threading.Thread(target=think, daemon=True).start()
        client = LLMClient(LLMConfig(
            provider="ollama", ollama_host=f"http://127.0.0.1:{server.getsockname()[1]}"))
        stop = time.perf_counter() + 0.3
        client.cancelled = lambda: time.perf_counter() > stop
        with pytest.raises(Cancelled):
            client.complete("s", "u")
        assert 0 < time.perf_counter() - stop < 2 and hung_up.wait(2)


def test_an_answer_is_stopped_when_it_is_enough(monkeypatch, ollama):
    _lines(monkeypatch, *({"message": {"content": "ab"}, "done": False} for _ in range(9)))
    ollama.enough = lambda text: len(text) > 4
    resp = ollama.complete("s", "u", schema={"type": "object"})
    assert resp.text == "ababab" and resp.tokens_out == 3


def test_the_model_says_how_sure_it_was_only_if_asked(monkeypatch, ollama):
    assert "logprobs" not in ollama.ollama_request("s", "u")
    ollama.odds, ollama.options = True, {"presence_penalty": 0}
    body = ollama.ollama_request("s", "u")
    assert body["logprobs"] is True
    assert body["options"]["presence_penalty"] == 0 == body["options"]["temperature"]
    odds = [{"token": t, "logprob": -0.1, "top_logprobs": []} for t in "ab"]
    _lines(monkeypatch, {"message": {"content": "a"}, "logprobs": odds[:1], "done": False},
           {**OLLAMA_OK, "message": {"content": "b"}, "logprobs": odds[1:]})
    assert ollama.complete("s", "u", schema=False).odds == odds


@pytest.mark.parametrize("last, says", [
    ({"error": "out of memory"}, "out of memory"),
    ({"message": {"content": " []}"}, "done": False}, "connection closed")])
def test_half_an_answer_is_not_used(monkeypatch, ollama, last, says):
    _lines(monkeypatch, {"message": {"content": '{"steps":'}, "done": False}, last)
    with pytest.raises(LLMError, match=says):
        ollama.complete("s", "u", schema=False)


@pytest.mark.parametrize("broken", [ConnectionResetError("reset"),
                                    http.client.IncompleteRead(b"")])
def test_a_broken_connection_is_reported(monkeypatch, ollama, broken):
    _server(monkeypatch, [broken])
    with pytest.raises(LLMError, match="Could not reach Ollama"):
        ollama.complete("s", "u")


def test_timeout_is_retried(monkeypatch, ollama):
    calls = {"n": 0}

    def urlopen(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("The read operation timed out")
        return _Resp(json.dumps(OLLAMA_OK).encode())

    _answer_with(monkeypatch, urlopen)
    assert ollama.complete("s", "u").text == '{"steps": []}' and calls["n"] == 2


def test_local_calls_are_never_budget_limited(monkeypatch):
    _server(monkeypatch, [dict(OLLAMA_OK)])
    client = LLMClient(LLMConfig(provider="ollama"), spent_usd=lambda: 999.0, budget_usd=1.0)
    assert client.complete("s", "u").text == '{"steps": []}'
