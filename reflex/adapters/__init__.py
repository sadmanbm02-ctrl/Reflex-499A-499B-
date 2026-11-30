"""
OS adapters. ``get_adapter`` picks the right one for this machine.

* ``--sandbox`` (or tests/demo)  -> SandboxAdapter (simulated settings, private home)
* Windows                        -> WindowsAdapter
* Linux                          -> LinuxAdapter
"""

from __future__ import annotations

from pathlib import Path

from reflex.adapters.base import Adapter, NotAvailableYet, NotSupported
from reflex.adapters.sandbox import SandboxAdapter
from reflex.core.context import current_os

__all__ = ["Adapter", "NotSupported", "NotAvailableYet", "SandboxAdapter", "get_adapter"]


def get_adapter(sandbox_root: Path | None = None) -> Adapter:
    """Return the adapter for this run."""
    if sandbox_root is not None:
        return SandboxAdapter(sandbox_root)
    if current_os() == "windows":
        from reflex.adapters.windows import WindowsAdapter

        return WindowsAdapter()
    from reflex.adapters.linux import LinuxAdapter

    return LinuxAdapter()
