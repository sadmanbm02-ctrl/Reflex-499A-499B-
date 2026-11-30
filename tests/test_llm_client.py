"""
The Anthropic request is built for low latency (proposal Section 4.3, R1).

No network: a fake ``anthropic`` module records what the client sends.
"""

from __future__ import annotations

import sys
import types

import pytest

from reflex.config import LLMConfig
from reflex.core.planner import Planner
from reflex.llm.client import LLMClient, LLMError


class _Block:
    def __init__(self, type_, text=""):
        self.type, self.text = type_, text


class _Usage:
    input_tokens, output_tokens = 40, 60
    cache_read_input_tokens, cache_creation_input_tokens = 3000, 0


class _Message:
    def __init__(self, stop_reason="end_turn"):
        self.stop_reason = stop_reason
        self.model = "claude-haiku-5-5"
        # A thinking block first: the client must read text blocks by type.
        self.content = [_Block("thinking"), _Block("text", '{"steps": []}')]
        self.usage = _Usage()


def _fake_sdk(monkeypatch, stop_reason="end_turn"):
    sent: list[dict] = []
    created: list[object] = []

    class Messages:
        def create(self, **kwargs):
            sent.append(kwargs)
            return _Message(stop_reason)

    class Anthropic:
        def __init__(self, **kwargs):
            created.append(self)
            self.messages = Messages()
            self.beta = types.SimpleNamespace(messages=Messages())

    mod = types.ModuleType("anthropic")
    mod.Anthropic = Anthropic
    mod.APIConnectionError = type("APIConnectionError", (Exception,), {})
    mod.APIStatusError = type("APIStatusError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "anthropic", mod)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return sent, created


def test_r1_request_is_fast_and_cached(monkeypatch):
    sent, created = _fake_sdk(monkeypatch)
    client = LLMClient(LLMConfig(provider="anthropic"))
    client.complete("system prompt", "Request: \"x\"")
    client.complete("system prompt", "Request: \"y\"")

    assert len(created) == 1, "the SDK client (and its connection) is reused"
    req = sent[0]
    assert req["model"] == "claude-haiku-5-5"
    assert req["output_config"] == {"effort": "low"}
    assert req["thinking"] == {"type": "disabled"}
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "betas" not in req and "fallbacks" not in req  # Haiku 5.5 has no fallback


def test_usage_and_cost_include_cached_tokens(monkeypatch):
    _fake_sdk(monkeypatch)
    resp = LLMClient(LLMConfig(provider="anthropic")).complete("s", "u")
    assert resp.text == '{"steps": []}'
    assert resp.tokens_in == 3040 and resp.cache_read_tokens == 3000
    expected = (40 + 0.1 * 3000) * 0.10 / 1e6 + 60 * 0.50 / 1e6
    assert resp.cost_usd == pytest.approx(expected)


def test_fallback_only_when_enabled(monkeypatch):
    sent, _ = _fake_sdk(monkeypatch)
    cfg = LLMConfig(provider="anthropic", model="claude-opus-5-5", thinking="adaptive",
                    server_fallback=True)
    LLMClient(cfg).complete("s", "u")
    assert sent[0]["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent[0]["fallbacks"] == "default"
    assert sent[0]["thinking"] == {"type": "adaptive"}


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_bad_stop_reasons_raise(monkeypatch, reason):
    _fake_sdk(monkeypatch, stop_reason=reason)
    with pytest.raises(LLMError):
        LLMClient(LLMConfig(provider="anthropic")).complete("s", "u")


def test_offline_delay_is_counted_as_network_time():
    client = LLMClient(LLMConfig(provider="offline", offline_delay_ms=30))
    resp = client.complete("s", 'Request: "Set the volume to 30%"')
    assert resp.network_ms == 30 and resp.latency_ms >= 30


def test_catalogue_prompt_is_compact():
    system = Planner(LLMClient(LLMConfig()), "linux").system_prompt()
    assert '", "' not in system.split("Tool catalogue (JSON):")[1]  # no padding spaces
