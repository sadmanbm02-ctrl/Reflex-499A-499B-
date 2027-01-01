"""
Configuration loading (proposal Appendix A.4 "Configuration defaults").

Settings come from ``reflex.toml``. We look for it in this order:

1. the path given with ``reflex --config FILE``
2. the ``REFLEX_CONFIG`` environment variable
3. ``./reflex.toml`` (the repository root when you run from source)
4. ``~/.reflex/reflex.toml``

Anything missing falls back to the defaults below, so Reflex also works
with no config file at all.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class LLMConfig:
    """Which model provider the planner (rung R1) talks to."""

    # "ollama"    - a local open-weight model (Qwen3) served on this machine by Ollama:
    #               no API key, no cloud, no cost (the main provider of Reflex)
    # "auto"      - "ollama" if the local server is running and has the model, otherwise
    #               the offline planner (what reflex.toml ships with)
    # "offline"   - built-in rule-based planner, no model at all (the code default; CI)
    # "openai_compat" - any other local OpenAI-compatible server (llama.cpp, LM Studio, vLLM)
    # "anthropic" - optional hosted Claude, kept only for comparison; no result uses it
    provider: str = "offline"
    # The settings from here down to ``prompt_cache`` and the two prices belong to the
    # optional hosted provider ("anthropic"): R1 is "one fast-model call" (proposal
    # Figure 2), so its planner model is the fast Haiku tier. The local model has its
    # own ``ollama_*`` settings further down.
    model: str = "claude-haiku-5-5"
    strong_model: str = "claude-opus-5-5"
    effort: str = "low"  # Anthropic effort level; low keeps R1 fast and cheap
    # "disabled" turns thinking off (fastest; accepted by Haiku 5.5 at effort
    # low/medium/high). Use "adaptive" for models where thinking cannot be
    # turned off, such as Opus 5.5. "" sends nothing (the model's default).
    thinking: str = "disabled"
    prompt_cache: bool = True  # cache the fixed system prompt (instructions + catalogue)
    server_fallback: bool = False  # refusal fallback; not available for Haiku 5.5
    base_url: str = ""  # only used by openai_compat, e.g. http://localhost:11434/v1
    api_key_env: str = "ANTHROPIC_API_KEY"  # env var holding the key
    max_tokens: int = 4000
    # A plan is short: a call this slow is retried (see max_retries). A plain-text answer from
    # Ollama may take longer, as long as it is never silent for this long.
    timeout_s: float = 30.0
    # Prices used for cost tracking (USD per million tokens), Haiku 5.5 rates
    # for prompts of 100K tokens or fewer. Change them with the model.
    usd_per_mtok_in: float = 0.10
    usd_per_mtok_out: float = 0.50
    # OpenAI-compatible servers (Ollama, ...): "reasoning_effort" for models
    # that think ("" sends nothing).
    reasoning_effort: str = ""
    # How often a timed-out or briefly overloaded call (HTTP 429/5xx) is retried.
    max_retries: int = 3
    # provider = "ollama": a local model served by Ollama (https://ollama.com).
    # Everything runs on this computer: no key, no network, no cost.
    ollama_model: str = "qwen3.5:9b"
    # rung R3 looks at the screen with this one; it must run on this computer
    vision_model: str = "lfm3-vl:2b"
    # files.to_table reads photos and scans with this one if ollama_model cannot see
    paper_model: str = "qwen3.5:9b"
    # Tool Forge writes new tools with this one if it is installed ("" = ollama_model)
    forge_model: str = "nemotron-3.5-bolt:e4b"
    ollama_host: str = "http://127.0.0.1:11434"
    # Context window. It must stay the same for every call: Ollama reloads the
    # model when it changes. It has to hold the planner prompt (instructions +
    # tool catalogue, about 4K tokens) plus the state summary and the reply.
    ollama_num_ctx: int = 8192
    # Qwen3 "thinking" off: the plan is short JSON and thinking only adds seconds.
    ollama_think: bool = False
    ollama_keep_alive: str = "30m"  # keep the model in GPU memory between requests
    ollama_seed: int = 7  # with temperature 0: the same request gives the same plan
    # Schema-constrained decoding (reflex/llm/grammar.py): the server may only
    # produce plans that fit our tool catalogue. Turn it off to measure what it adds
    # (then no output format is requested at all and the model only follows the prompt).
    ollama_constrain: bool = True
    # Benchmark only: make each offline planning call wait this many ms, as if
    # a remote model answered. 0 = no delay (the default).
    offline_delay_ms: float = 0.0


@dataclass
class Config:
    """All Reflex settings in one object."""

    # Where the SQLite database, trash and logs live.
    data_dir: Path = field(default_factory=lambda: Path.home() / ".reflex")

    # --- thresholds from Appendix A.4 ---
    skill_match_threshold: float = 0.82  # cosine (or fuzzy) similarity for R0
    matcher: str = "lexical"  # "lexical" (RapidFuzz/difflib) or "embeddings" (MiniLM)
    a11y_node_cap: int = 150  # max accessibility-tree nodes shown at R2
    repair_attempts: int = 1  # one repair call, then escalate or stop
    demotion_failures: int = 2  # consecutive failed replays before demotion
    forge_trust_uses: int = 3  # forged tools stay in Confirm until 3 verified uses
    killswitch_hotkey: str = "<ctrl>+<alt>+k"
    talk_hotkey: str = "<ctrl>+<alt>+r"  # hold it in any program and speak (the window, Windows)
    budget_bdt: float = 4000.0  # hard cap on hosted model spend
    bdt_per_usd: float = 122.0

    # --- extra knobs used by this implementation ---
    confirm_bulk_threshold: int = 3  # moving more files than this needs confirmation
    max_download_mb: int = 2048  # web.download refuses anything larger
    task_timeout_s: int = 3600  # data.* worker processes are stopped after this long
    web_headless: bool = False  # page actions: hide the browser window (tests)
    candidate_replay: bool = True  # let freshly compiled skills replay (verified)
    compile_in_background: bool = True

    llm: LLMConfig = field(default_factory=LLMConfig)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "reflex.db"

    @property
    def trash_dir(self) -> Path:
        return self.data_dir / "trash"


def _find_config_file(explicit: str | None) -> Path | None:
    """Return the first config file that exists, following the search order."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get("REFLEX_CONFIG"):
        candidates.append(Path(os.environ["REFLEX_CONFIG"]))
    candidates.append(Path.cwd() / "reflex.toml")
    candidates.append(Path.home() / ".reflex" / "reflex.toml")
    for path in candidates:
        if path.is_file():
            return path
    return None


def load_config(explicit_path: str | None = None, data_dir: str | None = None) -> Config:
    """Build a ``Config`` from defaults + the first ``reflex.toml`` we find."""
    return read_config(_find_config_file(explicit_path), data_dir)


def read_config(path: str | Path | None, data_dir: str | None = None) -> Config:
    cfg = Config()
    if path is not None:
        with open(path, "rb") as fh:
            raw: dict[str, Any] = tomllib.load(fh)
        _apply(cfg, raw)
    # Environment / command-line overrides win over the file.
    if os.environ.get("REFLEX_HOME"):
        cfg.data_dir = Path(os.environ["REFLEX_HOME"])
    if data_dir:
        cfg.data_dir = Path(data_dir)
    if os.environ.get("REFLEX_PROVIDER"):
        cfg.llm.provider = os.environ["REFLEX_PROVIDER"]
    cfg.data_dir = cfg.data_dir.expanduser()
    return cfg


def _apply(cfg: Config, raw: dict[str, Any]) -> None:
    """Copy known keys from the parsed TOML into the dataclasses."""
    reflex = raw.get("reflex", {})
    thresholds = raw.get("thresholds", {})
    safety = raw.get("safety", {})
    budget = raw.get("budget", {})
    llm = raw.get("llm", {})

    if "data_dir" in reflex:
        cfg.data_dir = Path(reflex["data_dir"])
    for key in ("candidate_replay", "compile_in_background"):
        if key in reflex:
            setattr(cfg, key, reflex[key])
    for key in (
        "skill_match_threshold",
        "matcher",
        "a11y_node_cap",
        "repair_attempts",
        "demotion_failures",
        "forge_trust_uses",
    ):
        if key in thresholds:
            setattr(cfg, key, thresholds[key])
    for key in ("killswitch_hotkey", "talk_hotkey", "confirm_bulk_threshold", "max_download_mb",
                "task_timeout_s"):
        if key in safety:
            setattr(cfg, key, safety[key])
    if "cap_bdt" in budget:
        cfg.budget_bdt = float(budget["cap_bdt"])
    if "bdt_per_usd" in budget:
        cfg.bdt_per_usd = float(budget["bdt_per_usd"])
    for key, value in llm.items():
        if hasattr(cfg.llm, key):
            setattr(cfg.llm, key, value)
