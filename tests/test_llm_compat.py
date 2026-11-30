"""
The Gemini provider (native API, free tier) and OpenAI-compatible servers.

No network: urllib's urlopen is replaced by a fake server.
"""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

from reflex.config import LLMConfig
from reflex.llm import client as client_mod
from reflex.llm.client import GEMINI_BASE_URL, LLMClient, LLMError

OK_REPLY = {"choices": [{"message": {"content": '{"steps": []}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 40}}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _server(monkeypatch, answers):
    """Fake urlopen: each item of ``answers`` is a dict (200) or an HTTP status code."""
    sent: list[dict] = []

    def urlopen(req, timeout=None):
        body = json.loads(req.data) if req.data else None
        sent.append({"url": req.full_url, "headers": dict(req.header_items()), "body": body})
        answer = answers.pop(0)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(req.full_url, answer, "error", {"Retry-After": "0"},
                                         io.BytesIO(b'{"error": "x"}'))
        return _Resp(json.dumps(answer).encode())

    monkeypatch.setattr(client_mod.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(client_mod.time, "sleep", lambda s: None)
    return sent


GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True},
                                                   {"text": '{"steps": []}'}]},
                             "finishReason": "STOP"}],
             "usageMetadata": {"promptTokenCount": 1200, "candidatesTokenCount": 30,
                               "thoughtsTokenCount": 0},
             "modelVersion": "gemini-test-flash-lite"}


@pytest.fixture
def gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    return LLMClient(LLMConfig(provider="gemini", gemini_model="gemini-test-flash-lite"))


def test_gemini_native_request(monkeypatch, gemini):
    sent = _server(monkeypatch, [dict(GEMINI_OK)])
    resp = gemini.complete("system", 'Request: "x"')
    req = sent[0]
    assert req["url"] == GEMINI_BASE_URL + "/models/gemini-test-flash-lite:generateContent"
    headers = {k.lower(): v for k, v in req["headers"].items()}
    assert headers["x-goog-api-key"] == "test-key-not-real"
    gen = req["body"]["generationConfig"]
    assert gen["responseMimeType"] == "application/json"
    assert gen["thinkingConfig"] == {"thinkingLevel": "minimal"}
    assert req["body"]["systemInstruction"]["parts"][0]["text"] == "system"
    assert resp.text == '{"steps": []}'  # thought parts are skipped
    assert resp.tokens_in == 1200 and resp.cost_usd == 0.0  # free tier
    assert gemini.describe() == "gemini:gemini-test-flash-lite"


def test_rate_limit_is_retried(monkeypatch, gemini):
    sent = _server(monkeypatch, [429, 429, dict(GEMINI_OK)])
    assert gemini.complete("s", "u").text == '{"steps": []}'
    assert len(sent) == 3


def test_rate_limit_gives_up_after_max_retries(monkeypatch, gemini):
    _server(monkeypatch, [429, 429, 429, 429])
    with pytest.raises(LLMError, match="429"):
        gemini.complete("s", "u")


def test_optional_fields_dropped_after_a_400(monkeypatch, gemini):
    sent = _server(monkeypatch, [400, dict(GEMINI_OK)])
    gemini.complete("s", "u")
    gen = sent[1]["body"]["generationConfig"]
    assert "thinkingConfig" not in gen and "responseMimeType" not in gen


@pytest.mark.parametrize("finish", ["MAX_TOKENS", "SAFETY"])
def test_gemini_bad_finish_raises(monkeypatch, gemini, finish):
    reply = {"candidates": [{"content": {"parts": [{"text": "{"}]}, "finishReason": finish}]}
    _server(monkeypatch, [reply])
    with pytest.raises(LLMError):
        gemini.complete("s", "u")


def test_null_usage_is_tolerated(monkeypatch):
    sent = _server(monkeypatch, [{"choices": [{"message": {"content": "{}"}}], "usage": None}])
    resp = LLMClient(LLMConfig(provider="openai_compat", model="m")).complete("s", "u")
    assert resp.tokens_in == 0 and resp.tokens_out == 0 and len(sent) == 1


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        LLMClient(LLMConfig(provider="gemini")).complete("s", "u")


def test_list_models(monkeypatch, gemini):
    _server(monkeypatch, [{"models": [
        {"name": "models/gemini-b", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embedder", "supportedGenerationMethods": ["embedContent"]},
        {"name": "models/gemini-a", "supportedGenerationMethods": ["generateContent"]}]}])
    assert gemini.list_models() == ["gemini-a", "gemini-b"]


def test_list_models_openai_compat(monkeypatch):
    _server(monkeypatch, [{"data": [{"id": "qwen"}, {"id": "llama"}]}])
    assert LLMClient(LLMConfig(provider="openai_compat")).list_models() == ["llama", "qwen"]


def test_ollama_defaults_unchanged(monkeypatch):
    sent = _server(monkeypatch, [dict(OK_REPLY)])
    LLMClient(LLMConfig(provider="openai_compat", model="qwen2.5:7b")).complete("s", "u")
    assert sent[0]["url"] == "http://localhost:11434/v1/chat/completions"
    assert "reasoning_effort" not in sent[0]["body"]


def test_anthropic_key_never_sent_to_other_servers(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "claude-key-not-real")
    monkeypatch.delenv("OPENAI_COMPAT_API_KEY", raising=False)
    sent = _server(monkeypatch, [dict(OK_REPLY)])
    LLMClient(LLMConfig(provider="openai_compat", model="m")).complete("s", "u")
    assert "Authorization" not in sent[0]["headers"]


def test_rate_limit_wait_is_reported_separately(monkeypatch, gemini):
    _server(monkeypatch, [429, dict(GEMINI_OK)])
    monkeypatch.setattr(client_mod, "_retry_after", lambda exc: 1.5)
    resp = gemini.complete("s", "u")
    assert resp.wait_ms == 1500.0


def test_timeout_is_retried(monkeypatch, gemini):
    calls = {"n": 0}

    def urlopen(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("The read operation timed out")
        return _Resp(json.dumps(GEMINI_OK).encode())

    monkeypatch.setattr(client_mod.urllib.request, "urlopen", urlopen)
    assert gemini.complete("s", "u").text == '{"steps": []}' and calls["n"] == 2
