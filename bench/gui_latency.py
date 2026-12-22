"""
Time from asking to seeing the result: the window against `reflex run` (CSE499B).

    python -m bench.gui_latency --provider ollama

Same requests, same sandbox adapter, model already loaded in both. The window
keeps the agent loaded; each command starts Python and Reflex again. For the R1
request, learned skills are removed before every repeat (window) and every
command gets a new sandbox (CLI), so both plan with the model each time.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # allow running from a clone without installing

from reflex.app import build_reflex  # noqa: E402
from reflex.config import load_config  # noqa: E402
from reflex.gui import Window  # noqa: E402

REQUESTS = [("R0 setting", "R0", "set the volume to 20%"),
            ("R0 RAM report", "R0", "What is using my RAM?"),
            ("R1 two settings", "R1", "Set the volume to 30% and turn on dark mode")]


def time_window(provider: str, repeats: int) -> dict[str, list[float]]:
    config = load_config()
    config.llm.provider = provider
    root = tk.Tk()
    window = Window(root, sandbox=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as box:
        agent = build_reflex(config, sandbox=Path(box), confirm=window.confirm)
        window.attach(agent)
        agent.planner.warm_up()
        shown: list = []
        handle = window._handle

        def record(kind, *payload):
            handle(kind, *payload)
            if kind == "result":
                root.update_idletasks()  # drawn on screen, not only queued
                shown.append((time.perf_counter(), payload[0]))

        window._handle = record
        times: dict[str, list[float]] = {}
        for label, rung, request in REQUESTS:
            for _ in range(repeats):
                for skill in agent.skills.all():
                    if skill.state != "builtin":
                        agent.skills.delete(skill.name)
                shown.clear()
                start = time.perf_counter()
                window.submit(request)
                while window.busy:
                    root.update()
                    time.sleep(0.001)
                end, result = shown[0]
                assert (result.rung, result.status) == (rung, "done"), (request, result.message)
                times.setdefault(label, []).append((end - start) * 1000)
        agent.close()
    root.destroy()
    return times


def time_cli(provider: str, repeats: int) -> tuple[dict, dict]:
    """Milliseconds until the result line is printed, and until the process exits."""
    shown: dict[str, list[float]] = {}
    ended: dict[str, list[float]] = {}
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"}
    for label, rung, request in REQUESTS:
        for _ in range(repeats):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as box:
                command = [sys.executable, "-m", "reflex", "--no-color", "--sandbox", box,
                           "--provider", provider, "run", request]
                start = time.perf_counter()
                proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                        text=True, encoding="utf-8")
                seen = None
                for line in proc.stdout:
                    if seen is None and line.lstrip().startswith(rung + " "):
                        seen = time.perf_counter()
                code = proc.wait(timeout=300)
                assert code == 0 and seen, (request, code)
                shown.setdefault(label, []).append((seen - start) * 1000)
                ended.setdefault(label, []).append((time.perf_counter() - start) * 1000)
    return shown, ended


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Window vs command line latency.")
    parser.add_argument("--provider", default="ollama", choices=["ollama", "offline"])
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--out", default="docs/499B/results/gui-latency.json")
    args = parser.parse_args(argv)

    window = time_window(args.provider, args.repeats)
    shown, ended = time_cli(args.provider, args.repeats)
    series = {"window": window, "cli_result_shown": shown, "cli_process_exit": ended}
    meta = {"provider": args.provider, "repeats": args.repeats, "os": platform.system(),
            "python": platform.python_version(), "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "requests": {label: request for label, _, request in REQUESTS}}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": meta, "ms": series}, indent=1), encoding="utf-8")
    print(f"{'median ms':<18}" + "".join(f"{label:>17}" for label, _, _ in REQUESTS))
    for name, data in series.items():
        print(f"{name:<18}" + "".join(f"{statistics.median(data[label]):>17.0f}"
                                      for label, _, _ in REQUESTS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
