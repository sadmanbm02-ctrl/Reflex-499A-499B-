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

    # "offline"   - built-in rule-based planner, no network, no API key (default)
    # "anthropic" - Claude through the official Anthropic SDK
    # "openai_compat" - any OpenAI-compatible endpoint (Ollama, Groq, OpenRouter, ...)
    provider: str = "offline"
    # R1 is "one fast-model call" (proposal Figure 2), so the default planner
    # model is the fast Haiku tier. The strong model is kept for R2/R3 and Tool
    # Forge in CSE499B.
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
    timeout_s: float = 30.0  # a plan is short; a call this slow is retried (see max_retries)
    # Prices used for cost tracking (USD per million tokens), Haiku 5.5 rates
    # for prompts of 100K tokens or fewer. Change them with the model.
    usd_per_mtok_in: float = 0.10
    usd_per_mtok_out: float = 0.50
    # OpenAI-compatible servers (Ollama, ...): "reasoning_effort" for models
    # that think ("" sends nothing).
    reasoning_effort: str = ""
    # How often a rate-limit answer (HTTP 429) is retried, for Gemini and
    # OpenAI-compatible servers. Free tiers limit requests per minute.
    max_retries: int = 3
    # provider = "gemini": Google's native Gemini API, key in GEMINI_API_KEY.
    # `reflex --provider gemini models` lists the models the key can use; the
    # free-tier lineup changes. "minimal" thinking keeps the R1 call fastest
    # (Gemini 3 models; use "" for 2.5 models). Prices are 0: free tier.
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_thinking: str = "minimal"
    gemini_usd_per_mtok_in: float = 0.0
    gemini_usd_per_mtok_out: float = 0.0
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
    budget_bdt: float = 4000.0  # hard cap on hosted model spend
    bdt_per_usd: float = 122.0

    # --- extra knobs used by this implementation ---
    confirm_bulk_threshold: int = 3  # moving more files than this needs confirmation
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
    cfg = Config()
    path = _find_config_file(explicit_path)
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
    for key in ("killswitch_hotkey", "confirm_bulk_threshold"):
        if key in safety:
            setattr(cfg, key, safety[key])
    if "cap_bdt" in budget:
        cfg.budget_bdt = float(budget["cap_bdt"])
    if "bdt_per_usd" in budget:
        cfg.bdt_per_usd = float(budget["bdt_per_usd"])
    for key, value in llm.items():
        if hasattr(cfg.llm, key):
            setattr(cfg.llm, key, value)
