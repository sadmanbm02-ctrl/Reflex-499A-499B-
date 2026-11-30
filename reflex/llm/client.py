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


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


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
        self._compat_plain = False  # True after a server rejected the optional fields

    @property
    def is_offline(self) -> bool:
        return self.provider == "offline"

    def describe(self) -> str:
        if self.is_offline:
            return "offline rule-based planner (no API key needed)"
        if self.provider == "gemini":
            return f"gemini:{self.config.gemini_model}"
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
        elif self.provider in ("openai_compat", "ollama", "openai", "gemini"):
            resp = self._openai_compat(system, user)
        else:
            raise LLMError(f"Unknown provider '{self.provider}' in reflex.toml")
        resp.latency_ms = (time.perf_counter() - start) * 1000
        self.calls += 1
        return resp

    # ------------------------------------------------------------------ #
    def _api_key(self, env_name: str | None = None) -> str | None:
        """Look for the key in the OS keyring first, then in the environment."""
        env_name = env_name or self.config.api_key_env
        try:
            import keyring  # type: ignore

            key = keyring.get_password("reflex", env_name)
            if key:
                return key
        except Exception:
            pass
        return os.environ.get(env_name)

    def _cost(self, tokens_in: int, tokens_out: int) -> float:
        cfg = self.config
        if self.provider == "gemini":  # free tier by default, so 0 unless prices are set
            return (tokens_in * cfg.gemini_usd_per_mtok_in
                    + tokens_out * cfg.gemini_usd_per_mtok_out) / 1_000_000
        return (tokens_in * cfg.usd_per_mtok_in + tokens_out * cfg.usd_per_mtok_out) / 1_000_000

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

    # ------------------------------------------------------------------ #
    # OpenAI-compatible servers: Ollama, Google Gemini, Groq, OpenRouter...
    # ------------------------------------------------------------------ #
    def compat_settings(self) -> tuple[str, str, str]:
        """(base URL, model, API-key variable) for the OpenAI-compatible path.

        ``provider = "gemini"`` is a preset: Google's OpenAI-compatible endpoint,
        the model in ``gemini_model`` and the key in GEMINI_API_KEY. Gemini's free
        tier needs no payment card (key from Google AI Studio).
        """
        cfg = self.config
        if self.provider == "gemini":
            return (cfg.base_url or GEMINI_BASE_URL).rstrip("/"), cfg.gemini_model, \
                "GEMINI_API_KEY"
        # Never send the Anthropic key to another server: the default key
        # variable is for Claude, so other servers read OPENAI_COMPAT_API_KEY
        # unless api_key_env names something else.
        key_env = cfg.api_key_env if cfg.api_key_env != "ANTHROPIC_API_KEY" \
            else "OPENAI_COMPAT_API_KEY"
        return (cfg.base_url or "http://localhost:11434/v1").rstrip("/"), cfg.model, key_env

    def compat_body(self, system: str, user: str) -> dict:
        """The chat-completions request body (also used by the tests)."""
        _, model, _ = self.compat_settings()
        body: dict = {
            "model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},  # the plan must be JSON
            "temperature": 0,
        }
        effort = self.config.reasoning_effort
        if not effort and self.provider == "gemini":
            effort = "low"  # short thinking; accepted by Gemini's Flash models
        if effort and not self._compat_plain:
            # Gemini: "none" or "low" keeps thinking short, which keeps R1 fast.
            body["reasoning_effort"] = effort
        if self._compat_plain:
            body.pop("response_format")
        return body

    def _compat_post(self, url: str, body: dict, key: str | None) -> dict:
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
            return json.loads(resp.read())

    def _openai_compat(self, system: str, user: str) -> LLMResponse:
        """Any server that speaks the OpenAI chat-completions format.

        Free tiers limit requests per minute. A 429 answer is retried after the
        wait the server asks for (or 2, 4, 8 s), at most ``max_retries`` times;
        the waiting time counts as network time, so it shows up in the timings.
        If a server rejects the optional fields (``reasoning_effort``,
        ``response_format``) with a 400, the call is repeated once without them.
        """
        base, model, key_env = self.compat_settings()
        key = self._api_key(key_env)
        if self.provider == "gemini" and not key:
            raise LLMError("Set GEMINI_API_KEY (a free key from Google AI Studio).")
        url = base + "/chat/completions"
        t0 = time.perf_counter()
        attempt = 0
        while True:
            try:
                data = self._compat_post(url, self.compat_body(system, user), key)
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300] if exc.fp else ""
                if exc.code == 429 and attempt < self.config.max_retries:
                    attempt += 1
                    wait = _retry_after(exc) or 2.0 ** attempt
                    time.sleep(min(wait, 60.0))
                    continue
                if exc.code == 400 and not self._compat_plain:
                    self._compat_plain = True  # drop optional fields from now on
                    continue
                raise LLMError(f"{base} answered HTTP {exc.code}: {detail}") from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                raise LLMError(f"Could not reach {base}: {exc}") from exc
        network_ms = (time.perf_counter() - t0) * 1000
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected reply from {base}: {str(data)[:200]}") from exc
        if choice.get("finish_reason") == "length":
            raise LLMError("The plan was cut off (length); raise [llm] max_tokens.")
        usage = data.get("usage") or {}  # some servers send null
        tin, tout = usage.get("prompt_tokens", 0) or 0, usage.get("completion_tokens", 0) or 0
        return LLMResponse(text, self.provider, model, tin, tout, self._cost(tin, tout),
                           network_ms=network_ms)

    def list_models(self) -> list[str]:
        """Model IDs the configured OpenAI-compatible server offers (``reflex models``)."""
        base, _, key_env = self.compat_settings()
        key = self._api_key(key_env)
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        req = urllib.request.Request(base + "/models", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300] if exc.fp else ""
            raise LLMError(f"{base} answered HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise LLMError(f"Could not list models at {base}: {exc}") from exc
        ids = [m.get("id", "") for m in data.get("data", [])]
        return sorted(i.removeprefix("models/") for i in ids if i)


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    """Seconds from a Retry-After header, if the server sent one."""
    try:
        return float(exc.headers.get("Retry-After", ""))
    except (TypeError, ValueError, AttributeError):
        return None
