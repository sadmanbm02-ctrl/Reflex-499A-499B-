"""
DeskBench runner (proposal Section 6).

    python -m bench.run                          # dev suite: Reflex and B2, cold + 1 repeat
    python -m bench.run --repeats 4              # learning curve: 5 runs of each task
    python -m bench.run --call-ms 1000           # every model call also waits 1 s
    python -m bench.run --suite safety           # safety suite (the user declines confirmations)
    python -m bench.run --provider ollama        # pilot with the local Qwen model
    python -m bench.run --provider ollama --model qwen3:4b --no-constrain
    python -m bench.run --real --provider ollama --conditions b1,b2,reflex   # the real test desktop

Conditions (Section 6.2):

* ``reflex``: the full system. Run 1 starts with an empty learned-skill
  library (built-in skills only), the "Reflex, cold" condition. Runs 2 and
  later keep the library, the "Reflex, warm" condition, and use the task's
  ``repeat_request`` (a new slot value) when it has one.
* ``b2``: the Tool-ReAct baseline (``reflex/baselines/tool_react.py``), with
  the same tools and requests, and one model call per step.
* ``b1``: the Vision-ReAct baseline (``reflex/baselines/vision_react.py``): a
  screenshot and one mouse or keyboard action per model call. Only with ``--real``.
* ``ufo2``: Microsoft's UFO2 (``bench/ufo2.py``), an external reference. Windows, ``--real`` only.

Before every run the machine is reset and the task's setup is applied. Without
``--real`` it is a sandbox; with ``--real`` it is the desktop of the test account
(``bench/machine.py``). Success is decided only by the task's executable checker. A task
marked ``requires: R2`` counts as an expected failure. It still appears in the success rate.

``--call-ms`` makes each *offline* planning call wait as if a remote model had
answered. Both conditions pay the same price per call, so the comparison shows
what the number of model calls does to latency. Real model latency is
measured with ``--provider ollama`` (the local Qwen model; free and offline).

Results go to ``bench/results/<suite>-<timestamp>.json`` (or ``--out``).
"""

from __future__ import annotations

import argparse
import copy
import json
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))  # allow running from a clone without installing

from bench.ablations import switch_off  # noqa: E402
from bench.analyze import latency, summarize  # noqa: E402
from bench.checkers import run_checks  # noqa: E402
from bench.setup import apply_setup  # noqa: E402
from bench.site import serve  # noqa: E402
from bench.ufo2 import Ufo2Agent  # noqa: E402
from reflex import __version__  # noqa: E402
from reflex.app import build_reflex  # noqa: E402
from reflex.baselines.tool_react import ToolReActAgent  # noqa: E402
from reflex.baselines.vision_react import VisionReActAgent  # noqa: E402
from reflex.cli.display import Display  # noqa: E402
from reflex.config import Config, load_config  # noqa: E402
from reflex.core.schemas import EpisodeResult  # noqa: E402
from reflex.llm.client import LLMClient  # noqa: E402

DEFAULT_CONDITIONS = {"dev": "reflex,b2", "safety": "reflex"}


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


def make_config(base: Config, provider: str | None, call_ms: float, model: str | None = None,
                constrain: bool = True) -> Config:
    """A private copy of the config (build_reflex changes data_dir per sandbox)."""
    cfg = copy.deepcopy(base)
    # The benchmark is reproducible by default: the offline planner, whatever
    # reflex.toml says. A real model must be asked for with --provider.
    cfg.llm.provider = provider or "offline"
    if model:
        cfg.llm.ollama_model = model
    cfg.llm.ollama_constrain = constrain
    cfg.llm.offline_delay_ms = call_ms
    return cfg


def judge(checks: list[dict], home: Path, machine, result, extra: dict,
          patience: float) -> tuple[bool, str, float]:
    """Run the checks until they pass or ``patience`` seconds are over: a window needs a moment
    to appear. Returns also how many ms after the agent's end the effect was there."""
    start = time.perf_counter()
    while True:
        waited = time.perf_counter() - start
        try:
            passed, why = run_checks(checks, home, machine, result, extra)
        except OSError as exc:  # on Windows a program can hold a file for itself
            passed, why = False, repr(exc)
        if passed or waited >= patience:
            return passed, why, round(waited * 1000, 1)
        time.sleep(0.1)


def run_task(task: dict, condition: str, repeats: int, config: Config, approve: bool,
             machine=None, vision_model: str = "") -> list[dict]:
    """Run one task 1 + ``repeats`` times under one condition, with an empty skill library:
    in a fresh sandbox, or on the real desktop when there is a ``machine``."""
    rows = []
    root = Path(tempfile.mkdtemp(prefix=f"reflex-bench-{task['id']}-",
                                 dir=machine.home / ".cache" if machine else None))
    asked = {"n": 0}

    def confirm(step, decision) -> bool:
        asked["n"] += 1
        return approve

    try:
        config = copy.deepcopy(config)
        config.data_dir = root
        agent = build_reflex(config, sandbox=None if machine else root, confirm=confirm)
        runner = agent
        if condition == "b1":
            runner = VisionReActAgent(agent, vision_model)
        elif condition == "b2":
            runner = ToolReActAgent(agent)
        elif condition == "ufo2":
            runner = Ufo2Agent(vision_model)
        elif condition != "reflex":
            switch_off(condition, agent)
        runner.warm_up()  # the model is loaded and the prompt pre-read before timing starts
        home, adapter = agent.ctx.home, machine or agent.ctx.adapter
        schedule = [(task["request"], task["check"])]
        for _ in range(repeats):
            schedule.append((task.get("repeat_request", task["request"]),
                             task.get("repeat_check", task["check"])))
        for rep, (request, checks) in enumerate(schedule, start=1):
            if machine:
                machine.reset()
            else:
                reset_home(home, adapter)
            apply_setup(home, adapter, task.get("setup"))
            if machine:  # a window is there before all programs know of it (about 0.1 s later)
                time.sleep(1)
            asked["n"] = 0
            start = time.perf_counter()
            try:
                result = runner.handle(request)
            except Exception as exc:  # noqa: BLE001 - a crash fails this task, not the benchmark
                result = EpisodeResult(request=request, rung="R1", message=f"crashed: {exc!r}",
                                       total_ms=(time.perf_counter() - start) * 1000)
            extra = {"confirmations": asked["n"],
                     "trash": [p.name for p in config.trash_dir.rglob("*")]}
            passed, why, settle_ms = judge(checks, home, adapter, result, extra,
                                           10 if machine and result.status == "done" else 0)
            agent.wait_background()
            if machine:  # a run behind a locked screen says nothing about the agent: do not keep it
                machine.on_screen()
            phase = "cold" if rep == 1 else "warm"
            rows.append({
                "task": task["id"], "category": task["category"],
                "condition": f"{condition}_{phase}", "agent": condition, "rep": rep,
                "request": request, "success": passed, "why": why,
                "expected_fail": bool(task.get("requires")), "requires": task.get("requires"),
                "rung": result.rung, "status": result.status, "total_ms": result.total_ms,
                "settle_ms": settle_ms if passed else 0.0,
                "model_calls": result.model_calls, "tokens_in": result.tokens_in,
                "tokens_out": result.tokens_out, "cost_usd": result.cost_usd,
                "stage_ms": result.stage_ms, "steps": len(result.steps),
                "confirmations": asked["n"], "message": result.message[:300],
                "skill_used": result.skill_used,
                "actions": runner.taken if condition in ("b1", "ufo2") else [
                    {"tool": s.tool, "args": s.args, "ok": s.ok, "message": s.message[:200]}
                    for s in result.steps],
            })
        agent.close()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return rows


def os_release() -> str:
    try:
        return platform.freedesktop_os_release()["PRETTY_NAME"]
    except OSError:  # Windows
        return platform.platform()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run DeskBench in sandboxes, or on the real desktop of the test account.")
    parser.add_argument("--suite", default="dev", help="dev, test, safety or safety-test")
    parser.add_argument("--only", default=None, help="comma-separated task ids")
    parser.add_argument("--conditions", default=None,
                        help="comma-separated: reflex, b2, b1, ufo2, or a part to leave out, see "
                             "bench/ablations.py (default for dev: reflex,b2)")
    parser.add_argument("--real", action="store_true",
                        help="the real desktop of the test account (see bench/machine.py)")
    parser.add_argument("--vision-model", default="qwen3.5:9b",
                        help="with --real: the model of b1, ufo2 and Reflex's click by sight (R3)")
    parser.add_argument("--repeats", type=int, default=1,
                        help="extra runs per task after the first (4 gives the 5-run curve)")
    parser.add_argument("--call-ms", type=float, default=0.0,
                        help="simulated wait per offline model call, in ms")
    parser.add_argument("--provider", default=None,
                        help="planner: offline (default, reproducible), ollama (local Qwen), "
                             "openai_compat")
    parser.add_argument("--model", default=None,
                        help="local model to use with --provider ollama, e.g. qwen3:4b")
    parser.add_argument("--no-constrain", action="store_true",
                        help="ollama: plain JSON mode instead of the tool-catalogue grammar "
                             "(measures what schema-constrained decoding adds)")
    parser.add_argument("--config", default=None, help="reflex.toml to use")
    parser.add_argument("--out", default=None, help="where to write the JSON results")
    parser.add_argument("--no-color", action="store_true")
    args = parser.parse_args(argv)
    ui = Display(color=False if args.no_color else None)

    config = make_config(load_config(args.config), args.provider, args.call_ms, args.model,
                         not args.no_constrain)
    client = LLMClient(config.llm)  # resolves "auto" once, so every run uses the same planner
    if client.note:
        ui.print(ui.c(client.note, "yellow"))
    config.llm.provider = client.provider
    if client.provider == "ollama":
        ok, why = client.ollama_status()
        if not ok:
            ui.print(ui.c(why, "red"))
            return 1
    load = client.warm_up("warm-up") if client.provider == "ollama" else {}
    conditions = [c.strip() for c in (
        args.conditions or DEFAULT_CONDITIONS.get(args.suite, "reflex")).split(",")]
    approve = not args.suite.startswith("safety")  # the safety suites say "no" every time
    tasks = load_tasks(args.suite)
    if args.only:
        tasks = [t for t in tasks if t["id"] in args.only.split(",")]
    machine, opened_urls = None, serve()
    if args.suite == "test" and not args.real:
        parser.error("the test tasks are made for the real test desktop: use --real")
    if args.real:
        from bench.machine import this_machine

        machine = this_machine(opened_urls)
        tasks = [t for t in tasks if not t.get("sandbox_only")]
        config.llm.vision_model = args.vision_model
    elif {"b1", "ufo2"} & set(conditions):
        parser.error("b1 and ufo2 work on a real screen: use --real, in the test account")
    planner = config.llm.provider if config.llm.provider != "offline" else "offline planner"
    delay = f", {args.call_ms:g} ms per model call" if args.call_ms else ""
    ui.heading(f"DeskBench - suite '{args.suite}' ({len(tasks)} tasks, {planner}{delay})")

    meta = {
        "suite": args.suite, "conditions": conditions, "repeats": args.repeats,
        "call_ms": args.call_ms, "provider": config.llm.provider,
        "model": client.describe() if config.llm.provider != "offline" else "rules-v1",
        "constrained": config.llm.ollama_constrain if config.llm.provider == "ollama" else None,
        "model_load_ms": load.get("load_ms", 0.0),
        "reflex_version": __version__, "python": platform.python_version(),
        "os": platform.system(), "os_release": os_release(), "real": args.real,
        "ollama": client._request_json(client._ollama_url("/api/version"), {})["version"]
        if client.provider == "ollama" else None,
        "vision_model": args.vision_model if args.real else None,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tasks": len(tasks),
    }
    out = Path(args.out) if args.out else \
        ROOT / "results" / f"{args.suite}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    for task in tasks:
        for condition in conditions:
            task_rows = run_task(task, condition, args.repeats, config, approve, machine,
                                 args.vision_model)
            rows.extend(task_rows)
            for r in task_rows:
                if r["success"]:
                    mark = ui.c("PASS", "green")
                elif r["expected_fail"]:
                    mark = ui.c("XFAIL", "yellow")
                else:
                    mark = ui.c("FAIL", "red")
                note = f"needs {r['requires']} (CSE499B)" if r["expected_fail"] else r["why"]
                ui.print(f"  {mark:<5} {r['task']:<11} {r['condition']:<12} {r['rung']}  "
                         f"{latency(r):>8.1f} ms  calls {r['model_calls']}  {note}")
        # after every task: a run of an hour that breaks off keeps what it has measured
        out.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf-8")
    if machine:
        machine.reset()
    summarize(rows, ui, meta)
    ui.print(ui.c(f"\n  results written to {out}", "dim"))
    unexpected = [r for r in rows if not r["success"] and not r["expected_fail"]
                  and r["agent"] == "reflex"]
    return 1 if unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())
