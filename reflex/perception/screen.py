"""
Screenshot with numbered marks - rung R3 ("See"), the last resort.

Scheduled for CSE499B (feature freeze 21 Feb 2027). Screenshots are off by
default and never stored (Section 4.8 "Privacy"). On Ubuntu this needs the
"Ubuntu on Xorg" session because Wayland restricts screen capture.

Planned implementation: capture the active window with ``mss``, draw numbered
boxes on candidate regions, send one multimodal call per step.
"""

from __future__ import annotations

from reflex.adapters.base import NotAvailableYet


def capture_marked(window: str | None = None) -> bytes:
    raise NotAvailableYet("Vision fallback (R3) is planned for CSE499B.")
