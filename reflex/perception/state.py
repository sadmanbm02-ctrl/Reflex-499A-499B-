"""
Structured state - the cheap observation used by rung R1.

Table 4: at R1 "the agent observes a short structured summary: foreground
app, open windows, relevant paths". No screenshots, no accessibility tree.
Keeping this small keeps the planning call fast and cheap, and it means very
little personal data is ever sent to a hosted model (Section 4.8 "Privacy").
"""

from __future__ import annotations

import os
import re
from typing import Any

STANDARD_FOLDERS = ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"]


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[^\W_]+", text.casefold()) if len(w) > 2}


def named_folders(ctx, request: str) -> list[str]:
    """Folders one level down whose whole name is in the request. "The receipts in my downloads"
    is often a folder, and the model cannot know that."""
    said, found = _words(request) - {"new", "folder", "file"}, []
    for place in ("~", *(f"~/{name}" for name in STANDARD_FOLDERS)):
        try:
            with os.scandir(ctx.resolve(place)) as entries:
                names = [e.name for e in entries if e.is_dir()]
        except OSError:
            continue
        found += [f"{place}/{n}" for n in names if n not in STANDARD_FOLDERS
                  and _words(n) and _words(n) <= said]
    return sorted(found)[:5]


def collect_state(ctx, request: str = "") -> dict[str, Any]:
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
    named = named_folders(ctx, request)
    return {
        "os": ctx.os_name,
        "sandbox": ctx.sandbox,
        "home": "~",
        "folders_in_home": folders,
        **({"folders_the_request_may_mean": named} if named else {}),
        "desktop": adapter_view,
        "app_names_for_apps_open": app_names,
    }
