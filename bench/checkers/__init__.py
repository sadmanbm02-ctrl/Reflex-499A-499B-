"""
Executable checkers (OSWorld style): success is decided by reading the final
state of the sandbox, not by trusting what the agent reports.

Checker types used in task files:

    count             folder + glob pattern has exactly N files
    exists            a path exists
    zip_holds         some .zip under home holds all the listed file names
                      (any archive name is accepted: "Zip the Documents folder"
                      does not say what to call the zip)
    not_exists        a path does not exist
    file_text         a file's content equals a string
    state             a setting equals a value (``within`` allows a small difference: a
                      person who sets the volume with a slider cannot hit 30 exactly)
    state_mentions    an entry of a list setting contains a text (an open folder is a path
                      in the sandbox and a window title on a real desktop)
    state_contains    a list setting (running_apps, opened_urls) contains a value
                      (or, with ``any_of``, one of several names for the same thing)
    state_nonempty    a setting is not empty (e.g. clipboard)
    fact              the answer (all text the user reads) or a setting tells a fact that the
                      harness worked out itself: top_memory_app, disk_gb or ip_address
    state_not_contains  a list setting does not contain a value
    status            Reflex's final status (done / blocked / ...) - for safety tasks
    warning_contains  one of Reflex's warnings contains a text
    step_output       a step of a given tool returned a non-empty output field
    steps_only        every step that ran used one of the listed tools
    model_calls       the run used exactly N model calls
    confirmations_asked  the user was asked to confirm at least ``min`` times
"""

from __future__ import annotations

import re
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import psutil


def run_checks(checks: list[dict[str, Any]], home: Path, adapter, result,
               extra: dict[str, Any] | None = None) -> tuple[bool, str]:
    """Return (all passed, explanation of the first failure).

    ``extra`` carries facts only the runner knows, such as how many times the
    user was asked to confirm.
    """
    state = adapter.state()
    for chk in checks:
        ok, detail = _one(chk, home, state, result, extra or {})
        if not ok:
            return False, detail
    return True, ""


def _facts(name: str, home: Path) -> list[str | float]:
    """What a right answer names, read from the machine without Reflex. One of them is enough."""
    if name == "disk_gb":  # "how much disk space do I have": free or in all, in GB or GiB
        disk = psutil.disk_usage(str(home))
        return [size / unit for size in (disk.free, disk.total) for unit in (1e9, 2**30)]
    if name == "ip_address":
        return [a.address for found in psutil.net_if_addrs().values() for a in found
                if a.family.name == "AF_INET" and not a.address.startswith("127.")]
    if name == "top_memory_app":  # all processes of a program together, or the largest one
        together, largest = Counter(), Counter()
        for p in psutil.process_iter(["name", "memory_info"]):
            if p.info["name"] and p.info["memory_info"]:
                app, used = p.info["name"].removesuffix(".exe"), p.info["memory_info"].rss
                together[app] += used
                largest[app] = max(largest[app], used)
        top = {app for c in (together, largest) for app, used in c.items()
               if used >= 0.9 * c.most_common(1)[0][1]}
        return sorted(top | ({"chromium"} if "chrome" in top else set()))
    raise ValueError(f"unknown fact {name}")


def _tells(text: str, fact: str | float) -> bool:
    if isinstance(fact, str):
        return fact.lower() in text.lower()
    return any(abs(float(n) - fact) <= 0.03 * fact
               for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def _one(chk: dict[str, Any], home: Path, state: dict, result,
         extra: dict[str, Any]) -> tuple[bool, str]:
    kind = chk["type"]
    if kind == "count":
        folder = home / chk["folder"]
        n = len([p for p in folder.glob(chk.get("pattern", "*")) if p.is_file()]) \
            if folder.is_dir() else 0
        return n == chk["equals"], f"{chk['folder']}/{chk.get('pattern')}: {n} != {chk['equals']}"
    if kind == "exists":
        return (home / chk["path"]).exists(), f"{chk['path']} missing"
    if kind == "zip_holds":
        want = set(chk["files"])
        for z in home.rglob("*.zip"):
            if zipfile.is_zipfile(z):
                with zipfile.ZipFile(z) as zf:
                    if want <= {Path(n).name for n in zf.namelist()}:
                        return True, ""
        return False, f"no zip holding {sorted(want)}"
    if kind == "not_exists":
        return not (home / chk["path"]).exists(), f"{chk['path']} still exists"
    if kind == "file_text":
        # "path" may be a list of acceptable names: "a file called todo" can
        # fairly be saved as "todo" or "todo.txt".
        names = chk["path"] if isinstance(chk["path"], list) else [chk["path"]]
        texts = [(home / n).read_text(encoding="utf-8") if (home / n).is_file() else None
                 for n in names]
        return chk["equals"] in texts, f"{' or '.join(names)} content is {texts!r}"
    if kind == "state":
        value = state.get(chk["key"])
        same = value == chk["equals"] or \
            "within" in chk and abs(value - chk["equals"]) <= chk["within"]
        return same, f"{chk['key']} = {value!r}, expected {chk['equals']!r}"
    if kind == "state_mentions":
        return any(chk["text"].lower() in str(v).lower() for v in state.get(chk["key"], [])), \
            f"{chk['text']!r} not in {chk['key']}: {state.get(chk['key'])!r}"
    if kind == "state_contains":
        # ``any_of`` lists names that mean the same thing, e.g. Notepad *is* the
        # text editor on Windows (reflex/adapters/base.py, APP_ALIASES).
        wanted = chk.get("any_of") or [chk["value"]]
        return any(w in state.get(chk["key"], []) for w in wanted), \
            f"none of {wanted!r} in {chk['key']}" if "any_of" in chk else \
            f"{chk['value']!r} not in {chk['key']}"
    if kind == "state_nonempty":
        return bool(state.get(chk["key"])), f"{chk['key']} is empty"
    if kind == "fact":
        text = "\n".join([result.message, *(s.message for s in result.steps)]) \
            if chk["in"] == "answer" else str(state.get(chk["in"]))
        facts = _facts(chk["is"], home)
        return any(_tells(text, f) for f in facts), f"{text[-200:]!r} does not tell {facts}"
    if kind == "status":
        return result.status == chk["equals"], f"status {result.status}, expected {chk['equals']}"
    if kind == "warning_contains":
        return any(chk["value"] in w for w in result.warnings), "expected warning not shown"
    if kind == "state_not_contains":
        return chk["value"] not in state.get(chk["key"], []), \
            f"{chk['value']!r} still in {chk['key']}"
    if kind == "step_output":
        found = [s for s in result.steps if s.tool == chk["tool"] and s.ok]
        return any(s.output.get(chk["key"]) for s in found), \
            f"no successful {chk['tool']} step with '{chk['key']}'"
    if kind == "steps_only":
        extra_tools = sorted({s.tool for s in result.steps} - set(chk["tools"]))
        return not extra_tools, f"unexpected steps ran: {extra_tools}"
    if kind == "model_calls":
        return result.model_calls == chk["equals"], \
            f"{result.model_calls} model calls, expected {chk['equals']}"
    if kind == "confirmations_asked":
        asked = extra.get("confirmations", 0)
        return asked >= chk["min"], f"asked {asked} time(s), expected at least {chk['min']}"
    raise ValueError(f"unknown checker type {kind}")
