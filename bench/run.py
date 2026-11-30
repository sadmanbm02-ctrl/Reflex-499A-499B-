"""
Benchmark runner.

    python -m bench.run                  # dev suite, cold + warm
    python -m bench.run --suite dev --repeats 3

For every task:
  1. **cold**: a fresh sandbox machine and an empty learned-skill library
     (built-in skills only) -> the "Reflex, cold" condition of Section 6.2
  2. **warm**: the machine is reset to the start state, but the skill library
     is kept, and the task's ``repeat_request`` (or the same request) runs
     again -> the "Reflex, warm" condition, which should be served at R0

Every run is checked by the task's executable checker. Results go to
``bench/results/<suite>-<timestamp>.json`` and a summary is printed.
Timing uses a monotonic clock (time.perf_counter) inside Reflex.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))  # allow running from a clone without installing

from bench.analyze import summarize  # noqa: E402
from bench.checkers import run_checks  # noqa: E402
from bench.setup import apply_setup  # noqa: E402
from reflex.app import build_reflex  # noqa: E402
from reflex.cli.display import Display  # noqa: E402
from reflex.config import Config  # noqa: E402


def load_tasks(suite: str) -> list[dict]:
    files = sorted((ROOT / "tasks" / suite).glob("*.yaml"))
    if not files:
        raise SystemExit(f"No tasks found in bench/tasks/{suite}")
    return [yaml.safe_load(f.read_text(encoding="utf-8")) for f in files]


def reset_home(home: Path, adapter) -> None:
    """Back to an empty machine, keeping the .reflex database (the skill library)."""
    for child in home.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    adapter.reset()


def run_task(task: dict, repeats: int) -> list[dict]:
    rows = []
    root = Path(tempfile.mkdtemp(prefix=f"reflex-bench-{task['id']}-"))
    try:
        agent = build_reflex(Config(), sandbox=root, confirm=lambda step, decision: True)
        home, adapter = agent.ctx.home, agent.ctx.adapter
        plan = [("reflex_cold", task["request"], task["check"])]
        for _ in range(repeats):
            plan.append(("reflex_warm", task.get("repeat_request", task["request"]),
                         task.get("repeat_check", task["check"])))
        for condition, request, checks in plan:
            reset_home(home, adapter)
            apply_setup(home, adapter, task.get("setup"))
            result = agent.handle(request)
            agent.wait_background()
            passed, why = run_checks(checks, home, adapter, result)
            rows.append({
                "task": task["id"], "category": task["category"], "condition": condition,
                "request": request, "success": passed, "why": why, "rung": result.rung,
                "status": result.status, "total_ms": result.total_ms,
                "model_calls": result.model_calls, "tokens_in": result.tokens_in,
                "tokens_out": result.tokens_out, "cost_usd": result.cost_usd,
                "stage_ms": result.stage_ms,
            })
        agent.close()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Reflex benchmark in sandboxes.")
    parser.add_argument("--suite", default="dev")
    parser.add_argument("--repeats", type=int, default=1, help="warm repetitions per task")
    parser.add_argument("--no-color", action="store_true")
    args = parser.parse_args(argv)
    ui = Display(color=False if args.no_color else None)

    tasks = load_tasks(args.suite)
    ui.heading(f"DeskBench - suite '{args.suite}' ({len(tasks)} tasks, offline planner)")
    rows: list[dict] = []
    for task in tasks:
        task_rows = run_task(task, args.repeats)
        rows.extend(task_rows)
        for r in task_rows:
            mark = ui.c("PASS", "green") if r["success"] else ui.c("FAIL", "red")
            ui.print(f"  {mark} {r['task']:<12} {r['condition']:<12} {r['rung']}  "
                     f"{r['total_ms']:>7.1f} ms  calls {r['model_calls']}  {r['why']}")

    out = ROOT / "results" / f"{args.suite}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    summarize(rows, ui)
    ui.print(ui.c(f"\n  results written to {out}", "dim"))
    return 0 if all(r["success"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
