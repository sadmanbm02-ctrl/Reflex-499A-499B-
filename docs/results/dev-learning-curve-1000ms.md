Suite `dev`, 15 tasks, provider `offline`, simulated wait per model call 1000 ms, Reflex 0.1.0, Python 3.13.18 on Linux, 2026-11-30 01:56:34.

| Condition | Runs | Success | Median ms (95% CI) | p90 ms | Model calls / task | At R0 |
|---|---|---|---|---|---|---|
| Reflex, cold (first run) | 15 | 93% | 1002.9 (1002.5–1004.0) | 1006.0 | 0.86 | 14% |
| Reflex, warm (repeats) | 60 | 93% | 1.0 (0.8–1.5) | 3.1 | 0.02 | 98% |
| B2 Tool-ReAct (first run) | 15 | 93% | 2003.3 (2001.8–3003.2) | 4004.4 | 2.64 | 0% |
| B2 Tool-ReAct (repeats) | 60 | 93% | 2003.7 (2002.2–3002.8) | 4003.8 | 2.64 | 0% |

| Comparison | Median: Reflex vs B2 | Mean: Reflex vs B2 | Model calls / task: Reflex vs B2 |
|---|---|---|---|
| First runs | 1002.9 vs 2003.3 ms (50% lower) | 860.7 vs 2645.7 ms (67% lower) | 0.86 vs 2.64 |
| Repeats | 1.0 vs 2003.7 ms (99.9% lower) | 19.4 vs 2646.3 ms (99% lower) | 0.02 vs 2.64 |

| Run | Reflex median ms | Reflex calls | Reflex at R0 | B2 median ms | B2 calls |
|---|---|---|---|---|---|
| 1 | 1002.9 | 0.86 | 14% | 2003.3 | 2.64 |
| 2 | 1.3 | 0.07 | 93% | 2003.7 | 2.64 |
| 3 | 1.1 | 0.00 | 100% | 2003.3 | 2.64 |
| 4 | 0.9 | 0.00 | 100% | 2003.8 | 2.64 |
| 5 | 0.8 | 0.00 | 100% | 2003.9 | 2.64 |

Expected failures (need rung R2, CSE499B): inapp-01. They count in the success column and are left out of latency and model calls.
