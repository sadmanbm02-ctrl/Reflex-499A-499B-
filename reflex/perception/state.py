"""
Structured state - the cheap observation used by rung R1.

Table 4: at R1 "the agent observes a short structured summary: foreground
app, open windows, relevant paths". No screenshots, no accessibility tree.
Keeping this small keeps the planning call fast and cheap, and it means very
little personal data is ever sent to a hosted model (Section 4.8 "Privacy").
"""

from __future__ import annotations

from typing import Any

STANDARD_FOLDERS = ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"]


def collect_state(ctx) -> dict[str, Any]:
    """Return a small JSON-able summary of the machine for the planner."""
    folders = [name for name in STANDARD_FOLDERS if ctx.resolve(f"~/{name}").is_dir()]
    try:
        adapter_view = ctx.adapter.observe("summary")
    except Exception:  # perception must never block planning
        adapter_view = {}
    try:
        app_names = ctx.adapter.app_names()
    except Exception:
        app_names = []
    return {
        "os": ctx.os_name,
        "sandbox": ctx.sandbox,
        "home": "~",
        "folders_in_home": folders,
        "desktop": adapter_view,
        "app_names_for_apps_open": app_names,
    }
