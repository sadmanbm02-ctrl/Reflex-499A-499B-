"""
Helpers shared by the Windows and Linux adapters.

Things that work the same on both systems live here: running a command with
a timeout, opening URLs with the default browser, and the optional
``pyperclip`` clipboard.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import webbrowser

from reflex.adapters.base import NotSupported


def run_cmd(args: list[str], timeout: float = 10.0, check: bool = True,
            env: dict[str, str] | None = None) -> str:
    """Run a command and return its stdout.

    ``env`` adds variables for this command only. Raises ``NotSupported`` if the
    program is missing, and ``RuntimeError`` if it fails, so the executor can
    report a clean error message.
    """
    if shutil.which(args[0]) is None:
        raise NotSupported(f"'{args[0]}' is not installed on this machine.")
    proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, **env} if env else None)
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


def has(program: str) -> bool:
    """True if a command-line program is on PATH."""
    return shutil.which(program) is not None


def open_url_default_browser(url: str) -> None:
    """Open a URL in the default browser (same code on both systems)."""
    if not webbrowser.open(url):
        raise NotSupported("No default web browser could be started.")


def pyperclip_or_none():
    """Return the pyperclip module if it is installed, else None."""
    try:
        import pyperclip  # type: ignore

        return pyperclip
    except ImportError:
        return None
