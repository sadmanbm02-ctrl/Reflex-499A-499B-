"""
RunContext - the bundle of things every tool needs while it runs.

Tools never talk to the operating system directly for OS-specific work; they
call ``ctx.adapter`` (Windows, Linux or Sandbox). File tools use plain
``pathlib`` which works the same everywhere, but they always turn user paths
into real paths with ``ctx.resolve`` so that ``~`` means the *sandbox* home
during demos and tests.
"""

from __future__ import annotations

import platform
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from reflex.config import Config

if TYPE_CHECKING:  # imported only for type hints, avoids import cycles
    from reflex.adapters.base import Adapter


def current_os() -> str:
    """Return "windows" or "linux" (what the tool catalogue calls the OS)."""
    system = platform.system().lower()
    if system.startswith("win"):
        return "windows"
    return "linux"  # Ubuntu is the supported Linux; macOS is out of scope


@dataclass
class RunContext:
    config: Config
    adapter: Adapter
    home: Path  # what "~" means for this run (real home, or the sandbox home)
    sandbox: bool = False
    os_name: str = field(default_factory=current_os)
    # One lock shared by tools that touch the same resource from parallel steps.
    lock: threading.Lock = field(default_factory=threading.Lock)

    def resolve(self, user_path: str | Path) -> Path:
        """Turn a path written by the user/planner into an absolute Path.

        * ``~`` or ``~/x``  -> inside ``self.home``
        * relative paths    -> relative to ``self.home``
        * absolute paths    -> unchanged
        """
        text = str(user_path).strip().strip('"').strip("'")
        if text == "~":
            return self.home
        if text.startswith("~/") or text.startswith("~\\"):
            return self.home / text[2:]
        path = Path(text)
        if not path.is_absolute():
            path = self.home / path
        return path

    def pretty(self, path: str | Path) -> str:
        """Show a path the way a user expects (``~/Desktop/x`` instead of /home/...)."""
        p = Path(path)
        try:
            return "~/" + p.relative_to(self.home).as_posix()
        except ValueError:
            return str(p)

    def is_inside_home(self, path: Path) -> bool:
        """True if ``path`` is inside the user's (or sandbox's) home folder."""
        try:
            path.resolve().relative_to(self.home.resolve())
            return True
        except ValueError:
            return False
