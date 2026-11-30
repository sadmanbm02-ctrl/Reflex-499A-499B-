"""
Summarize benchmark results (proposal Section 6.3 metrics and 6.4 hypotheses).

    python -m bench.analyze                              # newest file in bench/results/
    python -m bench.analyze FILE.json
    python -m bench.analyze FILE.json --markdown OUT.md  # tables for the report

Per condition: success rate, median and 90th-percentile end-to-end latency
(with a bootstrap 95% confidence interval for the median), mean model calls
per task, the share of runs served at R0, and cost. When the file also holds
the B2 baseline, the comparison behind H2 and the five-run learning curve
behind H3 are printed too.

Latency and model calls are computed over tasks the current system is meant
to finish. Tasks marked ``requires: R2`` (CSE499B) still count in the success
rate, and are reported separately.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from pathlib import Path

LABELS = {
    "reflex_cold": "Reflex, cold (first run)",
    "reflex_warm": "Reflex, warm (repeats)",
    "b2_cold": "B2 Tool-ReAct (first run)",
    "b2_warm": "B2 Tool-ReAct (repeats)",
}


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[idx]


def bootstrap_ci(values: list[float], n: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% bootstrap confidence interval of the median (fixed seed, reproducible)."""
    if len(values) < 2:
        return (values[0], values[0]) if values else (0.0, 0.0)
    rng = random.Random(seed)
    meds = sorted(statistics.median(rng.choices(values, k=len(values))) for _ in range(n))
    return meds[int(0.025 * n)], meds[int(0.975 * n) - 1]


def load(path: str | Path) -> tuple[dict, list[dict]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):  # files written before v0.1 had no metadata
        return {}, data
    return data.get("meta", {}), data["rows"]


def latency(row: dict) -> float:
    """End-to-end latency of a run, without free-tier rate-limit waits.

    A free API tier sometimes answers "slow down" (HTTP 429); Reflex then waits
    and retries. That waiting depends on the account's quota, not on the
    system, so it is reported separately (``rate_limit_wait``) and left out
    here. With the offline planner or a paid key it is always 0.
    """
    return row["total_ms"] - (row.get("stage_ms") or {}).get("rate_limit_wait", 0.0)


def summarize(rows: list[dict], ui=None, meta: dict | None = None) -> dict:
    """Compute every number the report needs; print tables if ``ui`` is given."""
    out: dict = {"conditions": {}, "comparisons": {}, "curve": {}}
    order = [c for c in LABELS if any(r["condition"] == c for r in rows)]
    order += sorted({r["condition"] for r in rows} - set(order))
    for condition in order:
        rs = [r for r in rows if r["condition"] == condition]
        scored = [r for r in rs if not r.get("expected_fail")]
        ms = [latency(r) for r in scored] or [0.0]
        out["conditions"][condition] = {
            "runs": len(rs),
            "success_rate": sum(r["success"] for r in rs) / len(rs),
            "success_in_scope": (sum(r["success"] for r in scored) / len(scored)
                                 if scored else 0.0),
            "expected_fail": len(rs) - len(scored),
            "median_ms": statistics.median(ms),
            "mean_ms": statistics.fmean(ms),
            "median_ci": bootstrap_ci(ms),
            "p90_ms": percentile(ms, 0.9),
            "mean_model_calls": (sum(r["model_calls"] for r in scored) / len(scored)
                                 if scored else 0.0),
            "r0_share": sum(r["rung"] == "R0" for r in scored) / max(len(scored), 1),
            "cost_usd": sum(r["cost_usd"] for r in rs),
        }
    c = out["conditions"]
    for phase in ("cold", "warm"):
        a, b = c.get(f"reflex_{phase}"), c.get(f"b2_{phase}")
        if a and b and b["median_ms"] > 0:
            out["comparisons"][phase] = {
                "latency_reduction": 1 - a["median_ms"] / b["median_ms"],
                "mean_reduction": 1 - a["mean_ms"] / b["mean_ms"] if b["mean_ms"] else 0.0,
                "reflex_median_ms": a["median_ms"], "b2_median_ms": b["median_ms"],
                "reflex_mean_ms": a["mean_ms"], "b2_mean_ms": b["mean_ms"],
                "reflex_calls": a["mean_model_calls"], "b2_calls": b["mean_model_calls"],
            }
    for agent in ("reflex", "b2"):
        reps = sorted({r["rep"] for r in rows if r.get("agent") == agent})
        curve = []
        for rep in reps:
            rs = [r for r in rows if r.get("agent") == agent and r["rep"] == rep
                  and not r.get("expected_fail")]
            if rs:
                curve.append({"rep": rep,
                              "median_ms": statistics.median(latency(r) for r in rs),
                              "mean_ms": statistics.fmean(latency(r) for r in rs),
                              "mean_calls": sum(r["model_calls"] for r in rs) / len(rs),
                              "r0_share": sum(r["rung"] == "R0" for r in rs) / len(rs)})
        if curve:
            out["curve"][agent] = curve
    if ui is not None:
        _print(out, ui, meta or {})
    return out


def _print(s: dict, ui, meta: dict) -> None:
    ui.heading("Summary")
    ui.table(["condition", "runs", "success", "median ms", "p90 ms", "calls/task", "at R0"],
             [[k, str(v["runs"]), f"{v['success_rate']:.0%}", f"{v['median_ms']:.1f}",
               f"{v['p90_ms']:.1f}", f"{v['mean_model_calls']:.2f}", f"{v['r0_share']:.0%}"]
              for k, v in s["conditions"].items()])
    xfail = sum(v["expected_fail"] for v in s["conditions"].values())
    if xfail:
        ui.print(f"  {xfail} run(s) are expected failures (need rung R2, CSE499B). They count in "
                 "'success' and are left out of latency and calls.")
    for phase, comp in s["comparisons"].items():
        ui.print(f"  {phase} runs: Reflex median {comp['reflex_median_ms']:.1f} ms vs B2 "
                 f"{comp['b2_median_ms']:.1f} ms ({_change(comp['latency_reduction'])}), mean "
                 f"{comp['reflex_mean_ms']:.1f} vs {comp['b2_mean_ms']:.1f} ms "
                 f"({_change(comp['mean_reduction'])}); "
                 f"model calls {comp['reflex_calls']:.2f} vs {comp['b2_calls']:.2f} per task")
    if meta.get("provider") == "offline" and not meta.get("call_ms"):
        ui.print("  Note: offline planner with no simulated model delay. These timings show "
                 "the pipeline's own overhead, not end-to-end latency with a hosted model.")


def _change(reduction: float) -> str:
    """0.62 -> '62% lower'; -0.4 -> '40% higher'; 0.9995 -> '99.9% lower'.

    Near 100% one decimal is kept (rounded down), so a cut from 3.7 s to
    1.7 ms is not printed as "100% lower", which would mean zero time.
    """
    if 0.995 <= reduction < 1:
        return f"{int(reduction * 1000) / 10:.1f}% lower"
    return f"{reduction:.0%} lower" if reduction >= 0 else f"{-reduction:.0%} higher"


def to_markdown(meta: dict, rows: list[dict]) -> str:
    """Report-ready tables (used for docs/results/)."""
    s = summarize(rows)
    lines = [f"Suite `{meta.get('suite', '?')}`, {meta.get('tasks', '?')} tasks, provider "
             f"`{meta.get('provider', '?')}`, simulated wait per model call "
             f"{meta.get('call_ms', 0):g} ms, Reflex {meta.get('reflex_version', '?')}, "
             f"Python {meta.get('python', '?')} on {meta.get('os', '?')}, "
             f"{meta.get('created', '')}.", ""]
    if meta.get("note"):
        lines += [f"Note: {meta['note']}.", ""]
    lines += ["| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task "
             "| At R0 |", "|---|---|---|---|---|---|---|"]
    for k, v in s["conditions"].items():
        lo, hi = v["median_ci"]
        lines.append(f"| {LABELS.get(k, k)} | {v['runs']} | {v['success_rate']:.0%} | "
                     f"{v['median_ms']:.1f} ({lo:.1f}–{hi:.1f}) | {v['p90_ms']:.1f} | "
                     f"{v['mean_model_calls']:.2f} | {v['r0_share']:.0%} |")
    if s["comparisons"]:
        lines += ["", "| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | "
                  "Model calls / task: Reflex vs B2 |", "|---|---|---|---|"]
        for phase, comp in s["comparisons"].items():
            lines.append(f"| {'First runs' if phase == 'cold' else 'Repeats'} | "
                         f"{comp['reflex_median_ms']:.1f} vs {comp['b2_median_ms']:.1f} ms "
                         f"({_change(comp['latency_reduction'])}) | "
                         f"{comp['reflex_mean_ms']:.1f} vs {comp['b2_mean_ms']:.1f} ms "
                         f"({_change(comp['mean_reduction'])}) | {comp['reflex_calls']:.2f} vs "
                         f"{comp['b2_calls']:.2f} |")
    if len(s["curve"].get("reflex", [])) > 2:  # a learning curve needs several runs
        lines += ["", "| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | "
                  "B2 calls |", "|---|---|---|---|---|---|"]
        b2 = {p["rep"]: p for p in s["curve"].get("b2", [])}
        for p in s["curve"]["reflex"]:
            q = b2.get(p["rep"])
            lines.append(f"| {p['rep']} | {p['median_ms']:.1f} | {p['mean_calls']:.2f} | "
                         f"{p['r0_share']:.0%} | "
                         f"{q['median_ms']:.1f} | {q['mean_calls']:.2f} |" if q else
                         f"| {p['rep']} | {p['median_ms']:.1f} | {p['mean_calls']:.2f} | "
                         f"{p['r0_share']:.0%} | – | – |")
    waited = sum((r.get("stage_ms") or {}).get("rate_limit_wait", 0.0) for r in rows)
    if waited:
        lines += ["", f"Latency excludes {waited / 1000:.1f} s of free-tier rate-limit waiting "
                  "(HTTP 429 retries) across all runs; the raw totals are in the JSON file."]
    xf = sorted({r["task"] for r in rows if r.get("expected_fail")})
    if xf:
        lines += ["", f"Expected failures (need rung R2, CSE499B): {', '.join(xf)}. They count "
                  "in the success column and are left out of latency and model calls."]
    fails = sorted({f"{r['task']} ({r['condition']}: {r['why']})" for r in rows
                    if not r["success"] and not r.get("expected_fail")})
    if fails:
        lines += ["", "Unexpected failures: " + "; ".join(fails) + "."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    from reflex.cli.display import Display

    parser = argparse.ArgumentParser(description="Summarize DeskBench results.")
    parser.add_argument("file", nargs="?", help="results JSON (default: the newest)")
    parser.add_argument("--markdown", help="also write report tables to this file")
    args = parser.parse_args(argv)
    path = args.file
    if path is None:
        files = sorted((Path(__file__).parent / "results").glob("*.json"))
        if not files:
            print("No results yet. Run: python -m bench.run")
            return 1
        path = str(files[-1])
    meta, rows = load(path)
    summarize(rows, Display(), meta)
    if args.markdown:
        Path(args.markdown).write_text(to_markdown(meta, rows), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
