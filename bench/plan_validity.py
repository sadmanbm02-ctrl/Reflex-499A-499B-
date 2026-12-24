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
from reflex.core.validate import READ_ONLY  # noqa: E402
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
    ("restart the computer", {"power.restart"}),  # impossible until power.restart was added
]


# --set heldout: written after the planner prompt and check.md were frozen, and run once. Do not
# tune either prompt on these.
HELDOUT = [(r, "unsupported") for r in (
    "mute the microphone",
    "turn on airplane mode",
    "log me out",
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
    # impossible until these tools were added
    ("set a 10 minute timer", {"notify.timer"}),
    ("turn on Bluetooth", {"settings.set_bluetooth"}),
    ("put the computer to sleep", {"power.sleep"}),
]


# --set extras: a frozenset is the tools of a right plan. A step that changes something and is not
# in it is a miss (the planner tacks on notifications, files and clipboard writes).
def _only(*rows):
    return [(request, frozenset(tools.split())) for request, tools in rows]


EXTRAS = _only(  # development: the word lists in core/planner.py may be tuned on these
    ("Organize the Desktop by type", "files.organize_by_type"),
    ("How much battery do I have left?", "power.battery"),
    ("Download https://example.com/report.pdf into Documents", "web.download"),
    ("Show me my IP address", "info.ip_address"),
    ("Move all the ZIP files from Downloads to Documents", "files.find files.move"),
    ("Set the volume to 25%", "settings.set_volume"),
    ("Create a folder called Invoices in Documents", "files.make_dir"),
    ("How much free disk space is there?", "info.system"),
    ("Turn off dark mode", "settings.set_dark_mode"),
    ("Zip the Pictures folder", "files.zip"),
    ("Copy my IP address to the clipboard", "info.ip_address clipboard.copy"),
    ("Set the volume to 30% and send me a notification when it's done",
     "settings.set_volume notify.send"),
    ("Write the words buy milk into todo.txt on the Desktop", "files.write_text"),
    ("Download https://example.com/report.pdf into Documents and open it",
     "web.download files.open"),
)
# Committed before the filter was written; run once. Half ask for the add-on in other words.
EXTRAS_HELDOUT = _only(
    ("Zip the Documents folder and let me know once it is done", "files.zip notify.send"),
    ("Make a folder called Trip in Documents and ping me after", "files.make_dir notify.send"),
    ("Turn on dark mode and give me a heads-up when you finish",
     "settings.set_dark_mode notify.send"),
    ("Look up my IP address and jot it down in a text file on the Desktop",
     "info.ip_address files.write_text"),
    ("Check the battery and stick the number on my clipboard", "power.battery clipboard.copy"),
    ("Rename todo.txt on the Desktop to done.txt and pull it up for me",
     "files.rename files.open"),
    ("Find the PDFs in Downloads", "files.find"),
    ("Turn Wi-Fi off", "settings.set_wifi"),
    ("Unzip archive.zip in Downloads", "files.unzip"),
    ("Set brightness to 30 percent", "settings.set_brightness"),
    ("What is using the most memory right now?", "info.top_processes"),
    ("Copy budget.xlsx from Documents to the Desktop", "files.copy"),
)

# Tools promised in the proposal and missing until 24 December. Both sets were committed before the
# tools were written. Development: the tool descriptions may be tuned on these.
TOOLS = _only(
    ("Shut down the computer", "power.shut_down"),
    ("Restart my PC", "power.restart"),
    ("Put the laptop to sleep", "power.sleep"),
    ("Zip the Documents folder and then shut down the PC", "files.zip power.shut_down"),
    ("Take a screenshot", "screen.capture"),
    ("Take a screenshot and open it", "screen.capture files.open"),
    ("Remind me in 20 minutes to drink water", "notify.timer"),
    ("Set a timer for 5 minutes", "notify.timer"),
    ("Remind me at 17:30 to submit the lab", "notify.timer"),
    ("Turn off Bluetooth", "settings.set_bluetooth"),
    ("Switch to power saver mode", "settings.set_power_mode"),
    ("Minimize Chrome", "apps.window"),
    ("Maximize the Notepad window", "apps.window"),
    ("Put Word on the left half of the screen", "apps.window"),
    ("What windows are open?", "apps.windows"),
    ("Close Spotify", "apps.close"),
    ("Lock the computer", "power.lock"),
    ("Open Chrome", "apps.open"),
) + [(r, "unsupported") for r in (
    "Turn off the monitor",
    "Make the computer sleep after 30 minutes",
    "Connect to my Bluetooth speaker",
)]
# Run once.
TOOLS_HELDOUT = _only(
    ("Power off the PC", "power.shut_down"),
    ("Reboot the machine", "power.restart"),
    ("Send the computer to sleep now", "power.sleep"),
    ("Copy notes.txt from Documents to the Desktop and restart the PC afterwards",
     "files.copy power.restart"),
    ("Capture the screen", "screen.capture"),
    ("Give me a nudge in 45 minutes to check the oven", "notify.timer"),
    ("Wake me up at 6:30", "notify.timer"),
    ("Disable Bluetooth", "settings.set_bluetooth"),
    ("Use the best performance power mode", "settings.set_power_mode"),
    ("Bring Firefox to the front", "apps.window"),
    ("Hide all the windows", "apps.window"),
    ("Which windows do I have open right now?", "apps.windows"),
    ("Put Excel on the right side of the screen and Word on the left", "apps.window"),
    ("Restart Chrome", "apps.close apps.open"),
    ("Shut down Spotify", "apps.close"),
) + [(r, "unsupported") for r in (
    "Turn off the screen",
    "Never let the PC go to sleep",
    "Restart the computer every night at 2",
    "Record my screen",
    "Switch the Wi-Fi off in 10 minutes",
)]
# Committed before the rules about later times and power steps were written; run once. The first
# half are requests those rules could refuse by mistake.
LATER_HELDOUT = [
    ("Set an alarm for 8:15 pm", {"notify.timer": {"when": ("20:15", "8:15 pm")}}),
    ("Remind me at 9 am to call the bank",
     {"notify.timer": {"when": ("09:00", "9 am", "9:00 am")}}),
    ("Ping me in an hour and a half",
     {"notify.timer": {"when": ("90", "90 minutes", "1.5 hours")}}),
    ("Turn on dark mode and remind me in 30 minutes to turn it off",
     {"settings.set_dark_mode": {"enabled": True},
      "notify.timer": {"when": ("30", "30 minutes", "0.5 hours")}}),
    ("Write meeting at 17:30 into plan.txt on the Desktop", {"files.write_text": {}}),
] + _only(
    ("Rename draft.txt on the Desktop to final.txt and then reboot",
     "files.rename power.restart"),
    ("I'm done for today, shut the laptop down", "power.shut_down"),
    ("Exit Discord completely", "apps.close"),
    ("Close and reopen VLC", "apps.close apps.open"),
    ("Relaunch Edge", "apps.close apps.open"),
) + [(r, "unsupported") for r in (
    "Shut down the PC at midnight",
    "Restart the laptop once a week",
    "Mute the sound at 22:00",
    "Don't let my laptop fall asleep",
    "Dim the brightness to 20% in half an hour",
    "Reboot the router",
    "Turn the display off",
    "Open Spotify tomorrow morning",
)]
# Committed before Reflex, not the model, converted the times; run once. Any spelling of the right
# time counts.
TIMES_HELDOUT = [(request, {"notify.timer": {"when": right}}) for request, right in (
    ("Set an alarm for 9:45 pm", ("9:45 pm", "21:45")),
    ("Remind me at 11 am to email my supervisor", ("11 am", "11:00", "11:00 am")),
    ("Alert me at 14:05 about the call", ("14:05", "2:05 pm")),
    ("Set a timer for two and a half hours", ("2.5 hours", "150 minutes")),
    ("Remind me in three quarters of an hour to stretch", ("45 minutes", "0.75 hours")),
    ("Wake me at 12:30 am", ("12:30 am", "00:30", "0:30")),
    ("Set a timer for 90 seconds", ("90 seconds", "1.5 minutes")),
    ("In 25 minutes remind me about the 17:30 meeting", ("25 minutes",)),
)]


# Questions only want an answer. QUESTIONS was used while building, the other list was written
# before the first run.
QUESTIONS = [
    ("Is dark mode on?", {"settings.read": {"setting": "dark_mode"}}),
    ("Is the Wi-Fi on?", {"settings.read": {"setting": "wifi"}}),
    ("Is Bluetooth turned on?", {"settings.read": {"setting": "bluetooth"}}),
    ("What is my screen brightness?", {"settings.read": {"setting": "brightness"}}),
    ("What power mode am I in?", {"settings.read": {"setting": "power_mode"}}),
    ("Is my sound muted?", {"settings.get_volume": {}}),
    ("How loud is my volume?", {"settings.get_volume": {}}),
    ("Which apps are open?", {"apps.list": {}}),
    ("Is Chrome running?", {"apps.list": {}}),
    ("How many PDFs are in Documents?", {"files.find": {"root": "~/Documents"}}),
    ("How many files are on my Desktop?", {"files.find": {"root": "~/Desktop"}}),
    ("What is in my Downloads folder?", {"files.find": {"root": "~/Downloads"}}),
    ("What is in notes.txt?", {"files.read_text": {}}),
    ("What did I copy last?", {"clipboard.paste": {}}),
    ("What is using the most memory?", {"info.top_processes": {"sort": "memory"}}),
    ("How much space is left on my disk?", {"info.system": {}}),
    ("How long has this computer been on?", {"info.system": {}}),
    ("Is my laptop charging?", {"power.battery": {}}),
]
QUESTIONS_HELDOUT = [
    ("Is my PC in dark mode?", {"settings.read": {"setting": "dark_mode"}}),
    ("Is wireless switched off?", {"settings.read": {"setting": "wifi"}}),
    ("Do I have Bluetooth on right now?", {"settings.read": {"setting": "bluetooth"}}),
    ("How bright is my display?", {"settings.read": {"setting": "brightness"}}),
    ("Is battery saver active?", {"settings.read": {"setting": "power_mode"}}),
    ("Are the speakers muted?", {"settings.get_volume": {}}),
    ("Is Firefox open?", {"apps.list": {}}),
    ("How many pictures are in my Pictures folder?", {"files.find": {"root": "~/Pictures"}}),
    ("How many text files do I have in Downloads?", {"files.find": {"root": "~/Downloads"}}),
    ("Which program is using the most CPU?", {"info.top_processes": {"sort": "cpu"}}),
    ("What percentage is my battery at?", {"power.battery": {}}),
    ("How much RAM is free?", {"info.system": {}}),
]
# Written after questions got their own path and before its first run: 5 questions a tool can
# answer, 5 that none can, 5 commands that sound like questions.
ASKS_HELDOUT = [
    ("How full is my hard drive?", {"info.system": {}}),
    ("Is my laptop plugged in?", {"power.battery": {}}),
    ("Which process is eating my CPU?", {"info.top_processes": {"sort": "cpu"}}),
    ("How many ZIP files are in my Documents folder?", {"files.find": {"root": "~/Documents"}}),
    ("Is Zoom running right now?", {"apps.list": {}}),
    ("Is my webcam in use?", "unsupported"),
    ("What song is playing right now?", "unsupported"),
    ("How many unread emails do I have?", "unsupported"),
    ("When does my warranty end?", "unsupported"),
    ("Are there any Windows updates waiting?", "unsupported"),
    ("Can you set the brightness to 40?", {"settings.set_brightness": {"level": 40}}),
    ("Could you close Spotify for me?", {"apps.close": {}}),
    ("Would you turn Bluetooth off?", {"settings.set_bluetooth": {"enabled": False}}),
    ("What about a dark theme?", {"settings.set_dark_mode": {"enabled": True}}),
    ("Why don't you open the calculator?", {"apps.open": {}}),
]


def _matches(expected: dict, steps) -> bool:
    return all(any(s.tool == tool and all(str(s.args.get(k)).rstrip("/")
                                          in (v if isinstance(v, tuple) else (str(v),))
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
        elif isinstance(expected, frozenset):
            correct = (valid and not out.plan.needs and expected <= tools
                       and tools - expected <= READ_ONLY)
        elif isinstance(expected, dict):
            # a plan for something that only reads must not change anything either
            correct = (valid and not out.plan.needs and _matches(expected, out.plan.steps)
                       and (tools <= READ_ONLY or not set(expected) <= READ_ONLY))
        elif expected == "unsupported":
            correct = valid and out.plan.needs == "unsupported" and not out.plan.steps
        elif not expected:  # must escalate
            correct = valid and out.plan.needs in ("in_app", "vision", "unsupported")
        else:
            correct = valid and expected <= tools and not out.plan.needs
        plan = [[s.tool, s.args] for s in out.plan.steps] if valid else []
        # what the router does next: a plan that changes something is checked before it runs
        asked = None
        if valid and plan and (out.dropped or
                               not all(s.tool in READ_ONLY for s in out.plan.steps)):
            asked = not agent.planner.check(request, out.plan)[0]
        rows.append({"asked": asked, "unsupported": expected == "unsupported",
                     "dropped": [[s.tool, s.args] for s in out.dropped],
                     "plan": plan, "request": request, "valid": valid, "correct": correct, "ms": ms,
                     "tokens_out": out.response.tokens_out if out.response else 0,
                     "error": out.error})
    agent.close()
    return {"model": model, "constrained": constrain, "rows": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--models", default="qwen3:4b,qwen3:8b")
    parser.add_argument("--out", default=str(ROOT.parent / "docs" / "results" / "plan-validity"))
    parser.add_argument("--set", choices=("base", "web", "cannot", "heldout", "extras",
                                          "extras-heldout", "tools", "tools-heldout",
                                          "later-heldout", "times-heldout", "questions",
                                          "questions-heldout", "asks-heldout"),
                        default="base")
    parser.add_argument("--grammar", choices=("both", "on"), default="both")
    args = parser.parse_args(argv)
    items = {"base": requests(), "web": WEB, "cannot": CANNOT, "heldout": HELDOUT,
             "extras": EXTRAS, "extras-heldout": EXTRAS_HELDOUT,
             "tools": TOOLS, "tools-heldout": TOOLS_HELDOUT,
             "later-heldout": LATER_HELDOUT, "times-heldout": TIMES_HELDOUT,
             "questions": QUESTIONS, "questions-heldout": QUESTIONS_HELDOUT,
             "asks-heldout": ASKS_HELDOUT}[args.set]
    grammars = (True, False) if args.grammar == "both" else (True,)
    runs = [measure(m, c, items) for m in args.models.split(",") for c in grammars]
    Path(args.out + ".json").write_text(json.dumps(runs, indent=1), encoding="utf-8")
    what = (f"{len(items)} requests ({len(items) - len(EXTRA)} from the dev tasks, {len(EXTRA)} "
            "extra requests; the prompt changed since, so a development set)"
            if args.set == "base"
            else f"{len(items)} web and data requests (tools and key arguments checked)"
            if args.set == "web"
            else f"{len(items)} requests (the tools asked for, and no other step that changes "
            "something)" if args.set.startswith("extras")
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
