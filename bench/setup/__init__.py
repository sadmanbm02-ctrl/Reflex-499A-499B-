"""
Task setup: put the sandbox machine into a task's start state.

A task's ``setup`` block may contain:

    folders: [Desktop, Documents]                 empty folders to create
    files:   [Downloads/a.pdf, Downloads/b.pdf]   small files to create
    text:    {Desktop/notes.txt: "content"}       files with specific content
    zips:    {Downloads/a.zip: [b.jpg, c.jpg]}    zip files that hold such small files
    state:   {volume: 50, dark_mode: false}       simulated system settings
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any


def apply_setup(home: Path, adapter, setup: dict[str, Any] | None) -> None:
    setup = setup or {}
    for folder in setup.get("folders", []):
        (home / folder).mkdir(parents=True, exist_ok=True)
    for rel in setup.get("files", []):
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"benchmark file {rel}\n", encoding="utf-8")
    for rel, content in (setup.get("text") or {}).items():
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    for rel, names in (setup.get("zips") or {}).items():
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(home / rel, "w") as made:
            for name in names:
                made.writestr(name, f"benchmark file {name}\n")
    if setup.get("state"):
        adapter._update(**setup["state"])  # SandboxAdapter: set simulated settings
