"""Write the charts and tables of the CSE499B report from the recorded result files.

Run from the repository root:  python docs/499B/report/make_data.py
It stops when a number does not agree with the analysis.txt beside the raw files.
"""

import json
import re
import statistics
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from bench.analyze import latency  # noqa: E402

RESULTS = HERE.parent / "results"
OUT = HERE / "data"
MAIN = ("reflex_cold", "reflex_warm", "b2_cold", "b1_cold")
NAMES = {"reflex_cold": "Reflex, first run", "reflex_warm": "Reflex, repeat", "b2_cold": "B2",
         "b1_cold": "B1"}


def rows_of(folder):
    rows = []
    for path in sorted((RESULTS / folder).glob("*-[123].json")):
        rows += json.loads(path.read_text(encoding="utf-8"))["rows"]
    return rows


def of(rows, condition):
    return [r for r in rows if r["condition"] == condition]


def check(folder, rows):
    """Success, median and calls of every condition must be those of analysis.txt."""
    text = (RESULTS / folder / "analysis.txt").read_text(encoding="utf-8")
    line = re.compile(r"^\s+([\w-]+_(?:cold|warm))\s+(\d+)\s+(\d+)%\s+(?:\d+%\s+)?"
                      r"([\d.]+)\s+[\d.]+\s+([\d.]+)", re.M)
    found = line.findall(text)
    assert found, f"no summary table in {folder}/analysis.txt"
    for condition, runs, success, median, calls in found:
        sel = of(rows, condition)
        assert len(sel) == int(runs), (folder, condition, len(sel))
        assert round(100 * sum(r["success"] for r in sel) / len(sel)) == int(success), condition
        assert abs(statistics.median(latency(r) for r in sel) - float(median)) < 0.06, condition
        assert abs(statistics.mean(r["model_calls"] for r in sel) - float(calls)) < 0.006, condition
    print(folder, "agrees with its analysis:", len(found), "conditions")


def write(name, lines):
    (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_ecdf(rows, suffix):
    styles = {"reflex_warm": "rflx!55,very thick,dotted", "reflex_cold": "rflx,very thick",
              "b2_cold": "base,very thick,densely dashed", "b1_cold": "ink,thick,dash dot"}
    lines = []
    for condition, style in styles.items():
        times = sorted(latency(r) for r in of(rows, condition))
        points = [(times[0], 0.0)] + [(t, 100 * (i + 1) / len(times)) for i, t in enumerate(times)]
        coords = " ".join(f"({x:.1f},{y:.1f})" for x, y in points)
        lines.append(f"\\addplot[const plot,mark=none,{style}] coordinates {{{coords}}};")
    write(f"ecdf{suffix}.tex", lines)


def write_matrix(rows, suffix):
    """One column per task, one row per condition, the number of successful rounds in the cell."""
    tasks = sorted({(r["category"], r["task"]) for r in rows})
    lines, x, start, last = [], 0.0, 0.0, tasks[0][0]
    fills = {3: ("rflx", "white"), 2: ("rflx!55", "white"), 1: ("rflx!22", "ink"),
             0: ("white", "bad")}

    def bracket(category, a, b):
        short = category.split(" and ")[0].split(",")[0].replace("System settings", "Settings")
        short = short.replace("Information", "Info").replace("Multi-step workflows", "Multi-step")
        lines.append(f"\\draw[ink!50] ({a:.2f},0.25) -- ({b - 0.06:.2f},0.25);")
        lines.append(f"\\node[tag,anchor=south] at ({(a + b) / 2:.2f},0.25) {{{short}}};")

    for category, task in tasks:
        if category != last:
            bracket(last, start, x)
            x += 0.16
            start, last = x, category
        for row, condition in enumerate(MAIN):
            n = sum(r["success"] for r in of(rows, condition) if r["task"] == task)
            (fill, text), y = fills[n], -row * 0.46
            lines.append(f"\\draw[draw=ink!35,line width=0.3pt,fill={fill}] ({x:.2f},{y:.2f}) "
                         f"rectangle +(0.33,-0.4);")
            lines.append(f"\\node[font=\\scriptsize,text={text}] "
                         f"at ({x + 0.165:.3f},{y - 0.2:.2f}) {{{n}}};")
        lines.append(f"\\node[tag,rotate=90,anchor=east] at ({x + 0.165:.3f},-1.86) {{{task}}};")
        x += 0.37
    bracket(last, start, x)
    for row, condition in enumerate(MAIN):
        lines.append(f"\\node[tag,anchor=east] at (-0.05,{-row * 0.46 - 0.2:.2f}) "
                     f"{{{NAMES[condition]}}};")
    write(f"matrix{suffix}.tex", lines)


def write_stages(rows, suffix):
    """Mean time per run: the model (the second check included), acting, waiting for the screen."""
    lines = []
    for condition in MAIN:
        sel = of(rows, condition)

        def mean(*keys, sel=sel):
            return statistics.mean(sum(r["stage_ms"].get(k, 0) for k in keys) for r in sel)

        total = statistics.mean(latency(r) for r in sel)
        model, act, wait = mean("plan", "check"), mean("act"), mean("settle")
        cells = " & ".join(f"{v:,.0f}".replace(",", "\\,") for v in
                           (total, model, act, wait, total - model - act - wait))
        lines.append(f"{NAMES[condition]} & {cells} & {100 * model / total:.0f}\\%\\\\")
    write(f"stages{suffix}.tex", lines)
    print("\n".join(lines))


def write_tasks():
    lines = ["\\begin{longtable}{@{}P{17mm}P{136mm}@{}}", "\\toprule", "Task & Request\\\\",
             "\\midrule", "\\endhead"]
    for path in sorted((HERE.parents[2] / "bench/tasks/test").glob("*.yaml")):
        task = yaml.safe_load(path.read_text(encoding="utf-8"))
        request = task["request"].replace("%", "\\%").replace("_", "\\_")
        lines.append(f"{task['id']} & {request}\\\\")
    write("tasks.tex", [*lines, "\\bottomrule", "\\end{longtable}"])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name in ("ubuntu-main", "ubuntu-qwen3-8b", "ubuntu-ablation"):
        check(name, rows_of(name))
    for name, suffix in (("ubuntu-main2", ""), ("windows-main", "-windows")):
        if (RESULTS / name).exists():
            main = rows_of(name)
            check(name, main)
            write_ecdf(main, suffix)
            write_matrix(main, suffix)
            write_stages(main, suffix)
    write_tasks()
