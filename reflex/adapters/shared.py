"""
Helpers shared by the Windows and Linux adapters.

Things that work the same on both systems live here: running a command with
a timeout, and the optional ``pyperclip`` clipboard.
"""

from __future__ import annotations

import heapq
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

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


def pyperclip_or_none():
    """Return the pyperclip module if it is installed, else None."""
    try:
        import pyperclip  # type: ignore

        return pyperclip
    except ImportError:
        return None


def disk_facts(home: Path) -> dict[str, Any]:
    """Free space for the PC Doctor; the biggest files only when the disk is full, for one
    second at most."""
    from reflex.checkup import LOW_DISK, LOW_DISK_GB
    from reflex.tools.files import walk

    disk = shutil.disk_usage(home)
    share, gb = disk.free / disk.total, disk.free / 2**30
    sizes, end = [], time.perf_counter() + 1.0
    if share < LOW_DISK or gb < LOW_DISK_GB:
        for path in walk(home):
            try:
                sizes.append((path.stat().st_size, str(path)))
            except OSError:  # gone again, or not ours to read
                continue
            if time.perf_counter() > end:
                break
    return {"disk_free": round(share, 3), "disk_free_gb": round(gb, 1),
            "files": [f"{Path(name).name} ({size / 2**30:.1f} GB)"
                      for size, name in heapq.nlargest(3, sizes)]}
