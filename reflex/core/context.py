"""
RunContext - the bundle of things every tool needs while it runs.

Tools never talk to the operating system directly for OS-specific work; they
call ``ctx.adapter`` (Windows, Linux or Sandbox). File tools use plain
``pathlib`` which works the same everywhere, but they always turn user paths
into real paths with ``ctx.resolve`` so that ``~`` means the *sandbox* home
during demos and tests.
"""

from __future__ import annotations

import re
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from reflex.config import Config

if TYPE_CHECKING:  # imported only for type hints, avoids import cycles
    from reflex.adapters.base import Adapter


def current_os() -> str:
    """Return "windows" or "linux" (what the tool catalogue calls the OS)."""
    if sys.platform == "win32":  # platform.system() asks WMI, which takes 55 ms
        return "windows"
    return "linux"  # Ubuntu is the supported Linux; macOS is out of scope


class Cancelled(Exception):
    """A long-running tool noticed the kill switch and gave up."""


@dataclass
class RunContext:
    config: Config
    adapter: Adapter
    home: Path  # what "~" means for this run (real home, or the sandbox home)
    sandbox: bool = False
    os_name: str = field(default_factory=current_os)
    # One lock shared by tools that touch the same resource from parallel steps.
    lock: threading.Lock = field(default_factory=threading.Lock)
    # Set by the router. Long tools poll ``cancelled`` and report through ``progress``;
    # ``ask`` sends text to the model (data only, it cannot call tools).
    cancelled: Callable[[], bool] = lambda: False
    progress: Callable[[str], None] = lambda message: None
    ask: Callable[[str, str], str | None] | None = None
    reader: Callable[[], Any] | None = None  # makes the reader of papers (reflex/papers.py)
    rules: Any = None  # what to do with new files (reflex/rules.py)
    # Rung R2: the window and controls the current in-app actions refer to.
    ui_snapshot: dict = field(default_factory=dict)
    page: Any = None  # the open web page (perception/page.py), instead of a window
    ui_selected: tuple | None = None  # (element, line) last selected, for undo
    screen_found: dict | None = None  # R3: the spot found and shown, waiting for a yes
    # Tool Forge: runs an allowed system command (argv, os_name). None = the real one,
    # which a sandbox never uses. Tests put a fake here.
    command_runner: Callable[[list[str], str], str] | None = None
    # Standard folders that are not simply home/<name>, e.g. {"Desktop":
    # C:/Users/x/OneDrive/Desktop} when OneDrive backs up the Desktop. Empty in
    # the sandbox and in tests that pass their own home folder.
    folders: dict[str, Path] = field(default_factory=dict)

    def _folder(self, name: str) -> Path | None:
        """The real location of a standard folder named by the user, if it moved."""
        for key, path in self.folders.items():
            if key.lower() == name.lower():
                return path
        return None

    def _under_home(self, rest: str) -> Path:
        # Split on both separators: a model may write "~\\Desktop\\x" on any OS,
        # and on Linux pathlib would treat the backslashes as part of a name.
        parts = [p for p in re.split(r"[\\/]+", rest) if p]
        if parts:
            moved = self._folder(parts[0])
            if moved is not None:
                return moved.joinpath(*parts[1:])
        return self.home / rest

    def resolve(self, user_path: str | Path) -> Path:
        """Turn a path written by the user/planner into an absolute Path.

        * ``~`` or ``~/x``  -> inside ``self.home``
        * relative paths    -> relative to ``self.home``
        * absolute paths    -> unchanged

        ``~/Desktop/x`` (and the other standard folders) goes to where the OS
        really keeps that folder (see ``folders``).
        """
        text = str(user_path).strip().strip('"').strip("'")
        if text == "~":
            return self.home
        if text.startswith("~/") or text.startswith("~\\"):
            return self._under_home(text[2:])
        path = Path(text)
        if not path.is_absolute():
            return self._under_home(text)
        return path

    def home_parts(self, path: Path) -> tuple[str, ...] | None:
        """Path parts as the user names them (``("Desktop", "CSE499")``), or None
        if the path is outside home and outside every standard folder."""
        p = Path(path).resolve()
        for name, base in self.folders.items():
            try:
                return (name, *p.relative_to(base.resolve()).parts)
            except ValueError:
                continue
        try:
            return p.relative_to(self.home.resolve()).parts
        except ValueError:
            return None

    def pretty(self, path: str | Path) -> str:
        """Show a path the way a user expects (``~/Desktop/x`` instead of /home/...)."""
        p = Path(path)
        for name, base in self.folders.items():
            try:
                rel = p.relative_to(base)
            except ValueError:
                continue
            return f"~/{name}" if rel == Path(".") else f"~/{name}/{rel.as_posix()}"
        try:
            return "~/" + p.relative_to(self.home).as_posix()
        except ValueError:
            return str(p)

    def is_inside_home(self, path: Path) -> bool:
        """True if ``path`` is inside the user's (or sandbox's) home folder, or
        inside one of the standard folders the OS keeps elsewhere (e.g. D:\\Documents)."""
        return self.home_parts(path) is not None
