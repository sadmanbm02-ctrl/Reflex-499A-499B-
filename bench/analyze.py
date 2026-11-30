"""
Summarize benchmark results (proposal Section 6.3 metrics).

    python -m bench.analyze bench/results/dev-20261201-101500.json

Per condition: success rate, median and 90th-percentile end-to-end latency,
mean model calls per task, share of runs served at R0, and total cost.
(Bootstrap 95% confidence intervals are added with the full study in CSE499B.)
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[idx]


def summarize(rows: list[dict], ui=None) -> dict:
    out: dict[str, dict] = {}
    for condition in sorted({r["condition"] for r in rows}):
        rs = [r for r in rows if r["condition"] == condition]
        ms = [r["total_ms"] for r in rs]
        out[condition] = {
            "runs": len(rs),
            "success_rate": sum(r["success"] for r in rs) / len(rs),
            "median_ms": statistics.median(ms),
            "p90_ms": percentile(ms, 0.9),
            "mean_model_calls": sum(r["model_calls"] for r in rs) / len(rs),
            "r0_share": sum(r["rung"] == "R0" for r in rs) / len(rs),
            "cost_usd": sum(r["cost_usd"] for r in rs),
        }
    if ui is not None:
        ui.heading("Summary")
        ui.table(["condition", "runs", "success", "median ms", "p90 ms", "calls/task", "at R0"],
                 [[c, str(s["runs"]), f"{s['success_rate']:.0%}", f"{s['median_ms']:.1f}",
                   f"{s['p90_ms']:.1f}", f"{s['mean_model_calls']:.2f}", f"{s['r0_share']:.0%}"]
                  for c, s in out.items()])
    return out


def main(argv: list[str] | None = None) -> int:
    from reflex.cli.display import Display

    args = argv if argv is not None else sys.argv[1:]
    if not args:
        files = sorted((Path(__file__).parent / "results").glob("*.json"))
        if not files:
            print("No results yet. Run: python -m bench.run")
            return 1
        args = [str(files[-1])]
    rows = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    summarize(rows, Display())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
