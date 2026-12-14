"""Write the chart data of the report from the recorded result files.

Run from the repository root:  python docs/report/make_data.py
The .tex files in docs/report/data/ are inputs of CSE499A_Report.tex, so the
charts are never typed by hand.
"""

import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
OUT = HERE / "data"

PILOTS = {"win": "pilot-local-qwen3-8b-pooled", "lin": "pilot-wsl-qwen3-8b-pooled"}


def rows_of(name):
    rows = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))["rows"]
    return [r for r in rows if not r["requires"]]  # in-app tasks have no latency to compare


def ecdf(values):
    ordered = sorted(values)
    n = len(ordered)
    points = [(ordered[0], 0.0)] + [(v, 100 * (i + 1) / n) for i, v in enumerate(ordered)]
    return " ".join(f"({x:.2f},{y:.1f})" for x, y in points)


def write_ecdf():
    styles = [("reflex_cold", "rflx,very thick"), ("b2_cold", "base,very thick,densely dashed"),
              ("reflex_warm", "rflx!55,very thick,dotted")]
    for key, name in PILOTS.items():
        rows = rows_of(name)
        lines = []
        for condition, style in styles:
            values = [r["total_ms"] for r in rows if r["condition"] == condition]
            lines.append(f"\\addplot[const plot,mark=none,{style}] coordinates {{{ecdf(values)}}};")
        (OUT / f"ecdf-{key}.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def stage_means(rows, condition):
    """Mean milliseconds per run of five parts that add up to the run."""
    sel = [r["stage_ms"] for r in rows if r["condition"] == condition]

    def mean(*names):
        return statistics.mean(sum(s.get(n, 0.0) for n in names) for s in sel)

    plan, read, write = mean("plan"), mean("prompt_eval"), mean("generate")
    return [mean("match", "perceive"), read, write, max(plan - read - write, 0.0),
            mean("act", "verify")]


def write_stages():
    conditions = ["reflex_warm", "b2_cold", "reflex_cold"]  # bottom to top in the chart
    for key, name in PILOTS.items():
        rows = rows_of(name)
        parts = [stage_means(rows, c) for c in conditions]
        lines = []
        for i, colour in enumerate(["stOwn", "stRead", "stWrite", "stOther", "stTool"]):
            coords = " ".join(f"({p[i]:.1f},{y})" for y, p in enumerate(parts))
            lines.append(f"\\addplot[fill={colour},draw=white,line width=0.4pt] "
                         f"coordinates {{{coords}}};")
        for y, (condition, p) in enumerate(zip(conditions, parts, strict=True)):
            # label with the mean run time (as in the tables); the parts leave out under 2 ms
            total = statistics.mean(r["total_ms"] for r in rows if r["condition"] == condition)
            lines.append(f"\\node[anchor=west,font=\\footnotesize] at (axis cs:{sum(p):.1f},{y}) "
                         f"{{{total:.0f}\\,ms}};")
        (OUT / f"stages-{key}.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(key, {c: [round(v, 1) for v in p] for c, p in zip(conditions, parts, strict=True)})


def write_plan_times():
    data = json.loads((RESULTS / "plan-validity.json").read_text(encoding="utf-8"))
    medians = {(d["model"], d["constrained"]): statistics.median(r["ms"] for r in d["rows"])
               for d in data}
    lines = []
    for constrained, style in [(True, "fill=rflx,draw=rflx"), (False, "fill=base,draw=base")]:
        coords = " ".join(f"({{Qwen3 {m[-2:].upper()}}},{medians[(m, constrained)]:.0f})"
                          for m in ("qwen3:4b", "qwen3:8b"))
        lines.append(f"\\addplot[{style}] coordinates {{{coords}}};")
    (OUT / "plan-times.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print({f"{m} grammar={c}": round(v) for (m, c), v in medians.items()})


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    write_ecdf()
    write_stages()
    write_plan_times()
