"""
Windows accessibility tree through UI Automation (pywinauto "uia" backend).

Rung R2 ("Ground") - scheduled for CSE499B (milestone 24 Jan 2027). The
interface is fixed now so the router and the speculative-perception thread
can already call it; until then it raises ``NotAvailableYet`` and the router
explains that the request needs in-app control.

Planned implementation (Section 4.3):
    from pywinauto import Desktop
    win = Desktop(backend="uia").window(title_re=window)
    walk win.descendants(), keep visible + actionable controls (buttons, edits,
    menu items), cap at ``a11y_node_cap`` (150) nodes, never read password fields.
"""

from __future__ import annotations

from reflex.adapters.base import NotAvailableYet


def get_tree(window: str, max_nodes: int = 150) -> list[dict]:
    raise NotAvailableYet("In-app control (R2, UI Automation) is planned for CSE499B.")
