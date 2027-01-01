"""
Shared pytest fixtures.

Every test runs Reflex inside a fresh *sandbox*: a temporary home folder and
a simulated machine, so tests never touch the real computer and give the
same result on Windows, Ubuntu and GitHub's CI runners.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from reflex.app import build_reflex
from reflex.config import Config


def pytest_terminal_summary(terminalreporter):
    """GitHub shows these lines beside the run; the log itself can only be read signed in."""
    if os.environ.get("GITHUB_ACTIONS"):
        for bad in [r for kind in ("failed", "error")
                    for r in terminalreporter.stats.get(kind, [])][:9]:
            name = bad.nodeid.replace(":", "%3A").replace(",", "%2C")
            text = bad.longreprtext[-1500:].replace("%", "%25").replace("\r", "")
            terminalreporter.write_line(
                f"::error title={name}::" + text.replace("\n", "%0A"))


@pytest.fixture(autouse=True)
def _offline_planner(monkeypatch):
    """Tests never talk to a model, even on a computer where Ollama is running."""
    monkeypatch.setenv("REFLEX_PROVIDER", "offline")


@pytest.fixture
def make_agent(tmp_path):
    """Factory: make_agent(confirm=...) -> a Router running in a sandbox."""
    agents = []

    def _make(confirm=lambda step, decision: True, **config_overrides):
        config = Config()
        config.compile_in_background = False  # deterministic for tests
        for key, value in config_overrides.items():
            setattr(config, key, value)
        agent = build_reflex(config, sandbox=tmp_path / f"sb{len(agents)}", confirm=confirm)
        agents.append(agent)
        return agent

    yield _make
    for agent in agents:
        agent.close()


@pytest.fixture
def agent(make_agent):
    """A sandboxed agent that approves Confirm-tier steps."""
    return make_agent()


@pytest.fixture
def home(agent) -> Path:
    """The sandbox home folder with the usual demo files."""
    h = agent.ctx.home
    for folder in ("Desktop", "Documents", "Downloads"):
        (h / folder).mkdir(parents=True, exist_ok=True)
    for name in ("l1.pdf", "l2.pdf", "l3.pdf", "l4.pdf", "photo.jpg"):
        (h / "Downloads" / name).write_text("x", encoding="utf-8")
    for name in ("thesis.docx", "cv.pdf"):
        (h / "Documents" / name).write_text("x", encoding="utf-8")
    return h


def count(folder: Path, pattern: str = "*") -> int:
    return len([p for p in folder.glob(pattern) if p.is_file()]) if folder.is_dir() else 0
