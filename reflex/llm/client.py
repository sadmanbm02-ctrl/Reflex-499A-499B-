"""
Provider-agnostic model client (proposal Section 4.9 "Model access").

Reflex can talk to any model provider; which one is chosen in ``reflex.toml``:

    [llm]
    provider = "offline"        # default: built-in rule-based planner, no key, no network
    provider = "anthropic"      # Claude via the official Anthropic SDK (pip install anthropic)
    provider = "openai_compat"  # any OpenAI-compatible server: Ollama, Groq, OpenRouter...

Every call returns an ``LLMResponse`` with token counts, cost and the time
spent waiting on the network, so the episode log can report them separately
(Section 6.5: "network time logged separately").

Budget cap (Appendix A.4): once the total spend reaches ``budget_bdt``, hosted
calls are refused with ``BudgetExceeded``.

API keys are read from the OS keyring (``pip install keyring``) or from the
environment variable named in ``api_key_env`` - never from the repository.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from reflex.config import LLMConfig


class LLMError(RuntimeError):
    """A model call failed (network, auth, refusal, bad output...)."""


class BudgetExceeded(LLMError):
    """The configured spending cap has been reached."""


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0  # whole call
    network_ms: float = 0.0  # time spent waiting on a remote server
    cache_read_tokens: int = 0  # input tokens served from the prompt cache


def cfg_in(config: LLMConfig) -> float:
    """Price of one fresh input token in USD."""
    return config.usd_per_mtok_in / 1_000_000


class LLMClient:
    """Sends one (system, user) prompt and returns the text reply."""

    def __init__(self, config: LLMConfig, spent_usd: Callable[[], float] | None = None,
                 budget_usd: float | None = None):
        self.config = config
        self.provider = config.provider
        self._spent_usd = spent_usd or (lambda: 0.0)
        self.budget_usd = budget_usd
        self.calls = 0
        self._sdk = None  # Anthropic SDK client, created on first use and reused
        self._sdk_module = None

    @property
    def is_offline(self) -> bool:
        return self.provider == "offline"

    def describe(self) -> str:
        if self.is_offline:
            return "offline rule-based planner (no API key needed)"
        return f"{self.provider}:{self.config.model}"

    # ------------------------------------------------------------------ #
    def complete(self, system: str, user: str,
                 offline: Callable[[str, str], LLMResponse] | None = None) -> LLMResponse:
        """One model call. Raises LLMError on failure.

        ``offline`` replaces the rule-based planner in offline mode; the B2
        baseline uses it to emulate a step-by-step model.
        """
        if not self.is_offline and self.budget_usd is not None:
            if self._spent_usd() >= self.budget_usd:
                raise BudgetExceeded("Model budget cap reached; calls are refused (reflex.toml).")
        start = time.perf_counter()
        if self.provider == "offline":
            from reflex.llm.offline import OfflinePlanner

            resp = (offline or OfflinePlanner().complete)(system, user)
            if self.config.offline_delay_ms > 0:
                # Benchmark option: pretend each call waits this long on a remote
                # model, so latency comparisons include a realistic model cost.
                time.sleep(self.config.offline_delay_ms / 1000)
                resp.network_ms = self.config.offline_delay_ms
        elif self.provider == "anthropic":
            resp = self._anthropic(system, user)
        elif self.provider in ("openai_compat", "ollama", "openai"):
            resp = self._openai_compat(system, user)
        else:
            raise LLMError(f"Unknown provider '{self.provider}' in reflex.toml")
        resp.latency_ms = (time.perf_counter() - start) * 1000
        self.calls += 1
        return resp

    # ------------------------------------------------------------------ #
    def _api_key(self) -> str | None:
        """Look for the key in the OS keyring first, then in the environment."""
        try:
            import keyring  # type: ignore

            key = keyring.get_password("reflex", self.config.api_key_env)
            if key:
                return key
        except Exception:
            pass
        return os.environ.get(self.config.api_key_env)

    def _cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.config.usd_per_mtok_in
                + tokens_out * self.config.usd_per_mtok_out) / 1_000_000

    def _anthropic_sdk(self):
        """Create the SDK client once and reuse it.

        Reusing one client keeps its HTTPS connection open between calls, so
        only the first request pays for the TCP and TLS handshake.
        """
        if self._sdk is None:
            try:
                import anthropic  # type: ignore
            except ImportError as exc:
                raise LLMError("pip install anthropic   (needed for provider = 'anthropic')"
                               ) from exc
            key = self._api_key()
            self._sdk_module = anthropic
            self._sdk = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        return self._sdk

    def anthropic_request(self, system: str, user: str) -> dict:
        """The keyword arguments of one planning request (also used by the tests).

        Latency choices for rung R1:
        * a fast model (``claude-haiku-5-5`` by default) at low effort;
        * thinking off where the model allows it, because the plan is short JSON;
        * the system prompt (instructions + tool catalogue) is identical on every
          call, so it is marked for prompt caching: after the first call the
          model reads it from the cache, which is faster and costs 10% of the
          normal input price.
        """
        cfg = self.config
        kwargs: dict = {
            "model": cfg.model,
            "max_tokens": cfg.max_tokens,
            "system": [{"type": "text", "text": system,
                        **({"cache_control": {"type": "ephemeral"}} if cfg.prompt_cache
                           else {})}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": cfg.effort},
            "timeout": cfg.timeout_s,
        }
        if cfg.thinking in ("disabled", "adaptive"):
            kwargs["thinking"] = {"type": cfg.thinking}
        if cfg.server_fallback:
            # On a policy refusal the API re-runs the request on a fallback model
            # inside the same call. Not every model has one (Haiku 5.5 does not).
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
        return kwargs

    def _anthropic(self, system: str, user: str) -> LLMResponse:
        """Claude through the official Anthropic Python SDK."""
        client = self._anthropic_sdk()
        anthropic = self._sdk_module
        kwargs = self.anthropic_request(system, user)
        create = client.beta.messages.create if "betas" in kwargs else client.messages.create
        t0 = time.perf_counter()
        try:
            msg = create(**kwargs)
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"Could not reach the Anthropic API: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        network_ms = (time.perf_counter() - t0) * 1000
        if msg.stop_reason == "refusal":
            raise LLMError("The model declined this request.")
        if msg.stop_reason == "max_tokens":
            raise LLMError("The plan was cut off (max_tokens); raise [llm] max_tokens.")
        # Read blocks by type: a reply can also contain thinking blocks.
        text = "".join(block.text for block in msg.content if block.type == "text")
        usage = msg.usage
        fresh = usage.input_tokens
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        tout = usage.output_tokens
        # Cached input is billed at 0.1x (read) and 1.25x (5-minute write).
        cost = (fresh + 0.1 * cache_read + 1.25 * cache_write) * cfg_in(self.config) \
            + tout * self.config.usd_per_mtok_out / 1_000_000
        return LLMResponse(text, "anthropic", msg.model, fresh + cache_read + cache_write, tout,
                           cost, network_ms=network_ms, cache_read_tokens=cache_read)

    def _openai_compat(self, system: str, user: str) -> LLMResponse:
        """Any server that speaks the OpenAI chat-completions format (e.g. Ollama)."""
        base = (self.config.base_url or "http://localhost:11434/v1").rstrip("/")
        body = json.dumps({
            "model": self.config.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }).encode()
        headers = {"Content-Type": "application/json"}
        key = self._api_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        req = urllib.request.Request(base + "/chat/completions", data=body, headers=headers)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                data = json.loads(resp.read())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise LLMError(f"Could not reach {base}: {exc}") from exc
        network_ms = (time.perf_counter() - t0) * 1000
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        tin, tout = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        return LLMResponse(text, self.provider, self.config.model, tin, tout,
                           self._cost(tin, tout), network_ms=network_ms)
