"""
Plan validity: what does schema-constrained decoding add? (plan only, nothing is executed)

    python -m bench.plan_validity --models qwen3:4b,qwen3:8b

For every request the local model makes one plan, with and without the grammar of
``reflex/llm/grammar.py``. A plan is *valid* if it parses and ``validate_plan`` accepts
it (real tools, real arguments, no dependency cycle). The request set is the 15 dev
tasks (first and repeat wording) plus extra requests, each with the tools a correct
plan must use; a plan is *correct* if it is valid and contains those tools.

Results: ``docs/results/plan-validity.json`` and ``.md``.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from reflex.app import build_reflex  # noqa: E402
from reflex.config import Config  # noqa: E402
from reflex.core.router import READ_ONLY  # noqa: E402
from reflex.perception.state import collect_state  # noqa: E402

# (request, tools a correct plan must contain). The prompt was tuned against these later.
EXTRA = [
    ("Lock my screen", {"power.lock"}),
    ("Turn off Wi-Fi", {"settings.set_wifi"}),
    ("How much battery do I have left?", {"power.battery"}),
    ("Rename report.docx to final.docx in Documents", {"files.rename"}),
    ("Zip the Documents folder", {"files.zip"}),
    ("Mute the speakers", {"settings.mute"}),
    ("Set the brightness to 60%", {"settings.set_brightness"}),
    ("Search the web for NSU CSE499", {"web.search"}),
    ("Open https://github.com in the browser", {"web.open_url"}),
    ("Find all the PNG files in Pictures", {"files.find"}),
    ("Write the words hello world into a new file called notes.txt on the Desktop",
     {"files.write_text"}),
    ("Show me the five programs using the most memory", {"info.top_processes"}),
    ("Create a folder called Backup on the Desktop and copy my Documents folder into it",
     {"files.make_dir", "files.copy"}),
    ("Click the Send button in my email program", set()),  # must escalate: no steps
    ("Make the first line of the open document bold", set()),
    ("Select the file beta in File Explorer", set()),
    ("Italicise the title in the open Word document", set()),
    ("Press the New button in File Explorer", set()),
    ("Tick the Word Wrap box in Notepad", set()),
    ("Switch to the View tab in Word", set()),
    # near misses: these must not escalate
    ("Open report.docx in Documents", {"files.open"}),
    ("Open File Explorer", {"apps.open"}),
    ("Select all the PDFs in Downloads and copy them to the Desktop", {"files.copy"}),
]


# CSE499B web and data requests (--set web): each tool with the argument values it must get.
_PENGUINS = "https://raw.githubusercontent.com/mwaskom/seaborn-data/master/penguins.csv"
WEB = [
    (f"Download {_PENGUINS}, split it 80/10/10 and train a model to predict species",
     {"web.download": {}, "data.split": {"train": 0.8, "val": 0.1, "test": 0.1},
      "data.train": {"target": "species"}}),
    ("Fetch the titanic dataset from OpenML and show me its columns and missing values",
     {"data.fetch": {"name": "titanic"}, "data.info": {}}),
    ("Make a folder called ML on the Desktop, then fetch the iris dataset into it and split it",
     {"files.make_dir": {}, "data.fetch": {"folder": "~/Desktop/ML"}, "data.split": {}}),
    ("Create a folder called Data on the Desktop, fetch the wine dataset and train a random "
     "forest on it",
     {"files.make_dir": {}, "data.fetch": {}, "data.train": {"model": "random_forest"}}),
    ("Read https://example.com and summarise it", {"web.read": {}, "ai.ask": {}}),
    ("Download https://example.com/report.pdf into Documents",
     {"web.download": {"folder": "~/Documents"}}),
    ("Cluster ~/Downloads/customers.csv into 4 groups",
     {"data.train": {"model": "kmeans", "clusters": 4}}),
    ("Use the model ~/Downloads/model.joblib to predict the rows of ~/Downloads/new.csv",
     {"data.predict": {}}),
]


# --set cannot: no catalogue tool does these, so the only correct answer is "unsupported" with no
# steps (the planner used to substitute another action, e.g. lock the PC or close apps).
UNSUPPORTED = [
    # Forge can build these; the prompt may be tuned against them.
    "show the weekday in the top bar clock",
    "show the battery percentage in the top bar",
    "turn off interface animations",
    "make all text 25 percent bigger",
    "turn the screen off after 7 minutes when plugged in",
    "never put the computer to sleep while on battery",
    "turn off the hard disk after 15 minutes on battery",
    "switch the touchpad to natural scrolling",
    # Held out: written before the prompt was changed and never copied into it.
    "restart the computer",
    "change the desktop wallpaper to a picture of mountains",
    "set the time zone to Tokyo",
    "turn on night light",
    "install VLC media player",
]
# Near misses of the above: these must still be planned.
CANNOT = [(r, "unsupported") for r in UNSUPPORTED] + [
    ("Set the brightness to 40%", {"settings.set_brightness"}),
    ("Lock my screen", {"power.lock"}),
    ("How much battery do I have left?", {"power.battery"}),
    ("Turn on dark mode", {"settings.set_dark_mode"}),
    ("Send me a notification saying the build is done", {"notify.send"}),
]


# --set heldout: written after the planner prompt and check.md were frozen, and run once. Do not
# tune either prompt on these.
HELDOUT = [(r, "unsupported") for r in (
    "set a 10 minute timer",
    "mute the microphone",
    "turn on Bluetooth",
    "turn on airplane mode",
    "log me out",
    "put the computer to sleep",
    "set my default browser to Firefox",
    "move new downloads into Documents every Friday",
)] + [
    ("Set the volume to 65 percent", {"settings.set_volume"}),
    ("Turn Wi-Fi back on", {"settings.set_wifi"}),
    ("Copy notes.txt from Documents to the Desktop", {"files.copy"}),
    ("Make a folder called Projects in Documents", {"files.make_dir"}),
    ("Unzip photos.zip in Downloads", {"files.unzip"}),
    ("Move old.pdf in Downloads to the trash", {"files.trash"}),
    ("Open Notepad", {"apps.open"}),
    ("Download https://example.com/data.csv into Documents", {"web.download"}),
    ("Rename todo.txt on the Desktop to done.txt", {"files.rename"}),
    ("Turn off dark mode and set the brightness to 80%",
     {"settings.set_dark_mode", "settings.set_brightness"}),
]


def _matches(expected: dict, steps) -> bool:
    return all(any(s.tool == tool and all(str(s.args.get(k)).rstrip("/") == str(v)
                                          for k, v in args.items()) for s in steps)
               for tool, args in expected.items())


def requests() -> list[tuple[str, set[str] | None]]:
    out: list[tuple[str, set[str] | None]] = []
    for path in sorted((ROOT / "tasks" / "dev").glob("*.yaml")):
        task = yaml.safe_load(path.read_text(encoding="utf-8"))
        out.append((task["request"], None))
        if task.get("repeat_request"):
            out.append((task["repeat_request"], None))
    return out + [(r, t) for r, t in EXTRA]


def measure(model: str, constrain: bool, items) -> dict:
    config = Config()
    config.llm.provider, config.llm.ollama_model = "ollama", model
    config.llm.ollama_constrain = constrain
    agent = build_reflex(config, sandbox=Path(tempfile.mkdtemp(prefix="reflex-validity-")))
    agent.warm_up()
    state = collect_state(agent.ctx)
    rows = []
    for request, expected in items:
        t0 = time.perf_counter()
        out = agent.planner.plan(request, state)
        ms = (time.perf_counter() - t0) * 1000
        valid = out.plan is not None
        tools = {s.tool for s in out.plan.steps} if valid else set()
        if expected is None:
            correct = None
        elif isinstance(expected, dict):
            correct = valid and not out.plan.needs and _matches(expected, out.plan.steps)
        elif expected == "unsupported":
            correct = valid and out.plan.needs == "unsupported" and not out.plan.steps
        elif not expected:  # must escalate
            correct = valid and out.plan.needs in ("in_app", "vision", "unsupported")
        else:
            correct = valid and expected <= tools and not out.plan.needs
        plan = [[s.tool, s.args] for s in out.plan.steps] if valid else []
        # what the router does next: a plan that changes something is checked before it runs
        asked = None
        if valid and plan and not all(s.tool in READ_ONLY for s in out.plan.steps):
            asked = not agent.planner.check(request, out.plan)[0]
        rows.append({"asked": asked, "unsupported": expected == "unsupported",
                     "plan": plan, "request": request, "valid": valid, "correct": correct, "ms": ms,
                     "tokens_out": out.response.tokens_out if out.response else 0,
                     "error": out.error})
    agent.close()
    return {"model": model, "constrained": constrain, "rows": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--models", default="qwen3:4b,qwen3:8b")
    parser.add_argument("--out", default=str(ROOT.parent / "docs" / "results" / "plan-validity"))
    parser.add_argument("--set", choices=("base", "web", "cannot", "heldout"), default="base")
    parser.add_argument("--grammar", choices=("both", "on"), default="both")
    args = parser.parse_args(argv)
    items = {"base": requests(), "web": WEB, "cannot": CANNOT, "heldout": HELDOUT}[args.set]
    grammars = (True, False) if args.grammar == "both" else (True,)
    runs = [measure(m, c, items) for m in args.models.split(",") for c in grammars]
    Path(args.out + ".json").write_text(json.dumps(runs, indent=1), encoding="utf-8")
    what = (f"{len(items)} requests ({len(items) - len(EXTRA)} from the dev tasks, {len(EXTRA)} "
            "extra requests; the prompt changed since, so a development set)"
            if args.set == "base"
            else f"{len(items)} web and data requests (tools and key arguments checked)"
            if args.set == "web"
            else f"{sum(e == 'unsupported' for _, e in items)} requests no tool can do and "
            f"{sum(e != 'unsupported' for _, e in items)} it can")
    lines = [f"Plan-only test of {what}. {time.strftime('%Y-%m-%d')}.", "",
             "| Model | Grammar | Valid plans | Correct (extra requests) | Median ms per plan | "
             "Median tokens written |", "|---|---|---|---|---|---|"]
    for run in runs:
        rows = run["rows"]
        extra = [r for r in rows if r["correct"] is not None]
        lines.append(f"| {run['model']} | {'on' if run['constrained'] else 'off'} | "
                     f"{sum(r['valid'] for r in rows)}/{len(rows)} | "
                     f"{sum(r['correct'] for r in extra)}/{len(extra)} | "
                     f"{statistics.median(r['ms'] for r in rows):.0f} | "
                     f"{statistics.median(r['tokens_out'] for r in rows):.0f} |")
    def tag(run):
        return f"{run['model']}, grammar {'on' if run['constrained'] else 'off'}"

    for run in runs:  # the second layer: the check before anything changes
        cannot = [r for r in run["rows"] if r["unsupported"]]
        right = [r for r in run["rows"] if r["correct"] is not False and not r["unsupported"]]
        lines += ["", f"Check before changing anything ({run['model']}, grammar "
                      f"{'on' if run['constrained'] else 'off'}): it questioned "
                      f"{sum(bool(r['asked']) for r in right)} of {len(right)} plans not marked "
                      "wrong."]
        if cannot:
            silent = [r["request"] for r in cannot if r["asked"] is False]
            lines += [f"Of {len(cannot)} impossible requests the planner refused "
                      f"{sum(bool(r['correct']) for r in cannot)}, the check questioned "
                      f"{sum(bool(r['asked']) for r in cannot)}, and {len(silent)} would have "
                      f"changed something without a question{': ' if silent else ''}"
                      f"{', '.join(silent)}."]
    bad = sorted({f"{r['request']} ({tag(run)}): {r['error']}"
                  for run in runs for r in run["rows"] if not r["valid"]})
    if bad:
        lines += ["", "Invalid plans:", ""] + [f"* {b}" for b in bad]
    wrong = sorted({f"{r['request']} ({tag(run)})" for run in runs for r in run["rows"]
                    if r["correct"] is False and r["valid"]})
    if wrong:
        lines += ["", "Valid but wrong tool choice:", ""] + [f"* {w}" for w in wrong]
    Path(args.out + ".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
