"""
Provider-agnostic model client (proposal Section 4.9 "Model access").

Reflex plans with a model that runs on the user's own computer; which provider
is chosen in ``reflex.toml``:

    [llm]
    provider = "ollama"         # local Qwen3 through Ollama: no key, no cloud, no cost
    provider = "auto"           # ollama if it is running, otherwise the offline planner
    provider = "offline"        # built-in rule-based planner, no model at all (CI, tests)
    provider = "openai_compat"  # another local OpenAI-compatible server (llama.cpp, LM Studio)
    provider = "anthropic"      # optional hosted Claude, kept for comparison only

Every call returns an ``LLMResponse`` with token counts, cost and timing. For a
local model the time is split into loading the model, reading the prompt and
generating the plan; a hosted model's network wait is reported separately
(Section 6.5: "network time logged separately").

Budget cap (Appendix A.4): once the total spend reaches ``budget_bdt``, hosted
calls are refused with ``BudgetExceeded``. Local calls cost nothing.

A hosted provider's API key is read from the OS keyring (``pip install keyring``)
or from the environment variable named in ``api_key_env`` - never from the
repository. The default setup needs no key at all.
"""

from __future__ import annotations

# urllib.request and http.client are imported where they are used: a learned request never
# talks to a model, and they would cost it 40 ms.
import base64
import contextlib
import functools
import json
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from reflex.config import LLMConfig
from reflex.core.context import Cancelled

KNOWN = ("qwen3.5:9b", "qwen3:8b", "qwen3:4b")  # tried with Reflex, the best first

if TYPE_CHECKING:
    import urllib.error
    import urllib.request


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
    wait_ms: float = 0.0  # time spent waiting out rate limits (HTTP 429), not model time
    # Local model only (Ollama reports these): loading the weights into GPU memory,
    # reading the prompt, and generating the reply.
    load_ms: float = 0.0
    prompt_eval_ms: float = 0.0
    generate_ms: float = 0.0
    calls: int = 1
    odds: list[dict] = field(default_factory=list)  # of every token, if the caller asked

    def with_costs_of(self, earlier: LLMResponse) -> LLMResponse:
        """This reply, with what the call before it cost added: the user waited for both."""
        costs = ("tokens_in", "tokens_out", "cost_usd", "latency_ms", "network_ms", "wait_ms",
                 "cache_read_tokens", "load_ms", "prompt_eval_ms", "generate_ms", "calls")
        return replace(self, **{c: getattr(self, c) + getattr(earlier, c) for c in costs})


def _strip_think(text: str) -> str:
    """Remove a ``<think>...</think>`` block, so reasoning text can never be mistaken
    for the plan (a model that thinks may put braces inside it)."""
    end = text.rfind("</think>")
    return text[end + len("</think>"):] if end >= 0 else text


def cfg_in(config: LLMConfig) -> float:
    """Price of one fresh input token in USD."""
    return config.usd_per_mtok_in / 1_000_000


class LLMClient:
    """Sends one (system, user) prompt and returns the text reply."""

    def __init__(self, config: LLMConfig, spent_usd: Callable[[], float] | None = None,
                 budget_usd: float | None = None):
        self.config = config
        self._note = ""
        self._spent_usd = spent_usd or (lambda: 0.0)
        self.budget_usd = budget_usd
        self.calls = 0
        self._sdk = None  # Anthropic SDK client, created on first use and reused
        self._sdk_module = None
        self._compat_plain = False  # True after a server rejected the optional fields
        self._waited_ms = 0.0  # time spent in HTTP 429/5xx retry waits during the current call
        self.cancelled: Callable[[], bool] = lambda: False  # the router sets it: Stop was pressed
        # Gets the answer so far (Ollama); True stops the model there and keeps what it wrote.
        self.enough: Callable[[str], bool] | None = None
        self.odds = False  # True: the reply says how sure the model was of each token (Ollama)
        self.options: dict = {}  # of Ollama, in place of what the model came with

    @functools.cached_property
    def provider(self) -> str:
        """"auto" looks for Ollama at the first use: a learned request never needs to know."""
        if self.config.provider != "auto":
            return self.config.provider
        ok, why = self.ollama_status()
        if not ok:
            self._note = f"local model not available, using the offline planner: {why}"
        return "ollama" if ok else "offline"

    @property
    def note(self) -> str:
        """What the user should know about the model, e.g. why "auto" chose the offline planner."""
        return self._note if self.provider else ""

    @note.setter
    def note(self, text: str) -> None:
        self._note = text

    @property
    def is_offline(self) -> bool:
        return self.provider == "offline"

    @property
    def is_local(self) -> bool:
        return self.provider in ("ollama", "openai_compat")

    def describe(self) -> str:
        if self.is_offline:
            return "offline rule-based planner (no model)"
        if self.provider == "ollama":
            return f"ollama:{self.config.ollama_model} (local)"
        return f"{self.provider}:{self.config.model}"

    # ------------------------------------------------------------------ #
    def complete(self, system: str, user: str,
                 offline: Callable[[str, str], LLMResponse] | None = None,
                 schema: dict | None = None,
                 image: bytes | list[bytes] | None = None) -> LLMResponse:
        """One model call. Raises LLMError on failure.

        ``offline`` replaces the rule-based planner in offline mode; the B2
        baseline uses it to emulate a step-by-step model. ``schema`` is the JSON
        Schema the reply must follow (schema-constrained decoding); only the
        ollama provider can enforce it. ``schema=False`` asks for plain text.
        ``image`` is a picture, or several, for a local vision model (ollama only).
        """
        if self.provider == "anthropic" and self.budget_usd is not None:
            if self._spent_usd() >= self.budget_usd:
                raise BudgetExceeded("Model budget cap reached; calls are refused (reflex.toml).")
        if image and self.provider != "ollama":
            raise LLMError("Pictures go only to a local vision model (provider = 'ollama').")
        start = time.perf_counter()
        self._waited_ms = 0.0
        if self.provider == "offline":
            from reflex.llm.offline import OfflinePlanner

            resp = (offline or OfflinePlanner().complete)(system, user)
            if self.config.offline_delay_ms > 0:
                # Benchmark option: pretend each call waits this long on a remote
                # model, so latency comparisons include a realistic model cost.
                time.sleep(self.config.offline_delay_ms / 1000)
                resp.network_ms = self.config.offline_delay_ms
        elif self.provider == "ollama":
            resp = self._ollama(system, user, schema, image)
        elif self.provider == "anthropic":
            resp = self._anthropic(system, user)
        elif self.provider == "openai_compat":
            resp = self._openai_compat(system, user, schema)
        else:
            raise LLMError(f"Unknown provider '{self.provider}' in reflex.toml")
        resp.latency_ms = (time.perf_counter() - start) * 1000
        if self._waited_ms:
            # Retry waits are not model time: report them separately so they do
            # not inflate network time.
            resp.wait_ms = round(self._waited_ms, 2)
            resp.network_ms = max(resp.network_ms - self._waited_ms, 0.0)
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
        if self.is_local:  # runs on this computer: no cost
            return 0.0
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
    # HTTP helpers shared by Ollama and OpenAI-compatible servers
    # ------------------------------------------------------------------ #
    def _request_json(self, url: str, headers: dict, body: dict | None = None,
                      timeout: float | None = None, retries: int | None = None,
                      stoppable: bool = False) -> dict:
        """GET (no body) or POST JSON. A busy server answers 429 or 5xx, so those
        answers are retried after the wait the server asks for (or 2, 4, 8 s), and
        a timed-out call is tried again, at most ``max_retries`` times in all.
        Other errors are raised."""
        import urllib.error
        import urllib.request

        attempt = 0
        timeout = self.config.timeout_s if timeout is None else timeout
        retries = self.config.max_retries if retries is None else retries
        while True:
            data = json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(url, data=data,
                                         headers={"Content-Type": "application/json", **headers})
            try:
                with (self._hangs_up_on_stop(req) if stoppable else contextlib.nullcontext(),
                      local_urlopen(req, timeout) as resp):
                    if not (body or {}).get("stream"):
                        return json.loads(resp.read())
                    # The time limit is for each line, so a long answer is not taken for a
                    # server that hangs.
                    last, text, pieces, odds = {}, "", 0, []
                    for line in resp:
                        if self.cancelled():  # closing the connection stops the model too
                            raise Cancelled
                        last = json.loads(line)
                        text += (last.get("message") or {}).get("content") or ""
                        odds += last.get("logprobs") or []
                        pieces += 1
                        if self.enough and self.enough(text):
                            last |= {"done": True, "eval_count": pieces}
                            break
                return {**last, "message": {"content": text}, "logprobs": odds}
            except TimeoutError:
                # A server sometimes stops answering. The time spent is real
                # latency (it stays in the call's time); try again if allowed.
                if attempt < retries:
                    attempt += 1
                    continue
                raise
            except urllib.error.HTTPError as exc:
                # 429 = rate limit; 500/502/503/504 = the server is briefly
                # overloaded. Both are worth a retry.
                if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                    attempt += 1
                    wait = min(_retry_after(exc) or 2.0 ** attempt, 60.0)
                    time.sleep(wait)
                    self._waited_ms += wait * 1000
                    continue
                raise

    @contextlib.contextmanager
    def _hangs_up_on_stop(self, request: urllib.request.Request):
        """A plan comes in one piece, so nobody can look for a stop while the model thinks.
        This thread does, and closes the connection: the waiting ends and the model stops."""
        import socket

        over = threading.Event()

        def watch() -> None:
            while not over.wait(0.05):
                line = getattr(getattr(request, "connection", None), "sock", None)
                if line and self.cancelled():
                    with contextlib.suppress(OSError):  # the answer came a moment ago
                        line.shutdown(socket.SHUT_RDWR)
                    return

        threading.Thread(target=watch, daemon=True).start()
        try:
            yield
        finally:
            over.set()

    def _post_with_fallback(self, url: str, headers: dict, make_body, server: str) -> dict:
        """POST ``make_body()``. If the server rejects the optional fields (JSON mode,
        thinking settings) with a 400, repeat once without them."""
        import http.client
        import urllib.error

        while True:
            try:
                return self._request_json(url, headers, make_body(), stoppable=True)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300] if exc.fp else ""
                if exc.code == 400 and not self._compat_plain:
                    self._compat_plain = True  # drop optional fields from now on
                    self.note = f"{server} rejected the optional fields ({detail[:120]}); " \
                                "continuing in plain mode"
                    continue
                raise LLMError(f"{server} answered HTTP {exc.code}: {detail}") from exc
            except (OSError, http.client.HTTPException) as exc:  # also a broken connection
                if self.cancelled():
                    raise Cancelled from None
                raise LLMError(f"Could not reach {server}: {exc}") from exc

    # ------------------------------------------------------------------ #
    # Local model through Ollama's native API (the main provider)
    # ------------------------------------------------------------------ #
    def ollama_request(self, system: str, user: str, schema: dict | None = None) -> dict:
        """The ``/api/chat`` request body of one planning call (also used by the tests).

        Why the native API and not the OpenAI-style one: only the native API lets
        Reflex set the context window, switch Qwen3's thinking off, keep the model
        loaded and pass a schema as the output grammar.
        """
        cfg = self.config
        body: dict = {
            "model": cfg.ollama_model,
            # plain text can be long; for a plan it costs 1-3%
            "stream": schema is False or self.enough is not None,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "options": {"temperature": 0, "seed": cfg.ollama_seed,
                        "num_ctx": cfg.ollama_num_ctx, "num_predict": cfg.max_tokens,
                        **self.options},
            "keep_alive": cfg.ollama_keep_alive,
        }
        if self.odds:  # a tenth more time: Ollama sorts all its words for every one it writes
            body |= {"logprobs": True, "top_logprobs": 8}
        if not self._compat_plain:
            body["think"] = cfg.ollama_think
            if schema and cfg.ollama_constrain:
                body["format"] = schema
            elif cfg.ollama_constrain and schema is not False:
                body["format"] = "json"  # no schema for this call: at least valid JSON
        return body

    def _ollama_url(self, path: str) -> str:
        return (self.config.base_url or self.config.ollama_host).rstrip("/") + path

    def _ollama(self, system: str, user: str, schema: dict | None = None,
                image: bytes | list[bytes] | None = None) -> LLMResponse:
        url = self._ollama_url("/api/chat")

        def body() -> dict:
            request = self.ollama_request(system, user, schema)
            if image:
                request["messages"][-1]["images"] = [
                    base64.b64encode(p).decode()
                    for p in (image if isinstance(image, list) else [image])]
            return request

        t0 = time.perf_counter()
        data = self._post_with_fallback(url, {}, body, "Ollama")
        server_ms = (time.perf_counter() - t0) * 1000
        msg = data.get("message") or {}
        text = _strip_think(msg.get("content") or "")
        if not data.get("done"):
            if self.cancelled():
                raise Cancelled
            raise LLMError("Ollama stopped before its answer was complete: "
                           f"{data.get('error') or 'the connection closed'}")
        if data.get("done_reason") == "length":
            raise LLMError("The plan was cut off (length); raise [llm] max_tokens "
                           "or ollama_num_ctx.")
        if not text.strip():
            raise LLMError("Ollama returned an empty reply.")
        tin, tout = data.get("prompt_eval_count", 0) or 0, data.get("eval_count", 0) or 0
        # The model runs on this computer: nothing crosses a network, so network_ms
        # stays 0. Loading the model into GPU memory is reported on its own.
        return LLMResponse(text, "ollama", data.get("model", self.config.ollama_model), tin, tout,
                           0.0, latency_ms=server_ms,
                           load_ms=round((data.get("load_duration", 0) or 0) / 1e6, 2),
                           prompt_eval_ms=round(
                               (data.get("prompt_eval_duration", 0) or 0) / 1e6, 2),
                           generate_ms=round((data.get("eval_duration", 0) or 0) / 1e6, 2),
                           odds=data.get("logprobs") or [])

    def ollama_status(self) -> tuple[bool, str]:
        """Is the local server up, and has it got the configured model? (ok, explanation)"""
        model = self.config.ollama_model
        try:
            data = self._request_json(self._ollama_url("/api/tags"), {}, timeout=1.5, retries=0)
        except (OSError, ValueError):  # URLError and TimeoutError are OSErrors
            return False, (f"Ollama is not running at {self.config.ollama_host} "
                           "(install it from https://ollama.com, then start it)")
        have = {m.get("name", "") for m in data.get("models", [])}
        if self.config.provider == "auto" and not {model, f"{model}:latest"} & have:
            # a smaller computer, or one set up for an older Reflex
            model = self.config.ollama_model = next((m for m in KNOWN if m in have), model)
        if model in have or f"{model}:latest" in have:
            return True, f"{model} is ready"
        return False, f"Ollama is running but '{model}' is not downloaded: ollama pull {model}"

    def can_see(self) -> bool:
        """Is the configured model installed in Ollama, and does it read pictures?"""
        try:
            about = self._request_json(self._ollama_url("/api/show"), {},
                                       {"model": self.config.ollama_model}, timeout=1.5, retries=0)
        except (OSError, ValueError):  # not installed is an HTTP error, an OSError
            return False
        return "vision" in (about.get("capabilities") or [])

    def warm_up(self, system: str) -> dict:
        """Load the model into GPU memory and pre-read the fixed system prompt.

        The first call after a start pays for loading the weights; this pays it
        once, up front, so planning latency is measured without it. Ollama keeps
        the processed system prompt, so later requests only read the new part.
        Returns the timings; it is not counted as a planning call.
        """
        if self.provider != "ollama":
            return {}
        cfg = self.config
        url, timeout = self._ollama_url("/api/chat"), max(cfg.timeout_s, 180.0)
        body = self.ollama_request(system, 'Request: "warm-up"')
        body["options"]["num_predict"] = 1
        # Qwen3.5 can go back only to a place the server saved, a few tokens before the end of a
        # prompt. The system prompt alone puts that place where all requests begin to differ
        # ("think": false would add an empty thinking block after it): 120 ms instead of 400.
        alone = {**body, "messages": body["messages"][:1], "think": True}
        alone.pop("format", None)
        import urllib.error

        t0 = time.perf_counter()
        try:
            data = self._request_json(url, {}, alone, timeout=timeout, retries=0)
        except urllib.error.HTTPError:  # a model that cannot think, or needs a user message
            data = self._request_json(url, {}, body, timeout=timeout)
        return {"model": cfg.ollama_model,
                "load_ms": round((data.get("load_duration", 0) or 0) / 1e6, 1),
                "prompt_tokens": data.get("prompt_eval_count", 0) or 0,
                "total_ms": round((time.perf_counter() - t0) * 1000, 1)}

    # ------------------------------------------------------------------ #
    # OpenAI-compatible servers: llama.cpp, LM Studio, vLLM...
    # ------------------------------------------------------------------ #
    def compat_settings(self) -> tuple[str, str, str]:
        """(base URL, model, API-key variable) for the OpenAI-compatible path."""
        cfg = self.config
        # Never send the Anthropic key to another server: the default key
        # variable is for Claude, so other servers read OPENAI_COMPAT_API_KEY
        # unless api_key_env names something else.
        key_env = cfg.api_key_env if cfg.api_key_env != "ANTHROPIC_API_KEY" \
            else "OPENAI_COMPAT_API_KEY"
        return (cfg.base_url or "http://127.0.0.1:11434/v1").rstrip("/"), cfg.model, key_env

    def compat_body(self, system: str, user: str) -> dict:
        """The chat-completions request body (also used by the tests)."""
        _, model, _ = self.compat_settings()
        body: dict = {
            "model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": 0,
        }
        if not self._compat_plain:
            body["response_format"] = {"type": "json_object"}  # the plan must be JSON
            if self.config.reasoning_effort:
                body["reasoning_effort"] = self.config.reasoning_effort
        return body

    def _openai_compat(self, system: str, user: str,
                       schema: dict | None = None) -> LLMResponse:
        """Any server that speaks the OpenAI chat-completions format."""
        base, model, key_env = self.compat_settings()
        key = self._api_key(key_env)
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        t0 = time.perf_counter()
        def body() -> dict:
            request = self.compat_body(system, user)
            if schema is False:  # plain text wanted (ai.ask), not a JSON plan
                request.pop("response_format", None)
            return request

        data = self._post_with_fallback(base + "/chat/completions", headers, body, base)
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

    # ------------------------------------------------------------------ #
    def list_models(self) -> list[str]:
        """Models the server offers (``reflex models``): the ones Ollama has downloaded."""
        import urllib.error

        try:
            if self.provider == "ollama":
                data = self._request_json(self._ollama_url("/api/tags"), {})
                return sorted(m.get("name", "") for m in data.get("models", []) if m.get("name"))
            base, _, key_env = self.compat_settings()
            key = self._api_key(key_env)
            data = self._request_json(base + "/models",
                                      {"Authorization": f"Bearer {key}"} if key else {})
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300] if exc.fp else ""
            raise LLMError(f"HTTP {exc.code} while listing models: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise LLMError(f"Could not list models: {exc}") from exc
        ids = [m.get("id", "") for m in data.get("data", [])]
        return sorted(i.removeprefix("models/") for i in ids if i)


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    """Seconds from a Retry-After header, if the server sent one."""
    try:
        return float(exc.headers.get("Retry-After", ""))
    except (TypeError, ValueError, AttributeError):
        return None


def is_here(url: str) -> bool:
    """Is this server on this computer? Pictures and papers go nowhere else."""
    return urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1")


@functools.cache
def _local(secure: bool):
    """For a server on this computer: no proxy, no certificates to load when it speaks plain http
    (15 ms at the first request), and the request knows its connection, so Stop can close it."""
    import http.client
    import urllib.request

    class Handler(urllib.request.HTTPHandler):
        def http_open(self, req):
            def connect(host, **options):
                req.connection = http.client.HTTPConnection(host, **options)
                return req.connection

            return self.do_open(connect, req)

    opener = urllib.request.OpenerDirector()
    for handler in (Handler, urllib.request.HTTPErrorProcessor,
                    urllib.request.HTTPDefaultErrorHandler,
                    *([urllib.request.HTTPSHandler] if secure else [])):
        opener.add_handler(handler())
    return opener


def local_urlopen(request: urllib.request.Request, timeout: float):
    """urlopen, but a server on this computer is never reached through a proxy: the request
    (and for rung R3 the picture of the screen) would leave the machine."""
    import urllib.request

    if is_here(request.full_url):
        return _local(request.type == "https").open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)
