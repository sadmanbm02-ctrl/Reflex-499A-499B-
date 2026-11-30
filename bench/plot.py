"""
Learning-curve figure (proposal Section 6.3: "latency and model calls over
five repetitions of each recurring task").

    python -m bench.plot docs/results/dev-learning-curve-1000ms.json docs/figures/learning-curve.svg

Writes a self-contained SVG with two panels side by side: median latency per
run, and mean model calls per task per run, for Reflex and the B2 baseline.
Two panels instead of one chart with two y-axes, because the two measures have
different units. No plotting library is needed, so the figure can be rebuilt on
any machine that runs the benchmark. The SVG follows the viewer's light or dark
theme.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from bench.analyze import load, summarize

W, H = 880, 400
PANEL_W, PANEL_H = 360, 230
TOP, LEFT_PAD = 112, 56
GAP = 88

STYLE = """
  .bg { fill: #ffffff; }
  .t1 { fill: #191919; } .t2 { fill: #666666; }
  .grid { stroke: #e6e6e6; } .axis { stroke: #b8b8b8; }
  .s1 { stroke: #257de0; } .f1 { fill: #257de0; }
  .s2 { stroke: #f47230; } .f2 { fill: #f47230; }
  .ring { stroke: #ffffff; }
  @media (prefers-color-scheme: dark) {
    .bg { fill: #191919; }
    .t1 { fill: #efefef; } .t2 { fill: #9c9c9c; }
    .grid { stroke: #333333; } .axis { stroke: #555555; }
    .s1 { stroke: #338ced; } .f1 { fill: #338ced; }
    .s2 { stroke: #e76624; } .f2 { fill: #e76624; }
    .ring { stroke: #191919; }
  }
  text { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
"""


def _nice_step(v: float, ticks: int = 4) -> float:
    """A round tick step (1, 2, 2.5 or 5 x 10^k) so that ``ticks`` steps cover ``v``."""
    raw = max(v, 1e-9) / ticks
    mag = 10 ** math.floor(math.log10(raw))
    for step in (1, 2, 2.5, 5, 10):
        if raw <= step * mag:
            return step * mag
    return 10 * mag


def _num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _panel(x0: float, title: str, unit: str, series: list[tuple[str, int, list[float]]],
           reps: list[int], fmt) -> list[str]:
    step = _nice_step(max(max(vals) for _, _, vals in series) * 1.05)
    ymax = step * 4
    out = [f'<text class="t1" x="{x0}" y="{TOP - 30}" font-size="14" '
           f'font-weight="600">{title}</text>',
           f'<text class="t2" x="{x0}" y="{TOP - 13}" font-size="12">{unit}</text>']

    def px(i: int) -> float:
        return x0 + LEFT_PAD + (PANEL_W - LEFT_PAD - 70) * (i / max(len(reps) - 1, 1))

    def py(v: float) -> float:
        return TOP + PANEL_H - PANEL_H * (v / ymax)

    for k in range(5):  # recessive horizontal grid with value labels
        v = ymax * k / 4
        y = py(v)
        cls = "axis" if k == 0 else "grid"
        out.append(f'<line class="{cls}" x1="{x0 + LEFT_PAD}" x2="{px(len(reps) - 1) + 8}" '
                   f'y1="{y:.1f}" y2="{y:.1f}" stroke-width="1"/>')
        out.append(f'<text class="t2" x="{x0 + LEFT_PAD - 8}" y="{y + 4:.1f}" font-size="11" '
                   f'text-anchor="end">{fmt(v)}</text>')
    for i, rep in enumerate(reps):
        out.append(f'<text class="t2" x="{px(i):.1f}" y="{TOP + PANEL_H + 20}" font-size="11" '
                   f'text-anchor="middle">{rep}</text>')
    out.append(f'<text class="t2" x="{(x0 + LEFT_PAD + px(len(reps) - 1)) / 2:.1f}" '
               f'y="{TOP + PANEL_H + 40}" font-size="12" text-anchor="middle">'
               'run of the same task</text>')
    label_y: list[float] = []
    for name, slot, vals in series:
        pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(vals))
        out.append(f'<polyline class="s{slot}" points="{pts}" fill="none" stroke-width="2" '
                   'stroke-linejoin="round" stroke-linecap="round"/>')
        for i, v in enumerate(vals):
            out.append(f'<circle class="f{slot} ring" cx="{px(i):.1f}" cy="{py(v):.1f}" r="4.5" '
                       f'stroke-width="2"><title>{name}, run {reps[i]}: {fmt(v)}</title></circle>')
        # Direct label at the line end; nudge apart if two labels would collide.
        y = py(vals[-1]) + 4
        for other in label_y:
            if abs(y - other) < 14:
                y = other - 14 if y <= other else other + 14
        label_y.append(y)
        out.append(f'<text class="t1" x="{px(len(vals) - 1) + 12:.1f}" y="{y:.1f}" '
                   f'font-size="12">{name}</text>')
    return out


def render_svg(rows: list[dict], meta: dict) -> str:
    s = summarize(rows)
    reflex, b2 = s["curve"].get("reflex", []), s["curve"].get("b2", [])
    if not reflex:
        raise SystemExit("No learning-curve data (run bench.run with --repeats).")
    reps = [p["rep"] for p in reflex]
    lat = [("Reflex", 1, [p["median_ms"] / 1000 for p in reflex])]
    calls = [("Reflex", 1, [p["mean_calls"] for p in reflex])]
    if b2:
        lat.append(("B2 Tool-ReAct", 2, [p["median_ms"] / 1000 for p in b2]))
        calls.append(("B2 Tool-ReAct", 2, [p["mean_calls"] for p in b2]))
    note = (f"DeskBench dev split, {meta.get('tasks', '?')} tasks, sandbox, "
            f"{meta.get('provider', '?')} planner")
    if meta.get("call_ms"):
        note += f", {meta['call_ms']:g} ms simulated wait per model call"
    body = [f'<rect class="bg" width="{W}" height="{H}"/>',
            '<text class="t1" x="24" y="30" font-size="16" font-weight="600">'
            'Learning curve: Reflex gets faster on repeats, B2 does not</text>',
            f'<text class="t2" x="24" y="50" font-size="12">{note}</text>']
    body += _panel(24, "Median latency per run", "seconds", lat, reps, _num)
    body += _panel(24 + PANEL_W + GAP, "Model calls per task", "mean per run", calls, reps,
                   _num)
    desc = "; ".join(f"run {p['rep']}: Reflex {p['median_ms']:.0f} ms, "
                     f"{p['mean_calls']:.2f} calls" for p in reflex)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" '
            f'height="{H}" role="img" aria-labelledby="t d">'
            f'<title id="t">Reflex learning curve</title><desc id="d">{desc}</desc>'
            f"<style>{STYLE}</style>" + "".join(body) + "</svg>\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw the learning-curve figure.")
    parser.add_argument("results", help="results JSON from bench.run --repeats N")
    parser.add_argument("out", help="SVG file to write")
    args = parser.parse_args(argv)
    meta, rows = load(args.results)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(render_svg(rows, meta), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
