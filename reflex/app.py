"""
Wiring: build a ready-to-use Reflex agent from a config.

    from reflex.app import build_reflex
    agent = build_reflex(sandbox="./my-sandbox")   # simulated OS, safe to play with
    result = agent.handle("Set the volume to 30% and turn on dark mode")
    print(result.rung, result.success, result.total_ms)

The CLI, the demo, the benchmark and the tests all create the agent through
``build_reflex`` so they run exactly the same code.
"""

from __future__ import annotations

from pathlib import Path

import reflex.tools  # noqa: F401  (registers the tool catalogue)
from reflex.adapters import get_adapter
from reflex.config import Config, load_config
from reflex.core.context import RunContext
from reflex.core.executor import ConfirmFn
from reflex.core.router import Router
from reflex.learning import forge
from reflex.llm.client import LLMClient
from reflex.memory.builtin_skills import seed_builtin_skills
from reflex.memory.db import Database
from reflex.memory.episodes import EpisodeLog


def build_reflex(config: Config | None = None, sandbox: str | Path | None = None,
                 confirm: ConfirmFn | None = None, on_event=None,
                 home: str | Path | None = None,
                 folders: dict[str, Path] | None = None) -> Router:
    """Create the agent.

    ``sandbox``: a folder for a simulated machine. Its ``home/`` sub-folder is
    used as "~", settings are simulated, and the database lives inside it, so
    nothing outside that folder is touched.

    ``home``: use the real OS adapter, but treat this folder as "~". The
    real-adapter tests use it to run file tools on a real disk without
    touching the user's own files.

    ``folders``: with ``home``, standard folders that live elsewhere in that
    test home (e.g. {"Desktop": home/"OneDrive"/"Desktop"}). With the real
    home they are asked from the OS instead.
    """
    config = config or load_config()
    if sandbox is not None:
        root = Path(sandbox).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        config.data_dir = root / ".reflex"
        adapter = get_adapter(root)
        home = adapter.home  # type: ignore[attr-defined]
    folders = dict(folders or {})
    if sandbox is None:
        adapter = get_adapter(None)
        if home is None:
            home = Path.home()
            folders = moved_folders(adapter, home)
        else:  # a test home: never the user's own folders
            home = Path(home).expanduser().resolve()
    else:
        folders = {}
    config.data_dir.mkdir(parents=True, exist_ok=True)

    ctx = RunContext(config=config, adapter=adapter, home=home, sandbox=sandbox is not None,
                     folders=folders)
    db = Database(config.db_path)
    log = EpisodeLog(db)
    budget_usd = config.budget_bdt / config.bdt_per_usd
    llm = LLMClient(config.llm, spent_usd=log.total_cost_usd, budget_usd=budget_usd)

    forge.load(db, ctx)  # tools the user added, before the planner builds its prompt
    router = Router(ctx, db, llm, confirm=confirm, on_event=on_event)
    seed_builtin_skills(router.skills)
    return router


def moved_folders(adapter, home: Path) -> dict[str, Path]:
    """Standard folders the OS keeps somewhere other than ``home/<name>``.

    Asking the adapter can fail on unusual systems; then Reflex falls back to
    ``home/<name>`` as before.
    """
    try:
        found = adapter.user_folders()
    except Exception:
        return {}
    return {name: path for name, path in found.items()
            if Path(path).resolve() != (home / name).resolve()}
