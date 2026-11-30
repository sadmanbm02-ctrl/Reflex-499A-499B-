"""
Linux accessibility tree through AT-SPI (pyatspi).

Rung R2 ("Ground") - scheduled for CSE499B. Works under Wayland, which is why
the proposal prefers AT-SPI over screen capture on Ubuntu (Section 1.4).

Planned implementation:
    import pyatspi
    desktop = pyatspi.Registry.getDesktop(0)
    find the application/window whose name matches ``window``, walk children,
    keep visible + actionable nodes (STATE_SHOWING, action interface), cap at
    ``a11y_node_cap`` nodes, skip ROLE_PASSWORD_TEXT.
"""

from __future__ import annotations

from reflex.adapters.base import NotAvailableYet


def get_tree(window: str, max_nodes: int = 150) -> list[dict]:
    raise NotAvailableYet("In-app control (R2, AT-SPI) is planned for CSE499B.")
